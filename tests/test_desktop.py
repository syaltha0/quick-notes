import ctypes
import json
import re
import subprocess
import sys
from dataclasses import replace
from pathlib import Path
from threading import Event

import pytest
from PySide6.QtCore import QEvent, QMimeData, QPoint, QRect, Qt, QThreadPool, QTimer
from PySide6.QtGui import QColor, QKeyEvent
from PySide6.QtNetwork import QLocalServer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QColorDialog, QMessageBox

from install_linux import install, uninstall
from quicknotes.app import QtText, Resident, load
from quicknotes.core import i18n
from quicknotes.core.cloud import CloudError, Offline
from quicknotes.core.keys import key_char, shown
from quicknotes.core.options import Options, load_options
from quicknotes.system import desktop
from quicknotes.system.desktop import WINDOWS, key_codes, modifiers
from quicknotes.system.instance import claim, message, parse, send, serve
from quicknotes.ui.picker import NotePicker
from quicknotes.ui.settings import Settings
from quicknotes.ui.settings.page import Page
from quicknotes.ui.window import NoteWindow

SHIFT = Qt.KeyboardModifier.ShiftModifier
CTRL = Qt.KeyboardModifier.ControlModifier


def settle(window):
    for _attempt in range(300):
        QTest.qWait(10)
        if window.saver.job is None and not window.saver.waiting:
            return
    raise AssertionError("still saving")


def wait_saved(window):
    assert window.saver.job is not None
    assert window.saver.job.wait(3000)
    QApplication.processEvents()
    assert window.saver.job is None


@pytest.fixture
def window(app, tmp_path, monkeypatch):
    window = NoteWindow(Options(str(tmp_path / "notes"), animate=False), tmp_path)
    monkeypatch.setattr(window.hotkey, "bind", lambda key: None)
    window.reveal()
    app.processEvents()
    yield window
    window.draft_timer.stop()
    window.saver.retry.stop()
    window.hide()
    window.deleteLater()
    app.processEvents()


@pytest.fixture
def remote(window, monkeypatch):
    monkeypatch.setattr("quicknotes.core.cloud.credential", lambda c: "fake")
    monkeypatch.setattr(QMessageBox, "warning", lambda *args: None)
    window.config = replace(
        window.config, remote=True, server="https://cloud.example.test", username="demo"
    )
    return window


def note(window, name="Quick Notes.md"):
    return (window.data / "notes" / name).read_text(encoding="utf-8")


def write(window, text):
    window.editor.setPlainText(text)
    window.save()
    wait_saved(window)


def test_capture(window, app):
    assert window.editor.hasFocus()
    window.editor.setPlainText("Türkçe")
    window.editor.moveCursor(window.editor.textCursor().MoveOperation.End)
    QTest.keyClick(window.editor, Qt.Key.Key_Return, SHIFT)
    QTest.keyClicks(window.editor, "ikinci")
    assert window.editor.toPlainText() == "Türkçe\nikinci"
    QTest.keyClick(window.editor, Qt.Key.Key_Escape)
    assert not window.isVisible()
    assert json.loads(window.draft.path.read_text(encoding="utf-8"))["text"] == "Türkçe\nikinci"
    window.reveal()
    app.processEvents()
    QTest.keyClick(window.editor, Qt.Key.Key_Return)
    wait_saved(window)
    assert not window.isVisible()
    assert not window.editor.toPlainText()
    assert not window.draft.path.exists()
    assert note(window) == "Türkçe\nikinci\n"


def test_draft_recovery_and_disabled_drafts(window):
    window.editor.setPlainText("taslak")
    window.dismiss()
    restored = NoteWindow(window.config, window.data)
    assert restored.editor.toPlainText() == "taslak"
    restored.deleteLater()
    window.config = replace(window.config, drafts=False)
    window.dismiss()
    assert not window.draft.path.exists()
    assert window.editor.toPlainText() == "taslak"


