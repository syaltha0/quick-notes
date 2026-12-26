"""The list of keys that stand for single notes."""

from typing import TYPE_CHECKING

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QComboBox, QHBoxLayout, QLineEdit, QVBoxLayout, QWidget

from ...core.i18n import _, current
from ...core.keys import key_char, shown
from ...core.names import note_name
from ...system.desktop import WINDOWS, global_key, modifiers
from ..choices import ChoiceList
from ..controls import hint, tool
from ..style import active_colors, icon

if TYPE_CHECKING:
    from .notes import NotesPage


class KeyRow(QWidget):
    """One key and the note it stands for."""

    def __init__(self, keys: "NoteKeys", char: str, name: str):
        super().__init__()
        self.keys = keys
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
        self.name.addItems(keys.names())
        self.name.setEditText(name)
        ChoiceList(self.name, keys.page.dialog)
        self.remove = tool(_("Remove"), lambda: keys.drop(self))
        row.addWidget(self.char)
        row.addWidget(self.name, 1)
        row.addWidget(self.remove)

    def tidy(self, text: str):
        """Show a letter the way the keyboard does, and nothing for any other sign."""
        char = key_char(text)
        self.char.setText(shown(char, current()) if char else "")
        self.keys.explain()

    def value(self) -> str:
        text = self.char.text()
        # A capital I is the dotless letter on a Turkish keyboard.
        return "ı" if text == "I" and current() == "tr" else key_char(text)


class NoteKeys(QWidget):
    dropped = Signal()

    def __init__(self, page: "NotesPage", keys: dict[str, str], opening: str):
        super().__init__()
        self.page = page
        self.opening = opening
        self.rows: list[KeyRow] = []
        self.column = QVBoxLayout(self)
        self.column.setContentsMargins(0, 0, 0, 0)
        self.column.setSpacing(8)
        self.reach = hint("")
        for char, name in keys.items():
            self.add(char, name)
        self.explain()

    def refill(self):
        """The notes were loaded, or another folder was chosen."""
        for row in self.rows:
            text = row.name.currentText()
            row.name.clear()
            row.name.addItems(self.names())
            row.name.setCurrentIndex(row.name.findText(text))
            row.name.setEditText(text)

    def names(self) -> list[str]:
        """The names already loaded for the default note."""
        source = self.page.default_note
        return [source.itemText(i) for i in range(source.count())]

    def add(self, char: str = "", name: str = "") -> KeyRow:
        row = KeyRow(self, char, name)
        self.rows.append(row)
        self.column.addWidget(row)
        for control in (row.char, row.name):
            self.page.follow(control)
        if hasattr(self.page.dialog, "last_colors") and self.window() is self.page.dialog:
            self.refresh()
        return row

    def drop(self, row: KeyRow):
        self.rows.remove(row)
        self.column.removeWidget(row)
        row.hide()
        row.deleteLater()
        self.explain()
        self.dropped.emit()

    def refresh(self):
        for row in self.rows:
            row.remove.setIcon(icon("close", active_colors(self).muted))

    def follow(self, opening: str):
        """The opening shortcut changed, and with it what works from anywhere."""
        self.opening = opening
        self.explain()

    def explain(self):
        """Say how the keys are used, and name the ones that only work inside the window."""
        keys = modifiers(self.opening)
        if not keys:
            self.reach.setText(_("This needs an opening shortcut with Ctrl, Alt or Win."))
            return
        chars = [row.value() for row in self.rows if row.value()]
        example = shown(chars[0], current()) if chars else "B"
        text = _("Press {keys} for example.").format(keys=f"{keys}+{example}")
        inside = [c for c in chars if WINDOWS and not global_key(self.opening, c)]
        if inside:
            text = _("These keys type a sign with AltGr, so they only work in the window: {keys}")
            text = text.format(keys=", ".join(shown(c, current()) for c in inside))
        self.reach.setText(text)

    def value(self, *, remote: bool) -> dict[str, str]:
        """The finished rows. Raises ValueError when two notes share a key."""
        found: dict[str, str] = {}
        for row in self.rows:
            char, name = row.value(), row.name.currentText().strip()
            if not char or not name:
                continue  # The user is still filling this row in.
            if char in found:
                text = _("The key {key} is used for two notes.")
                raise ValueError(text.format(key=row.char.text()))
            found[char] = note_name(name, remote=remote)
        return found
