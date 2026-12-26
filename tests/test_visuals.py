"""Regression tests for the rendered controls. No real notes or accounts are used."""

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QColor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from quicknote.settings import NotePicker
from quicknote.storage import Options
from quicknote.window import NoteWindow


@pytest.fixture(scope="module")
def app():
    app = QApplication.instance() or QApplication([])
    app.setStyle("Fusion")
    return app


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