def test_damaged_draft_and_state_do_not_stop_the_app(window):
    window.draft.path.write_text('{"text": 4', encoding="utf-8")
    window.state.path.write_text('{"spot": "x", "recent": 3}', encoding="utf-8")
    restored = NoteWindow(replace(window.config, position="last"), window.data)
    restored.reveal()
    assert restored.editor.toPlainText() == "" and restored.state.recent(restored.config) == [
        "Quick Notes.md"
    ]
    assert (window.data / "draft.damaged.json").exists()
    restored.hide()
    restored.deleteLater()


def test_save_failure_keeps_editor(window, monkeypatch):
    monkeypatch.setattr(QMessageBox, "warning", lambda *args: None)
    window.config = replace(window.config, folder=str(window.data / "offline" / "notes"))
    write(window, "önemli")
    assert window.isVisible()
    assert window.editor.toPlainText() == "önemli"
    assert json.loads(window.draft.path.read_text(encoding="utf-8"))["text"] == "önemli"


def test_undo_returns_the_text(window):
    write(window, "bir")
    write(window, "iki")
    window.reveal()
    window.undo_save()
    wait_saved(window)
    assert note(window) == "bir\n"
    assert window.editor.toPlainText() == "iki" and window.isVisible()
    window.undo_save()
    assert window.saver.job is None and window.status.text() == "Nothing to undo"


def test_settings(window):
    dialog = Settings(window, window.config, window.apply_options)
    dialog.appearance.theme.set_value("night")
    dialog.appearance.size_box.setValue(20)
    dialog.shortcuts.enter.set_value("ctrl")
    dialog.appearance.accent.set_value("#123456")
    dialog.placement.position.setCurrentIndex(dialog.placement.position.findData("cursor"))
    assert dialog.save_now()
    saved = load_options(window.data / "settings.json")
    assert saved == window.config
    assert saved.theme == "night" and saved.size == 20 and not saved.enter
    assert saved.accent == "#123456" and saved.position == "cursor"
    window.restyle()
    window.reveal()
    QTest.keyClicks(window.editor, "not")
    QTest.keyClick(window.editor, Qt.Key.Key_Return)
    assert window.editor.toPlainText() == "not\n"
    QTest.keyClick(window.editor, Qt.Key.Key_Return, CTRL)
    wait_saved(window)
    assert not window.isVisible()


def test_changes_are_saved_while_the_dialog_stays_open(app, window):
    dialog = Settings(window, window.config, window.apply_options)
    dialog.show()
    path = window.data / "settings.json"
    dialog.appearance.theme.set_value("plum")
    for _step in range(3):
        dialog.placement.width_box.more.click()
    assert not path.exists()
    QTest.qWait(400)
    assert dialog.isVisible() and window.isVisible()
    assert load_options(path).theme == "plum" and load_options(path).width == 640
    assert window.config.width == 640 and dialog.status.text() == "Saved"
    dialog.placement.on_top.click()
    QTest.qWait(400)
    assert window.isVisible() and dialog.isVisible() and not window.config.on_top
    assert not window.windowFlags() & Qt.WindowType.WindowStaysOnTopHint
    dialog.undo_changes()
    fresh = dialog.replacement
    assert fresh and fresh.isVisible() and not dialog.isVisible()
    assert window.config.theme == "laurel" and window.config.width == 580
    assert fresh.appearance.theme.value() == "laurel" and not fresh.revert.isVisible()
    fresh.reject()
    fresh.deleteLater()


def test_cancelled_color_returns_to_the_previous_one(window, monkeypatch):
    dialog = Settings(window, window.config, window.apply_options)
    accent = dialog.appearance.accent
    accent.set_value("coral")
    answers = [QColor(), QColor("#336699"), QColor()]
    monkeypatch.setattr(QColorDialog, "getColor", lambda *args: answers.pop(0))
    custom = accent.group.button(len(accent.names) - 1)
    seen = []
    accent.changed.connect(lambda: seen.append(accent.value()))
    custom.click()
    assert accent.value() == "coral" and "auto" not in seen
    custom.click()
    assert accent.value() == "#336699"
    custom.click()
    assert accent.value() == "#336699"


