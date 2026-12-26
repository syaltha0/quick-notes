"""Plain-text editor with light Markdown help. Every edit stays a single undo step."""

import re
from collections.abc import Callable

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QKeyEvent, QTextCursor
from PySide6.QtWidgets import QMenu, QPlainTextEdit

from .thumbnails import has_pictures

LIST_LINE = re.compile(r"(\s*)(?:([-*+])( \[[ xX]\])?|(\d{1,8})([.)])) (.*)")


class Editor(QPlainTextEdit):
    submit = Signal()
    zoom = Signal(int)
    # Clipboard or drag data that holds pictures instead of text.
    pictures = Signal(object)
    enter_saves = True

    def __init__(self):
        super().__init__()
        # Asked first about keys held with Alt, which may stand for a note.
        self.claims_key: Callable[[QKeyEvent], bool] = lambda event: False
        self.dress: Callable[[QMenu], None] = lambda menu: None

    def contextMenuEvent(self, event):
        menu = self.createStandardContextMenu()
        self.dress(menu)
        menu.exec(event.globalPos())
        menu.deleteLater()

    def keyPressEvent(self, event):
        if self.claims_key(event):
            event.accept()
            return
        mods = event.modifiers() & ~Qt.KeyboardModifier.KeypadModifier
        control = mods == Qt.KeyboardModifier.ControlModifier
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            if control or (self.enter_saves and mods == Qt.KeyboardModifier.NoModifier):
                if not event.isAutoRepeat():
                    self.submit.emit()
            elif not self.isReadOnly():
                self.new_line()
            event.accept()
            return
        if control and not self.isReadOnly():
            action = {
                Qt.Key.Key_B: lambda: self.wrap("**"),
                Qt.Key.Key_I: lambda: self.wrap("*"),
                Qt.Key.Key_L: self.toggle_task,
            }.get(event.key())
            if action:
                action()
                event.accept()
                return
        super().keyPressEvent(event)

    def wheelEvent(self, event):
        if event.modifiers() == Qt.KeyboardModifier.ControlModifier:
            if event.angleDelta().y():
                self.zoom.emit(1 if event.angleDelta().y() > 0 else -1)
            event.accept()
            return
        super().wheelEvent(event)

    def new_line(self):
        """Continue a list on the next line, or end it when its last item is empty."""
        cursor = self.textCursor()
        match = LIST_LINE.fullmatch(cursor.block().text())
        cursor.beginEditBlock()
        if match and not cursor.hasSelection():
            indent, bullet, task, number, dot, rest = match.groups()
            if not rest.strip():
                cursor.movePosition(QTextCursor.MoveOperation.StartOfBlock)
                cursor.movePosition(
                    QTextCursor.MoveOperation.EndOfBlock, QTextCursor.MoveMode.KeepAnchor
                )
                cursor.removeSelectedText()
            elif cursor.positionInBlock() >= match.start(6):
                mark = f"{int(number) + 1}{dot}" if number else bullet + (" [ ]" if task else "")
                cursor.insertText(f"\n{indent}{mark} ")
            else:
                cursor.insertText("\n")
        else:
            cursor.insertText("\n")
        cursor.endEditBlock()
        self.setTextCursor(cursor)
        self.ensureCursorVisible()

    def wrap(self, mark):
        cursor = self.textCursor()
        text = cursor.selectedText()
        size = len(mark)
        if text.startswith(mark) and text.endswith(mark) and len(text) > 2 * size:
            changed = text[size:-size]
        else:
            changed = mark + text + mark
        start = cursor.selectionStart()
        cursor.insertText(changed)
        if text:
            cursor.setPosition(start)
            cursor.setPosition(start + len(changed), QTextCursor.MoveMode.KeepAnchor)
        else:
            cursor.setPosition(start + size)
        self.setTextCursor(cursor)

    def toggle_task(self):
        """Turn the line into a checkbox, then tick and untick it."""
        cursor = self.textCursor()
        line = cursor.block().text()
        task = re.match(r"(\s*[-*+] )\[([ xX])\] ", line)
        bullet = re.match(r"\s*[-*+] ", line)
        cursor.beginEditBlock()
        cursor.movePosition(QTextCursor.MoveOperation.StartOfBlock)
        if task:
            cursor.movePosition(
                QTextCursor.MoveOperation.Right, QTextCursor.MoveMode.MoveAnchor, task.start(2)
            )
            cursor.deleteChar()
            cursor.insertText("x" if task.group(2) == " " else " ")
        elif bullet:
            cursor.movePosition(
                QTextCursor.MoveOperation.Right, QTextCursor.MoveMode.MoveAnchor, bullet.end()
            )
            cursor.insertText("[ ] ")
        else:
            cursor.insertText("- [ ] ")
        cursor.endEditBlock()

    def canInsertFromMimeData(self, source):
        return has_pictures(source) or super().canInsertFromMimeData(source)

    def add_line(self, text: str):
        """Insert something on a line of its own."""
        cursor = self.textCursor()
        cursor.insertText(("\n" if cursor.positionInBlock() else "") + text + "\n")
        self.setTextCursor(cursor)
        self.ensureCursorVisible()

    def insertFromMimeData(self, source):
        if has_pictures(source):
            self.pictures.emit(source)
            return
        # Clipboard text from web pages often carries characters that look like spaces.
        if source.hasText():
            text = source.text().replace(" ", " ").replace("​", "")
            self.textCursor().insertText(text)
            self.ensureCursorVisible()
