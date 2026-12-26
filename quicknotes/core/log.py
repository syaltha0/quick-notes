"""A small local log for problem reports. Note text, note names and logins never enter it."""

import logging
import platform
import sys
import threading
from logging.handlers import RotatingFileHandler
from pathlib import Path

from PySide6.QtCore import QtMsgType, qInstallMessageHandler, qVersion
from PySide6.QtGui import QGuiApplication

from .. import __version__
from .options import Options

log = logging.getLogger("quicknotes")
FILE = "quick-notes.log"


class Private(logging.Formatter):
    """Replace the home folder, which usually contains the user's name."""

    def format(self, record: logging.LogRecord) -> str:
        text = super().format(record)
        home = str(Path.home())
        for spelling in (home.replace("\\", "\\\\"), home, home.replace("\\", "/")):
            text = text.replace(spelling, "~")
        return text


def reason(error: BaseException) -> str:
    """Describe a failure without the file name, which may be a private note title."""
    if isinstance(error, OSError) and error.errno is not None:
        code = getattr(error, "winerror", None) or error.errno
        return f"{type(error).__name__} {code}: {error.strerror}"
    return f"{type(error).__name__}: {error}"


def start(data: Path) -> None:
    log.setLevel(logging.INFO)
    log.propagate = False
    try:
        handler = RotatingFileHandler(
            data / FILE, maxBytes=256 * 1024, backupCount=1, encoding="utf-8"
        )
    except OSError:
        return  # The app must work even where it cannot write a log.
    handler.setFormatter(Private("%(asctime)s %(levelname)s %(message)s"))
    log.addHandler(handler)

    def crashed(kind, error, trace):
        log.critical("Unexpected error", exc_info=(kind, error, trace))

    sys.excepthook = crashed
    threading.excepthook = lambda args: crashed(
        args.exc_type, args.exc_value or args.exc_type(), args.exc_traceback
    )
    levels = {
        QtMsgType.QtWarningMsg: logging.WARNING,
        QtMsgType.QtCriticalMsg: logging.ERROR,
        QtMsgType.QtFatalMsg: logging.CRITICAL,
    }

    def from_qt(kind, _context, text):
        if kind in levels:
            log.log(levels[kind], "Qt: %s", text)

    qInstallMessageHandler(from_qt)


def stop() -> None:
    qInstallMessageHandler(None)
    for handler in log.handlers[:]:
        handler.close()
        log.removeHandler(handler)


def details(config: Options) -> str:
    """Facts that usually matter for a bug. Folder, server and note names are left out."""
    screens = ", ".join(
        f"{s.size().width()}x{s.size().height()} at {s.devicePixelRatio():.0%}"
        for s in QGuiApplication.screens()
    )
    return "\n".join(
        [
            f"Quick Notes {__version__}",
            f"System: {platform.platform()}",
            f"Python {platform.python_version()}, Qt {qVersion()}, {QGuiApplication.platformName()}",
            f"Screens: {screens}",
            f"Notes: {'Nextcloud API' if config.remote else 'folder'}",
            f"Language {config.language}, theme {config.theme}, scale {config.scale} %",
        ]
    )


def report(data: Path, config: Options, lines: int = 60) -> str:
    try:
        recent = (data / FILE).read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        recent = []
    return details(config) + "\n\nLog:\n" + "\n".join(recent[-lines:])