def test_language_changes_inside_the_open_dialog(window):
    dialog = Settings(window, window.config, window.apply_options)
    dialog.show()
    dialog.show_section(5)
    dialog.general.language.setCurrentIndex(dialog.general.language.findData("tr"))
    assert dialog.save_now()
    fresh = dialog.replacement
    assert fresh and fresh.isVisible() and fresh.windowTitle() == "Ayarlar"
    assert fresh.pages.currentIndex() == 5 and window.submit.text() == "Kaydet"
    fresh.reject()
    fresh.deleteLater()


def test_taken_shortcut_does_not_hold_back_other_changes(window, monkeypatch):
    def taken(key):
        if key != "Ctrl+Alt+N":
            raise ValueError("taken")

    monkeypatch.setattr(window.hotkey, "bind", taken)
    dialog = Settings(window, window.config, window.apply_options)
    dialog.shortcuts.show_key("Ctrl+Alt+M")
    if WINDOWS:
        assert not dialog.save_now() and dialog.status.text() == "taken"
    dialog.appearance.theme.set_value("sky")
    assert dialog.save_now()
    assert window.config.theme == "sky" and window.config.hotkey == "Ctrl+Alt+N"


def test_invalid_folder_is_reported_once_before_closing(window):
    dialog = Settings(window, window.config, window.apply_options)
    dialog.show()
    dialog.notes.path.setText("notes")
    dialog.reject()
    assert dialog.isVisible() and "full path" in dialog.status.text()
    dialog.reject()
    assert not dialog.isVisible() and window.config.folder == str(window.data / "notes")


def test_new_scale_offers_a_restart(window):
    restarts = []
    window.restart.connect(lambda: restarts.append(window.config.scale))
    dialog = Settings(window, window.config, window.apply_options)
    dialog.show()
    dialog.show_section(5)
    assert not dialog.general.restart.isVisible()
    dialog.general.scale.setCurrentIndex(dialog.general.scale.findData("150"))
    assert dialog.save_now() and dialog.general.restart.isVisible() and not restarts
    dialog.general.restart.click()
    assert restarts == [150]
    dialog.reject()


def test_key_names_stay_as_they_are_on_the_keyboard():
    assert QtText().translate("QShortcut", "Ctrl") == "Ctrl"


def test_opening_and_applying_settings_changes_nothing(window):
    dialog = Settings(window, window.config, window.apply_options)
    # The system font is stored once the user applies. Everything else stays as it was.
    assert replace(dialog.options(), family="") == window.config
    dialog.reject()


def test_restore_defaults_keeps_the_notes(window, monkeypatch):
    window.config = replace(window.config, theme="plum", size=30, default_note="Ev.md")
    choice = QMessageBox.StandardButton.RestoreDefaults
    monkeypatch.setattr(QMessageBox, "question", lambda *args: choice)
    dialog = Settings(window, window.config, window.apply_options)
    dialog.restore()
    assert window.config.theme == "laurel" and window.config.size == 14
    assert window.config.default_note == "Ev.md"
    assert window.config.folder == str(window.data / "notes")


def test_stamp_reaches_the_note_but_not_the_draft(window):
    dialog = Settings(window, window.config, window.apply_options)
    dialog.entries.stamp.set_value("datetime")
    assert "14:05" in dialog.entries.sample.text()
    assert dialog.save_now()
    window.set_target("Başka.md")
    window.editor.setPlainText("süt al")
    window.dismiss()
    assert json.loads(window.draft.path.read_text(encoding="utf-8"))["text"] == "süt al"
    window.save()
    wait_saved(window)
    text = note(window, "Başka.md")
    assert re.fullmatch(r"\d\d\.\d\d\.\d{4} \d\d:\d\d\nsüt al\n", text)


def test_language_switches_without_a_restart(window):
    i18n.set_language("tr")
    window.retranslate()
    assert window.submit.text() == "Kaydet"
    assert window.editor.placeholderText() == "Aklında ne var?"


def test_pick_once_or_persist(window):
    folder = window.data / "notes"
    folder.mkdir()
    chosen = folder / "Kitaplar.md"
    chosen.write_bytes(b"eski")

    def choose(permanent=False):
        picker = QApplication.activeModalWidget()
        assert isinstance(picker, NotePicker)
        picker.search.setText("KİTAP")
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
    assert window.state.recent(window.config) == ["Quick Notes.md", "Kitaplar.md"]
    window.reveal()
    window.jump(2)
    assert window.target == chosen.name
    window.jump(3)
    assert window.target == chosen.name
    QTimer.singleShot(0, lambda: choose(True))
    window.pick_note()
    assert load_options(window.data / "settings.json").default_note == chosen.name


