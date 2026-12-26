"""Press random keys and buttons for a while and report every error.

uv run python tools/monkey.py [seconds] [seed]

Works offscreen on temporary folders. Everything that reaches outside the app is replaced first.
"""

import faulthandler
import os
import random
import sys
import tempfile
import time
import traceback
from pathlib import Path

os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import QMimeData, QPoint, Qt, QTimer
from PySide6.QtGui import QColor, QDesktopServices, QImage
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QAbstractButton,
    QApplication,
    QColorDialog,
    QComboBox,
    QFileDialog,
    QLineEdit,
    QMenu,
    QMessageBox,
    QWidget,
)

from quicknotes.core import cloud, i18n, updates
from quicknotes.core.options import Options, load_options
from quicknotes.system import desktop
from quicknotes.ui import storing
from quicknotes.ui.settings import dialog, pages
from quicknotes.ui.setup import dress
from quicknotes.ui.window import NoteWindow

KEYS = [
    Qt.Key.Key_Return,
    Qt.Key.Key_Tab,
    Qt.Key.Key_Backtab,
    Qt.Key.Key_Up,
    Qt.Key.Key_Down,
    Qt.Key.Key_Left,
    Qt.Key.Key_Right,
    Qt.Key.Key_Space,
    Qt.Key.Key_Backspace,
    Qt.Key.Key_Delete,
    Qt.Key.Key_Escape,
    Qt.Key.Key_Home,
    Qt.Key.Key_PageDown,
    *(Qt.Key(k) for k in range(0x30, 0x3A)),
    *(Qt.Key(k) for k in range(0x41, 0x5B)),
    Qt.Key.Key_Comma,
    Qt.Key.Key_Plus,
    Qt.Key.Key_Minus,
]
MODIFIERS = [
    Qt.KeyboardModifier.NoModifier,
    Qt.KeyboardModifier.NoModifier,
    Qt.KeyboardModifier.ControlModifier,
    Qt.KeyboardModifier.ShiftModifier,
    Qt.KeyboardModifier.AltModifier,
    Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier,
]
WORDS = ["süt al ", "- [ ] iş", "**kalın**", "🐈 ", "https://a.test ", "# Başlık", "İı", "{tarih}"]


