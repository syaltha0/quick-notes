"""Every window must fit and stay legible on every supported display, language and text size.

The areas are logical pixels, so 200 % scaling on a 1366x768 laptop is the 683x384 case.
"""

from dataclasses import replace

import pytest
from layout import problems
from PySide6.QtCore import QRect, Qt, QThreadPool
from PySide6.QtGui import QFont, QImage

from quicknotes.core import i18n
from quicknotes.core.options import Options
from quicknotes.ui.note_dialog import NoteDialog
from quicknotes.ui.peek import Peek
from quicknotes.ui.picker import NotePicker
from quicknotes.ui.settings import Settings
from quicknotes.ui.thumbnails import png
from quicknotes.ui.window import NoteWindow

SCREENS = [
    (320, 480),
    (360, 640),
    (480, 320),
    (640, 360),
    (683, 384),
    (720, 1280),
    (800, 480),
    (1024, 600),
    (1080, 1920),
    (1280, 720),
    (1366, 728),
    (1920, 1040),
    (2560, 1400),
    (3440, 1400),
    (3840, 2120),
]
LONG = "Kişisel/Ev ve bahçe/" + "Haftalık iş listesi " * 6 + ".md"


def show(window, app, area):
    window.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
    window.show()
    window.fit(area)
    for _round in range(3):
        app.processEvents()
    assert area.contains(window.geometry())


@pytest.fixture
def notes(tmp_path):
    for name in ("Fikirler", "Kitaplar", "Çok uzun bir not adı " * 6):
        (tmp_path / f"{name.strip()}.md").touch()
    return tmp_path


@pytest.fixture(params=[100, 125], ids=["usual-font", "wide-font"])
def letters(app, request):
    """Fonts on other systems are wider than Segoe UI, so leave room for them."""
    usual = QFont(app.font())
    font = QFont(usual)
    font.setStretch(request.param)
    app.setFont(font)
    yield
    app.setFont(usual)


@pytest.mark.usefixtures("letters")
@pytest.mark.parametrize("language", ["tr", "en"])
@pytest.mark.parametrize("screen", SCREENS, ids=lambda s: f"{s[0]}x{s[1]}")
def test_everything_fits(app, notes, screen, language):
    i18n.set_language(language)
    area = QRect(100, 50, *screen)
    found = []
    base = Options(str(notes), default_note=LONG, position="corner")
    for name, config in {
        "usual": base,
        "large": replace(base, size=40, lines=16, width=1200, enter=False, remote=True),
        "small": replace(base, size=10, lines=2, width=360, theme="contrast"),
    }.items():
        window = NoteWindow(config, notes)
        show(window, app, area)
        for status in ("", i18n._("Draft not saved"), i18n._("Save this text first")):
            window.tell(status)
            app.processEvents()
            found += [f"{name} note {p}" for p in problems(window)]
        assert window.editor.height() >= 24
        window.hide()
        window.deleteLater()

    window = NoteWindow(Options(str(notes), default_note=LONG), notes)
    image = QImage(80, 60, QImage.Format.Format_RGB32)
    for _picture in range(6):
        window.editor.add_line(f"![](pasted/{window.saver.pasted.add(png(image))})")
    show(window, app, area)
    found += [f"pictures {p}" for p in problems(window)]
    window.hide()
    peek = Peek(window, window.config, LONG)
    show(peek, app, area)
    QThreadPool.globalInstance().waitForDone(3000)
    app.processEvents()
    found += [f"peek {p}" for p in problems(peek)]
    assert peek.view.height() >= 90
    peek.reject()
    window.editor.clear()
    picker = NotePicker(window, window.config, window.target)
    show(picker, app, area)
    found += [f"picker {p}" for p in problems(picker)]
    assert picker.notes.height() >= 46
    picker.say(i18n._("The save could not be confirmed. Check the note before trying again."))
    app.processEvents()
    found += [f"picker message {p}" for p in problems(picker)]
    own = {"stamp": "datetime", "entry": "bullet", "gap": "rule"}
    for name, dialog in {
        "new note": NoteDialog(picker, window.config, "", taken=[]),
        "note settings": NoteDialog(picker, replace(window.config, note_formats={LONG: own}), LONG),
    }.items():
        show(dialog, app, area)
        found += [f"{name} {p}" for p in problems(dialog)]
        dialog.accept()
        dialog.own.setChecked(True)
        dialog.fit(area)
        for _round in range(3):
            app.processEvents()
        found += [f"open {name} {p}" for p in problems(dialog)]
        dialog.reject()
        dialog.deleteLater()
    picker.search.setText("zzz/")
    app.processEvents()
    found += [f"empty picker {p}" for p in problems(picker)]
    picker.reject()

    dialog = Settings(window, window.config, window.apply_options)
    dialog.entries.stamp.set_value("datetime")
    show(dialog, app, area)
    for section in range(dialog.pages.count()):
        dialog.show_section(section)
        app.processEvents()
        app.processEvents()
        found += [f"settings {section} {p}" for p in problems(dialog)]
        assert dialog.pages.height() >= 90
    dialog.show_section(0)
    dialog.notes.mode.set_value("remote")
    dialog.tell(i18n._("Enter your Nextcloud username."), error=True)
    app.processEvents()
    app.processEvents()
    found += [f"settings remote {p}" for p in problems(dialog)]
    dialog.reject()
    for used in (dialog, picker, window):
        used.deleteLater()
    app.processEvents()
    assert not found, "\n".join(dict.fromkeys(found))


@pytest.mark.parametrize("language", ["tr", "en"])
def test_pages_need_no_scrolling_on_a_usual_display(app, notes, language):
    i18n.set_language(language)
    config = Options(
        str(notes),
        entry="bullet",
        gap="rule",
        stamp="datetime",
        note_keys={"i": "Fikirler.md", "k": "Kitaplar.md"},
    )
    window = NoteWindow(config, notes)
    dialog = Settings(window, config, window.apply_options)
    show(dialog, app, QRect(0, 0, 1707, 1019))
    longer = {}
    for index, page in enumerate(dialog.sections):
        dialog.show_section(index)
        app.processEvents()
        app.processEvents()
        if page.area.verticalScrollBar().maximum():
            longer[page.title] = page.area.verticalScrollBar().maximum()
    dialog.reject()
    assert not longer