ALT = Qt.KeyboardModifier.AltModifier


def test_note_key_selects_its_note(window):
    window.config = replace(window.config, note_keys={"i": "İş/Toplantı.md", "ş": "Şiir.md"})
    QTest.keyClicks(window.editor, "metin")
    QTest.keyClick(window.editor, Qt.Key.Key_I, ALT)
    assert window.target == "İş/Toplantı.md" and window.editor.toPlainText() == "metin"
    # QTest knows no Turkish letters, so this one arrives as the system would send it.
    QApplication.sendEvent(window.folder, QKeyEvent(QEvent.Type.KeyPress, 0x15E, ALT, "ş"))
    assert window.target == "Şiir.md"
    QTest.keyClick(window.editor, Qt.Key.Key_X, ALT)
    assert window.target == "Şiir.md"
    window.open_by_key("i")
    assert window.target == "İş/Toplantı.md"
    with pytest.raises(ValueError):
        window.open_note("../x")


def test_note_keys_in_settings(window):
    window.config = replace(window.config, note_keys={"i": "İş.md"})
    dialog = Settings(window, window.config, window.apply_options)
    page = dialog.notes
    assert len(page.keys.rows) == 1
    row = page.keys.add("", "")
    row.char.setText("k")
    assert dialog.options().note_keys == {"i": "İş.md"}
    row.name.setEditText("Kitaplar")
    assert dialog.options().note_keys == {"i": "İş.md", "k": "Kitaplar.md"}
    row.char.setText("i")
    with pytest.raises(ValueError):
        dialog.options()
    assert dialog.pages.currentWidget() is page
    page.keys.drop(row)
    assert dialog.save_now()
    assert window.config.note_keys == {"i": "İş.md"}


def test_note_of_a_saved_key_can_be_changed(app, window):
    folder = window.data / "notes"
    folder.mkdir()
    for name in ("Fikirler", "Kitaplar"):
        (folder / f"{name}.md").touch()
    window.config = replace(window.config, note_keys={"k": "Kitaplar.md"})
    dialog = Settings(window, window.config, window.apply_options)
    dialog.show()
    app.processEvents()
    for row in (dialog.notes.keys.rows[0], dialog.notes.keys.add()):
        box = row.name
        row.char.setText("k" if row is dialog.notes.keys.rows[0] else "f")
        index = box.findText("Fikirler.md")
        assert index >= 0
        box.showPopup()
        app.processEvents()
        view = box.view()
        spot = view.visualRect(box.model().index(index, 0)).center()
        QTest.mouseMove(view.viewport(), spot)
        QTest.qWait(QApplication.doubleClickInterval() + 50)  # Qt ignores a click right away.
        QTest.mouseClick(view.viewport(), Qt.MouseButton.LeftButton, pos=spot)
        app.processEvents()
        assert box.currentText() == "Fikirler.md"
        row.name.setEditText("Fikirler.md")
    assert dialog.save_now()
    assert window.config.note_keys == {"k": "Fikirler.md", "f": "Fikirler.md"}
    dialog.reject()


def test_picker_gives_and_takes_note_keys(window):
    folder = window.data / "notes"
    folder.mkdir()
    (folder / "Kitaplar.md").touch()
    picker = NotePicker(window, window.config, window.target)
    picker.keys_changed.connect(window.give_key)
    picker.show()
    picker.search.setText("kitaplar")
    QTest.keyClick(picker.search, Qt.Key.Key_K, ALT)
    assert picker.search.text() == "kitaplar"
    assert window.config.note_keys == {"k": "Kitaplar.md"}
    QTest.keyClick(picker.search, Qt.Key.Key_M, ALT)
    assert load_options(window.data / "settings.json").note_keys == {"m": "Kitaplar.md"}
    stored = window.config
    QTest.keyClick(picker.notes, Qt.Key.Key_M, ALT)
    assert stored.note_keys == {"m": "Kitaplar.md"}
    assert window.config.note_keys == {}
    picker.reject()


