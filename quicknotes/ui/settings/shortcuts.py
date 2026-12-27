"""The opening shortcut and a list of the fixed keys."""

import shlex

from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QKeySequenceEdit, QLineEdit, QWidget

from ...core.i18n import N_, _
from ...core.packaged import short_command
from ...system.desktop import WINDOWS
from ..controls import Segments, hint, label
from .page import Page

SHORTCUTS = [
    (N_("New line"), "Shift+Enter"),
    (N_("Save"), "Ctrl+S"),
    (N_("Hide"), "Esc"),
    (N_("Choose a note"), "Ctrl+K"),
    (N_("New note"), "Ctrl+N"),
    (N_("Look at the note"), "Ctrl+P"),
    (N_("Switch to a recent note"), "Ctrl+1 … 9"),
    (N_("Undo the last save"), "Ctrl+Shift+Z"),
    (N_("Bold, italic"), "Ctrl+B, I"),
    (N_("Checkbox"), "Ctrl+L"),
    (N_("Text size"), "Ctrl  +  −  0"),
    (N_("Open notes"), "Ctrl+O"),
    (N_("Paste text or a picture"), "Ctrl+V"),
    (N_("Settings"), "Ctrl+,"),
    (N_("Quit"), "Ctrl+Q"),
]


class ShortcutsPage(Page):
    title = N_("Shortcuts")
    glyph = "keyboard"

    def build(self):
        config = self.config
        self.heading(_("Opening and saving"))
        self.key = QKeySequenceEdit(QKeySequence(config.hotkey))
        self.key.setMaximumSequenceLength(1)
        self.enter = Segments(
            {"enter": "Enter", "ctrl": "Ctrl+Enter"},
            "enter" if config.enter else "ctrl",
            _("Save and hide"),
        )
        if WINDOWS:
            self.field(_("Open Quick Notes"), self.key)
            self.form.addRow(hint(_("Click the box, then press the keys you want.")))
        else:
            self.form.addRow(
                hint(_("Assign a key to Quick Notes in your desktop's shortcut settings."))
            )
            command = QLineEdit(shlex.join(short_command()))
            command.setReadOnly(True)
            command.setCursorPosition(0)
            self.field(_("Command"), command)
        self.field(_("Save and hide"), self.enter)
        self.heading(_("In the note window"))
        self.cells = []
        for name, key in SHORTCUTS:
            cell = QWidget()
            row = QHBoxLayout(cell)
            row.setContentsMargins(0, 0, 0, 0)
            row.addWidget(label(_(name), wrap=True), 1)
            row.addWidget(label(key, "keycap"))
            self.cells.append(cell)
        self.grid = QGridLayout()
        self.grid.setHorizontalSpacing(32)
        self.grid.setVerticalSpacing(12)
        self.form.addRow(self.grid)
        self.columns = 0
        self.arrange(1)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.arrange(2 if self.width() >= 560 else 1)

    def arrange(self, columns: int):
        """Two columns read downwards, like a printed list."""
        if columns != self.columns:
            self.columns = columns
            rows = -(-len(self.cells) // columns)
            for i, cell in enumerate(self.cells):
                self.grid.removeWidget(cell)
                self.grid.addWidget(cell, i % rows, i // rows)

    def show_key(self, shortcut: str):
        self.key.setKeySequence(QKeySequence(shortcut))

    def changes(self):
        found: dict[str, object] = {"enter": self.enter.value() == "enter"}
        if WINDOWS:
            found["hotkey"] = self.key.keySequence().toString()
        return found
