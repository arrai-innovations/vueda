"""Shared CLI utilities for colored output and interactive input."""

__all__ = (
    "BadArgumentError",
    "NoExitArgumentParser",
    "blue_color",
    "error_color",
    "fake_arg_quoting",
    "getch",
    "open_orange",
    "orange_color",
    "reset_prompt",
)

import argparse
import sys
from functools import partial
from shlex import quote as shell_quote

from colors import color


if sys.platform == "win32":
    import ctypes
    import msvcrt
else:
    import termios
    import tty


blue_color = partial(color, fg="#0077f7", style="bold")  # arrai blue
orange_color = partial(color, fg="#ff7f00", style="bold")  # complimentary orange
open_orange = "\x1b[38;2;255;127;0m\x1b[1m"  # for user input
reset_prompt = "\x1b[0m"  # after user input
error_color = partial(color, fg="#ff0000", style="bold")  # error red


def _stdin_is_console():
    """
    Return whether stdin is a Windows console.
    ``sys.stdin.isatty()`` cannot answer this, because it also returns ``True`` for ``NUL``.
    """
    try:
        handle = msvcrt.get_osfhandle(sys.stdin.fileno())
    except (OSError, ValueError):
        return False
    return bool(ctypes.windll.kernel32.GetConsoleMode(handle, ctypes.byref(ctypes.c_ulong())))


def getch():
    """
    Read one character from the terminal without waiting for Enter.
    Raise ``KeyboardInterrupt`` on Ctrl-C or Escape and ``EOFError`` on Ctrl-D.
    When stdin is not a terminal, such as a pipe or a file, raise an error instead of waiting.
    That error is ``OSError`` on Windows and ``termios.error`` on other platforms.
    On Windows, Enter reads as ``"\\r"``. Arrow and function keys are skipped there.
    """
    if sys.platform == "win32":
        # msvcrt reads the console directly and ignores stdin, so it would wait for a key that never comes.
        if not _stdin_is_console():
            raise OSError("stdin is not a console")
        ch = msvcrt.getwch()
        # An arrow or function key arrives as a "\x00" or "\xe0" prefix followed by its key code.
        while ch in ("\x00", "\xe0"):
            msvcrt.getwch()
            ch = msvcrt.getwch()
    else:
        fd = sys.stdin.fileno()
        old_settings = termios.tcgetattr(fd)
        try:
            tty.setraw(fd)
            ch = sys.stdin.read(1)
        finally:
            termios.tcsetattr(fd, termios.TCSADRAIN, old_settings)
    if ch in ("\x03", "\x1b"):
        raise KeyboardInterrupt
    if ch == "\x04":
        raise EOFError
    return ch


class BadArgumentError(ValueError):
    pass


class NoExitArgumentParser(argparse.ArgumentParser):
    """
    An ``argparse.ArgumentParser`` that raises ``BadArgumentError`` with the message when parsing fails, so a
    parse error does not exit the process.
    """

    def error(self, message):
        raise BadArgumentError(message)


def fake_arg_quoting(cl_args):
    """
    Fake the quoting of arguments for display purposes.
    """
    if issubclass(type(cl_args), str):
        return cl_args
    return " ".join([shell_quote(arg) for arg in cl_args])