@pytest.mark.parametrize(
    ("typed", "stored", "turkish"),
    [
        ("İ", "i", "İ"),
        ("ı", "ı", "I"),
        ("Ş", "ş", "Ş"),
        ("7", "7", "7"),
        ("+", "", ""),
        ("ab", "", ""),
    ],
)
def test_key_letters(typed, stored, turkish):
    assert key_char(typed) == stored
    assert not stored or shown(stored, "tr") == turkish


def test_damaged_note_keys_are_dropped(tmp_path):
    path = tmp_path / "settings.json"
    keys = {"i": "İş.md", "ab": "x.md", "k": 5, "+": "y.md", "z": "../z.md"}
    path.write_text(json.dumps({"note_keys": keys}), encoding="utf-8")
    assert load_options(path).note_keys == {"i": "İş.md"}


@pytest.mark.parametrize(
    ("shortcut", "start"),
    [("Ctrl+Alt+N", "Ctrl+Alt"), ("Meta+Space", "Meta"), ("F9", ""), ("Shift+F9", "")],
)
def test_modifiers_for_note_keys(shortcut, start):
    assert modifiers(shortcut) == start


@pytest.mark.skipif(not WINDOWS, reason="Windows keyboard layouts")
def test_turkish_keys_are_told_apart(monkeypatch):
    # Turkish Q: the key of the dotless letter also types i with AltGr.
    plain = {0x49: "ı", 0xDE: "i", 0x51: "q", 0x42: "b", 0x41: "a"}
    altgr = {0x49: "i", 0x51: "@", 0x41: "æ"}
    monkeypatch.setattr(
        desktop,
        "typed",
        lambda vk, altgr=False, _more=altgr: (_more if altgr else plain).get(vk, ""),
    )
    assert desktop.virtual_key("i") == 0xDE and desktop.virtual_key("ı") == 0x49
    assert desktop.global_key("Ctrl+Alt+N", "i") == (0x4003, 0xDE)
    assert desktop.global_key("Ctrl+Alt+N", "a") == (0x4003, 0x41)
    assert desktop.global_key("Ctrl+Alt+N", "q") is None
    assert desktop.global_key("Ctrl+Shift+N", "q") == (0x4006, 0x51)
    assert desktop.global_key("F9", "b") is None


def test_tray_menu_is_themed(app, window):
    server = QLocalServer()
    resident = Resident(app, window, server)
    assert resident.menu.testAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
    actions = [a for a in resident.menu.actions() if not a.isSeparator()]
    assert all(not action.icon().isNull() for action in actions)
    resident.tray.hide()


def test_picker_keyboard_and_new_note(window):
    folder = window.data / "notes"
    folder.mkdir()
    (folder / "Kitaplar.md").touch()
    picker = NotePicker(window, window.config, window.target)
    picker.show()
    QTest.keyClick(picker.search, Qt.Key.Key_Down)
    assert picker.selected() == "Kitaplar.md"
    picker.search.setText("Alışveriş/Market")
    assert picker.selected() == "Alışveriş/Market.md" and picker.choose.isEnabled()
    picker.search.setText("kitaplar")
    assert picker.selected() == "Kitaplar.md" and picker.fresh.isHidden()
    picker.search.setText("yok/")
    assert not picker.choose.isEnabled() and picker.notes.currentRow() == -1
    picker.search.clear()
    assert picker.choose.isEnabled()
    picker.reject()


@pytest.mark.parametrize(
    ("before", "after"),
    [
        ("- bir", "- bir\n- "),
        ("  * bir", "  * bir\n  * "),
        ("- [x] bir", "- [x] bir\n- [ ] "),
        ("9. bir", "9. bir\n10. "),
        ("- bir\n- ", "- bir\n"),
        ("düz", "düz\n"),
        ("-5 derece", "-5 derece\n"),
    ],
)
def test_lists_continue_and_end(window, before, after):
    window.editor.setPlainText(before)
    window.editor.moveCursor(window.editor.textCursor().MoveOperation.End)
    QTest.keyClick(window.editor, Qt.Key.Key_Return, SHIFT)
    assert window.editor.toPlainText() == after


