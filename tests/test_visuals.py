"""Regression tests for the rendered controls. No real notes or accounts are used."""

import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QColor
from PySide6.QtTest import QTest

from quicknotes.core.options import Options
from quicknotes.ui.picker import NotePicker
from quicknotes.ui.settings import Settings
from quicknotes.ui.window import NoteWindow


@pytest.fixture
def editor(tmp_path, app):
    window = NoteWindow(Options(str(tmp_path)), tmp_path)
    yield window
    window.hide()
    window.deleteLater()
    app.processEvents()


@pytest.fixture
def picker(editor, app):
    for i in range(12):
        (editor.data / f"Örnek {i}.md").touch()
    dialog = NotePicker(editor, editor.config, editor.target)
    dialog.show()
    dialog.activateWindow()
    app.processEvents()
    yield dialog
    dialog.reject()
    dialog.deleteLater()
    app.processEvents()


def test_switch_focus_stays_inside_thumb_area(picker, app):
    switch = picker.default
    before = switch.grab().toImage()
    switch.setFocus(Qt.FocusReason.TabFocusReason)
    app.processEvents()
    assert switch.hasFocus()
    after = switch.grab().toImage()
    # The focus indicator must be visible but must never draw over the label or at an edge.
    scale = after.devicePixelRatio()
    changed = [
        (x, y)
        for y in range(after.height())
        for x in range(after.width())
        if before.pixel(x, y) != after.pixel(x, y)
    ]
    assert changed
    assert all(
        after.width() - 54 * scale < x < after.width() - 1 and 0 < y < after.height() - 1
        for x, y in changed
    )
    QTest.keyClick(switch, Qt.Key.Key_Space)
    assert switch.isChecked()
    QTest.mouseClick(switch, Qt.MouseButton.LeftButton, pos=QPoint(10, switch.height() // 2))
    assert not switch.isChecked()


def test_list_thumb_has_an_inset_and_a_large_drag_target(picker):
    bar = picker.notes.verticalScrollBar()
    assert bar.isVisible() and bar.maximum() > 0
    assert bar.width() >= 14
    image = picker.notes.grab().toImage()
    scale = image.devicePixelRatio()
    left = bar.mapTo(picker.notes, QPoint(0, 0)).x()
    y = bar.mapTo(picker.notes, QPoint(0, 12)).y()
    paper = QColor(picker.last_colors.paper)
    row = [
        image.pixelColor(round((left + x) * scale), round(y * scale)) for x in range(bar.width())
    ]
    assert row[:4] == [paper] * 4
    assert any(color != paper for color in row[4:-2])
    assert row[-2:] == [paper] * 2


@pytest.mark.parametrize("theme", ["laurel", "night"])
@pytest.mark.parametrize("name", ["default_note", "family", "position"])
def test_popup_surfaces_follow_panel_instead_of_os(app, editor, name, theme):
    dialog = Settings(editor, editor.config, editor.apply_options)
    dialog.appearance.theme.set_value(theme)
    dialog.show_section({"default_note": 0, "family": 2, "position": 3}[name])
    dialog.show()
    app.processEvents()
    page = {"default_note": "notes", "family": "appearance", "position": "placement"}[name]
    box = getattr(getattr(dialog, page), name)
    if name == "family" and not box.count():
        dialog.deleteLater()
        pytest.skip("This Qt backend has no font families")
    popup = box.view().window()
    try:
        box.showPopup()
        app.processEvents()
        assert popup.isVisible()
        assert abs(popup.width() - box.width()) <= 1
        # The list opens below the box, or above it on a short display. It never covers it.
        top = box.mapToGlobal(box.rect().topLeft()).y()
        room = box.screen().availableGeometry().bottom() - top - box.height()
        if room > popup.height() + 8:
            assert popup.y() >= top + box.height()
        else:
            assert popup.geometry().bottom() < top
        image = popup.grab().toImage()
        y = round(3 * image.devicePixelRatio())
        expected = QColor(dialog.last_colors.paper)
        assert image.pixelColor(image.width() // 2, y) == expected
        assert image.pixelColor(image.width() // 2, image.height() - y) == expected
        assert image.pixelColor(0, 0).alpha() < 30
        assert box.view().currentIndex().row() == box.currentIndex()
    finally:
        box.hidePopup()
        dialog.reject()
        dialog.deleteLater()
        app.processEvents()


def test_popup_tracks_active_choice_and_escape_cancels(app, editor):
    config = Options(editor.config.folder, position="corner")
    dialog = Settings(editor, config, editor.apply_options)
    dialog.show_section(3)
    dialog.show()
    box = dialog.placement.position
    box.showPopup()
    app.processEvents()
    view = box.view()
    assert view.currentIndex().row() == box.currentIndex() == 2
    QTest.keyClick(view, Qt.Key.Key_Up)
    QTest.keyClick(view, Qt.Key.Key_Escape)
    app.processEvents()
    assert dialog.isVisible() and not view.window().isVisible()
    assert box.currentData() == "corner"
    box.showPopup()
    app.processEvents()
    QTest.keyClick(view, Qt.Key.Key_Home)
    QTest.keyClick(view, Qt.Key.Key_Return)
    app.processEvents()
    assert box.currentData() == "center"
    assert dialog.isVisible()
    dialog.reject()
    dialog.deleteLater()


def test_unicode_folder_and_empty_state(editor, app):
    folder = editor.data / "İş"
    folder.mkdir()
    (folder / "Haftalık plan.md").touch()
    picker = NotePicker(editor, editor.config, editor.target)
    picker.show()
    app.processEvents()
    picker.search.setText("iş")
    assert picker.selected() == "İş/Haftalık plan.md"
    assert picker.content.currentWidget() == picker.notes
    picker.search.setText("sonuç/")
    assert picker.content.currentWidget() == picker.blank
    assert not picker.choose.isEnabled() and not picker.default.isEnabled()
    picker.search.clear()
    assert picker.choose.isEnabled() and picker.default.isEnabled()
    picker.reject()
    picker.deleteLater()


def test_reader_error_can_retry_without_closing(picker, monkeypatch, app):
    from quicknotes.ui.jobs import FetchNotes

    def succeed(self):
        self.finished.emit(["İş/Program.md"], "")

    monkeypatch.setattr(FetchNotes, "start", succeed)
    picker.populate([], "Ağ bağlantısı yok.")
    assert picker.retry.isVisible() and not picker.choose.isEnabled()
    picker.retry.click()
    app.processEvents()
    assert picker.search.isEnabled() and picker.choose.isEnabled()
    assert not picker.retry.isVisible()
    assert picker.notes.count() == 3  # The hidden third row creates a new note.


def test_theme_keyboard_and_live_preview(editor, app, monkeypatch):
    monkeypatch.setattr(editor.hotkey, "bind", lambda key: None)
    dialog = Settings(editor, editor.config, editor.apply_options)
    dialog.show_section(2)
    dialog.show()
    app.processEvents()
    first = dialog.appearance.theme.group.checkedButton()
    assert first and first.text() == "Laurel"
    first.setFocus()
    QTest.keyClick(first, Qt.Key.Key_Right)
    assert dialog.appearance.theme.value() == "paper"
    assert dialog.last_colors.paper == "#fff8eb"
    dialog.appearance.accent.set_value("coral")
    assert "Coral" in dialog.appearance.accent_title.text()
    dialog.appearance.theme.set_value("contrast")
    assert not dialog.appearance.accent.isEnabled()
    dialog.appearance.theme.set_value("rose")
    assert dialog.appearance.accent.isEnabled()
    assert dialog.options().accent == "coral"
    dialog.reject()
    dialog.deleteLater()
    assert editor.config.theme == "rose" and editor.config.accent == "coral"


def test_placeholder_and_text_change_font_together(editor, app):
    editor.show()
    app.processEvents()
    for size in (32, 10, 24, 14):
        editor.config = Options(str(editor.data), size=size)
        editor.restyle()
        app.processEvents()
        assert editor.editor.viewport().font().pointSize() == size
        assert editor.editor.document().defaultFont().pointSize() == size


@pytest.mark.parametrize("width", [440, 510, 580, 960])
def test_capture_actions_never_overlap(editor, app, width):
    editor.config = Options(str(editor.data), width=width, remote=True, enter=False)
    editor.target = "Kişisel/Yazı & notlar/" + "Haftalık iş listesi " * 11 + ".md"
    editor.restyle()
    editor.reveal()
    app.processEvents()
    assert editor.folder.geometry().right() < editor.submit.geometry().left()
    assert editor.folder.width() >= editor.folder.minimumSizeHint().width()
    assert editor.submit.width() >= editor.submit.sizeHint().width()
    assert editor.target in editor.folder.accessibleName()
    assert not editor.footer.help.isVisible()
