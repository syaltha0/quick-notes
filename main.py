"""Quick Note entry point. A second launch asks the resident process to show."""

import hashlib
import sys
from pathlib import Path

from PySide6.QtCore import QLibraryInfo, QLocale, QLockFile, QStandardPaths, QTranslator
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication, QMenu, QMessageBox, QSystemTrayIcon

from quicknote.desktop import WINDOWS
from quicknote.storage import load_options
from quicknote.style import logo
from quicknote.window import NoteWindow


def listen(data: Path, background: bool) -> tuple[QLockFile, QLocalServer] | None:
    name = "quick-note-" + hashlib.sha256(str(data).encode()).hexdigest()[:24]
    lock = QLockFile(str(data / "instance.lock"))
    lock.setStaleLockTime(0)
    if not lock.tryLock(0):
        if not background:
            client = QLocalSocket()
            client.connectToServer(name)
            if not client.waitForConnected(1500):
                raise OSError("Quick Note penceresine ulaşılamadı. Uygulamayı yeniden açmayı dene.")
            client.write(b"show")
            client.flush()
            client.disconnectFromServer()
        return None

    server = QLocalServer()
    server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
    if not WINDOWS:
        QLocalServer.removeServer(name)
    if not server.listen(name):
        raise OSError(server.errorString())
    return lock, server


def run() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("Quick Note")
    app.setDesktopFileName("quick-note")
    app.setStyle("Fusion")
    app.setQuitOnLastWindowClosed(False)
    app.setWindowIcon(logo())
    translator = QTranslator()
    if translator.load(
        QLocale("tr_TR"),
        "qtbase",
        "_",
        QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath),
    ):
        app.installTranslator(translator)
    background = "--background" in sys.argv
    data = Path(
        QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppLocalDataLocation)
    )
    try:
        data.mkdir(parents=True, exist_ok=True, mode=0o700)
        instance = listen(data, background)
        if instance is None:
            return 0
        lock, server = instance
        config = load_options(data / "settings.json")
        window = NoteWindow(config, data)
    except (OSError, ValueError) as error:
        QMessageBox.critical(None, "Quick Note açılamadı", f"{error}\n\nAyar klasörü\n{data}")
        return 1

    def activate():
        while server.hasPendingConnections():
            connection = server.nextPendingConnection()
            connection.disconnectFromServer()
            connection.deleteLater()
            window.reveal()

    server.newConnection.connect(activate)
    app.aboutToQuit.connect(window.hotkey.unbind)
    app.aboutToQuit.connect(server.close)
    app.aboutToQuit.connect(lock.unlock)
    app.commitDataRequest.connect(lambda _: window.write_draft())
    tray = QSystemTrayIcon(app.windowIcon(), app)
    tray.setToolTip("Quick Note")
    menu = QMenu()
    menu.addAction("Hızlı not", window.reveal)
    menu.addAction("Not klasörünü aç", window.open_folder)
    menu.addAction("Ayarlar…", window.settings)
    menu.addSeparator()
    menu.addAction("Çıkış", window.quit)
    tray.setContextMenu(menu)
    tray.activated.connect(
        lambda reason: (
            window.reveal()
            if reason
            in (
                QSystemTrayIcon.ActivationReason.Trigger,
                QSystemTrayIcon.ActivationReason.DoubleClick,
            )
            else None
        )
    )
    tray.show()
    try:
        window.hotkey.bind(config.hotkey)
    except ValueError as error:
        window.reveal()
        QMessageBox.warning(window, "Kısayol atanamadı", str(error))
    if not background:
        window.reveal()
    return app.exec()


if __name__ == "__main__":
    sys.exit(run())
