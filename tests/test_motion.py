"""Animations must end in the right state, also when they are interrupted."""

from dataclasses import replace

import pytest
from layout import problems
from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QColor, QPalette
from PySide6.QtTest import QTest

from quicknotes.core.options import Options
from quicknotes.ui import motion, toast
from quicknotes.ui.settings import Settings
from quicknotes.ui.toast import Toast
from quicknotes.ui.window import NoteWindow

SLOW = motion.USUAL * 3
UNDO = ("Undo", lambda: None)


@pytest.fixture
def window(app, tmp_path):
    window = NoteWindow(Options(str(tmp_path)), tmp_path)
    yield window
    window.draft_timer.stop()
    window.hide()
    window.deleteLater()
    app.processEvents()


def test_opening_and_saving_ends_clean(app, moving, window):
    window.reveal()
    assert motion.running(window, "float") and window.windowOpacity() < 0.5
    QTest.qWait(SLOW)
    place = window.pos()
    assert window.windowOpacity() == 1 and not motion.running(window, "float")
    window.editor.setPlainText("bir")
    window.save()
    assert window.saver.job and window.saver.job.wait(3000)
    app.processEvents()
    assert window.leaving and window.isVisible() and not window.editor.toPlainText()
    QTest.qWait(SLOW)
    assert not window.isVisible() and not window.leaving and window.layer is None
    assert window.windowOpacity() == 1 and window.submit.state == ""
    window.reveal()
    QTest.qWait(SLOW)
    assert window.pos() == place


def test_opening_again_while_closing_keeps_the_window(moving, window):
    window.reveal()
    QTest.qWait(SLOW)
    place = window.pos()
    window.dismiss()
    QTest.qWait(30)
    window.reveal()
    QTest.keyClicks(window.editor, "iki")
    QTest.qWait(SLOW)
    assert window.isVisible() and window.windowOpacity() == 1
    assert window.pos() == place and window.editor.toPlainText() == "iki"


def test_nothing_moves_when_animations_are_off(moving, window):
    window.config = replace(window.config, animate=False)
    window.restyle()
    window.reveal()
    assert window.windowOpacity() == 1 and not motion.running(window, "float")
    window.save()
    assert not motion.running(window, "float")
    window.dismiss()
    assert not window.isVisible()


def test_controls_settle_on_the_last_choice(app, moving, window):
    window.reveal()
    dialog = Settings(window, window.config, window.apply_options)
    dialog.show()
    for section in (3, 1, 5, 1):
        dialog.show_section(section)
        QTest.qWait(15)
    for value in ("task", "plain", "bullet"):
        dialog.entries.entry.set_value(value)
        QTest.qWait(15)
    dialog.placement.on_top.setChecked(False)
    dialog.placement.on_top.setChecked(True)
    for theme in ("plum", "sky", "night"):
        dialog.appearance.theme.set_value(theme)
    QTest.qWait(SLOW)
    assert dialog.glider.geometry() == dialog.nav.button(1).geometry()
    assert dialog.entries.entry.glider.geometry() == dialog.entries.entry.group.button(1).geometry()
    assert dialog.placement.on_top.slide == 1 and dialog.last_colors.dark
    assert not dialog.findChildren(motion.Cover)
    dialog.accept()
    dialog.reject()
    assert dialog.isVisible()
    QTest.qWait(SLOW)
    assert not dialog.isVisible() and dialog.result() == 1
    dialog.deleteLater()


def test_list_fades_in_where_it_stays(app, moving, window):
    window.reveal()
    dialog = Settings(window, window.config, window.apply_options)
    dialog.show()
    dialog.show_section(3)
    QTest.qWait(SLOW)
    assert not app.isEffectEnabled(Qt.UIEffect.UI_AnimateCombo)
    box = dialog.placement.position
    popup = box.view().window()
    for _time in range(2):
        box.showPopup()
        first = popup.geometry()
        assert popup.windowOpacity() < 0.5
        QTest.qWait(SLOW)
        assert popup.geometry() == first and popup.windowOpacity() == 1
        box.hidePopup()
    dialog.reject()


