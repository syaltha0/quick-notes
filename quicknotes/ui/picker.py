"""Search, switch to or name the note that receives the next entry."""

from dataclasses import replace
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QEvent, Qt, QTimer, Signal, Slot
from PySide6.QtGui import QIcon, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ..core.cloud import Nextcloud, Offline
from ..core.i18n import _, count_notes, current
from ..core.keys import key_char, shown
from ..core.log import log, reason
from ..core.names import expand_name, note_name, note_names
from ..core.notes import create_note
from ..core.options import Options, format_key
from ..system.desktop import pressed_key
from .controls import Switch, announce, button, hint, label
from .jobs import FetchNotes, Question
from .note_dialog import NoteDialog
from .notelist import CREATE, NAME, SLOT, NoteRow
from .panel import Panel
from .saving import explain
from .style import icon


def search_key(text: str) -> str:
    """Match the Turkish I in either case, regardless of the interface language."""
    return text.replace("İ", "i").replace("I", "ı").casefold().replace("ı", "i")


class NotePicker(Panel):
    # Every note key, after one was given or taken away.
    keys_changed = Signal(dict)
    # Every note with a format of its own, after one was changed.
    formats_changed = Signal(dict)

    def __init__(self, parent, config: Options, selected: str, recent: list[str] | None = None):
        super().__init__(parent, _("Choose a note"), "note", 480, 500)
        self.config = config
        self.target = selected
        self.recent = recent or []
        self.formats = dict(config.note_formats)
        # The notes that really exist. The list also shows some that are only planned.
        self.names: list[str] = []
        self.made = ""
        self.roomy = True
        self.creating = False
        self.wants_new = False
        self.search = QLineEdit()
        self.search.setObjectName("search")
        self.search.setPlaceholderText(_("Search, or type a new name"))
        self.search.setAccessibleName(_("Search notes"))
        self.search.addAction(
            icon("search", self.last_colors.muted), QLineEdit.ActionPosition.LeadingPosition
        )
        self.search.setClearButtonEnabled(True)
        top = QHBoxLayout()
        top.setSpacing(8)
        top.addWidget(self.search, 1)
        self.new = button(_("New note"), self.new_note)
        self.new.setIcon(icon("plus", self.last_colors.accent))
        self.new.setToolTip(_("New note") + " (Ctrl+N)")
        self.new.setEnabled(False)
        top.addWidget(self.new)
        self.root.addLayout(top)
        QShortcut(QKeySequence("Ctrl+N"), self, self.new_note)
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
        middle = QHBoxLayout()
        middle.setSpacing(8)
        self.tune = button(_("Note settings"), self.edit_format)
        self.tune.setAccessibleName(_("Note settings"))
        self.tune.setToolTip(_("Note settings") + " (Ctrl+E)")
        self.tune.setEnabled(False)
        QShortcut(QKeySequence("Ctrl+E"), self, self.edit_format)
        middle.addWidget(self.tune)
        middle.addWidget(self.default, 1)
        self.root.addLayout(middle)
        self.notes.currentItemChanged.connect(self.follow_row)
        self.keys = dict(config.note_keys)
        self.key_help = hint(_("Press Alt and a letter to give the selected note its own key."))
        self.root.addWidget(self.key_help)
        self.notes.installEventFilter(self)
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

    def fit(self, area):
        super().fit(area)
        # A short display needs the space for the list itself.
        if hasattr(self, "key_help"):
            self.roomy = area.height() > 420
            self.key_help.setVisible(self.roomy)
            self.tune.setVisible(area.height() > 420)
            narrow = area.width() < 480
            self.tune.setText("" if narrow else _("Note settings"))
            self.tune.setIcon(icon("pen", self.last_colors.accent) if narrow else QIcon())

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
        self.names = names
        self.search.setEnabled(True)
        self.new.setEnabled(True)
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
        if self.wants_new:
            self.start_with_new()

    def start_with_new(self):
        """Ask for the name of a new note as soon as the notes are known."""
        self.wants_new = not self.new.isEnabled()
        if not self.wants_new:
            QTimer.singleShot(0, self, self.new_note)

    def give_key(self, event) -> bool:
        """Alt and a letter mark the selected note. The same key again removes the mark."""
        item = self.notes.currentItem()
        if event.modifiers() != Qt.KeyboardModifier.AltModifier or not item:
            return False
        native = pressed_key(event, self.keys) if self.keys else ""
        char = native or key_char(event.text()) or key_char(chr(event.key() & 0xFFFF))
        if not char:
            return False
        name = item.data(NAME)
        if self.keys.get(char) == name:
            self.keys = {k: v for k, v in self.keys.items() if k != char}
        else:
            self.keys = {k: v for k, v in self.keys.items() if v != name} | {char: name}
        self.notes.viewport().update()
        key = f"Alt+{shown(char, current())}"
        title = name.removesuffix(".md")
        self.key_help.setText(
            _("{key} now selects {name}.").format(key=key, name=title)
            if char in self.keys
            else _("{key} is free again.").format(key=key)
        )
        announce(self.key_help, self.key_help.text())
        self.keys_changed.emit(self.keys)
        return True

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Type.KeyPress and self.give_key(event):
            return True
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
        # A message about the last attempt ends here, and so does the space it took.
        self.key_help.setVisible(self.roomy)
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
        item = self.notes.currentItem()
        if not self.choose.isEnabled() or not item:
            return
        if item.data(CREATE):
            self.add_note(item.data(NAME), {})
        else:
            self.accept()

    def selected(self):
        return self.made or self.notes.currentItem().data(NAME)

    # New notes and the format of a single note

    def follow_row(self, item, _before=None):
        self.tune.setEnabled(item is not None and not item.data(CREATE))

    def new_note(self):
        if not self.new.isEnabled():
            return
        query = self.search.text().strip()
        dialog = NoteDialog(self, self.config, query, taken=self.names)
        if dialog.exec():
            self.add_note(dialog.name(), dialog.format())
        dialog.deleteLater()

    def edit_format(self):
        if not self.tune.isEnabled():
            return
        item = self.notes.currentItem()
        config = replace(self.config, note_formats=self.formats)
        name = format_key(config, item.data(NAME), datetime.now())
        dialog = NoteDialog(self, config, name)
        if dialog.exec():
            self.keep_format(name, dialog.format())
        dialog.deleteLater()

    def keep_format(self, name: str, own: dict):
        formats = {k: v for k, v in self.formats.items() if k != name} | (
            {name: own} if own else {}
        )
        if formats != self.formats:
            self.formats = formats
            self.notes.viewport().update()
            self.formats_changed.emit(formats)

    def add_note(self, name: str, own: dict):
        """Create the note now, then choose it."""
        if self.creating:
            return
        config, target = self.config, expand_name(name, datetime.now())
        self.wanted_note = (name, target, own)
        if target != name and target in self.names:
            self.created(target, None)  # Today's note of this pattern exists already.
        elif config.remote:
            self.wait(True)
            self.question = Question(lambda: Nextcloud(config).add_note(target))
            self.question.answered.connect(self.created)
            self.question.ask()
        else:
            try:
                create_note(config, target)
            except (OSError, ValueError) as error:
                self.created(None, error)
            else:
                self.created(target, None)

    def wait(self, active: bool):
        self.creating = active
        for control in (self.search, self.notes, self.new, self.choose, self.default, self.tune):
            control.setEnabled(not active)
        if active:
            self.say(_("Creating the note…"))
        else:
            self.follow_row(self.notes.currentItem())

    @Slot(object, object)
    def created(self, result: str | None, error: Exception | None):
        name, target, own = self.wanted_note
        if self.creating:
            self.wait(False)
        # Without a connection the first entry creates the note, once the server is back.
        if error and not isinstance(error, Offline):
            log.warning("Note not created: %s", reason(error))
            self.say(explain(error, remote=self.config.remote), error=True)
            self.search.setFocus()
            return
        self.made = name if result in (None, target) else result
        self.keep_format(self.made, own)
        self.accept()

    def say(self, text: str, *, error: bool = False):
        c = self.last_colors
        self.key_help.setStyleSheet(f"color: {c.warning};" if error else "")
        self.key_help.setText(text)
        self.key_help.show()
        announce(self.key_help, text)
