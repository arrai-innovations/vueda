"""Interactive update workflow for vueda-server deployments."""

__all__ = (
    "BACKUP_REV_ENV",
    "ExitWithCode",
    "all_steps",
    "ask",
    "ask_tag",
    "backup",
    "configure_django_settings",
    "detect_package_manager",
    "echo_and_eval",
    "echo_and_eval_with_cwd",
    "find_manage_py",
    "find_repo_root",
    "get_short_rev",
    "get_tag",
    "hand_off",
    "handoff_command",
    "install",
    "migrate",
    "orange_char",
    "orange_input",
    "post",
    "print_trace",
    "pull",
    "run",
    "static",
    "temp_terminal_width",
    "text_wrapper",
    "update_for_main",
    "wrap_text",
)

import argparse
import datetime
import os
import shutil
import subprocess
import sys
import tempfile
import typing
from collections import OrderedDict
from contextlib import contextmanager
from traceback import format_exception

from argparse_color_formatter import ColorHelpFormatter
from argparse_color_formatter import ColorTextWrapper

from vueda.cli import NoExitArgumentParser
from vueda.cli import blue_color
from vueda.cli import error_color
from vueda.cli import fake_arg_quoting
from vueda.cli import getch
from vueda.cli import open_orange
from vueda.cli import orange_color
from vueda.cli import reset_prompt


BACKUP_REV_ENV = "VUEDA_UPDATE_BACKUP_REV"
"""
The environment variable that carries the git revision from before ``pull`` to ``backup``.
``backup`` names the database dump after this revision, because the database still matches that code.
"""


def get_tag():
    """
    Get the current git tag, if it exists.
    """
    tag_sp = subprocess.run(
        ["git", "describe", "--tags", "--abbrev=0", "--exact-match"],
        capture_output=True,
    )
    return tag_sp


class ExitWithCode(Exception):  # noqa N818
    def __init__(self, *args, code=1):
        super().__init__(*args)
        self.code = code


def orange_char(stdout: typing.TextIO, stderr: typing.TextIO, default: str):
    """
    Get single character input, but color it orange.
    """
    answer = None
    try:
        stdout.write(open_orange)
        while answer is None:
            key = getch()
            if key.isprintable():
                answer = key.lower()
                stdout.write(key)
            elif "\n" in key or "\r" in key:
                answer = default
                stdout.write(f"({default})")
    except Exception:
        stderr.write("".join(format_exception(*sys.exc_info())))
        raise ExitWithCode()
    finally:
        stdout.write(reset_prompt + "\n")
    return answer


def orange_input(stdout: typing.TextIO, _stderr: typing.TextIO, default: str):
    """
    Get user input, but color it orange.
    """
    try:
        answer = input(open_orange)
        if answer == "":
            answer = default
            stdout.write(f"({default})")
    finally:
        stdout.write(reset_prompt)
    return answer


text_wrapper = ColorTextWrapper(width=80)


def wrap_text(text):
    """
    Wrap ``text`` to the shared text wrapper's width and join the lines.
    """
    return "\n".join(text_wrapper.wrap(text))


@contextmanager
def temp_terminal_width(width):
    """
    Set the shared text wrapper's width to ``width`` for the duration of the ``with`` block.
    """
    old_width = text_wrapper.width
    text_wrapper.width = width
    try:
        yield
    finally:
        text_wrapper.width = old_width


def print_trace(
    stderr,
    message,
    trace,
):
    """
    Print an error ``message`` and its ``trace`` to ``stderr`` with an "Error:" prefix.
    """
    error_prefix = f"{error_color('Error')}: "
    print(wrap_text(f"{error_prefix}{message}"), file=stderr)
    with temp_terminal_width(text_wrapper.width - len(error_prefix)):
        # Wrap each line on its own: wrapping the whole trace would join its lines into one paragraph.
        for trace_line in trace.splitlines():
            for line in text_wrapper.wrap(trace_line):
                print(f"{error_prefix}{line}", file=stderr)


