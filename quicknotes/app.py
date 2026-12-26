"""The resident process: tray menu, incoming commands and startup."""

import json
import os
import subprocess
from pathlib import Path

from PySide6.QtCore import (
    QLibraryInfo,
    QObject,
    QTimer,
    QTranslator,
)
from PySide6.QtNetwork import QLocalServer
from PySide6.QtWidgets import QApplication, QMenu, QMessageBox, QSystemTrayIcon

from . import __version__
from .core import i18n
from .core.i18n import _
from .core.log import details, log
from .core.options import default_options, load_options
from .system.desktop import launch_args
from .system.instance import MAX_MESSAGE, serve
from .ui.style import icon, logo
from .ui.toast import Toast, welcome
from .ui.window import NoteWindow

RESTART = 77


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
        self.toast = Toast()
        self.toast.opened.connect(window.reveal)
        self.toast.undo.connect(window.undo_save)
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

    def notify(self, kind, title, text):
        if self.window.wayland or not welcome():
            # Wayland places no windows for apps, and Windows holds messages back during games.
            self.tray.showMessage(title, text, self.app.windowIcon(), 4000)
            return
        undo = kind == "saved" and self.window.can_undo()
        self.toast.present(kind, title, text, self.window.config, can_undo=undo)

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
                self.notify("error", _("The note was not saved"), str(error))


def run(argv: list[str], data: Path, command: dict[str, str] | None) -> int:
    """Run until the user quits. The caller holds the instance lock."""
    problem = ""
    damaged = False
    config = default_options()
    try:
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
        server = serve(data)
        window = NoteWindow(config, data)
    except OSError as error:
        log.exception("Start failed")
        QMessageBox.critical(None, _("Quick Notes could not start"), f"{error}\n\n{data}")
        return 1

    log.info("Started\n%s", details(config))
    resident = Resident(app, window, server)
    app.aboutToQuit.connect(window.hotkey.unbind)
    app.commitDataRequest.connect(lambda _manager: window.write_draft())
    if damaged:
        log.warning("The settings file was damaged")
        QMessageBox.warning(
            None,
            "Quick Notes",
            _("The settings file was damaged, so the defaults are in use. A copy was kept."),
        )
    try:
        window.hotkey.bind(config.hotkey)
    except ValueError as error:
        log.warning("Shortcut not available: %s", config.hotkey)
        window.reveal()
        QMessageBox.warning(window, _("The shortcut is not available"), str(error))
    if command:
        # Settings opens its own event loop. Inside the main one, quitting ends both.
        QTimer.singleShot(0, lambda: resident.execute(command))
    code = app.exec()
    log.info("Stopped (%s)", code)
    window.write_draft()
    resident.tray.hide()
    resident.toast.clock.stop()
    resident.toast.hide()
    server.close()
    icon.cache_clear()
    logo.cache_clear()
    return code


def relaunch() -> None:
    environment = {k: v for k, v in os.environ.items() if k != "QT_SCALE_FACTOR"}
    subprocess.Popen([*launch_args(), "--settings"], env=environment, close_fds=True)
