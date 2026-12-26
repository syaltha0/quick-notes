"""Command line and the link between a new launch and the resident process.

This module loads only Qt's core and network parts, so a second launch answers quickly.
"""

import argparse
import hashlib
import json
import os
import time
from pathlib import Path

from PySide6.QtCore import QLockFile
from PySide6.QtNetwork import QLocalServer, QLocalSocket

from .. import __version__
from ..core.i18n import _

MAX_MESSAGE = 1024 * 1024
TOKEN = "XDG_ACTIVATION_TOKEN"


def parse(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="quick-notes", description="Quick Notes")
    parser.add_argument("--version", action="version", version=f"Quick Notes {__version__}")
    parser.add_argument("--background", action="store_true", help="start without a window")
    parser.add_argument("--settings", action="store_true", help="open the settings")
    parser.add_argument("--add", metavar="TEXT", help="save TEXT without opening the window")
    parser.add_argument(
        "--note", metavar="NAME", default="", help="note to open, or to receive --add"
    )
    parser.add_argument("--quit", action="store_true", help="close the running app")
    # Used by a downloaded update to put itself in place of the installed version.
    parser.add_argument("--finish-update", metavar="FOLDER", help=argparse.SUPPRESS)
    return parser.parse_args(argv)


def message(args: argparse.Namespace) -> dict[str, str] | None:
    if args.add is not None:
        return {"do": "add", "text": args.add, "note": args.note}
    if args.quit:
        return {"do": "quit"}
    if args.settings:
        return {"do": "settings"}
    return None if args.background else {"do": "show", "note": args.note}


def address(data: Path) -> str:
    return "quick-notes-" + hashlib.sha256(str(data).encode()).hexdigest()[:24]


def claim(data: Path) -> QLockFile | None:
    """Become the resident process, unless one already runs for this user."""
    lock = QLockFile(str(data / "instance.lock"))
    lock.setStaleLockTime(0)
    return lock if lock.tryLock(0) else None


def send(data: Path, command: dict[str, str]) -> None:
    token = os.environ.get(TOKEN)
    if token:
        command = command | {"token": token}
    client = QLocalSocket()
    answered = False
    for _attempt in range(20):
        client.connectToServer(address(data))
        if client.waitForConnected(500):
            break
        # The resident process may hold the lock but still be starting.
        time.sleep(0.2)
    if client.state() == QLocalSocket.LocalSocketState.ConnectedState:
        client.write(json.dumps(command).encode() + b"\n")
        # Closing early can drop the command, so stay until it was read.
        answered = client.waitForReadyRead(3000)
    client.abort()
    if not answered:
        raise OSError(_("The running Quick Notes did not answer. Try again."))


def serve(data: Path) -> QLocalServer:
    server = QLocalServer()
    # Only processes of the same user may send commands.
    server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
    # The lock proves that a socket file left on disk belongs to a process that is gone.
    QLocalServer.removeServer(address(data))
    if not server.listen(address(data)):
        raise OSError(server.errorString())
    return server