def ask(
    stdout: typing.TextIO,
    stderr: typing.TextIO,
    question: str,
    choices: list[str],
    default: str,
    non_interactive: bool = False,
):
    """
    Ask the user a question, with a list of choices and a default.
    """
    if non_interactive:
        return default
    char_input = all(len(x) == 1 for x in choices)
    get_answer = orange_char if char_input else orange_input
    answer = ""
    if "" in choices:
        raise ValueError("Choices cannot include an empty string.")
    if not all(x in choices for x in default):
        raise ValueError("Default must be a subset of choices.")
    if not all(x.isprintable() for x in choices):
        raise ValueError("Choices must be printable characters.")
    while answer not in choices:
        print(wrap_text(f"{question} [{'/'.join(choices)}] ({default}): "), file=stdout)
        answer = get_answer(stdout, stderr, default)
        input_choices = [choice.lower() for choice in choices]
        if answer not in input_choices:
            print(wrap_text(f"{error_color('Invalid choice')}: {answer}"), file=stderr)
    return answer


def ask_tag(
    stdout: typing.TextIO,
    stderr: typing.TextIO,
    debug_mode: bool = False,
):
    """
    Ask the user which git tag they would like to check out.
    We should not show all tags because there are too many.
    We can show the last 5 tags and default to the latest tag.
    We should allow the user to enter a tag that is not in the list.
    We should allow HEAD as a tag, for development.
    """
    tags = subprocess.run(
        ["git", "for-each-ref", "--sort=-committerdate", "--format", "%(refname:lstrip=2)", "refs/tags"],
        capture_output=True,
    )
    if tags.returncode != 0:
        print_trace(stderr, "Could not get tags.", tags.stderr.decode())
        return tags.returncode
    tags = ["HEAD"] + tags.stdout.decode().splitlines()
    question = "Which tag would you like to check out?"
    default_tag = tags[1] if len(tags) > 1 and not debug_mode else "HEAD"
    desired_tag = ""
    while desired_tag not in tags:
        # show head and last 5
        print(wrap_text(f"{question} [{'/'.join(tags[:6])}] ({default_tag}): "), file=stdout, end="")
        desired_tag = orange_input(stdout, stderr, default_tag)
        if desired_tag == "":
            desired_tag = default_tag
        # validate desired_tag is a git tag
        if desired_tag not in tags:
            print(wrap_text(f"{error_color('Invalid tag')}: {desired_tag}"), file=stderr)
    return desired_tag


def echo_and_eval(
    stdout: typing.TextIO,
    stderr: typing.TextIO,
    command: str | list[str],
    extra_env: dict | None = None,
    shell: bool = False,
):
    """
    Print a command to stdout and then execute it.
    """
    echo_and_eval_with_cwd(stdout, stderr, command, cwd=None, extra_env=extra_env, shell=shell)


def get_short_rev(stderr: typing.TextIO):
    """
    Return the abbreviated hash of the commit that ``HEAD`` points to.
    """
    rev_sp = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True)
    if rev_sp.returncode != 0:
        print_trace(stderr, "Could not get current revision.", rev_sp.stderr.decode())
        raise ExitWithCode(code=rev_sp.returncode)
    return rev_sp.stdout.decode().strip()


def _pg_dump_connection_args(database: dict) -> list[str]:
    """
    Return the ``pg_dump`` options for the host, port, and user in a ``DATABASES`` entry.

    The list leaves out each option whose value is missing or empty. ``pg_dump`` then uses its own default for it:
    the local Unix socket, the default port, and the operating system user.
    """
    args = []
    for option, key in (("-h", "HOST"), ("-p", "PORT"), ("-U", "USER")):
        value = database.get(key)
        if value:
            args += [option, str(value)]
    return args


