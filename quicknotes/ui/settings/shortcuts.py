"""The opening shortcut, the keys of single notes and a list of the fixed keys."""

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QKeySequenceEdit,
    QLineEdit,
    QVBoxLayout,
    QWidget,
)

from ...core.i18n import N_, _, current
from ...core.keys import key_char, shown
from ...core.names import note_name
from ...system.desktop import WINDOWS, global_key, modifiers
from ..choices import ChoiceList
from ..controls import Segments, Switch, button, hint, label, tool
from ..style import icon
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


class KeyRow(QWidget):
    """One key and the note it stands for."""

    def __init__(self, page: "ShortcutsPage", char: str, name: str):
        super().__init__()
        self.page = page
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(8)
        self.char = QLineEdit(shown(char, current()))
        self.char.setObjectName("key")
        self.char.setMaxLength(1)
        self.char.setFixedWidth(46)
        self.char.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.char.setAccessibleName(_("Key"))
        self.char.textEdited.connect(self.tidy)
        self.name = QComboBox()
        self.name.setEditable(True)
        self.name.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.name.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
        )
        self.name.setMinimumWidth(60)
        self.name.setAccessibleName(_("Note"))
        self.name.addItems(page.note_names())
        self.name.setEditText(name)
        ChoiceList(self.name, page.dialog)
        self.remove = tool(_("Remove"), lambda: page.drop(self))
        row.addWidget(self.char)
        row.addWidget(self.name, 1)
        row.addWidget(self.remove)

    def tidy(self, text: str):
        """Show a letter the way the keyboard does, and nothing for any other sign."""
        char = key_char(text)
        self.char.setText(shown(char, current()) if char else "")
        self.page.explain()

    def value(self) -> str:
        text = self.char.text()
        # A capital I is the dotless letter on a Turkish keyboard.
        return "ı" if text == "I" and current() == "tr" else key_char(text)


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
        self.build_note_keys()
        self.heading(_("In the note window"))
        for name, key in SHORTCUTS:
            row = QHBoxLayout()
            row.addWidget(label(_(name), wrap=True), 1)
            row.addWidget(label(key, "keycap"))
            self.form.addRow(row)

    def build_note_keys(self):
        self.heading(_("Keys for notes"))
        self.form.addRow(
            hint(_("Give a note its own key. With the window open, Alt and that key select it."))
        )
        self.rows: list[KeyRow] = []
        holder = QWidget()
        self.holder = QVBoxLayout(holder)
        self.holder.setContentsMargins(0, 0, 0, 0)
        self.holder.setSpacing(8)
        self.form.addRow(holder)
        self.left(button(_("Add a key"), lambda: self.add("", "").char.setFocus()))
        for char, name in self.config.note_keys.items():
            self.add(char, name)
        self.everywhere = Switch(
            _("Open the window on that note from anywhere"), self.config.note_keys_everywhere
        )
        self.reach = hint("")
        if WINDOWS:
            self.form.addRow(self.everywhere)
            self.form.addRow(self.reach)
            self.key.keySequenceChanged.connect(self.explain)
        self.explain()

    def explain(self):
        """Say how the keys are used, and name the ones that only work inside the window."""
        opening = self.key.keySequence().toString()
        keys = modifiers(opening)
        if not keys:
            self.reach.setText(_("This needs an opening shortcut with Ctrl, Alt or Win."))
            return
        chars = [row.value() for row in self.rows if row.value()]
        example = shown(chars[0], current()) if chars else "B"
        text = _("Press {keys} for example.").format(keys=f"{keys}+{example}")
        inside = [shown(c, current()) for c in chars if WINDOWS and not global_key(opening, c)]
        if inside:
            text = _("These keys type a sign with AltGr, so they only work in the window: {keys}")
            text = text.format(keys=", ".join(inside))
        self.reach.setText(text)

    def note_names(self) -> list[str]:
        """The names already loaded for the default note."""
        source = self.dialog.notes.default_note
        return [source.itemText(i) for i in range(source.count())]

    def add(self, char: str, name: str) -> KeyRow:
        row = KeyRow(self, char, name)
        self.rows.append(row)
        self.holder.addWidget(row)
        if hasattr(self.dialog, "last_colors"):
            self.paint(row)
        return row

    def drop(self, row: KeyRow):
        self.rows.remove(row)
        self.holder.removeWidget(row)
        row.hide()
        row.deleteLater()
        self.explain()

    def paint(self, row: KeyRow):
        row.remove.setIcon(icon("close", self.dialog.last_colors.muted))

    def refresh(self):
        for row in self.rows:
            self.paint(row)

    def changes(self):
        found: dict[str, object] = {
            "enter": self.enter.value() == "enter",
            "note_keys": self.note_keys(),
            "note_keys_everywhere": self.everywhere.isChecked(),
        }
        if WINDOWS:
            found["hotkey"] = self.key.keySequence().toString()
        return found

    def note_keys(self) -> dict[str, str]:
        keys: dict[str, str] = {}
        for row in self.rows:
            char, name = row.value(), row.name.currentText().strip()
            if not char and not name:
                continue
            if not char or not name:
                raise ValueError(_("Every note key needs a letter or digit and a note."))
            if char in keys:
                raise ValueError(
                    _("The key {key} is used for two notes.").format(key=row.char.text())
                )
            keys[char] = note_name(name, remote=self.dialog.notes.remote())
        return keys
