import io
import os
import stat
import subprocess
from types import SimpleNamespace

import dj_database_url
import pytest

from vueda import update
from vueda.cli import error_color
from vueda.update import BACKUP_REV_ENV
from vueda.update import print_trace
from vueda.update import update_for_main


def test_print_trace_prints_each_trace_line_with_the_error_prefix():
    stderr = io.StringIO()

    print_trace(stderr, "Could not get tags.", "fatal: not a git repository\nStopping at filesystem boundary.\n")

    prefix = f"{error_color('Error')}: "
    assert stderr.getvalue().splitlines() == [
        f"{prefix}Could not get tags.",
        f"{prefix}fatal: not a git repository",
        f"{prefix}Stopping at filesystem boundary.",
    ]


class HandOffError(Exception):
    """Stands in for ``os.execvp``, which never returns when it succeeds."""


@pytest.fixture
def deployment(monkeypatch):
    """
    Replace git, the package manager, settings, and ``os.execvp`` with recorders.
    ``configure_django_settings`` fails the test unless the test sets ``settings``.
    The recorder for commands copies each ``PGPASSFILE`` while the file exists. It fails each command with
    ``command_exit_code`` when the test sets it.
    """
    state = SimpleNamespace(
        package_manager="uv",
        commands=[],
        extra_envs=[],
        password_files=[],
        command_exit_code=0,
        chdirs=[],
        settings=None,
        head="abc1234",
    )
    # Register the variable so that monkeypatch removes it after the test, whatever pull sets.
    monkeypatch.setenv(BACKUP_REV_ENV, "")

    def fake_git(command, **_kwargs):
        if command[:3] == ["git", "rev-parse", "--short"]:
            return subprocess.CompletedProcess(command, 0, stdout=f"{state.head}\n".encode(), stderr=b"")
        if command[:3] == ["git", "rev-parse", "--abbrev-ref"]:
            return subprocess.CompletedProcess(command, 0, stdout=b"release\n", stderr=b"")
        raise AssertionError(f"unexpected subprocess.run: {command}")

    def fake_settings(_manage_py_dir):
        if state.settings is None:
            raise AssertionError("imported project settings")
        return state.settings

    def fake_eval(_stdout, _stderr, command, cwd=None, extra_env=None, shell=False):
        state.commands.append(command)
        state.extra_envs.append(extra_env)
        password_path = (extra_env or {}).get("PGPASSFILE")
        if password_path:
            with open(password_path) as password_file:
                contents = password_file.read()
            mode = stat.S_IMODE(os.stat(password_path).st_mode)
            state.password_files.append(SimpleNamespace(path=password_path, contents=contents, mode=mode))
        if state.command_exit_code:
            raise update.ExitWithCode(code=state.command_exit_code)

    def fake_execvp(file, args):
        raise HandOffError(file, args)

    monkeypatch.setattr(update.subprocess, "run", fake_git)
    monkeypatch.setattr(update, "detect_package_manager", lambda: (state.package_manager, "/repo", "/repo"))
    monkeypatch.setattr(update, "configure_django_settings", fake_settings)
    monkeypatch.setattr(update, "echo_and_eval_with_cwd", fake_eval)
    monkeypatch.setattr(update.os, "chdir", state.chdirs.append)
    monkeypatch.setattr(update.os, "execvp", fake_execvp)
    return state


def run_update(*argv):
    _run, parser = update_for_main(exit_on_error=False)
    return update.run(parser.parse_args(argv), exit_on_error=False, terminal_width=80)


def test_update_runs_pull_and_install_before_any_step_that_reads_settings():
    assert list(update.all_steps) == ["pull", "install", "backup", "static", "migrate", "post"]


def test_update_installs_without_settings_then_hands_the_rest_to_the_installed_vueda(deployment):
    with pytest.raises(HandOffError) as handed_off:
        run_update("--non-interactive")

    assert deployment.commands == [
        ["git", "pull", "--rebase", "--stat"],
        ["uv", "sync", "--frozen", "--no-dev"],
    ]
    assert handed_off.value.args == (
        "uv",
        ["uv", "run", "--no-sync", "vueda", "update", "backup", "--no-dev", "--non-interactive"],
    )
    assert deployment.chdirs == ["/repo"]


def test_update_hands_off_through_pipenv_and_passes_dev(deployment):
    deployment.package_manager = "pipenv"

    with pytest.raises(HandOffError) as handed_off:
        run_update("install", "--dev", "--non-interactive")

    assert deployment.commands == [["pipenv", "sync", "--dev"], ["pipenv", "clean"]]
    assert handed_off.value.args == (
        "pipenv",
        ["pipenv", "run", "vueda", "update", "backup", "--dev", "--non-interactive"],
    )