@contextmanager
def _pg_password_file(password: str):
    """
    Write ``password`` to a new libpq password file, and yield the file's path.

    Only the current user can read the file. The single entry matches any host, port, database, and user, so it
    serves only the ``pg_dump`` run that names it in ``PGPASSFILE``. The context manager deletes the file on exit,
    including when the body raises.
    """
    escaped = password.replace("\\", "\\\\").replace(":", "\\:")
    # mkstemp creates the file with mode 0600.
    fd, path = tempfile.mkstemp(prefix="vueda-pgpass-")
    try:
        with os.fdopen(fd, "w") as password_file:
            password_file.write(f"*:*:*:*:{escaped}\n")
        yield path
    finally:
        os.remove(path)


def backup(
    stdout: typing.TextIO,
    stderr: typing.TextIO,
    non_interactive: bool = False,
    dev: bool = False,
):
    """
    Clean up backups older than a week. Create a new database backup.

    The backup file name holds the git revision from the ``BACKUP_REV_ENV`` environment variable, which ``pull``
    sets. Without it, the name holds the current revision.

    ``pg_dump`` connects with the host, port, user, and password in ``DATABASES["default"]``. When the entry has a
    password, ``pg_dump`` reads it from a temporary password file that ``PGPASSFILE`` names, so the password does not
    appear in the command. When the entry has no password, ``pg_dump`` uses ``~/.pgpass`` or the server's other
    authentication methods.
    """
    # Configure Django settings and get config up front in this command, so we are not halfway through and throw an
    # error
    _, _, manage_py_dir = detect_package_manager()
    settings = configure_django_settings(manage_py_dir)
    backup_dir = os.path.expanduser(settings.DATABASE_BACKUP_DIR)
    database = settings.DATABASES["default"]
    database_name = database["NAME"]
    database_password = database.get("PASSWORD")

    backup_dir_blue = blue_color(backup_dir)
    rev = os.environ.pop(BACKUP_REV_ENV, "") or get_short_rev(stderr)
    print(wrap_text(f"The backup is named for git revision: {blue_color(rev)}"), file=stdout)
    clean = ask(stdout, stderr, "Do you want to clean the database backup folder?", ["y", "n"], "y", non_interactive)
    if clean == "y":
        # skip if the backup dir doesn't exist
        if os.path.exists(backup_dir):
            # clean files from the backup directory older than a week.
            # files not in the format db_name-*.pg are ignored.
            echo_and_eval(
                stdout,
                stderr,
                ["find", backup_dir, "-type", "f", "-mtime", "+7", "-name", f"{database_name}_*.pg", "-delete"],
            )
        else:
            print(wrap_text(f"{orange_color('Skipping')}: {backup_dir_blue} doesn't exist"), file=stdout)
    doit = ask(stdout, stderr, "Do you want to backup the database?", ["y", "n"], "y", non_interactive)
    if doit == "y":
        # if the backup directory doesn't exist, create it
        if not os.path.exists(backup_dir):
            print(wrap_text(f"{orange_color('Creating')}: backup folder {backup_dir_blue}"), file=stdout)
            os.makedirs(backup_dir)
        # backup the database
        timestamp = datetime.datetime.now().strftime("%Y-%m-%d_%H%M")
        backup_path = os.path.join(backup_dir, f"{database_name}_{timestamp}@{rev}.pg")
        command = ["pg_dump", "-Fc", "-f", backup_path, *_pg_dump_connection_args(database), database_name]
        if database_password:
            with _pg_password_file(database_password) as password_path:
                echo_and_eval(stdout, stderr, command, extra_env={"PGPASSFILE": password_path})
        else:
            echo_and_eval(stdout, stderr, command)