def test_markdown_keys_and_single_undo(window):
    editor = window.editor
    editor.setPlainText("süt")
    editor.selectAll()
    QTest.keyClick(editor, Qt.Key.Key_B, CTRL)
    assert editor.toPlainText() == "**süt**"
    QTest.keyClick(editor, Qt.Key.Key_B, CTRL)
    assert editor.toPlainText() == "süt"
    for expected in ("- [ ] süt", "- [x] süt", "- [ ] süt"):
        QTest.keyClick(editor, Qt.Key.Key_L, CTRL)
        assert editor.toPlainText() == expected
    editor.undo()
    assert editor.toPlainText() == "- [x] süt"


def test_paste_drops_formatting(window):
    data = QMimeData()
    data.setHtml("<b>a</b>")
    data.setText("a\u00a0b\u200b")
    window.editor.insertFromMimeData(data)
    assert window.editor.toPlainText() == "a b"


def test_zoom_is_remembered_and_limited(window):
    for _step in range(40):
        window.zoom(1)
    assert window.editor.font().pointSize() == 40
    assert load_options(window.data / "settings.json").size == 40
    window.zoom(0)
    assert window.config.size == 14


def test_position_is_remembered_inside_the_screen(window):
    window.config = replace(window.config, position="last")
    area = window.screen().availableGeometry()
    window.move(area.topLeft() + QPoint(20, 30))
    window.put_away()
    window.fit(area)
    assert window.pos() == area.topLeft() + QPoint(20, 30)
    # The saved place belongs to a monitor that is gone now.
    window.state.values["spot"] = [9000, -4000]
    window.fit(area)
    assert area.contains(window.geometry())
    for position in ("center", "top", "corner", "cursor"):
        window.config = replace(window.config, position=position)
        window.fit(QRect(-1920, 100, 800, 480))
        assert QRect(-1920, 100, 800, 480).contains(window.geometry())


