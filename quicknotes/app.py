"""The resident process: tray menu, incoming commands and startup."""

import json
import os
from collections.abc import Callable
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
from .core.packaged import launch_args
from .core.updates import clean, hand_over, start
from .system.instance import MAX_MESSAGE, TOKEN, serve
from .ui.settings import ABOUT
from .ui.setup import dress
from .ui.style import colors, dress_menu, icon, logo
from .ui.toast import Toast, welcome
from .ui.window import NoteWindow

RESTART = 77
UPDATE = 78


def load(path: Path):
    """Start with defaults when the settings are damaged, but keep the damaged file."""
    try:
        return load_options(path), False
    except ValueError:
        path.replace(path.with_name("settings.damaged.json"))
        return default_options(), True


class QtText(QTranslator):
    """Qt's own words, except its Turkish key names, which nobody finds on a keyboard."""

    def translate(self, context, source, disambiguation=None, n=-1):
        if context == "QShortcut":
            return source
        return super().translate(context, source, disambiguation, n)


class Resident(QObject):
    """Connects the window to the tray and to later launches."""

    def __init__(self, app: QApplication, window: NoteWindow, server: QLocalServer):
        super().__init__(app)
        self.app = app
        self.window = window
        self.server = server
        self.translator = QtText()
        self.tray = QSystemTrayIcon(app.windowIcon(), app)
        self.tray.setToolTip("Quick Notes")
        self.menu = QMenu()
        self.menu.aboutToShow.connect(self.fill_menu)
        self.tray.setContextMenu(self.menu)
        self.tray.activated.connect(self.clicked)
        self.tray.messageClicked.connect(window.reveal)
        self.toast = Toast()
        window.notice.connect(self.notify)
        window.language_changed.connect(self.translate)
        window.restart.connect(lambda: app.exit(RESTART))
        window.updater.found.connect(self.announce_update)
        window.updater.ready.connect(self.leave_for_update)
        window.updater.schedule(window.config.updates)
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
        c = colors(window.config)
        dress_menu(menu, c)
        menu.clear()

        def add(glyph, text, action, *, enabled=True):
            entry = menu.addAction(icon(glyph, c.accent if enabled else c.muted), text, action)
            entry.setEnabled(enabled)

        shortcut = window.hotkey.current
        add("pen", _("Quick note") + (f"\t{shortcut}" if shortcut else ""), window.reveal)
        add("folder", _("Open notes"), window.open_folder)
        undo = window.saver.can_undo()
        add("undo", _("Undo the last save"), window.undo_save, enabled=undo)
        waiting = window.saver.pending()
        if waiting:
            text = _("Send waiting entries ({count})").format(count=waiting)
            add("cloud", text, window.send_waiting)
        menu.addSeparator()
        release = window.updater.release
        if release:
            text = _("Update to {version}").format(version=release.version)
            add("gift", text, self.update_now)
        add("settings", _("Settings…"), window.settings)
        add("close", _("Quit"), window.quit)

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
        action = None
        if kind == "saved" and self.window.saver.can_undo():
            action = (_("Undo"), self.window.undo_save)
        elif kind == "update":
            action = (_("Update"), self.update_now)
        opens = self.show_about if kind == "update" else self.window.reveal
        self.toast.present(kind, title, text, self.window.config, opens=opens, action=action)

    def announce_update(self, version):
        text = _("Version {version} is ready to install.").format(version=version)
        self.notify("update", _("Update available"), text)

    def show_about(self):
        QTimer.singleShot(0, lambda: self.window.settings(ABOUT))

    def update_now(self):
        self.window.updater.install()
        if self.window.updater.can_install():
            self.show_about()

    def leave_for_update(self):
        if self.window.text_is_safe() and not self.window.saver.busy():
            self.app.exit(UPDATE)
        else:
            self.window.updater.enter("failed", _("Save this text first"))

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
            token = command.get("token")
            if isinstance(token, str) and token:
                # The desktop lets a window take the focus only for a launch the user asked for.
                os.environ[TOKEN] = token
            self.execute(command)

    def execute(self, command):
        action = command.get("do")
        if action == "show":
            try:
                self.window.open_note(str(command.get("note") or ""))
            except ValueError as error:
                self.notify("error", _("The note could not be opened"), str(error))
        elif action == "settings":
            self.window.settings()
        elif action == "quit":
            self.window.quit()
        elif action == "add" and isinstance(command.get("text"), str):
            try:
                self.window.saver.add(command["text"], str(command.get("note") or ""))
            except ValueError as error:
                self.notify("error", _("The note was not saved"), str(error))


def run(
    argv: list[str], data: Path, command: dict[str, str] | None
) -> tuple[int, Callable[[], None] | None]:
    """Run until the user quits. The caller holds the instance lock.

    Returns the exit code and what to do once the lock is free, such as starting again.
    """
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
    dress(app)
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
        return 1, None

    log.info("Started\n%s", details(config))
    resident = Resident(app, window, server)
    app.aboutToQuit.connect(window.hotkey.unbind)
    app.aboutToQuit.connect(window.note_hotkeys.unbind)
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
    window.bind_note_keys()
    if command:
        # Settings opens its own event loop. Inside the main one, quitting ends both.
        QTimer.singleShot(0, lambda: resident.execute(command))
    QTimer.singleShot(30_000, lambda: clean(data))
    QTimer.singleShot(40_000, window.saver.clean_pictures)
    code = app.exec()
    log.info("Stopped (%s)", code)
    window.write_draft()
    resident.tray.hide()
    resident.toast.clock.stop()
    resident.toast.hide()
    server.close()
    icon.cache_clear()
    logo.cache_clear()
    ready = window.updater.folder
    if code == RESTART:
        return 0, relaunch
    if code == UPDATE and ready:
        return 0, lambda: hand_over(ready)
    return code, None


def relaunch() -> None:
    start([*launch_args(), "--settings"], Path.cwd())