def pull(
    stdout: typing.TextIO,
    stderr: typing.TextIO,
    non_interactive: bool = False,
    dev: bool = False,
):
    """
    Pull the latest code from git. if on main, we ask the user if they want to
    check out a tag. if on a branch, we pull.

    Record the revision from before the pull in the ``BACKUP_REV_ENV`` environment variable for ``backup``.
    When ``dev`` is true, the tag prompt defaults to ``HEAD`` instead of the latest tag.
    """
    os.environ[BACKUP_REV_ENV] = get_short_rev(stderr)
    branch_sp = subprocess.run(["git", "rev-parse", "--abbrev-ref", "HEAD"], capture_output=True)
    if branch_sp.returncode != 0:
        print_trace(stderr, "Could not get current branch.", branch_sp.stderr.decode())
        raise ExitWithCode(code=branch_sp.returncode)
    branch = branch_sp.stdout.decode().strip()
    # HEAD is the branch name if you are in a detached HEAD, like checking out a tag.
    if branch in ("main", "HEAD"):
        echo_and_eval(stdout, stderr, ["git", "fetch"])
        desired_tag = "HEAD" if non_interactive else ask_tag(stdout, stderr, dev)
        # checkout desired_tag
        echo_and_eval(stdout, stderr, ["git", "checkout", desired_tag])
    else:
        echo_and_eval(stdout, stderr, ["git", "pull", "--rebase", "--stat"])


def find_repo_root():
    """
    Find the git repository root directory.
    Returns None if not in a git repo.
    """
    try:
        result = subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True, check=True)
        return result.stdout.strip()
    except (subprocess.CalledProcessError, FileNotFoundError):
        return None


def find_manage_py(start_dir=None):
    """
    Find manage.py starting from start_dir (or current directory).
    Searches common locations: ., server/, src/, backend/, app/
    Returns the directory containing manage.py, or None if not found.
    """
    if start_dir is None:
        start_dir = os.getcwd()

    # Common locations for manage.py in various project structures
    search_paths = [".", "server", "src", "backend", "app", "django_app"]

    for path in search_paths:
        full_path = os.path.join(start_dir, path)
        if os.path.exists(os.path.join(full_path, "manage.py")):
            return full_path

    return None


# Global cache for package manager detection to avoid repeated calls
_package_manager_cache = None


def configure_django_settings(manage_py_dir):
    """
    Configure Django settings from the correct directory so relative config lookups work.
    """
    original_cwd = os.getcwd()
    try:
        # Change to manage.py directory so Django settings can resolve relative paths.
        os.chdir(manage_py_dir)
        from django.conf import settings

        # Access settings to trigger configuration
        _ = settings.DEBUG
        return settings
    finally:
        # Restore original directory
        os.chdir(original_cwd)


def detect_package_manager():
    """
    Auto-detect package manager based on lock files and availability.
    Works from anywhere within a git repository.
    Returns tuple of (package_manager, repo_root, manage_py_dir).

    Results are cached to avoid repeated filesystem operations.
    """
    global _package_manager_cache
    if _package_manager_cache is not None:
        return _package_manager_cache
    # Find repository root
    repo_root = find_repo_root()
    if not repo_root:
        # If not in git repo, use current directory
        repo_root = os.getcwd()

    # Find manage.py location
    manage_py_dir = find_manage_py(repo_root)
    if not manage_py_dir:
        raise ExitWithCode("Could not find manage.py in repository", code=1)

    # Auto-detect based on lock files in repo root
    uv_lock_path = os.path.join(repo_root, "uv.lock")
    pipfile_lock_path = os.path.join(repo_root, "Pipfile.lock")
    pyproject_path = os.path.join(repo_root, "pyproject.toml")

    has_uv_lock = os.path.exists(uv_lock_path)
    has_pipfile_lock = os.path.exists(pipfile_lock_path)
    has_pyproject = os.path.exists(pyproject_path)

    # Check if uv command is available
    uv_available = shutil.which("uv") is not None

    # Prefer uv if available and has uv indicators
    if uv_available and (has_uv_lock or (has_pyproject and not has_pipfile_lock)):
        detected_manager = "uv"
    else:
        detected_manager = "pipenv"

    # Cache the result for future calls
    result = (detected_manager, repo_root, manage_py_dir)
    _package_manager_cache = result
    return result


