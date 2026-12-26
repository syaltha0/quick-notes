"""Colors only. The text, the undo history and the draft must not notice them."""

import pytest
from PySide6.QtGui import QFont, QTextCharFormat, QTextDocument

from quicknotes.core.options import Options
from quicknotes.ui.markdown import Highlighter
from quicknotes.ui.style import colors
from quicknotes.ui.window import NoteWindow


def shapes(text):
    document = QTextDocument(text)
    colored = Highlighter(document, colors(Options("")))
    found = []
    block = document.begin()
    while block.isValid():
        raw = block.text().encode("utf-16-le")
        for part in block.layout().formats():
            piece = raw[part.start * 2 : (part.start + part.length) * 2].decode("utf-16-le")
            found.append((piece, QTextCharFormat(part.format)))
        block = block.next()
    assert document.toPlainText() == text
    assert colored.document() is document
    return found


@pytest.mark.parametrize(
    ("text", "piece", "check"),
    [
        ("# Başlık", "# Başlık", lambda f: f.fontWeight() == QFont.Weight.Bold),
        ("bir **iki üç** dört", "**iki üç**", lambda f: f.fontWeight() == QFont.Weight.Bold),
        ("🐈 *eğik* 🐈", "*eğik*", lambda f: f.fontItalic()),
        ("- [x] bitti", "bitti", lambda f: f.fontStrikeOut()),
        ("- [ ] iş", "- [ ] ", lambda f: f.fontWeight() == QFont.Weight.DemiBold),
        ("bak ![](pasted/a.png)", "![](pasted/a.png)", lambda f: f.fontPointSize() < 14),
        ("(https://a.test/b)", "https://a.test/b", lambda f: f.foreground().color().isValid()),
    ],
)
def test_marks_are_shown(app, text, piece, check):
    assert any(part == piece and check(shape) for part, shape in shapes(text))


@pytest.mark.parametrize("text", ["2 * 3 * 4", "a_b_c", "#etiket", "-5 derece", "** boş **"])
def test_plain_text_stays_plain(app, text):
    assert not [p for p, f in shapes(text) if f.fontItalic() or f.fontWeight() > 500]


def test_window_grows_with_the_text_and_shrinks_again(app, tmp_path):
    window = NoteWindow(Options(str(tmp_path), animate=False), tmp_path)
    window.reveal()
    app.processEvents()
    usual, top = window.height(), window.y()
    window.put_text("\n".join("satır" for _line in range(9)))
    app.processEvents()
    taller = window.height()
    area = window.screen().availableGeometry()
    assert taller > usual and window.y() <= top and area.contains(window.geometry())
    window.put_text("\n".join("satır" for _line in range(300)))
    app.processEvents()
    assert taller < window.height() <= area.height()
    window.editor.clear()
    app.processEvents()
    assert window.height() == usual
    window.draft_timer.stop()
    window.hide()
    window.deleteLater()


def test_coloring_is_not_an_edit(app, tmp_path):
    window = NoteWindow(Options(str(tmp_path)), tmp_path)
    window.put_text("**kalın**")
    window.draft_timer.stop()
    window.status.setText("Draft")
    window.restyle()
    app.processEvents()
    assert window.status.text() == "Draft" and not window.draft_timer.isActive()
    assert not window.editor.document().isUndoAvailable()
    window.deleteLater()
