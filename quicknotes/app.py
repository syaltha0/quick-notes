"""Single resident process, tray menu and command line."""

import argparse
import hashlib
import json
import os
import subprocess
from pathlib import Path

from PySide6.QtCore import (
    QCoreApplication,
    QLibraryInfo,
    QLockFile,
    QObject,
    QStandardPaths,
    QTranslator,
)
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication, QMenu, QMessageBox, QSystemTrayIcon

from . import __version__, i18n
from .desktop import WINDOWS, launch_args
from .i18n import _
from .storage import default_options, load_options
from .style import icon, logo
from .window import NoteWindow

RESTART = 77
MAX_MESSAGE = 1024 * 1024


def parse(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="quick-notes", description="Quick Notes")
    parser.add_argument("--version", action="version", version=f"Quick Notes {__version__}")
    parser.add_argument("--background", action="store_true", help="start without a window")
    parser.add_argument("--settings", action="store_true", help="open the settings")
    parser.add_argument("--add", metavar="TEXT", help="save TEXT without opening the window")
    parser.add_argument("--note", metavar="NAME", default="", help="note that receives --add")
    parser.add_argument("--quit", action="store_true", help="close the running app")
    return parser.parse_args(argv)


def message(args: argparse.Namespace) -> dict[str, str] | None:
    if args.add is not None:
        return {"do": "add", "text": args.add, "note": args.note}
    if args.quit:
        return {"do": "quit"}
    if args.settings:
        return {"do": "settings"}
    return None if args.background else {"do": "show"}


def listen(data: Path, command: dict[str, str] | None) -> tuple[QLockFile, QLocalServer] | None:
    """Become the resident process, or hand the command to the one that already runs."""
    name = "quick-notes-" + hashlib.sha256(str(data).encode()).hexdigest()[:24]
    lock = QLockFile(str(data / "instance.lock"))
    lock.setStaleLockTime(0)
    if not lock.tryLock(0):
        if command:
            client = QLocalSocket()
            client.connectToServer(name)
            answered = False
            if client.waitForConnected(1500):
                client.write(json.dumps(command).encode() + b"\n")
                # Closing early can drop the command, so stay until it was read.
                answered = client.waitForReadyRead(3000)
            client.abort()
            if not answered:
                raise OSError(_("The running Quick Notes did not answer. Try again."))
        return None

    server = QLocalServer()
    # Only processes of the same user may send commands.
    server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
    if not WINDOWS:
        QLocalServer.removeServer(name)
    if not server.listen(name):
        raise OSError(server.errorString())
    return lock, server


def load(path: Path):
    """Start with defaults when the settings are damaged, but keep the damaged file."""
    try:
        return load_options(path), False
    except ValueError:
        path.replace(path.with_name("settings.damaged.json"))
        return default_options(), True