def echo_and_eval_with_cwd(
    stdout: typing.TextIO,
    stderr: typing.TextIO,
    command: str | list[str],
    cwd: str | None = None,
    extra_env: dict | None = None,
    shell: bool = False,
):
    """
    Print a command to stdout and then execute it from specified directory.
    """
    command_for_display = fake_arg_quoting(command)
    if cwd:
        print(wrap_text(f"{blue_color(f'[{cwd}] {command_for_display}')}"), file=stdout)
    else:
        print(wrap_text(f"{blue_color(command_for_display)}"), file=stdout)

    # Prepare environment variables
    env = os.environ.copy()
    if extra_env:
        env.update(extra_env)

    sp = subprocess.run(command, shell=shell, env=env, cwd=cwd)
    if sp.returncode != 0:
        print(
            wrap_text(f"{error_color('Error')}: {command_for_display} failed with code {sp.returncode}"),
            file=stderr,
        )
        raise ExitWithCode(code=sp.returncode)


def install(
    stdout: typing.TextIO,
    stderr: typing.TextIO,
    non_interactive: bool = False,
    dev: bool = False,
):
    """
    Install the locked requirements with uv or pipenv, whichever ``detect_package_manager`` finds.

    Install the development requirements too when ``dev`` is true.
    Use sync so deploys get locked files, and so devs don't change the lock unintentionally.
    This step does not import the project's settings, which may need the packages that it installs.
    """
    package_manager, repo_root, manage_py_dir = detect_package_manager()

    if package_manager == "uv":
        install_cmd = ["uv", "sync", "--frozen"]

        # Check if we're in a workspace and target specific package
        if repo_root != manage_py_dir:
            # Read package name from pyproject.toml in manage.py directory
            pyproject_path = os.path.join(manage_py_dir, "pyproject.toml")
            workspace_package = os.path.basename(manage_py_dir)  # fallback to directory name

            try:
                import tomllib

                with open(pyproject_path, "rb") as f:
                    pyproject_data = tomllib.load(f)
                    workspace_package = pyproject_data.get("project", {}).get("name", workspace_package)
            except (FileNotFoundError, ImportError, Exception):
                # Fallback to directory name if we can't read pyproject.toml
                pass

            install_cmd.extend(["--package", workspace_package])
            print(
                wrap_text(f"{blue_color('Info')}: Installing workspace package '{workspace_package}' dependencies"),
                file=stdout,
            )

        if dev:
            install_cmd.append("--dev")
            print(
                wrap_text(f"{orange_color('Warning')}: Installing dev requirements with uv (--dev)"),
                file=stdout,
            )
        else:
            install_cmd.append("--no-dev")
            print(
                wrap_text(f"{blue_color('Info')}: Installing production requirements with uv (--no-dev)"),
                file=stdout,
            )
        # Run uv commands from repo root where lock files are
        echo_and_eval_with_cwd(stdout, stderr, install_cmd, cwd=repo_root)

        # UV doesn't have a separate clean command like pipenv, it's built into sync
        print(wrap_text(f"{blue_color('Info')}: UV automatically manages dependencies during sync"), file=stdout)

    else:  # pipenv
        install_cmd = ["pipenv", "sync"]
        if dev:
            install_cmd.append("--dev")
            print(
                wrap_text(f"{orange_color('Warning')}: Installing dev requirements with pipenv (--dev)"),
                file=stdout,
            )
        else:
            print(
                wrap_text(f"{blue_color('Info')}: Installing production requirements with pipenv (--no-dev)"),
                file=stdout,
            )
        # Run pipenv commands from manage.py directory for compatibility
        echo_and_eval_with_cwd(stdout, stderr, install_cmd, cwd=manage_py_dir)

        clean_pipenv = ask(
            stdout, stderr, "Do you want to clean extraneous packages (pipenv clean)?", ["y", "n"], "y", non_interactive
        )
        if clean_pipenv == "y":
            echo_and_eval_with_cwd(stdout, stderr, ["pipenv", "clean"], cwd=manage_py_dir)


