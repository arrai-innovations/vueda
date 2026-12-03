import io
import subprocess
from types import SimpleNamespace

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
    """
    state = SimpleNamespace(
        package_manager="uv",
        commands=[],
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


def test_backup_names_the_dump_after_the_revision_from_before_pull(deployment, monkeypatch, tmp_path):
    deployment.settings = SimpleNamespace(
        DATABASE_BACKUP_DIR=str(tmp_path),
        DATABASES={"default": {"NAME": "app", "USER": "deploy"}},
    )
    deployment.head = "new5678"
    monkeypatch.setenv(BACKUP_REV_ENV, "old1234")

    run_update("backup", "--only", "--non-interactive")

    assert "@old1234.pg" in deployment.commands[-1]
    assert BACKUP_REV_ENV not in update.os.environ


def test_backup_names_the_dump_after_head_without_a_recorded_revision(deployment, tmp_path):
    deployment.settings = SimpleNamespace(
        DATABASE_BACKUP_DIR=str(tmp_path),
        DATABASES={"default": {"NAME": "app", "USER": "deploy"}},
    )

    run_update("backup", "--only", "--non-interactive")

    assert "@abc1234.pg" in deployment.commands[-1]


def test_pull_records_the_revision_from_before_the_pull(deployment):
    run_update("pull", "--only", "--non-interactive")

    assert update.os.environ[BACKUP_REV_ENV] == "abc1234"
