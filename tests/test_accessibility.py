"""Keyboard reach, spoken names and visible focus in every window."""

import pytest
from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QAccessible
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QAbstractButton, QApplication, QWidget

from quicknotes.core import i18n
from quicknotes.core.options import Options
from quicknotes.ui.picker import NotePicker
from quicknotes.ui.settings import Settings
from quicknotes.ui.settings.page import Page
from quicknotes.ui.window import NoteWindow

AREA = QRect(0, 0, 1280, 800)


@pytest.fixture
def window(app, tmp_path):
    (tmp_path / "Fikirler.md").touch()
    window = NoteWindow(Options(str(tmp_path), animate=False), tmp_path)
    window.reveal()
    app.processEvents()
    yield window
    window.draft_timer.stop()
    window.hide()
    window.deleteLater()
    app.processEvents()


def press(key: Qt.Key) -> None:
    current = QApplication.focusWidget()
    assert current
    QTest.keyClick(current, key)


def reachable(root: QWidget) -> list[QWidget]:
    """Follow the Tab key until it returns to a control that was already visited."""
    visited: list[QWidget] = []
    for _step in range(80):
        current = QApplication.focusWidget()
        if current is None or current in visited:
            break
        visited.append(current)
        QTest.keyClick(current, Qt.Key.Key_Tab)
    assert all(widget.window() is root for widget in visited)
    return visited


def spoken_name(widget: QWidget) -> str:
    interface = QAccessible.queryAccessibleInterface(widget)
    return interface.text(QAccessible.Text.Name)


def expect_every_button(root: QWidget, visited: list[QWidget]) -> None:
    for control in root.findChildren(QAbstractButton):
        if not control.isVisible() or control.focusPolicy() == Qt.FocusPolicy.NoFocus:
            continue
        group = control.group()
        # Arrow keys move inside a group, so Tab only has to reach one of its buttons.
        peers = group.buttons() if group else [control]
        assert any(peer in visited for peer in peers), control.text() or control.accessibleName()


@pytest.mark.parametrize("language", ["tr", "en"])
def test_tab_reaches_every_control_and_each_has_a_name(app, window, language):
    i18n.set_language(language)
    window.retranslate()
    window.reveal()
    app.processEvents()
    visited = reachable(window)
    expect_every_button(window, visited)
    names = [spoken_name(widget) for widget in visited]

    picker = NotePicker(window, window.config, window.target)
    picker.show()
    picker.activateWindow()
    picker.search.setFocus()
    app.processEvents()
    visited = reachable(picker)
    expect_every_button(picker, visited)
    names += [spoken_name(widget) for widget in visited]
    picker.reject()

    dialog = Settings(window, window.config, window.apply_options)
    dialog.show()
    dialog.activateWindow()
    dialog.entries.stamp.set_value("datetime")
    for section in range(dialog.pages.count()):
        dialog.show_section(section)
        dialog.nav.button(section).setFocus()
        app.processEvents()
        visited = reachable(dialog)
        expect_every_button(dialog, visited)
        names += [f"{section} {spoken_name(widget)}" for widget in visited]
        unnamed = [w for w in visited if not spoken_name(w)]
        assert not unnamed, (section, unnamed)
    dialog.reject()
    assert all(names), names


def test_focus_is_visible_on_every_control(app, window):
    dialog = Settings(window, window.config, window.apply_options)
    dialog.show()
    dialog.activateWindow()
    dialog.entries.stamp.set_value("datetime")
    for section in range(dialog.pages.count()):
        dialog.show_section(section)
        dialog.nav.button(section).setFocus()
        app.processEvents()
        for control in reachable(dialog):
            control.clearFocus()
            app.processEvents()
            before = control.grab().toImage()
            control.setFocus(Qt.FocusReason.TabFocusReason)
            app.processEvents()
            name = f"{section} {type(control).__name__} {spoken_name(control)}"
            assert control.grab().toImage() != before, name
    dialog.reject()


def test_sections_work_with_arrow_keys(app, window):
    dialog = Settings(window, window.config, window.apply_options)
    dialog.show()
    dialog.activateWindow()
    dialog.nav.button(0).setFocus()
    app.processEvents()
    for expected in (1, 2, 3):
        press(Qt.Key.Key_Down)
        assert dialog.pages.currentIndex() == expected
    dialog.entries.entry.group.button(0).setFocus()
    dialog.show_section(1)
    app.processEvents()
    dialog.entries.entry.group.button(0).setFocus()
    press(Qt.Key.Key_Right)
    assert dialog.entries.entry.value() == "bullet" and "- Buy milk" in dialog.entries.sample.text()
    dialog.reject()


def test_long_pages_scroll_from_the_keyboard(app, window):
    dialog = Settings(window, window.config, window.apply_options)
    dialog.show()
    dialog.fit(QRect(0, 0, 640, 360))
    dialog.activateWindow()
    dialog.show_section(4)
    dialog.shortcuts.enter.group.button(0).setFocus()
    app.processEvents()
    press(Qt.Key.Key_PageDown)
    page = dialog.pages.currentWidget()
    assert isinstance(page, Page) and page.area.verticalScrollBar().value() > 0
    dialog.reject()


def test_a_mouse_click_leaves_no_focus_ring(app, window):
    dialog = Settings(window, window.config, window.apply_options)
    dialog.show()
    dialog.activateWindow()
    button = dialog.nav.button(3)
    QTest.mouseClick(button, Qt.MouseButton.LeftButton)
    app.processEvents()
    assert button.hasFocus() and not button.property("keyboard")
    press(Qt.Key.Key_Down)
    assert dialog.nav.button(4).hasFocus() or button.property("keyboard")
    dialog.reject()


def test_number_buttons_show_that_they_are_pressed(app, window):
    dialog = Settings(window, window.config, window.apply_options)
    dialog.show()
    dialog.show_section(3)
    app.processEvents()
    box = dialog.placement.width_box
    idle = box.more.grab().toImage()
    QTest.mousePress(box.more, Qt.MouseButton.LeftButton)
    app.processEvents()
    assert box.more.grab().toImage() != idle
    QTest.mouseRelease(box.more, Qt.MouseButton.LeftButton)
    assert box.value() == 600
    box.setValue(box.maximum())
    assert not box.more.isEnabled() and box.less.isEnabled()
    dialog.reject()


def test_sketch_follows_the_chosen_place(app, window):
    dialog = Settings(window, window.config, window.apply_options)
    page = dialog.placement
    seen = []
    for index in range(page.position.count()):
        page.position.setCurrentIndex(index)
        area = page.sketch.area()
        frame = page.sketch.wanted
        assert 0 <= frame.left() and frame.right() <= area.width() + 1
        seen.append((frame.x(), frame.y()))
    assert len(set(seen[:4])) == 4
    dialog.reject()