def static(
    stdout: typing.TextIO,
    stderr: typing.TextIO,
    non_interactive: bool = False,
    dev: bool = False,
):
    """
    Run Django management command 'collectstatic', if on a live site.
    """
    package_manager, _, manage_py_dir = detect_package_manager()
    settings = configure_django_settings(manage_py_dir)

    if package_manager == "uv":
        cmd = ["uv", "run", "--no-sync", "python", "manage.py", "collectstatic", "--traceback"]
    else:  # pipenv
        cmd = ["pipenv", "run", "python", "manage.py", "collectstatic", "--traceback"]

    if non_interactive:
        cmd.append("--noinput")
    if not settings.DEBUG:
        # Run Django commands from manage.py directory
        echo_and_eval_with_cwd(stdout, stderr, cmd, cwd=manage_py_dir)
    else:
        print(
            wrap_text(f"{orange_color('Skipping')}: {blue_color('`collectstatic`')} is only run on live sites"),
            file=stdout,
        )


def migrate(
    stdout: typing.TextIO,
    stderr: typing.TextIO,
    non_interactive: bool = False,
    dev: bool = False,
):
    """
    Run Django management command 'migrate' and 'remove_stale_contenttypes'.
    """
    package_manager, _, manage_py_dir = detect_package_manager()

    if package_manager == "uv":
        migrate_cmd = ["uv", "run", "--no-sync", "python", "manage.py", "migrate", "--traceback"]
        stale_cmd = ["uv", "run", "--no-sync", "python", "manage.py", "remove_stale_contenttypes", "--traceback"]
    else:  # pipenv
        migrate_cmd = ["pipenv", "run", "python", "manage.py", "migrate", "--traceback"]
        stale_cmd = ["pipenv", "run", "python", "manage.py", "remove_stale_contenttypes", "--traceback"]

    if non_interactive:
        migrate_cmd.append("--noinput")
        stale_cmd.append("--noinput")
    # Run Django commands from manage.py directory
    echo_and_eval_with_cwd(stdout, stderr, migrate_cmd, cwd=manage_py_dir)
    echo_and_eval_with_cwd(stdout, stderr, stale_cmd, cwd=manage_py_dir)


def post(stdout: typing.TextIO, stderr: typing.TextIO, non_interactive: bool = False, dev: bool = False):
    """
    Run post-update commands. This is historical at the moment.
    """


all_steps = OrderedDict(
    [
        ("pull", pull),
        ("install", install),
        ("backup", backup),
        ("static", static),
        ("migrate", migrate),
        ("post", post),
    ]
)


def handoff_command(package_manager: str, first_step: str, non_interactive: bool, dev: bool):
    """
    Return the command that runs the installed ``vueda update`` from ``first_step`` onward.

    The command runs through the project's package manager, so it uses the packages that ``install`` just synced.
    """
    if package_manager == "uv":
        command = ["uv", "run", "--no-sync", "vueda", "update", first_step]
    else:  # pipenv
        command = ["pipenv", "run", "vueda", "update", first_step]
    command.append("--dev" if dev else "--no-dev")
    if non_interactive:
        command.append("--non-interactive")
    return command


