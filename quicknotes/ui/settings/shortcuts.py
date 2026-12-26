"""The opening shortcut and a list of the fixed keys."""

from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import QHBoxLayout, QKeySequenceEdit

from ...core.i18n import N_, _
from ...system.desktop import WINDOWS
from ..controls import Segments, hint, label
from .page import Page

SHORTCUTS = [
    (N_("New line"), "Shift+Enter"),
    (N_("Save"), "Ctrl+S"),
    (N_("Hide"), "Esc"),
    (N_("Choose a note"), "Ctrl+K"),
    (N_("Switch to a recent note"), "Ctrl+1 … 9"),
    (N_("Undo the last save"), "Ctrl+Shift+Z"),
    (N_("Bold, italic"), "Ctrl+B, I"),
    (N_("Checkbox"), "Ctrl+L"),
    (N_("Text size"), "Ctrl  +  −  0"),
    (N_("Open notes"), "Ctrl+O"),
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
        self.field(_("Save and hide"), self.enter)
        self.heading(_("In the note window"))
        for name, key in SHORTCUTS:
            row = QHBoxLayout()
            row.addWidget(label(_(name), wrap=True), 1)
            row.addWidget(label(key, "keycap"))
            self.form.addRow(row)

    def changes(self):
        found: dict[str, object] = {"enter": self.enter.value() == "enter"}
        if WINDOWS:
            found["hotkey"] = self.key.keySequence().toString()
        return found