def test_linux_installer(app, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    data = tmp_path / "xdg data"
    path = install(data, "/usr/bin/python3")
    content = path.read_text(encoding="utf-8")
    assert 'Exec="/usr/bin/python3" "' in content
    assert "X-KDE-Shortcuts=Ctrl+Alt+N" in content
    assert (data / "quick-notes/main.py").exists()
    assert (data / "quick-notes/quicknotes/ui/window.py").exists()
    stale = data / "quick-notes/quicknotes/removed.py"
    stale.touch()
    assert install(data, "/usr/bin/python3") == path
    assert not stale.exists()
    uninstall(data)
    assert not [p for p in data.rglob("*") if p.is_file()]


def test_remote_setup_picker_and_save(window, monkeypatch):
    saved = []
    monkeypatch.setattr("quicknotes.ui.jobs.credential", lambda c, p: saved.append((c.username, p)))
    monkeypatch.setattr("quicknotes.core.cloud.credential", lambda c: "fake")
    monkeypatch.setattr("quicknotes.core.cloud.Nextcloud.notes", lambda _: {"Okul/Ders.md": 12})
    dialog = Settings(window, window.config, window.apply_options)
    dialog.notes.mode.set_value("remote")
    dialog.notes.server.setText("https://cloud.example.test")
    dialog.notes.username.setText("demo")
    dialog.notes.password.setText("fake")
    assert dialog.save_now() and not window.config.remote
    assert "as soon as" in dialog.notes.connection.text()
    dialog.notes.default_note.setCurrentText("Okul/Ders.md")
    dialog.notes.sign_in()
    assert QThreadPool.globalInstance().waitForDone(3000)
    QApplication.processEvents()
    assert saved == [("demo", "fake")]
    assert dialog.notes.connection.text() == "Connected · 1 note"
    assert not dialog.notes.password.text() and not dialog.notes.pending()
    path = window.data / "settings.json"
    assert "fake" not in path.read_text(encoding="utf-8")
    assert load_options(path).remote and window.target == "Okul/Ders.md"
    assert not (window.data / "notes").exists()
    picker = NotePicker(window, window.config, window.target)
    assert QThreadPool.globalInstance().waitForDone(3000)
    QApplication.processEvents()
    assert picker.selected() == "Okul/Ders.md"
    picker.reject()


def test_remote_failure_keeps_target_and_draft(remote, monkeypatch):
    def conflict(*args):
        raise CloudError("The note changed.")

    monkeypatch.setattr("quicknotes.core.cloud.Nextcloud.append", conflict)
    remote.set_target("Başka.md")
    write(remote, "korunacak")
    assert remote.isVisible() and remote.editor.toPlainText() == "korunacak"
    assert json.loads(remote.draft.path.read_text(encoding="utf-8"))["target"] == "Başka.md"
    assert not (remote.data / "notes").exists() and remote.saver.pending() == 0


def test_offline_entries_wait_and_are_sent_later(remote, monkeypatch):
    sent, notices = [], []
    remote.notice.connect(lambda kind, title, text: notices.append(title))

    def offline(*args, **kwargs):
        raise Offline("x")

    monkeypatch.setattr("quicknotes.core.cloud.Nextcloud.append", offline)
    write(remote, "bir")
    write(remote, "iki")
    assert not remote.isVisible() and not remote.editor.toPlainText()
    assert (
        remote.saver.pending() == 2
        and remote.saver.retry.isActive()
        and not remote.saver.can_undo()
    )
    monkeypatch.setattr(
        "quicknotes.core.cloud.Nextcloud.append",
        lambda self, name, text, **kwargs: sent.append((name, text)),
    )
    remote.saver.send_pending()
    wait_saved(remote)
    assert sent == [("Quick Notes.md", "bir"), ("Quick Notes.md", "iki")]
    assert remote.saver.pending() == 0 and not remote.saver.retry.isActive()
    assert notices == ["Waiting for a connection"] * 2 + ["Entries sent"]


def test_background_sending_never_blocks_typing(remote, monkeypatch):
    sent, gate = [], Event()

    def append(self, name, text, **kwargs):
        if text == "eski":
            gate.wait(5)
        sent.append(text)

    monkeypatch.setattr("quicknotes.core.cloud.Nextcloud.append", append)
    remote.saver.outbox.add(remote.config, "A.md", "eski")
    remote.saver.send_pending()
    QTest.keyClicks(remote.editor, "yeni")
    assert remote.editor.toPlainText() == "yeni" and remote.submit.isEnabled()
    QTest.keyClick(remote.editor, Qt.Key.Key_Return)
    QTest.keyClick(remote.editor, Qt.Key.Key_Return)
    assert remote.editor.isReadOnly()
    gate.set()
    settle(remote)
    assert sent == ["eski", "yeni"]
    assert not remote.isVisible() and not remote.editor.toPlainText()


def test_quit_waits_for_the_running_save(window, monkeypatch):
    left = []
    monkeypatch.setattr(QApplication, "exit", lambda code: left.append(note(window)))
    window.saver.add("son")
    window.quit()
    assert not left
    settle(window)
    assert left == ["son\n"]


def test_quit_works_while_settings_are_open(app, window):
    QTimer.singleShot(0, window.settings)
    QTimer.singleShot(300, window.quit)
    # Fails the run instead of hanging it when quit is ignored.
    limit = QTimer(window, singleShot=True, interval=5000)
    limit.timeout.connect(lambda: app.exit(1))
    limit.start()
    code = app.exec()
    # Left running, it would close the dialogs of a later test.
    limit.stop()
    assert code == 0


def test_stuck_entry_does_not_hold_back_new_ones(remote, monkeypatch):
    remote.saver.outbox.add(remote.config, "Kilitli.md", "eski")

    def append(self, name, text, **kwargs):
        if name == "Kilitli.md":
            raise CloudError("locked", rejected=True)

    monkeypatch.setattr("quicknotes.core.cloud.Nextcloud.append", append)
    write(remote, "yeni")
    assert not remote.isVisible() and remote.saver.pending() == 1
    remote.take_back()
    assert remote.editor.toPlainText() == "eski" and remote.target == "Kilitli.md"
    assert remote.saver.pending() == 0


def test_entry_on_its_way_is_not_taken_back(app, remote, monkeypatch):
    remote.saver.outbox.add(remote.config, "Not.md", "bekleyen")
    gate = Event()
    monkeypatch.setattr(
        "quicknotes.core.cloud.Nextcloud.append", lambda *args, **more: gate.wait(5)
    )
    remote.saver.send_pending()
    remote.take_back()
    gate.set()
    settle(remote)
    assert remote.editor.toPlainText() == "" and remote.saver.pending() == 0


def test_settings_small_screen_scroll(window):
    dialog = Settings(window, window.config, window.apply_options)
    dialog.notes.mode.set_value("remote")
    dialog.show()
    dialog.fit(QRect(0, 0, 460, 400))
    QApplication.processEvents()
    page = dialog.pages.currentWidget()
    assert isinstance(page, Page) and page.area.verticalScrollBar().maximum() > 0
    dialog.reject()


def test_hotkey_codes():
    assert key_codes("Ctrl+Alt+N") == (0x4003, ord("N"))
    assert key_codes("Meta+Space") == (0x4008, 32)
    for key in ("A", "F12", "Shift+T", "Ctrl+", ""):
        with pytest.raises(ValueError):
            key_codes(key)


def test_command_line():
    assert message(parse([])) == {"do": "show", "note": ""}
    assert message(parse(["--background"])) is None
    assert message(parse(["--settings"])) == {"do": "settings"}
    assert message(parse(["--add", "süt", "--note", "Ev"])) == {
        "do": "add",
        "text": "süt",
        "note": "Ev",
    }


CLIENT = """
import json, sys
from pathlib import Path
from quicknotes.system.instance import claim, send
assert "PySide6.QtWidgets" not in sys.modules
data = Path(sys.argv[1])
assert claim(data) is None
send(data, json.loads(sys.argv[2]))
"""


def launch(app, data, command):
    root = Path(__file__).parents[1]
    args = [sys.executable, "-c", CLIENT, str(data), json.dumps(command)]
    with subprocess.Popen(args, cwd=root) as process:
        while process.poll() is None:
            QTest.qWait(10)
        assert process.returncode == 0


def test_second_launch_sends_its_command(app, window, monkeypatch):
    lock = claim(window.data)
    assert lock
    server = serve(window.data)
    resident = Resident(app, window, server)
    window.hide()
    launch(app, window.data, {"do": "add", "text": "satır\niki", "note": "Ev"})
    settle(window)
    assert note(window, "Ev.md") == "satır\niki\n"
    assert not window.isVisible()
    resident.execute({"do": "add", "text": "bir"})
    resident.execute({"do": "add", "text": "iki"})
    settle(window)
    assert note(window) == "bir\n\niki\n"
    for junk in ({}, {"do": "add"}, {"do": 3}, {"do": "add", "text": "x", "note": "../x"}):
        resident.execute(junk)
    launch(app, window.data, {"do": "show"})
    QTest.qWait(150)
    assert window.isVisible()
    resident.fill_menu()
    assert "Undo the last save" in [action.text() for action in resident.menu.actions()]
    resident.tray.hide()
    server.close()
    monkeypatch.setattr("quicknotes.system.instance.time.sleep", lambda seconds: None)
    with pytest.raises(OSError):
        send(window.data, {"do": "show"})
    lock.unlock()


def test_damaged_settings_are_kept_aside(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text("{", encoding="utf-8")
    config, damaged = load(path)
    assert damaged and config.theme == "laurel"
    assert (tmp_path / "settings.damaged.json").read_text(encoding="utf-8") == "{"


@pytest.mark.skipif(not WINDOWS, reason="Windows native messages")
def test_native_hotkey(app, tmp_path):

    window = NoteWindow(Options(str(tmp_path / "notes"), animate=False), tmp_path)
    window.hotkey.bind("Ctrl+Alt+Shift+F19")
    windll = getattr(ctypes, "windll")  # noqa: B009, missing from the type stubs on Linux
    user32, kernel32 = windll.user32, windll.kernel32
    assert user32.PostThreadMessageW(
        kernel32.GetCurrentThreadId(), 0x0312, window.hotkey.identifier, 0
    )
    QTest.qWait(80)
    assert window.isVisible()
    window.hotkey.unbind()
    window.hide()
    window.deleteLater()