def hand_off(stdout: typing.TextIO, stderr: typing.TextIO, first_step: str, non_interactive: bool, dev: bool):
    """
    Replace this process with the installed ``vueda update``, starting at ``first_step``.

    This process loaded VUEDA and Django before ``install`` changed the packages. A new process imports the
    project's settings against the packages that ``install`` synced, and runs the remaining steps with the
    installed VUEDA's code.
    """
    package_manager, repo_root, manage_py_dir = detect_package_manager()
    command = handoff_command(package_manager, first_step, non_interactive, dev)
    # Match the directory that install synced from.
    cwd = repo_root if package_manager == "uv" else manage_py_dir
    print(wrap_text(f"{blue_color(f'[{cwd}] {fake_arg_quoting(command)}')}"), file=stdout)
    stdout.flush()
    stderr.flush()
    os.chdir(cwd)
    try:
        os.execvp(command[0], command)
    except OSError as error:
        print_trace(stderr, f"Could not start {command[0]}.", str(error))
        raise ExitWithCode(code=1)


def run(
    parsed_args: argparse.Namespace,
    *,
    exit_on_error=True,
    terminal_width=None,
):
    """
    Run the update steps from ``parsed_args.first_step`` onward, or only that step with ``--only``.
    On a step failure, exit with its code, or return the code when ``exit_on_error`` is false.

    After ``install``, hand the remaining steps to a new process when any remain.
    """
    if not terminal_width:
        try:
            terminal_size = shutil.get_terminal_size((80, 20))
            terminal_width = terminal_size[0]
        except Exception:
            terminal_width = 80
    if text_wrapper.width != terminal_width:
        text_wrapper.width = terminal_width
    stdout = sys.stdout
    stderr = sys.stderr
    non_interactive = parsed_args.non_interactive
    dev = parsed_args.dev
    all_steps_keys = list(all_steps.keys())
    step_names = all_steps_keys[all_steps_keys.index(parsed_args.first_step) :]
    if parsed_args.only:
        step_names = step_names[:1]

    for index, step_name in enumerate(step_names):
        try:
            all_steps[step_name](stdout=stdout, stderr=stderr, non_interactive=non_interactive, dev=dev)
            remaining = step_names[index + 1 :]
            if step_name == "install" and remaining:
                hand_off(stdout, stderr, remaining[0], non_interactive, dev)
        except ExitWithCode as ewc:
            if exit_on_error:
                sys.exit(ewc.code)
            else:
                return ewc.code


def update_for_main(subparsers=None, exit_on_error=True):
    """
    Build the ``update`` argument parser as a subcommand of ``subparsers`` when given.
    Return ``run`` and the parser; the caller parses the arguments and passes them to ``run``.
    """
    parser_args = {
        "formatter_class": ColorHelpFormatter,
        "prog": "update",
        "description": f"Helper for update a {blue_color('vueda-server')} installation. Includes steps for pulling"
        f" the latest code, installing the locked dependencies, backing up the database, collecting static"
        f" files, migrating the database and running post-update commands. The steps after installing run in a"
        f" new process, with the installed packages.",
    }
    argparse_class = argparse.ArgumentParser if exit_on_error else NoExitArgumentParser
    if subparsers:  # we are a subcommand, attach to the parent parser
        parser_args["name"] = parser_args.pop("prog")
        parser = subparsers.add_parser(**parser_args)
    else:
        parser = argparse_class(**parser_args)
    all_steps_keys = list(all_steps.keys())
    parser.add_argument(
        "first_step",
        choices=all_steps_keys,
        default=all_steps_keys[0],
        nargs="?",
        help="The first step to run. Default: %(default)s",
    )
    parser.add_argument(
        "--only",
        "-o",
        action="store_true",
        help="Only run the first step. Default: %(default)s",
    )
    parser.add_argument(
        "--non-interactive",
        "-n",
        action="store_true",
        help="Run in non-interactive mode using default values.",
    )
    parser.add_argument(
        "--dev",
        action=argparse.BooleanOptionalAction,
        default=False,
        help="Install the development dependencies, and default the tag prompt to HEAD. Default: --no-dev",
    )
    # caller runs the parser and passes the args to run
    return run, parser


if __name__ == "__main__":
    main_run, main_parser = update_for_main()
    main_args = main_parser.parse_args()
    main_run(main_args)
