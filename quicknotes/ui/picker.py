"""Search, switch to or name the note that receives the next entry."""

from pathlib import Path

from PySide6.QtCore import QEvent, Qt, Slot
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ..core.i18n import _, count_notes
from ..core.names import note_name, note_names
from ..core.options import Options
from .controls import Switch, button, hint, label
from .jobs import FetchNotes
from .notelist import CREATE, NAME, SLOT, NoteRow
from .panel import Panel
from .style import icon


def search_key(text: str) -> str:
    """Match the Turkish I in either case, regardless of the interface language."""
    return text.replace("İ", "i").replace("I", "ı").casefold().replace("ı", "i")


class NotePicker(Panel):
    def __init__(self, parent, config: Options, selected: str, recent: list[str] | None = None):
        super().__init__(parent, _("Choose a note"), "note", 480, 500)
        self.config = config
        self.target = selected
        self.recent = recent or []
        self.search = QLineEdit()
        self.search.setObjectName("search")
        self.search.setPlaceholderText(_("Search, or type a new name"))
        self.search.setAccessibleName(_("Search notes"))
        self.search.addAction(
            icon("search", self.last_colors.muted), QLineEdit.ActionPosition.LeadingPosition
        )
        self.search.setClearButtonEnabled(True)
        self.root.addWidget(self.search)
        self.content = QStackedWidget()
        self.content.setMinimumHeight(56)
        self.root.addWidget(self.content, 1)
        self.notes = QListWidget()
        self.notes.setObjectName("notes")
        self.notes.setAccessibleName(_("Notes"))
        self.notes.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.notes.setTextElideMode(Qt.TextElideMode.ElideMiddle)
        self.notes.setMouseTracking(True)
        self.notes.setUniformItemSizes(True)
        self.notes.setVerticalScrollMode(QListWidget.ScrollMode.ScrollPerPixel)
        self.notes.setItemDelegate(NoteRow(self))
        self.content.addWidget(self.notes)
        self.blank = QWidget()
        blank = QVBoxLayout(self.blank)
        blank.setContentsMargins(18, 8, 18, 8)
        blank.setSpacing(6)
        blank.addStretch()
        self.empty_icon = label("")
        self.empty_icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        blank.addWidget(self.empty_icon)
        self.empty = label("", "field", True)
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        blank.addWidget(self.empty)
        self.empty_help = hint("")
        self.empty_help.setAlignment(Qt.AlignmentFlag.AlignCenter)
        blank.addWidget(self.empty_help)
        self.retry = button(_("Try again"), self.fetch_notes)
        blank.addWidget(self.retry, 0, Qt.AlignmentFlag.AlignCenter)
        blank.addStretch()
        self.content.addWidget(self.blank)
        self.default = Switch(_("Make this the default note"))
        self.root.addWidget(self.default)
        row = QHBoxLayout()
        self.count = label("", "secondary")
        row.addWidget(self.count)
        row.addStretch()
        row.addWidget(button(_("Cancel"), self.reject))
        self.choose = button(_("Choose"), self.accept_selection, "primary")
        self.choose.setDefault(True)
        row.addWidget(self.choose)
        self.root.addLayout(row)
        self.notes.itemActivated.connect(self.accept_selection)
        self.search.textChanged.connect(self.filter_notes)
        self.search.installEventFilter(self)
        self.search.setFocus()
        if config.remote:
            self.fetch_notes()
        else:
            self.populate(note_names(Path(config.folder)), "")

    def show_message(self, title, detail, glyph, retry=False):
        self.content.setCurrentWidget(self.blank)
        self.empty_icon.setPixmap(icon(glyph, self.last_colors.muted, 28).pixmap(28, 28))
        self.empty.setText(title)
        self.empty_help.setText(detail)
        self.retry.setVisible(retry)
        self.default.setEnabled(False)
        self.choose.setEnabled(False)

    def fetch_notes(self):
        self.count.clear()
        self.search.setEnabled(False)
        self.show_message(_("Loading notes…"), "Nextcloud", "cloud")
        self.fetch = FetchNotes(self.config)
        self.fetch.finished.connect(self.populate)
        self.fetch.start()

    @Slot(list, str)
    def populate(self, names, error):
        if error:
            self.show_message(_("Notes could not be loaded"), error, "cloud", retry=True)
            return
        self.search.setEnabled(True)
        self.notes.clear()
        self.notes.setUpdatesEnabled(False)
        # The first nine rows match the Ctrl+1 to Ctrl+9 shortcuts of the note window.
        quick = list(dict.fromkeys([self.config.default_note, *self.recent]))[:9]
        for name in dict.fromkeys([*quick, self.target, *names]):
            title = name.removesuffix(".md")
            spoken = f"{title}, {_('Default')}" if name == self.config.default_note else title
            item = QListWidgetItem(title, self.notes)
            item.setData(NAME, name)
            item.setData(Qt.ItemDataRole.AccessibleTextRole, spoken)
            if name in quick:
                item.setData(SLOT, quick.index(name) + 1)
            item.setToolTip(name)
        self.fresh = QListWidgetItem(self.notes)
        self.fresh.setData(CREATE, True)
        self.notes.setUpdatesEnabled(True)
        self.filter_notes(self.search.text())
        self.search.setFocus()

    def eventFilter(self, obj, event):
        if (
            obj is self.search
            and event.type() == QEvent.Type.KeyPress
            and event.key()
            in (Qt.Key.Key_Down, Qt.Key.Key_Up, Qt.Key.Key_PageDown, Qt.Key.Key_PageUp)
        ):
            self.notes.setFocus()
            self.notes.keyPressEvent(event)
            return True
        return super().eventFilter(obj, event)

    def new_name(self, query: str, existing: set[str]) -> str:
        """A name the search text could create, or nothing when it exists or is invalid."""
        if not query.strip():
            return ""
        try:
            name = note_name(query, remote=self.config.remote)
        except ValueError:
            return ""
        return "" if name.casefold() in existing else name

    def filter_notes(self, query):
        wanted = search_key(query.strip())
        matches = []
        preferred = None
        existing = set()
        last = self.notes.count() - 1
        for i in range(last):
            item = self.notes.item(i)
            name = item.data(NAME)
            existing.add(name.casefold())
            match = wanted in search_key(name)
            item.setHidden(not match)
            if match:
                matches.append(i)
                if name == self.target and not wanted:
                    preferred = i
        fresh = self.new_name(query, existing)
        self.fresh.setHidden(not fresh)
        self.fresh.setData(NAME, fresh)
        spoken = _("New note: {name}").format(name=fresh.removesuffix(".md"))
        self.fresh.setText(spoken if fresh else "")
        rows = matches + ([last] if fresh else [])
        self.count.setText(count_notes(len(matches)))
        if not rows:
            self.notes.setCurrentRow(-1)
            self.show_message(
                _("No matching notes"), _("This text cannot be a note name either."), "search"
            )
            return
        self.notes.setCurrentRow(rows[0] if preferred is None else preferred)
        self.content.setCurrentWidget(self.notes)
        self.choose.setEnabled(True)
        self.default.setEnabled(True)
        self.notes.scrollToItem(self.notes.currentItem())

    def accept_selection(self):
        if self.choose.isEnabled() and self.notes.currentItem():
            self.accept()

    def selected(self):
        return self.notes.currentItem().data(NAME)
