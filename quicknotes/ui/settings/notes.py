"""Where notes are kept: a folder or a Nextcloud account."""

from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import QSize, Signal, Slot
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QLineEdit,
    QVBoxLayout,
    QWidget,
)

from ...core.cloud import CloudError, server_url
from ...core.i18n import N_, _, count_notes
from ...core.names import note_name, note_names
from ...core.options import Options, default_options
from ...system.desktop import WINDOWS
from ..controls import Segments, Switch, announce, button, hint, label
from ..jobs import FetchNotes
from ..style import active_colors, icon
from .note_keys import NoteKeys
from .page import Page


class NotesPage(Page):
    title = N_("Notes")
    glyph = "folder"
    # A connection test started or ended.
    working = Signal(bool)
    # The account works and its password is stored.
    signed_in = Signal(object)

    def build(self):
        config = self.config
        self.fetch: FetchNotes | None = None
        self.mode = Segments(
            {"local": _("Folder"), "remote": "Nextcloud API"},
            "remote" if config.remote else "local",
            _("Where notes are kept"),
            cards=True,
        )
        for control in self.mode.group.buttons():
            control.setIconSize(QSize(19, 19))
            # Qt fixes the icon gap at 4px, so the visible text carries the extra space.
            control.setAccessibleName(control.text())
            control.setText(f" {control.text()}")
        self.bare(self.mode)
        self.form.addRow(self.folder_part())
        self.form.addRow(self.account_part())

        self.default_note = QComboBox()
        self.default_note.setEditable(True)
        self.default_note.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.default_note.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
        )
        self.default_note.setEditText(config.default_note)
        self.default_note.setAccessibleName(_("Default note"))
        self.heading(_("Default note")).setBuddy(self.default_note)
        self.form.addRow(self.default_note)
        self.form.addRow(
            hint(
                _(
                    "Pick a note or type a new name. "
                    "Add {date} to the name to start a new note every day."
                )
            )
        )
        self.heading(_("Keys for notes"))
        self.form.addRow(
            hint(_("Give a note its own key. With the window open, Alt and that key select it."))
        )
        self.keys = NoteKeys(self, config.note_keys, config.hotkey)
        self.keys.dropped.connect(self.edited)
        self.form.addRow(self.keys)
        self.left(button(_("Add a key"), lambda: self.keys.add().char.setFocus()))
        self.everywhere = Switch(
            _("Open the window on that note from anywhere"), config.note_keys_everywhere
        )
        if WINDOWS:
            self.form.addRow(self.everywhere)
            self.form.addRow(self.keys.reach)
        self.mode.changed.connect(self.change_mode)
        self.path.editingFinished.connect(self.reload)
        for control in (self.server, self.username, self.password):
            control.textChanged.connect(self.show_pending)
        self.change_mode()

    def folder_part(self) -> QWidget:
        self.local = QWidget()
        column = QVBoxLayout(self.local)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(9)
        top = QHBoxLayout()
        top.addWidget(label(_("Notes folder"), "field"))
        top.addStretch()
        self.file_count = label("", "secondary")
        top.addWidget(self.file_count)
        column.addLayout(top)
        self.path = QLineEdit(self.config.folder)
        self.path.setAccessibleName(_("Notes folder"))
        row = QHBoxLayout()
        row.addWidget(self.path)
        row.addWidget(button(_("Browse…"), self.browse))
        column.addLayout(row)
        column.addWidget(
            hint(_("To sync your notes, pick a folder from Nextcloud or another cloud app."))
        )
        return self.local

    def account_part(self) -> QWidget:
        config = self.config
        self.cloud = QWidget()
        form = self.new_form(self.cloud)
        self.server = QLineEdit(config.server)
        self.server.setPlaceholderText("https://cloud.example.com")
        self.username = QLineEdit(config.username)
        self.password = QLineEdit()
        self.password.setEchoMode(QLineEdit.EchoMode.Password)
        self.password.setPlaceholderText(_("Use the saved password") if config.server else "")
        self.field(_("Server"), self.server, form)
        self.field(_("Username"), self.username, form)
        self.field(_("App password"), self.password, form)
        form.addRow(
            hint(
                _(
                    "Create an app password in Nextcloud under Personal settings → Security. "
                    "It is kept in this device's password vault."
                )
            )
        )
        self.left(button(_("Connect"), self.sign_in), form=form)
        self.connection = hint("")
        form.addRow(self.connection)
        return self.cloud

    def refresh(self):
        c = active_colors(self)
        for index, glyph in enumerate(("folder", "cloud")):
            self.mode.group.button(index).setIcon(icon(glyph, c.accent))
        self.keys.refresh()

    def remote(self) -> bool:
        return self.mode.value() == "remote"

    def change_mode(self):
        self.show_pending()
        self.local.setVisible(not self.remote())
        self.cloud.setVisible(self.remote())
        self.reload()

    def reload(self):
        folder = Path(self.path.text().strip())
        self.path.setToolTip(str(folder))
        names = note_names(folder) if not self.remote() and folder.is_absolute() else []
        self.file_count.setText(count_notes(len(names)) if names else "")
        self.fill_names(names)

    def fill_names(self, names: list[str]):
        current = self.default_note.currentText()
        self.default_note.clear()
        self.default_note.addItems(list(dict.fromkeys([default_options().default_note, *names])))
        index = self.default_note.findText(current)
        self.default_note.setCurrentIndex(index)
        if index < 0:
            self.default_note.setEditText(current)
        self.keys.refill()

    def browse(self):
        path = QFileDialog.getExistingDirectory(self, _("Notes folder"), self.path.text())
        if path:
            self.path.setText(path)
            self.reload()
            self.edited.emit()

    def changes(self):
        if self.pending():
            # The new account counts from the moment the connection works.
            return {"note_keys_everywhere": self.everywhere.isChecked()}
        found = self.note_choices()
        if self.remote():
            return found
        folder = Path(self.path.text().strip()).expanduser()
        if not folder.is_absolute():
            raise ValueError(_("Enter the full path of the notes folder."))
        return found | {"folder": str(folder)}

    def note_choices(self) -> dict:
        remote = self.remote()
        return {
            "remote": remote,
            "default_note": note_name(self.default_note.currentText(), remote=remote),
            "note_keys": self.keys.value(remote=remote),
            "note_keys_everywhere": self.everywhere.isChecked(),
        }

    # Connecting

    def pending(self) -> bool:
        """An account or password that has not proved to work yet."""
        old = self.config
        typed = (self.server.text().strip(), self.username.text().strip())
        return self.remote() and (
            not old.remote or bool(self.password.text()) or typed != (old.server, old.username)
        )

    def show_pending(self):
        self.connection.setStyleSheet("")
        pending = self.pending()
        self.connection.setText(
            _("The account is saved as soon as the connection works.") if pending else ""
        )

    def sign_in(self):
        """Connect, and keep the account when that works."""
        try:
            username = self.username.text().strip()
            if not username:
                raise ValueError(_("Enter your Nextcloud username."))
            config = replace(
                self.config,
                **self.note_choices(),
                server=server_url(self.server.text()),
                username=username,
            )
        except (ValueError, CloudError) as error:
            self.show_connection(str(error), error=True)
            return
        self.connect_account(config)

    def connect_account(self, config: Options):
        if self.fetch:
            return
        self.show_connection(_("Connecting…"))
        self.working.emit(True)
        self.fetch = FetchNotes(config, self.password.text(), remember=True)
        self.fetch.finished.connect(self.connected)
        self.fetch.start()

    @Slot(list, str)
    def connected(self, names, error):
        job, self.fetch = self.fetch, None
        assert job is not None
        self.working.emit(False)
        if error:
            self.show_connection(error, error=True)
            return
        self.fill_names(names)
        self.server.setText(job.config.server)
        self.signed_in.emit(job.config)
        self.password.clear()
        self.password.setPlaceholderText(_("Use the saved password"))
        self.show_connection(f"{_('Connected')} · {count_notes(len(names))}")

    def show_connection(self, text, *, error=False):
        c = active_colors(self)
        self.connection.setStyleSheet(f"color: {c.warning if error else c.accent};")
        self.connection.setText(text)
        announce(self.connection, text)
        if error:
            self.dialog.show_page(self)
            self.area.ensureWidgetVisible(self.connection)