@pytest.fixture
def note(app):
    note = Toast()
    yield note
    note.clock.stop()
    note.hide()
    note.deleteLater()
    app.processEvents()


@pytest.mark.parametrize("kind", toast.SHOW_MS)
@pytest.mark.parametrize("size", [(320, 480), (1920, 1040)])
def test_toast_fits_and_never_takes_the_focus(app, note, kind, size):
    title = "The running save could not be confirmed"
    note.present(kind, title, "Çok uzun bir not adı " * 6, Options(""), action=UNDO)
    assert note.testAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
    assert note.windowFlags() & Qt.WindowType.WindowDoesNotAcceptFocus
    area = QRect(50, 20, *size)
    note.fit(area)
    app.processEvents()
    assert area.contains(note.geometry())
    for text in (note.title, note.text):
        assert text.height() >= text.heightForWidth(text.width())
    assert not problems(note)
    tall = note.height()
    note.present(kind, "Saved", "Note", Options(""))
    app.processEvents()
    assert note.height() < tall and not problems(note)


def test_toast_leaves_on_time_waits_for_the_pointer_and_acts(note, monkeypatch):
    monkeypatch.setitem(toast.SHOW_MS, "saved", 200)
    monkeypatch.setattr(note, "underMouse", lambda: True)
    note.present("saved", "Saved", "Note", Options(""), action=UNDO)
    QTest.qWait(500)
    assert note.isVisible()
    monkeypatch.setattr(note, "underMouse", lambda: False)
    QTest.qWait(500)
    assert not note.isVisible()

    acts = []
    undo = ("Undo", lambda: acts.append("undo"))
    note.present("saved", "Saved", "Note", Options(""), action=undo)
    note.action.click()
    note.present("saved", "Saved", "Note", Options(""), opens=lambda: acts.append("open"))
    assert not note.action.isVisible()
    QTest.mouseClick(note, Qt.MouseButton.LeftButton)
    assert acts == ["undo", "open"] and not note.isVisible()


def test_time_line_moves_in_small_steps(note, monkeypatch):
    monkeypatch.setitem(toast.SHOW_MS, "saved", 1000)
    monkeypatch.setattr(note, "underMouse", lambda: False)
    parts = []
    monkeypatch.setattr(note.line, "show_part", parts.append)
    note.present("saved", "Saved", "Note", Options(""))
    QTest.qWait(500)
    steps = [a - b for a, b in zip(parts, parts[1:], strict=False)]
    assert len(parts) > 15 and all(step >= 0 for step in steps)
    assert 0.3 < parts[-1] < 0.6


def test_new_toast_replaces_a_leaving_one(moving, note):
    note.present("saved", "Saved", "One", Options(""))
    QTest.qWait(SLOW)
    place = note.pos()
    note.dismiss()
    QTest.qWait(30)
    note.present("saved", "Saved", "Two", Options(""))
    QTest.qWait(SLOW)
    assert note.isVisible() and note.windowOpacity() == 1 and note.pos() == place
    assert note.text.text() == "Two"


def test_page_change_never_shows_the_system_background(app, tmp_path, moving):
    usual = app.palette()
    dark = QPalette(usual)
    dark.setColor(QPalette.ColorRole.Window, QColor("#202020"))
    app.setPalette(dark)
    try:
        window = NoteWindow(Options(str(tmp_path), theme="rose"), tmp_path)
        dialog = Settings(window, window.config, window.apply_options)
        dialog.show()
        for index in [*range(1, dialog.pages.count()), 0]:
            dialog.show_section(index)
            layer = dialog.pages.children()[-1]
            assert isinstance(layer, motion.Cover)  # Above the new page, not under it.
            picture = layer.picture.toImage()
            seen = {
                picture.pixelColor(x, y).lightness()
                for x in (0, 1, picture.width() - 1)
                for y in range(0, picture.height(), 5)
            }
            assert min(seen) > 200, index
            QTest.qWait(SLOW)
            assert not dialog.pages.findChildren(motion.Cover)
        dialog.close()
    finally:
        app.setPalette(usual)