class Monkey:
    def __init__(self, app: QApplication, seed: int, folder: Path):
        self.app = app
        self.random = random.Random(seed)
        self.folder = folder
        self.steps = 0
        self.errors: list[str] = []
        self.trail: list[str] = []
        self.login = False
        self.pause_until = 0.0
        self.block()
        sys.excepthook = self.caught
        notes = folder / "notes"
        notes.mkdir()
        for name in ("Fikirler", "Kitaplar", "İş"):
            (notes / f"{name}.md").write_text("ilk\n", encoding="utf-8")
        config = Options(str(notes))
        if seed % 3 == 0:
            # Every third session uses an account whose server never answers.
            config = Options(str(notes), remote=True, server="https://a.test", username="demo")
        self.window = NoteWindow(config, folder)
        self.window.restart.connect(lambda: None)
        self.window.reveal()

    def block(self) -> None:
        """Nothing may leave the temporary folder."""

        def set_login(value):
            self.login = value

        def refused(*args, **kwargs):
            raise cloud.Offline("offline")

        answers = [QMessageBox.StandardButton.Cancel, QMessageBox.StandardButton.RestoreDefaults]
        for owner, name, stand_in in (
            (storing, "starts_at_login", lambda: self.login),
            (dialog, "starts_at_login", lambda: self.login),
            (pages, "starts_at_login", lambda: self.login),
            (storing, "set_startup", set_login),
            (desktop.Hotkey, "bind", lambda hotkey, key: setattr(hotkey, "current", key)),
            (desktop.Hotkey, "unbind", lambda hotkey: None),
            (desktop.NoteHotkeys, "bind", lambda keys, shortcut, chars: None),
            (updates, "find", lambda: None),
            (cloud, "credential", lambda *args: "fake"),
            (cloud.Nextcloud, "call", refused),
            (QDesktopServices, "openUrl", lambda url: True),
            (QFileDialog, "getExistingDirectory", lambda *args: str(self.folder / "notes")),
            (QColorDialog, "getColor", lambda *args: self.random.choice([args[0], QColor()])),
            (QMessageBox, "question", lambda *args: self.random.choice(answers)),
            (QMessageBox, "warning", lambda *args: None),
            (QApplication, "exit", lambda *args: None),
            (QMenu, "exec", lambda *args: None),
        ):
            setattr(owner, name, stand_in)

    def caught(self, kind, error, trace) -> None:
        text = "".join(traceback.format_exception(kind, error, trace))
        self.errors.append(text + "\nLast steps: " + " | ".join(self.trail[-12:]))

    def step(self) -> None:
        active = QApplication.activePopupWidget() or QApplication.activeModalWidget()
        root = active or self.window
        if root is self.window and not self.window.isVisible():
            self.window.reveal()
        action = self.random.choices(
            [self.click, self.key, self.type_words, self.choose, self.paste, self.wait],
            [40, 30, 12, 12, 2, 4],
        )[0]
        self.steps += 1
        action(root)

    def note(self, text: str) -> None:
        self.trail.append(text)

    def click(self, root: QWidget) -> None:
        buttons = [b for b in root.findChildren(QAbstractButton) if b.isVisible() and b.isEnabled()]
        if buttons:
            button = self.random.choice(buttons)
            self.note(f"click {type(button).__name__} {button.text() or button.accessibleName()}")
            QTest.mouseClick(button, Qt.MouseButton.LeftButton)
        else:
            spot = QPoint(root.width() // 2, self.random.randrange(max(1, root.height())))
            self.note("click popup")
            QTest.mouseClick(root, Qt.MouseButton.LeftButton, pos=spot)

    def key(self, root: QWidget) -> None:
        key, modifier = self.random.choice(KEYS), self.random.choice(MODIFIERS)
        self.note(f"key {modifier.name} {key.name}")
        QTest.keyClick(QApplication.focusWidget() or root, key, modifier)

    def type_words(self, root: QWidget) -> None:
        target = QApplication.focusWidget()
        if isinstance(target, QLineEdit):
            target.insert(self.random.choice(WORDS))
        elif target is self.window.editor:
            self.window.editor.insertPlainText(self.random.choice(WORDS))
        self.note("type")

    def choose(self, root: QWidget) -> None:
        boxes = [b for b in root.findChildren(QComboBox) if b.isVisible() and b.isEnabled()]
        if boxes:
            box = self.random.choice(boxes)
            self.note(f"choose {box.accessibleName()}")
            if self.random.random() < 0.3:
                box.showPopup()
            elif box.count():
                box.setCurrentIndex(self.random.randrange(min(box.count(), 40)))

    def paste(self, root: QWidget) -> None:
        image = QImage(120, 90, QImage.Format.Format_RGB32)
        image.fill(self.random.randrange(0xFFFFFF))
        data = QMimeData()
        data.setImageData(image)
        self.note("paste picture")
        self.window.editor.insertFromMimeData(data)

    def wait(self, root: QWidget) -> None:
        self.note("wait")
        # Waiting in place would nest one event loop per pause until the stack is full.
        self.pause_until = time.monotonic() + self.random.choice([1, 20, 150, 300]) / 1000

    def verify(self) -> None:
        """What must hold at any moment."""
        config = load_options(self.folder / "settings.json")
        assert Path(config.folder).is_absolute()
        if self.window.saver.busy():
            return  # A temporary file is normal while a note is being written.
        stray = [p.name for p in (self.folder / "notes").rglob("*.tmp")]
        assert not stray, stray


def main(seconds: float, seed: int) -> int:
    faulthandler.enable()
    app = QApplication([])
    dress(app)
    i18n.set_language("tr")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        monkey = Monkey(app, seed, Path(folder))
        end = time.monotonic() + seconds

        def tick():
            if time.monotonic() > end or len(monkey.errors) >= 5:
                code = report(monkey, seed)
                # Dialogs may be nested deeply here, so the process ends without unwinding them.
                faulthandler.disable()
                os._exit(code)
            # Scheduled first, so the next step also runs inside a dialog this one opens.
            pausing = time.monotonic() < monkey.pause_until
            QTimer.singleShot(5 if pausing else 0, tick)
            if pausing:
                return
            monkey.step()
            if monkey.steps % 200 == 0:
                try:
                    monkey.verify()
                except AssertionError as error:
                    # Raised from here, it would surface in whatever the app calls next.
                    monkey.caught(type(error), error, error.__traceback__)

        seen = [0]

        def watch():
            """Restart the chain of steps if it breaks, and say what came before."""
            if monkey.steps == seen[0]:
                print("stalled after:", " | ".join(monkey.trail[-6:]), flush=True)
                QTimer.singleShot(0, tick)
            seen[0] = monkey.steps

        guard = QTimer(app, interval=3000)
        guard.timeout.connect(watch)
        guard.start()
        QTimer.singleShot(0, tick)
        app.exec()
    return 0


def report(monkey: Monkey, seed: int) -> int:
    print(f"seed {seed}: {monkey.steps} steps, {len(monkey.errors)} errors")
    for error in dict.fromkeys(monkey.errors):
        print(error)
    sys.stdout.flush()
    return 1 if monkey.errors else 0


if __name__ == "__main__":
    arguments = [*sys.argv[1:], "60", "1"][:2] if len(sys.argv) != 2 else [sys.argv[1], "1"]
    sys.exit(main(float(arguments[0]), int(arguments[1])))
