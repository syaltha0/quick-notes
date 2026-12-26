"""Quiet colors for Markdown. The text itself is never changed."""

import re

from PySide6.QtGui import QColor, QFont, QSyntaxHighlighter, QTextCharFormat, QTextDocument

from .style import Colors

HEADING = re.compile(r"#{1,6} .+")
TASK = re.compile(r"\s*[-*+] \[([ xX])\] ")
BULLET = re.compile(r"\s*(?:[-*+]|\d{1,9}[.)]) ")
RULE = re.compile(r"\s*(?:-{3,}|\*{3,}|_{3,})\s*")
BOLD = re.compile(r"(\*\*|__)(?=\S)(.+?)(?<=\S)\1")
ITALIC = re.compile(r"(?<![*\w])\*(?=[^\s*])([^*]+)(?<=\S)\*(?![*\w])")
CODE = re.compile(r"`[^`]+`")
PICTURE = re.compile(r"!\[[^\]]*\]\([^)]*\)")
ADDRESS = re.compile(r"https?://[^\s)>\]]+")
# Longer lines are data, not writing, and coloring them would hold up typing.
LONGEST = 4000


class Highlighter(QSyntaxHighlighter):
    def __init__(self, document: QTextDocument, theme: Colors):
        super().__init__(document)
        self.dress(theme, 14)

    def dress(self, theme: Colors, size: int) -> None:
        def style(color="", *, weight=0, italic=False, points=0.0, struck=False):
            shape = QTextCharFormat()
            if color:
                shape.setForeground(QColor(color))
            if weight:
                shape.setFontWeight(weight)
            if points:
                shape.setFontPointSize(points)
            shape.setFontItalic(italic)
            shape.setFontStrikeOut(struck)
            return shape

        self.heading = style(weight=QFont.Weight.Bold)
        self.mark = style(theme.accent, weight=QFont.Weight.DemiBold)
        self.done = style(theme.muted, struck=True)
        self.quiet = style(theme.muted)
        self.small = style(theme.muted, points=max(8.0, size * 0.72))
        self.bold = style(weight=QFont.Weight.Bold)
        self.italic = style(italic=True)
        self.address = style(theme.accent)
        self.rehighlight()

    def highlightBlock(self, text: str) -> None:
        if len(text) > LONGEST:
            return
        # Offsets count UTF-16 units here, so signs beyond them need a stand-in of two.
        text = "".join(char if ord(char) < 0x10000 else "��" for char in text)
        if HEADING.fullmatch(text):
            self.setFormat(0, len(text), self.heading)
        elif RULE.fullmatch(text):
            self.setFormat(0, len(text), self.quiet)
            return
        task = TASK.match(text)
        start = 0
        if task:
            start = task.end()
            self.setFormat(0, start, self.mark)
            if task.group(1) != " ":
                self.setFormat(start, len(text) - start, self.done)
                return
        elif bullet := BULLET.match(text):
            self.setFormat(0, bullet.end(), self.mark)
        for pattern, shape in (
            (BOLD, self.bold),
            (ITALIC, self.italic),
            (CODE, self.quiet),
            (ADDRESS, self.address),
            (PICTURE, self.small),
        ):
            for match in pattern.finditer(text, start):
                self.setFormat(match.start(), match.end() - match.start(), shape)