class Resident(QObject):
    """Connects the window to the tray and to later launches."""

    def __init__(self, app: QApplication, window: NoteWindow, server: QLocalServer):
        super().__init__(app)
        self.app = app
        self.window = window
        self.server = server
        self.translator = QTranslator()
        self.tray = QSystemTrayIcon(app.windowIcon(), app)
        self.tray.setToolTip("Quick Notes")
        self.menu = QMenu()
        self.menu.aboutToShow.connect(self.fill_menu)
        self.tray.setContextMenu(self.menu)
        self.tray.activated.connect(self.clicked)
        self.tray.messageClicked.connect(window.reveal)
        window.notice.connect(self.notify)
        window.language_changed.connect(self.translate)
        window.restart.connect(lambda: app.exit(RESTART))
        server.newConnection.connect(self.accept)
        self.translate()
        self.fill_menu()
        self.tray.show()

    def translate(self):
        """Qt's own dialogs follow the interface language too."""
        self.app.removeTranslator(self.translator)
        if i18n.current() != "en":
            folder = QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)
            if self.translator.load(f"qtbase_{i18n.current()}", folder):
                self.app.installTranslator(self.translator)

    def fill_menu(self):
        window, menu = self.window, self.menu
        menu.clear()
        menu.addAction(_("Quick note"), window.reveal)
        menu.addAction(_("Open notes"), window.open_folder)
        menu.addAction(_("Undo the last save"), window.undo_save).setEnabled(window.can_undo())
        waiting = window.pending()
        if waiting:
            text = _("Send waiting entries ({count})").format(count=waiting)
            menu.addAction(text, lambda: window.send_pending(report=True))
        menu.addSeparator()
        menu.addAction(_("Settings…"), window.settings)
        menu.addAction(_("Quit"), window.quit)

    def clicked(self, reason):
        if reason in (
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
        ):
            self.window.reveal()

    def notify(self, title, text):
        self.tray.showMessage(title, text, self.app.windowIcon(), 4000)

    def accept(self):
        while self.server.hasPendingConnections():
            connection = self.server.nextPendingConnection()
            connection.setReadBufferSize(MAX_MESSAGE)
            connection.readyRead.connect(lambda c=connection: self.receive(c))
            connection.disconnected.connect(connection.deleteLater)
            self.receive(connection)

    def receive(self, connection):
        if not connection.canReadLine():
            if connection.bytesAvailable() >= MAX_MESSAGE:
                connection.abort()
            return
        try:
            command = json.loads(bytes(connection.readLine().data()))
            connection.write(b"ok\n")
            connection.flush()
        except ValueError:
            return
        if isinstance(command, dict):
            self.execute(command)

    def execute(self, command):
        action = command.get("do")
        if action == "show":
            self.window.reveal()
        elif action == "settings":
            self.window.settings()
        elif action == "quit":
            self.window.quit()
        elif action == "add" and isinstance(command.get("text"), str):
            try:
                self.window.add(command["text"], str(command.get("note") or ""))
            except ValueError as error:
                self.notify(_("The note was not saved"), str(error))


def run(argv: list[str]) -> int:
    args = parse(argv[1:])
    command = message(args)
    QCoreApplication.setApplicationName("Quick Notes")
    data = Path(
        QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppLocalDataLocation)
    )
    i18n.set_language("system")  # Names the default note on the first start.
    problem = ""
    damaged = False
    config = default_options()
    try:
        data.mkdir(parents=True, exist_ok=True, mode=0o700)
        config, damaged = load(data / "settings.json")
    except OSError as error:
        problem = str(error)
    # Qt reads the scale only once, before the application object exists.
    if config.scale != 100:
        os.environ.setdefault("QT_SCALE_FACTOR", str(config.scale / 100))
    i18n.set_language(config.language)

    app = QApplication(argv[:1])
    app.setApplicationVersion(__version__)
    app.setDesktopFileName("quick-notes")
    app.setStyle("Fusion")
    app.setQuitOnLastWindowClosed(False)
    app.setWindowIcon(logo())
    try:
        if problem:
            raise OSError(problem)
        instance = listen(data, command)
        if instance is None or args.quit:
            return 0
        lock, server = instance
        window = NoteWindow(config, data)
    except OSError as error:
        QMessageBox.critical(None, _("Quick Notes could not start"), f"{error}\n\n{data}")
        return 1

    resident = Resident(app, window, server)
    app.aboutToQuit.connect(window.hotkey.unbind)
    app.commitDataRequest.connect(lambda _manager: window.write_draft())
    if damaged:
        QMessageBox.warning(
            None,
            "Quick Notes",
            _("The settings file was damaged, so the defaults are in use. A copy was kept."),
        )
    try:
        window.hotkey.bind(config.hotkey)
    except ValueError as error:
        window.reveal()
        QMessageBox.warning(window, _("The shortcut is not available"), str(error))
    if command:
        resident.execute(command)
    code = app.exec()
    window.write_draft()
    resident.tray.hide()
    server.close()
    lock.unlock()
    icon.cache_clear()
    logo.cache_clear()
    if code == RESTART:
        environment = {k: v for k, v in os.environ.items() if k != "QT_SCALE_FACTOR"}
        subprocess.Popen([*launch_args(), "--settings"], env=environment, close_fds=True)
        return 0
    return code
