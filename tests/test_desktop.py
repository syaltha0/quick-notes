import os
from dataclasses import replace

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMessageBox

from main import listen
from quicknote.desktop import WINDOWS, key_codes
from quicknote.settings import Settings
from quicknote.storage import Options, load_options
from quicknote.window import NoteWindow


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def window(app, tmp_path):
    window = NoteWindow(Options(str(tmp_path / "notes")), tmp_path)
    window.reveal()
    app.processEvents()
    yield window
    window.hotkey.unbind()
    window.timer.stop()
    window.hide()
    window.deleteLater()
    app.processEvents()


def test_capture(window, app):
    assert window.editor.hasFocus()
    window.editor.setPlainText("Türkçe")
    window.editor.moveCursor(window.editor.textCursor().MoveOperation.End)
    QTest.keyClick(window.editor, Qt.Key.Key_Return, Qt.KeyboardModifier.ShiftModifier)
    QTest.keyClicks(window.editor, "ikinci")
    assert window.editor.toPlainText() == "Türkçe\nikinci"
    QTest.keyClick(window.editor, Qt.Key.Key_Escape)
    assert not window.isVisible()
    assert window.draft.read_text(encoding="utf-8") == "Türkçe\nikinci"
    window.reveal()
    app.processEvents()
    QTest.keyClick(window.editor, Qt.Key.Key_Return)
    assert not window.isVisible()
    assert not window.editor.toPlainText()
    assert not window.draft.exists()
    notes = list((window.data / "notes").glob("*.md"))
    assert len(notes) == 1
    assert notes[0].read_text(encoding="utf-8") == "Türkçe\nikinci\n"


def test_draft_recovery_and_disabled_drafts(window):
    window.editor.setPlainText("taslak")
    window.dismiss()
    restored = NoteWindow(window.config, window.data)
    assert restored.editor.toPlainText() == "taslak"
    restored.deleteLater()
    window.config = replace(window.config, drafts=False)
    window.dismiss()
    assert not window.draft.exists()
    assert window.editor.toPlainText() == "taslak"


def test_save_failure_keeps_editor(window, monkeypatch):
    monkeypatch.setattr(QMessageBox, "warning", lambda *args: None)
    window.config = replace(window.config, folder=str(window.data / "offline" / "notes"))
    window.editor.setPlainText("önemli")
    window.save()
    assert window.isVisible()
    assert window.editor.toPlainText() == "önemli"
    assert window.draft.read_text(encoding="utf-8") == "önemli"


def test_settings(window, monkeypatch):
    monkeypatch.setattr(window.hotkey, "bind", lambda key: None)
    dialog = Settings(window, window.config, window.apply_options)
    dialog.theme.setCurrentText("Gece")
    dialog.size_box.setValue(20)
    dialog.enter.setCurrentIndex(1)
    dialog.submit()
    saved = load_options(window.data / "settings.json")
    assert saved == window.config
    assert saved.theme == "Gece" and saved.size == 20 and not saved.enter
    window.restyle()
    window.reveal()
    QTest.keyClicks(window.editor, "not")
    QTest.keyClick(window.editor, Qt.Key.Key_Return)
    assert window.editor.toPlainText() == "not\n"
    QTest.keyClick(window.editor, Qt.Key.Key_Return, Qt.KeyboardModifier.ControlModifier)
    assert not window.isVisible()


def test_hotkey_codes():
    assert key_codes("Ctrl+Alt+N") == (0x4003, ord("N"))
    assert key_codes("Meta+Space") == (0x4008, 32)
    for key in ("A", "F12", "Shift+T", "Ctrl+", ""):
        with pytest.raises(ValueError):
            key_codes(key)


def test_second_instance(app, tmp_path):
    first = listen(tmp_path, False)
    assert first
    lock, server = first
    assert listen(tmp_path, True) is None
    assert listen(tmp_path, False) is None
    app.processEvents()
    assert server.hasPendingConnections() or server.waitForNewConnection(1000)[0]
    server.close()
    lock.unlock()


@pytest.mark.skipif(not WINDOWS, reason="Windows native messages")
def test_native_hotkey(app, window):
    import ctypes

    window.dismiss()
    window.hotkey.bind("Ctrl+Alt+Shift+F19")
    assert ctypes.windll.user32.PostThreadMessageW(
        ctypes.windll.kernel32.GetCurrentThreadId(), 0x0312, window.hotkey.identifier, 0
    )
    QTest.qWait(80)
    assert window.isVisible()
