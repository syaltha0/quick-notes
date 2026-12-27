"""Name a new note, or give one note a format that differs from the general one."""

from collections.abc import Iterable
from dataclasses import replace

from PySide6.QtCore import QSize
from PySide6.QtWidgets import QHBoxLayout, QLineEdit

from ..core.i18n import _
from ..core.names import note_name
from ..core.options import Options
from .controls import Switch, announce, button, hint, label
from .panel import Panel
from .settings.pages import FormatPage


class NoteDialog(Panel):
    """With the names that are taken it asks for a new note, otherwise it edits this one."""

    def __init__(self, parent, config: Options, name: str, taken: Iterable[str] | None = None):
        self.new = taken is not None
        short = name.removesuffix(".md").rpartition("/")[2]
        title = _("New note") if self.new else short
        super().__init__(parent, title, "plus" if self.new else "pen", 640, 300)
        self.taken = {other.casefold() for other in taken or ()}
        own = {} if self.new else config.note_formats.get(name, {})
        # The page below shows what this note uses now.
        self.config = replace(config, **own)
        self.root.setSpacing(10)
        self.edit = QLineEdit(name)
        self.edit.setAccessibleName(_("Name"))
        if self.new:
            caption = label(_("Name"), "field")
            caption.setBuddy(self.edit)
            self.root.addWidget(caption)
            self.root.addWidget(self.edit)
        self.help = hint(
            _(
                "For a folder, type Work/Meetings. "
                "Add {date} to the name to start a new note every day."
            )
            if self.new
            else _("When this is off, the note follows Settings → Entries.")
        )
        self.own = Switch(_("Use a different format for this note"), bool(own))
        for part in (self.help, self.own) if self.new else (self.own, self.help):
            self.root.addWidget(part)
        self.page = FormatPage(self)  # ty: ignore[invalid-argument-type]
        self.root.addWidget(self.page, 1)
        self.root.addStretch()
        row = QHBoxLayout()
        row.addStretch()
        row.addWidget(button(_("Cancel"), self.reject))
        self.done_button = button(_("Create") if self.new else _("Save"), self.accept, "primary")
        self.done_button.setDefault(True)
        row.addWidget(self.done_button)
        self.root.addLayout(row)
        self.own.toggled.connect(self.show_page)
        self.show_page(bool(own))
        (self.edit if self.new else self.own).setFocus()

    def show_page(self, visible: bool):
        self.page.setVisible(visible)
        self.wanted = QSize(640, 820 if visible else 300 if self.new else 230)
        self.fit(self.screen().availableGeometry())

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "page"):
            self.page.set_narrow(self.width() - self.surface.extra().width() < 520)

    def name(self) -> str:
        return note_name(self.edit.text(), remote=self.config.remote)

    def format(self) -> dict:
        """The note's own format, or nothing when it follows the general one."""
        return self.page.changes() if self.own.isChecked() else {}

    def accept(self):
        if self.new:
            try:
                if self.name().casefold() in self.taken:
                    raise ValueError(_("A note with this name already exists."))
            except ValueError as error:
                self.help.setStyleSheet(f"color: {self.last_colors.warning};")
                self.help.setText(str(error))
                announce(self.help, str(error))
                self.edit.setFocus()
                return
        super().accept()
