"""The small window that opens on the shortcut, takes a note and leaves."""

from dataclasses import replace
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QEvent, QPoint, QRect, QSize, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QCursor, QDesktopServices, QKeySequence, QShortcut
from PySide6.QtWidgets import QApplication, QFrame, QHBoxLayout, QLabel, QMessageBox, QWidget

from ..core.cloud import CloudError, server_url
from ..core.i18n import _, set_language
from ..core.log import log, reason
from ..core.names import expand_name, note_name
from ..core.notes import prepare_folder
from ..core.options import RANGES, Options, save_options
from ..core.state import Draft, State
from ..system.desktop import (
    Hotkey,
    NoteHotkeys,
    focus,
    pressed_key,
    set_startup,
    starts_at_login,
)
from . import motion
from .capture_button import CaptureButton
from .controls import announce, label, tool, watch_focus
from .editor import Editor
from .fonts import chosen
from .panel import Surface
from .picker import NotePicker
from .placement import place
from .saving import Entry, Saver, explain
from .settings import Settings
from .style import colors, dress_menu, icon, logo, palette, sheet
from .updater import Updater


class NoteWindow(QWidget):
    # Kind, title and text for the notification, the only visible part after a save.
    notice = Signal(str, str, str)
    language_changed = Signal()
    restart = Signal()

    def __init__(self, config: Options, data: Path):
        super().__init__()
        self.data = data
        self.saver = Saver(config, data)
        self.draft = Draft(data / "draft.json")
        self.state = State(data / "state.json")
        self.updater = Updater(data, self.state)
        self.target = config.default_note
        self.quitting = False
        self.leaving = False
        # The user asked to send the waiting entries and wants to know why it failed.
        self.reporting = False
        self.layer: motion.Cover | None = None
        self.wayland = QApplication.platformName().startswith("wayland")
        self.hotkey = Hotkey(self.reveal)
        self.note_hotkeys = NoteHotkeys(self.open_by_key)
        self.draft_timer = QTimer(self, singleShot=True, interval=500)
        self.draft_timer.timeout.connect(self.write_draft)
        self.build()
        self.connect_saver()
        self.retranslate()
        self.restore_draft()
        self.editor.textChanged.connect(self.changed)
        QApplication.styleHints().colorSchemeChanged.connect(self.restyle)

    @property
    def config(self) -> Options:
        return self.saver.config

    @config.setter
    def config(self, config: Options):
        self.saver.use(config)

    def build(self):
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.surface = Surface(self)
        content = self.surface.body
        self.top = QHBoxLayout()
        self.top.setSpacing(5)
        self.mark = QLabel()
        self.title = label("", "brand")
        self.badge = label("Nextcloud", "badge")
        self.status = label("", "secondary")
        self.prefs = tool("", self.settings)
        self.close_button = tool("", self.dismiss)
        self.top.addWidget(self.mark)
        self.top.addSpacing(5)
        self.top.addWidget(self.title)
        self.top.addSpacing(5)
        self.top.addWidget(self.badge, 0, Qt.AlignmentFlag.AlignVCenter)
        self.top.addStretch()
        self.top.addWidget(self.status)
        self.top.addWidget(self.prefs)
        self.top.addWidget(self.close_button)
        content.addLayout(self.top)

        self.editor = Editor()
        self.editor.setTabChangesFocus(True)
        self.editor.setFrameShape(QFrame.Shape.NoFrame)
        self.editor.setMinimumHeight(24)
        self.editor.document().setDocumentMargin(2)
        self.editor.submit.connect(self.save)
        self.editor.zoom.connect(self.zoom)
        self.editor.claims_key = self.select_by_key
        self.editor.dress = lambda menu: dress_menu(menu, colors(self.config))
        content.addWidget(self.editor, 1)
        rule = QFrame()
        rule.setObjectName("rule")
        rule.setFixedHeight(1)
        content.addWidget(rule)

        self.footer = QHBoxLayout()
        self.footer.setSpacing(10)
        self.folder = CaptureButton()
        self.folder.clicked.connect(self.pick_note)
        self.help = label("", "secondary")
        self.submit = CaptureButton(primary=True)
        self.submit.clicked.connect(self.save)
        self.footer.addWidget(self.folder)
        self.footer.addStretch()
        self.footer.addWidget(self.help)
        self.footer.addSpacing(2)
        self.footer.addWidget(self.submit)
        content.addLayout(self.footer)

        for key, callback in [
            ("Esc", self.dismiss),
            ("Ctrl+,", self.settings),
            ("Ctrl+O", self.open_folder),
            ("Ctrl+K", self.pick_note),
            ("Ctrl+S", self.save),
            ("Ctrl+Q", self.quit),
            ("Ctrl+Shift+Z", self.undo_save),
            ("Ctrl++", lambda: self.zoom(1)),
            ("Ctrl+=", lambda: self.zoom(1)),
            ("Ctrl+-", lambda: self.zoom(-1)),
            ("Ctrl+0", lambda: self.zoom(0)),
            *((f"Ctrl+{i}", lambda slot=i: self.jump(slot)) for i in range(1, 10)),
        ]:
            QShortcut(QKeySequence(key), self, callback)
        order = [self.editor, self.folder, self.submit, self.prefs, self.close_button]
        for first, second in zip(order, order[1:], strict=False):
            QWidget.setTabOrder(first, second)
        watch_focus(self)

    def connect_saver(self):
        saver = self.saver
        saver.locked_changed.connect(self.lock)
        saver.saved.connect(self.saved)
        saver.failed.connect(self.save_failed)
        saver.undone.connect(self.undone)
        saver.undo_failed.connect(self.undo_failed)
        saver.queue_sent.connect(self.queue_sent)
        saver.queue_stuck.connect(self.queue_stuck)
        saver.idle.connect(self.quit_when_asked)

    # Appearance

    def retranslate(self):
        self.setWindowTitle("Quick Notes")
        self.setAccessibleName(_("Quick note"))
        self.title.setText(_("Quick note"))
        self.editor.setAccessibleName(_("Note text"))
        self.editor.setPlaceholderText(_("What's on your mind?"))
        self.submit.set_caption(_("Save"))
        for control, name in (
            (self.prefs, _("Settings (Ctrl+,)")),
            (self.close_button, _("Hide (Esc)")),
        ):
            control.setToolTip(name)
            control.setAccessibleName(name)
        self.restyle()

    def restyle(self):
        motion.configure(self.config)
        flags = Qt.WindowType.Window | Qt.WindowType.FramelessWindowHint
        if self.config.on_top:
            flags |= Qt.WindowType.WindowStaysOnTopHint
        if self.windowFlags() != flags:
            self.setWindowFlags(flags)
        c = colors(self.config)
        self.surface.set_look(c, self.config.corners)
        self.setPalette(palette(c))
        self.setStyleSheet(sheet(c))
        self.prefs.setIcon(icon("settings", c.muted))
        self.close_button.setIcon(icon("close", c.muted))
        self.mark.setPixmap(logo(30, c).pixmap(QSize(30, 30)))
        self.folder.configure(c, remote=self.config.remote)
        self.submit.configure(c, ctrl=not self.config.enter)
        self.editor.setPalette(palette(c))
        self.editor.setCursorWidth(2 if c.contrast else 1)
        self.editor.enter_saves = self.config.enter
        self.apply_font()
        key = "Enter" if self.config.enter else "Ctrl+Enter"
        self.submit.setToolTip(_("Save and hide ({key})").format(key=key))
        self.help.setText(
            _("Shift+Enter  ·  New line") if self.config.enter else _("Enter  ·  New line")
        )
        self.editor.setAccessibleDescription(
            _("{key} saves. Shift+Enter starts a new line. Esc hides the window.").format(key=key)
        )
        self.restore_opacity()

    def restore_opacity(self):
        if not self.wayland:
            self.setWindowOpacity(self.config.opacity / 100)

    def apply_font(self):
        font = chosen(self.config.family, self.config.size)
        self.editor.setFont(font)
        # Qt draws the empty-state text using the viewport's own style font.
        self.editor.viewport().setFont(font)

    def zoom(self, step):
        low, high = RANGES["size"]
        size = max(low, min(high, self.config.size + step)) if step else Options("").size
        if size != self.config.size:
            self.config = replace(self.config, size=size)
            self.apply_font()
            try:
                save_options(self.data / "settings.json", self.config)
            except OSError:
                self.tell(_("Settings could not be saved"))
                return
        self.tell(f"{size} pt")

    def tell(self, text):
        """Show a short status and let screen readers speak it."""
        self.status.setText(text)
        announce(self.status, text)
        if self.isVisible():
            self.arrange()

    # Size and place

    def fit(self, area: QRect):
        """Size and place the window. It never leaves the visible part of the display."""
        chrome = self.top.sizeHint().height() + self.footer.sizeHint().height() + 1
        text = self.editor.fontMetrics().height() * self.config.lines + 6
        self.surface.set_compact(
            area.width() < self.config.width + 60 or area.height() < chrome + text + 130
        )
        margins = self.surface.body.contentsMargins()
        chrome += margins.top() + margins.bottom() + 3 * self.surface.body.spacing()
        size = QSize(self.config.width + self.surface.extra().width(), chrome + max(text, 48))
        self.setFixedSize(size.boundedTo(area.size()))
        self.update_target()
        if not self.wayland:
            self.move(place(self.config.position, self.rect(), area, self.state.spot))

    def refit(self):
        if self.isVisible() and not self.leaving:
            self.stay()
            self.fit(self.screen().availableGeometry())

    def arrange(self):
        """Give up reminders first, then the title. Actions and status always stay whole."""
        margins = self.surface.body.contentsMargins()
        room = self.width() - margins.left() - margins.right()
        self.submit.set_compact(room < 340 or not self.config.hints)
        actions = self.submit.sizeHint().width() + self.folder.sizeHint().width()
        self.help.setVisible(
            self.config.hints and room >= actions + self.help.sizeHint().width() + 56
        )
        left = room - 30 - 2 * 34 - 62 - self.status.sizeHint().width()
        title = self.title.sizeHint().width()
        self.title.setVisible(left >= title)
        self.mark.setVisible(left >= 0)
        self.badge.setVisible(
            self.config.remote and left >= title + self.badge.sizeHint().width() + 12
        )

    # Opening and closing

    def reveal(self):
        modal = QApplication.activeModalWidget()
        if modal:
            focus(modal)
            return
        self.stay()
        shown = self.isVisible()
        display = QApplication.screenAt(QCursor.pos()) or QApplication.primaryScreen()
        if self.config.position == "last" and self.state.spot:
            display = QApplication.screenAt(QPoint(*self.state.spot)) or display
        self.fit(display.availableGeometry())
        if not shown:
            motion.prepare(self)
        focus(self)
        if not shown:
            motion.enter(self, self.config.opacity / 100)
        self.editor.setFocus(Qt.FocusReason.ShortcutFocusReason)

    def stay(self):
        """End a running animation in its visible state, for example when opened again."""
        self.leaving = False
        motion.stop(self, "float")
        if self.layer is not None:
            self.layer.deleteLater()
            self.layer = None
        self.submit.set_state("")
        self.restore_opacity()

    def dismiss(self):
        if self.saver.locked or self.leaving:
            return
        if not self.editor.toPlainText():
            self.target = self.config.default_note
        if self.write_draft() or not self.config.drafts:
            self.put_away()

    def put_away(self):
        if not self.isVisible():
            return
        if not self.wayland:
            motion.stop(self, "float")
            self.state.spot = (self.x(), self.y())
        self.leaving = True

        def gone():
            self.hide()
            self.stay()

        motion.leave(self, gone, self.config.opacity / 100)

    def quit(self):
        if self.saver.busy():
            # Leave as soon as the running save has an answer, so no entry is lost.
            self.quitting = True
            return
        if self.editor.toPlainText() and (not self.config.drafts or not self.write_draft()):
            self.reveal()
            answer = QMessageBox.question(
                self,
                "Quick Notes",
                _("Your draft is not saved on this device. Quit anyway?"),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
                return
        # quit() asks every window first and gives up when one stays open, such as Settings.
        QApplication.exit(0)

    def quit_when_asked(self):
        if self.quitting:
            self.quitting = False
            self.quit()

    def showEvent(self, event):
        super().showEvent(event)
        self.screen().availableGeometryChanged.connect(
            self.refit, Qt.ConnectionType.UniqueConnection
        )

    def closeEvent(self, event):
        event.ignore()
        self.dismiss()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.windowHandle():
            self.windowHandle().startSystemMove()
        super().mousePressEvent(event)

    def keyPressEvent(self, event):
        if not self.select_by_key(event):
            super().keyPressEvent(event)

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.Type.ActivationChange and not self.isActiveWindow():
            # A dialog of ours takes the focus a moment after this window loses it.
            QTimer.singleShot(150, self.hide_when_left)

    def hide_when_left(self):
        if (
            self.config.hide_on_blur
            and self.isVisible()
            and not self.saver.locked
            and QApplication.applicationState() != Qt.ApplicationState.ApplicationActive
        ):
            self.dismiss()

    # The draft

    def restore_draft(self):
        found = self.draft.load() if self.config.drafts else None
        if not found:
            return
        text, target = found
        try:
            self.target = note_name(target, remote=self.config.remote)
        except ValueError:
            self.target = self.config.default_note
        self.put_text(text)
        self.status.setText(_("Draft"))

    def put_text(self, text):
        self.editor.setPlainText(text)
        self.editor.moveCursor(self.editor.textCursor().MoveOperation.End)

    def changed(self):
        if self.status.text():
            self.status.clear()
            self.arrange()
        if self.config.drafts:
            self.draft_timer.start()

    def write_draft(self) -> bool:
        self.draft_timer.stop()
        text = self.editor.toPlainText()
        try:
            if text and self.config.drafts:
                self.draft.save(text, self.target)
                self.status.setText(_("Draft"))
                self.arrange()
            else:
                self.draft.clear()
            return True
        except OSError as error:
            log.error("Draft not saved: %s", reason(error))
            self.tell(_("Draft not saved"))
            return False

    # Saving

    def lock(self, active: bool):
        self.submit.set_state("busy" if active else "")
        self.editor.setReadOnly(active)
        for widget in (self.submit, self.folder, self.prefs, self.close_button):
            widget.setEnabled(not active)

    def save(self):
        if self.saver.locked:
            return
        text = self.editor.toPlainText()
        if not text.strip():
            self.tell(_("Write something first"))
            motion.shake(self)
            self.editor.setFocus()
            return
        self.write_draft()
        self.tell(_("Saving…"))
        self.saver.submit(Entry(text, self.target))

    def saved(self, entry: Entry):
        self.state.remember(self.config, entry.target)
        name = entry.target.removesuffix(".md")
        if self.saver.receipt is None:
            text = _("“{name}” gets this entry when Nextcloud is reachable.").format(name=name)
            self.notice.emit("waiting", _("Waiting for a connection"), text)
        elif self.config.notify:
            self.notice.emit("saved", _("Saved"), name)
        if not entry.typed:
            return
        # The text stays in view while the window leaves, although it is stored already.
        self.submit.set_state("done")
        self.layer = motion.cover(self)
        self.editor.clear()
        self.target = self.config.default_note
        if not self.write_draft():
            QMessageBox.warning(
                self,
                _("The note was saved"),
                _("The draft could not be deleted. It may appear again next time."),
            )
        self.status.clear()
        self.put_away()

    def save_failed(self, entry: Entry, error: Exception):
        if not entry.typed:
            current = self.editor.toPlainText()
            self.editor.setPlainText(f"{current}\n\n{entry.text}" if current else entry.text)
            if not current:
                self.target = entry.target
        self.status.clear()
        self.write_draft()
        self.reveal()
        self.warn(
            _("The note was not saved"),
            _("Your text is still here.") + "\n\n" + explain(error, remote=self.config.remote),
        )
        self.editor.setFocus()

    def warn(self, title: str, text: str):
        QMessageBox.warning(self, title, text)

    def undo_save(self):
        """Take the last entry back out of the note and return it to the window."""
        if self.saver.busy():
            return
        if self.saver.receipt is None:
            self.tell(_("Nothing to undo"))
            return
        self.tell(_("Undoing…"))
        self.saver.undo()

    def undone(self, receipt, text: str):
        self.status.clear()
        if not self.editor.toPlainText():
            self.put_text(text)
            if receipt.config.remote == self.config.remote:
                self.target = receipt.target
        self.write_draft()
        self.reveal()
        self.tell(_("Save undone"))

    def undo_failed(self, error: Exception):
        self.status.clear()
        self.reveal()
        self.warn(_("The save was not undone"), explain(error, remote=self.config.remote))

    def send_waiting(self):
        self.reporting = True
        self.saver.send_pending()

    def queue_sent(self, count: int):
        self.reporting = False
        text = _("Entries that reached Nextcloud: {count}").format(count=count)
        self.notice.emit("sent", _("Entries sent"), text)

    def queue_stuck(self, error: Exception):
        if not self.reporting:
            return
        self.reporting = False
        self.reveal()
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Warning)
        box.setWindowTitle(_("Entries are still waiting"))
        box.setText(explain(error, remote=self.config.remote))
        take = box.addButton(_("Edit the first one"), QMessageBox.ButtonRole.ActionRole)
        box.addButton(QMessageBox.StandardButton.Close)
        box.exec()
        if box.clickedButton() is take:
            self.take_back()

    def take_back(self):
        """Put the oldest waiting entry back into the window."""
        if self.editor.toPlainText():
            self.tell(_("Save this text first"))
            return
        found = self.saver.take_back()
        if found:
            text, target = found
            self.put_text(text)
            self.set_target(target)

    # The target note

    def update_target(self):
        shown = expand_name(self.target, datetime.now())
        self.folder.set_caption(shown.removesuffix(".md"))
        location = shown if self.config.remote else Path(self.config.folder) / shown
        self.folder.setToolTip(f"{_('Choose a note (Ctrl+K)')}\n{location}")
        self.folder.setAccessibleName(
            _("Choose a note, current target: {name}").format(name=self.target)
        )
        self.arrange()

    def set_target(self, name: str):
        self.target = name
        self.update_target()
        self.write_draft()

    def select_by_key(self, event) -> bool:
        """Alt and a note's own key choose that note while the window is open."""
        if event.modifiers() != Qt.KeyboardModifier.AltModifier or self.saver.locked:
            return False
        name = self.config.note_keys.get(pressed_key(event, self.config.note_keys))
        if not name:
            return False
        self.set_target(name)
        announce(self.folder, self.folder.accessibleName())
        return True

    def open_by_key(self, char: str):
        self.open_note(self.config.note_keys.get(char, ""))

    def open_note(self, name: str):
        """Open the window with this note as the target. Raises ValueError for a bad name."""
        if name and not self.saver.locked:
            self.target = note_name(name, remote=self.config.remote)
        self.reveal()
        if name and self.isVisible():
            self.write_draft()

    def bind_note_keys(self):
        keys = self.config.note_keys if self.config.note_keys_everywhere else {}
        self.note_hotkeys.bind(self.config.hotkey, keys)

    def store(self, config: Options) -> bool:
        """Save a change made outside the settings window."""
        try:
            save_options(self.data / "settings.json", config)
        except OSError as error:
            self.warn(_("Settings could not be saved"), str(error))
            return False
        self.config = config
        return True

    def give_key(self, keys: dict[str, str]):
        if self.store(replace(self.config, note_keys=keys)):
            self.bind_note_keys()

    def jump(self, slot: int):
        names = self.state.recent(self.config)
        if not self.saver.locked and slot <= len(names):
            self.set_target(names[slot - 1])
            announce(self.folder, self.folder.accessibleName())

    def pick_note(self):
        if self.saver.locked:
            return
        dialog = NotePicker(self, self.config, self.target, self.state.recent(self.config)[1:])
        dialog.keys_changed.connect(self.give_key)
        if dialog.exec() and dialog.notes.currentItem():
            target = dialog.selected()
            if dialog.default.isChecked():
                self.make_default(target)
            self.set_target(target)
        dialog.deleteLater()
        self.editor.setFocus()

    def make_default(self, target: str):
        self.store(replace(self.config, default_note=target))

    def open_folder(self):
        try:
            if self.config.remote:
                url = QUrl(server_url(self.config.server) + "/index.php/apps/notes/")
            else:
                url = QUrl.fromLocalFile(str(prepare_folder(Path(self.config.folder))))
            if not QDesktopServices.openUrl(url):
                raise OSError(url.toDisplayString())
        except (OSError, CloudError) as error:
            self.warn(_("The notes could not be opened"), str(error))

    # Settings

    def apply_options(self, config: Options, login: bool):
        """Store the settings. When that fails, the system changes are taken back."""
        if not config.remote:
            prepare_folder(Path(config.folder))
        previous = self.hotkey.current
        was_enabled = starts_at_login()
        self.hotkey.bind(config.hotkey)
        try:
            if login != was_enabled:
                set_startup(login)
            save_options(self.data / "settings.json", config)
        except OSError:
            if previous:
                self.hotkey.bind(previous)
            else:
                self.hotkey.unbind()
            if login != was_enabled and starts_at_login() != was_enabled:
                set_startup(was_enabled)
            raise
        location = ("folder", "default_note", "remote", "server", "username")
        if any(getattr(config, name) != getattr(self.config, name) for name in location):
            self.target = config.default_note
        self.config = config
        self.bind_note_keys()
        self.write_draft()

    def settings(self, section: int = 0):
        if self.saver.locked or QApplication.activeModalWidget():
            return
        visible = self.isVisible()
        before = self.config
        dialog = Settings(self, before, self.apply_options)
        # A clicked button passes its checked state, which is not a section.
        dialog.show_section(section if type(section) is int else 0)
        accepted = dialog.exec()
        dialog.deleteLater()
        if accepted and self.follow(before):
            return
        if visible:
            self.reveal()

    def follow(self, before: Options) -> bool:
        """Put new settings into effect. True when the app restarts for them."""
        if self.config.language != before.language:
            set_language(self.config.language)
            self.language_changed.emit()
        self.retranslate()
        self.updater.schedule(self.config.updates)
        if self.config.scale != before.scale and self.text_is_safe():
            self.restart.emit()
            return True
        return False

    def text_is_safe(self) -> bool:
        """Closing now loses nothing."""
        return not self.editor.toPlainText() or (self.config.drafts and self.write_draft())