@pytest.mark.parametrize(
    ("package_manager", "flag", "expected"),
    [
        ("uv", "--dev", ["uv", "sync", "--frozen", "--dev"]),
        ("uv", "--no-dev", ["uv", "sync", "--frozen", "--no-dev"]),
        ("uv", None, ["uv", "sync", "--frozen", "--no-dev"]),
        ("pipenv", "--dev", ["pipenv", "sync", "--dev"]),
        ("pipenv", None, ["pipenv", "sync"]),
    ],
)
def test_install_chooses_dev_requirements_from_the_dev_flag(deployment, package_manager, flag, expected):
    deployment.package_manager = package_manager

    run_update("install", "--only", "--non-interactive", *([flag] if flag else []))

    assert deployment.commands[0] == expected


def test_update_with_only_install_does_not_hand_off(deployment):
    run_update("install", "--only", "--non-interactive")

    assert deployment.chdirs == []


def dump_path(command):
    return command[command.index("-f") + 1]


def test_backup_names_the_dump_after_the_revision_from_before_pull(deployment, monkeypatch, tmp_path):
    deployment.settings = SimpleNamespace(
        DATABASE_BACKUP_DIR=str(tmp_path),
        DATABASES={"default": {"NAME": "app", "USER": "deploy"}},
    )
    deployment.head = "new5678"
    monkeypatch.setenv(BACKUP_REV_ENV, "old1234")

    run_update("backup", "--only", "--non-interactive")

    assert dump_path(deployment.commands[-1]).endswith("@old1234.pg")
    assert BACKUP_REV_ENV not in update.os.environ


def test_backup_names_the_dump_after_head_without_a_recorded_revision(deployment, tmp_path):
    deployment.settings = SimpleNamespace(
        DATABASE_BACKUP_DIR=str(tmp_path),
        DATABASES={"default": {"NAME": "app", "USER": "deploy"}},
    )

    run_update("backup", "--only", "--non-interactive")

    assert dump_path(deployment.commands[-1]).endswith("@abc1234.pg")


def backup_settings(tmp_path, database):
    return SimpleNamespace(DATABASE_BACKUP_DIR=str(tmp_path), DATABASES={"default": database})


def test_backup_connects_to_the_host_port_and_user_from_database_url(deployment, tmp_path):
    database = dj_database_url.parse("postgres://deploy:s3cr%3At%5Cx@db.example.com:6543/app")
    deployment.settings = backup_settings(tmp_path, database)

    run_update("backup", "--only", "--non-interactive")

    command = deployment.commands[-1]
    assert command == [
        "pg_dump",
        "-Fc",
        "-f",
        dump_path(command),
        "-h",
        "db.example.com",
        "-p",
        "6543",
        "-U",
        "deploy",
        "app",
    ]
    assert not any("s3cr" in arg for arg in command)


def test_backup_passes_the_password_in_a_private_password_file(deployment, tmp_path):
    database = dj_database_url.parse("postgres://deploy:s3cr%3At%5Cx@db.example.com:6543/app")
    deployment.settings = backup_settings(tmp_path, database)

    run_update("backup", "--only", "--non-interactive")

    [password_file] = deployment.password_files
    assert deployment.extra_envs[-1] == {"PGPASSFILE": password_file.path}
    assert password_file.contents == "*:*:*:*:s3cr\\:t\\\\x\n"
    assert password_file.mode == stat.S_IRUSR | stat.S_IWUSR
    assert not os.path.exists(password_file.path)


def test_backup_deletes_the_password_file_when_pg_dump_fails(deployment, tmp_path):
    database = dj_database_url.parse("postgres://deploy:secret@db.example.com/app")
    # backup skips the cleanup when the folder does not exist, so pg_dump is the first command that fails.
    deployment.settings = backup_settings(tmp_path / "backups", database)
    deployment.command_exit_code = 1

    with pytest.raises(update.ExitWithCode):
        update.backup(io.StringIO(), io.StringIO(), non_interactive=True)

    [password_file] = deployment.password_files
    assert not os.path.exists(password_file.path)


def test_backup_uses_the_local_socket_and_os_user_for_a_database_name_only_url(deployment, tmp_path):
    deployment.settings = backup_settings(tmp_path, dj_database_url.parse("postgres:///app"))

    run_update("backup", "--only", "--non-interactive")

    command = deployment.commands[-1]
    assert command == ["pg_dump", "-Fc", "-f", dump_path(command), "app"]
    assert deployment.extra_envs[-1] is None


def test_backup_accepts_a_database_table_without_user_or_host(deployment, tmp_path):
    deployment.settings = backup_settings(tmp_path, {"ENGINE": "django.db.backends.postgresql", "NAME": "app"})

    run_update("backup", "--only", "--non-interactive")

    command = deployment.commands[-1]
    assert command == ["pg_dump", "-Fc", "-f", dump_path(command), "app"]
    assert deployment.extra_envs[-1] is None


def test_pull_records_the_revision_from_before_the_pull(deployment):
    run_update("pull", "--only", "--non-interactive")

    assert update.os.environ[BACKUP_REV_ENV] == "abc1234"
