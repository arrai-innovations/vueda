import sys
from types import SimpleNamespace

import pytest

from vueda import cli


# Ctrl-C and Escape stop the prompt. Ctrl-D ends input.
STOP_KEYS = [("\x03", KeyboardInterrupt), ("\x1b", KeyboardInterrupt), ("\x04", EOFError)]


def fake_msvcrt(keys):
    """Stand in for ``msvcrt``. ``getwch`` returns each of ``keys`` in turn."""
    pending = list(keys)
    return SimpleNamespace(getwch=lambda: pending.pop(0))


@pytest.fixture
def windows(monkeypatch):
    monkeypatch.setattr(sys, "platform", "win32")

    def use_keys(keys):
        monkeypatch.setattr(cli, "msvcrt", fake_msvcrt(keys), raising=False)

    return use_keys


@pytest.fixture
def unix(monkeypatch):
    """
    Replace ``termios``, ``tty``, and ``sys.stdin`` with recorders.
    The returned function sets the next character on stdin and returns the list of terminal calls.
    """
    monkeypatch.setattr(sys, "platform", "linux")
    calls = []
    termios = SimpleNamespace(
        TCSADRAIN=1,
        tcgetattr=lambda fd: calls.append(("tcgetattr", fd)) or "saved",
        tcsetattr=lambda fd, when, settings: calls.append(("tcsetattr", fd, when, settings)),
    )
    tty = SimpleNamespace(setraw=lambda fd: calls.append(("setraw", fd)))
    monkeypatch.setattr(cli, "termios", termios, raising=False)
    monkeypatch.setattr(cli, "tty", tty, raising=False)

    def use_key(key):
        monkeypatch.setattr(sys, "stdin", SimpleNamespace(fileno=lambda: 7, read=lambda size: key))
        return calls

    return use_key


def test_getch_on_windows_returns_the_key_that_msvcrt_reads(windows):
    windows(["y"])

    assert cli.getch() == "y"


def test_getch_on_windows_skips_arrow_and_function_keys(windows):
    windows(["\xe0", "H", "\x00", ";", "n"])

    assert cli.getch() == "n"


@pytest.mark.parametrize(("key", "error"), STOP_KEYS)
def test_getch_on_windows_raises_for_ctrl_c_escape_and_ctrl_d(windows, key, error):
    windows([key])

    with pytest.raises(error):
        cli.getch()


def test_getch_on_unix_reads_in_raw_mode_and_restores_the_terminal(unix):
    calls = unix("y")

    assert cli.getch() == "y"
    assert calls == [("tcgetattr", 7), ("setraw", 7), ("tcsetattr", 7, 1, "saved")]


@pytest.mark.parametrize(("key", "error"), STOP_KEYS)
def test_getch_on_unix_restores_the_terminal_before_raising(unix, key, error):
    calls = unix(key)

    with pytest.raises(error):
        cli.getch()
    assert calls[-1] == ("tcsetattr", 7, 1, "saved")
