import json
import os
import re
from dataclasses import replace

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt, QThreadPool, QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMessageBox, QScrollArea

from install_linux import install
from main import listen
from quicknote.cloud import CloudError
from quicknote.desktop import WINDOWS, key_codes
from quicknote.settings import NotePicker, Settings
from quicknote.storage import Options, load_options
from quicknote.window import NoteWindow


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def wait_saved(window):
    assert window.job is not None
    assert window.job.wait(3000)
    QApplication.processEvents()
    assert window.job is None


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
    assert json.loads(window.draft.read_text(encoding="utf-8"))["text"] == "Türkçe\nikinci"
    window.reveal()
    app.processEvents()
    QTest.keyClick(window.editor, Qt.Key.Key_Return)
    wait_saved(window)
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
    wait_saved(window)
    assert window.isVisible()
    assert window.editor.toPlainText() == "önemli"
    assert json.loads(window.draft.read_text(encoding="utf-8"))["text"] == "önemli"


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
    wait_saved(window)
    assert not window.isVisible()


def test_stamp_setting_reaches_the_note_but_not_the_draft(window, monkeypatch):
    monkeypatch.setattr(window.hotkey, "bind", lambda key: None)
    dialog = Settings(window, window.config, window.apply_options)
    dialog.stamp.setCurrentIndex(2)
    assert "Örnek" in dialog.stamp_hint.text()
    dialog.submit()
    assert load_options(window.data / "settings.json").stamp == "Tarih ve saat"
    window.target = "Başka.md"
    window.editor.setPlainText("süt al")
    window.dismiss()
    assert json.loads(window.draft.read_text(encoding="utf-8"))["text"] == "süt al"
    window.save()
    wait_saved(window)
    text = (window.data / "notes" / "Başka.md").read_text(encoding="utf-8")
    assert re.fullmatch(r"\d\d\.\d\d\.\d{4} \d\d:\d\d\nsüt al\n", text)


def test_pick_once_or_persist(window):
    folder = window.data / "notes"
    folder.mkdir()
    chosen = folder / "Kitaplar.md"
    chosen.write_bytes(b"eski")

    def choose(permanent=False):
        picker = QApplication.activeModalWidget()
        assert isinstance(picker, NotePicker)
        picker.search.setText("kitap")
        picker.default.setChecked(permanent)
        picker.choose.click()

    QTimer.singleShot(0, choose)
    window.pick_note()
    assert window.target == chosen.name
    window.editor.setPlainText("yeni")
    window.save()
    window.save()
    wait_saved(window)
    assert chosen.read_bytes() == b"eski\n\nyeni\n"
    assert window.target == window.config.default_note != chosen.name
    window.reveal()
    QTimer.singleShot(0, lambda: choose(True))
    window.pick_note()
    assert load_options(window.data / "settings.json").default_note == chosen.name


def test_picker_keyboard_and_empty_result(window):
    folder = window.data / "notes"
    folder.mkdir()
    (folder / "Kitaplar.md").touch()
    picker = NotePicker(window, window.config, window.target)
    picker.show()
    QTest.keyClick(picker.search, Qt.Key.Key_Down)
    assert picker.selected() == "Kitaplar.md"
    picker.search.setText("yok")
    assert not picker.choose.isEnabled() and picker.notes.currentRow() == -1
    picker.search.setText("kitap")
    assert picker.choose.isEnabled() and picker.selected() == "Kitaplar.md"
    picker.reject()


def test_linux_installer(app, tmp_path):
    data = tmp_path / "xdg data"
    path = install(data, "/usr/bin/python3")
    content = path.read_text(encoding="utf-8")
    assert 'Exec="/usr/bin/python3" "' in content
    assert "X-KDE-Shortcuts=Ctrl+Alt+N" in content
    assert (data / "quick-note/main.py").exists()
    assert (data / "quick-note/quicknote/window.py").exists()
    assert (data / "quick-note/quick-note.png").read_bytes().startswith(b"\x89PNG")
    assert install(data, "/usr/bin/python3") == path


def test_remote_setup_picker_and_save(window, monkeypatch):
    saved = []
    monkeypatch.setattr(window.hotkey, "bind", lambda _: None)
    monkeypatch.setattr(
        "quicknote.components.credential", lambda c, p: saved.append((c.username, p))
    )
    monkeypatch.setattr("quicknote.cloud.credential", lambda c: "fake")
    monkeypatch.setattr("quicknote.cloud.Nextcloud.notes", lambda _: {"Okul/Ders.md": 12})
    dialog = Settings(window, window.config, window.apply_options)
    dialog.mode.setCurrentIndex(1)
    dialog.server.setText("https://cloud.example.test")
    dialog.username.setText("demo")
    dialog.password.setText("fake")
    dialog.probe()
    assert QThreadPool.globalInstance().waitForDone(3000)
    QApplication.processEvents()
    assert dialog.connection.text() == "Bağlandı · 1 not"
    assert saved == []
    dialog.default_note.setCurrentText("Okul/Ders.md")
    dialog.submit()
    assert QThreadPool.globalInstance().waitForDone(3000)
    QApplication.processEvents()
    assert saved == [("demo", "fake")]
    path = window.data / "settings.json"
    assert "fake" not in path.read_text(encoding="utf-8")
    assert load_options(path).remote and window.target == "Okul/Ders.md"
    assert not (window.data / "notes").exists()
    picker = NotePicker(window, window.config, window.target)
    assert QThreadPool.globalInstance().waitForDone(3000)
    QApplication.processEvents()
    assert picker.selected() == "Okul/Ders.md"
    picker.reject()
    writes = []
    monkeypatch.setattr(
        "quicknote.cloud.Nextcloud.append", lambda _, name, text: writes.append((name, text))
    )
    window.editor.setPlainText("ödev")
    window.save()
    wait_saved(window)
    assert writes == [("Okul/Ders.md", "ödev")]
    assert not window.isVisible() and not window.draft.exists()


def test_remote_failure_keeps_target_and_draft(window, monkeypatch):
    def conflict(*args):
        raise CloudError("Not başka bir cihazda değişti.")

    monkeypatch.setattr("quicknote.cloud.Nextcloud.append", conflict)
    monkeypatch.setattr("quicknote.cloud.credential", lambda c: "fake")
    monkeypatch.setattr(QMessageBox, "warning", lambda *args: None)
    window.config = replace(
        window.config, remote=True, server="https://cloud.example.test", username="demo"
    )
    window.target = "Başka.md"
    window.editor.setPlainText("korunacak")
    window.save()
    wait_saved(window)
    assert window.isVisible() and window.editor.toPlainText() == "korunacak"
    assert json.loads(window.draft.read_text(encoding="utf-8"))["target"] == "Başka.md"
    assert not (window.data / "notes").exists()


def test_settings_small_screen_scroll(window):
    dialog = Settings(window, window.config, window.apply_options)
    dialog.mode.setCurrentIndex(1)
    dialog.resize(460, 400)
    dialog.show()
    QApplication.processEvents()
    page = dialog.pages.currentWidget()
    assert isinstance(page, QScrollArea) and page.verticalScrollBar().maximum() > 0
    assert dialog.save.isVisible() and dialog.rect().contains(
        dialog.save.mapTo(dialog, dialog.save.rect().center())
    )
    dialog.reject()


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
