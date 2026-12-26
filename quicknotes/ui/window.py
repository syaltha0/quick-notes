import json
from collections.abc import Callable
from dataclasses import replace
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QEvent, QPoint, QSize, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QCursor, QDesktopServices, QFont, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QWidget,
)

from ..core.cloud import CloudError, Nextcloud, Offline, server_url
from ..core.files import atomic_write, read_json
from ..core.i18n import _, set_language
from ..core.log import log, reason
from ..core.names import expand_name, note_name
from ..core.notes import Receipt, format_entry, prepare_folder, save_note, undo_note
from ..core.options import RANGES, Options, save_options
from ..core.outbox import Outbox
from ..system.desktop import Hotkey, focus, set_startup, starts_at_login
from . import motion
from .capture_button import CaptureButton
from .controls import announce, label, tool
from .editor import Editor
from .jobs import Job
from .panel import Surface
from .picker import NotePicker
from .settings import Settings
from .style import colors, icon, logo, palette, sheet

RETRY_MS = 120_000


class NoteWindow(QWidget):
    # Kind, title and text for the notification, the only visible part after a save.
    notice = Signal(str, str, str)
    language_changed = Signal()
    restart = Signal()

    def __init__(self, config: Options, data: Path):
        super().__init__()
        self.config = config
        self.data = data
        self.draft = data / "draft.json"
        self.state_file = data / "state.json"
        self.state = read_json(self.state_file, {})
        self.outbox = Outbox(data / "outbox.json")
        self.target = config.default_note
        self.job: Job | None = None
        self.done: Callable[[Job], None] = lambda job: None
        self.receipt: Receipt | None = None
        self.receipt_text = ""
        self.waiting: list[tuple[str, str, bool]] = []
        # True while the user waits for a save. Background work never blocks typing.
        self.locked = False
        self.quitting = False
        self.wayland = QApplication.platformName().startswith("wayland")
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.hotkey = Hotkey(self.reveal)
        self.timer = QTimer(self, singleShot=True, interval=500)
        self.timer.timeout.connect(self.write_draft)
        self.retry = QTimer(self, interval=RETRY_MS)
        self.retry.timeout.connect(self.send_pending)
        self.leaving = False
        self.layer: motion.Cover | None = None

        self.surface = Surface(self)
        content = self.surface.body
        self.top = QHBoxLayout()
        self.top.setSpacing(5)
        self.mark = QLabel()
        self.top.addWidget(self.mark)
        self.top.addSpacing(5)
        self.title = label("", "brand")
        self.top.addWidget(self.title)
        self.top.addSpacing(5)
        self.badge = label("Nextcloud", "badge")
        self.top.addWidget(self.badge, 0, Qt.AlignmentFlag.AlignVCenter)
        self.top.addStretch()
        self.status = label("", "secondary")
        self.top.addWidget(self.status)
        self.prefs = tool("", self.settings)
        self.close_button = tool("", self.dismiss)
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
        content.addWidget(self.editor, 1)
        rule = QFrame()
        rule.setObjectName("rule")
        rule.setFixedHeight(1)
        content.addWidget(rule)
        self.footer = QHBoxLayout()
        self.footer.setSpacing(10)
        self.folder = CaptureButton()
        self.folder.clicked.connect(self.pick_note)
        self.footer.addWidget(self.folder)
        self.footer.addStretch()
        self.help = label("", "secondary")
        self.footer.addWidget(self.help)
        self.footer.addSpacing(2)
        self.submit = CaptureButton(primary=True)
        self.submit.clicked.connect(self.save)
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
        QWidget.setTabOrder(self.editor, self.folder)
        QWidget.setTabOrder(self.folder, self.submit)
        QWidget.setTabOrder(self.submit, self.prefs)
        QWidget.setTabOrder(self.prefs, self.close_button)
        self.retranslate()
        self.restore_draft()
        self.editor.textChanged.connect(self.changed)
        QApplication.styleHints().colorSchemeChanged.connect(self.restyle)
        self.schedule_retry()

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
        self.editor.setPalette(palette(c))
        self.apply_font()
        self.editor.setCursorWidth(2 if c.contrast else 1)
        self.editor.enter_saves = self.config.enter
        key = "Enter" if self.config.enter else "Ctrl+Enter"
        self.submit.configure(c, ctrl=not self.config.enter)
        self.submit.setToolTip(_("Save and hide ({key})").format(key=key))
        self.help.setText(
            _("Shift+Enter  ·  New line") if self.config.enter else _("Enter  ·  New line")
        )
        self.editor.setAccessibleDescription(
            _("{key} saves. Shift+Enter starts a new line. Esc hides the window.").format(key=key)
        )
        if not self.wayland:
            self.setWindowOpacity(self.config.opacity / 100)

    def apply_font(self):
        font = QFont(self.config.family) if self.config.family else QFont(self.font())
        font.setPointSize(self.config.size)
        self.editor.setFont(font)
        # Qt draws the empty-state text using the viewport's own style font.
        self.editor.viewport().setFont(font)

    def tell(self, text):
        self.status.setText(text)
        announce(self.status, text)
        if self.isVisible():
            self.arrange()

    def zoom(self, step):
        low, high = RANGES["size"]
        size = max(low, min(high, self.config.size + step)) if step else Options("").size
        if size != self.config.size:
            self.config = replace(self.config, size=size)
            self.apply_font()
            self.save_config()
        self.tell(f"{size} pt")

    def save_config(self):
        try:
            save_options(self.data / "settings.json", self.config)
        except OSError:
            self.tell(_("Settings could not be saved"))

    # Window

    def reveal(self):
        modal = QApplication.activeModalWidget()
        if modal:
            focus(modal)
            return
        self.stay()
        shown = self.isVisible()
        display = QApplication.screenAt(QCursor.pos()) or QApplication.primaryScreen()
        spot = self.spot()
        if self.config.position == "last" and spot:
            display = QApplication.screenAt(spot) or display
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
        if not self.wayland:
            self.setWindowOpacity(self.config.opacity / 100)

    def spot(self) -> QPoint | None:
        value = self.state.get("spot")
        if isinstance(value, list) and len(value) == 2 and all(type(v) is int for v in value):
            return QPoint(*value)
        return None

    def fit(self, area):
        """Size and place the window. It never leaves the visible part of the display."""
        chrome = self.top.sizeHint().height() + self.footer.sizeHint().height() + 1
        text = self.editor.fontMetrics().height() * self.config.lines + 6
        self.surface.set_compact(
            area.width() < self.config.width + 60 or area.height() < chrome + text + 130
        )
        margins = self.surface.body.contentsMargins()
        chrome += margins.top() + margins.bottom() + 3 * self.surface.body.spacing()
        extra = self.surface.extra()
        size = QSize(self.config.width + extra.width(), chrome + max(text, 48))
        size = size.boundedTo(area.size())
        self.setFixedSize(size)
        self.update_target()
        if self.wayland:
            return
        frame = self.rect()
        frame.moveCenter(area.center())
        position = self.config.position
        if position == "top":
            frame.moveTop(area.top() + 12)
        elif position == "corner":
            frame.moveBottomRight(area.bottomRight())
        elif position == "cursor":
            frame.moveCenter(QCursor.pos() + QPoint(0, frame.height() // 3))
        elif position == "last" and (spot := self.spot()):
            frame.moveTopLeft(spot)
        self.move(
            max(area.left(), min(frame.left(), area.right() + 1 - frame.width())),
            max(area.top(), min(frame.top(), area.bottom() + 1 - frame.height())),
        )

    def showEvent(self, event):
        super().showEvent(event)
        self.screen().availableGeometryChanged.connect(
            self.refit, Qt.ConnectionType.UniqueConnection
        )

    def refit(self):
        if self.isVisible() and not self.leaving:
            self.stay()
            self.fit(self.screen().availableGeometry())

    def update_target(self):
        shown = expand_name(self.target, datetime.now())
        self.folder.set_caption(shown.removesuffix(".md"))
        location = shown if self.config.remote else Path(self.config.folder) / shown
        self.folder.setToolTip(f"{_('Choose a note (Ctrl+K)')}\n{location}")
        self.folder.setAccessibleName(
            _("Choose a note, current target: {name}").format(name=self.target)
        )
        self.arrange()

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

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.windowHandle():
            self.windowHandle().startSystemMove()
        super().mousePressEvent(event)

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.Type.ActivationChange and not self.isActiveWindow():
            # A dialog of ours takes the focus a moment after this window loses it.
            QTimer.singleShot(150, self.hide_when_left)

    def hide_when_left(self):
        if (
            self.config.hide_on_blur
            and self.isVisible()
            and not self.locked
            and QApplication.applicationState() != Qt.ApplicationState.ApplicationActive
        ):
            self.dismiss()

    def closeEvent(self, event):
        event.ignore()
        self.dismiss()

    def dismiss(self):
        if self.locked or self.leaving:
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
            self.state["spot"] = [self.x(), self.y()]
            self.write_state()
        self.leaving = True

        def gone():
            self.hide()
            self.stay()

        motion.leave(self, gone, self.config.opacity / 100)

    def quit(self):
        if self.job:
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

    # Drafts and small state

    def restore_draft(self):
        if not self.config.drafts or not self.draft.exists():
            return
        draft = read_json(self.draft, {})
        text, target = draft.get("text"), draft.get("target")
        if not isinstance(text, str) or not isinstance(target, str):
            # Keep a damaged draft for manual recovery instead of refusing to start.
            self.draft.replace(self.draft.with_name("draft.damaged.json"))
            return
        try:
            self.target = note_name(target, remote=self.config.remote)
        except ValueError:
            self.target = self.config.default_note
        self.editor.setPlainText(text)
        self.editor.moveCursor(self.editor.textCursor().MoveOperation.End)
        self.status.setText(_("Draft"))

    def changed(self):
        if self.status.text():
            self.status.clear()
            self.arrange()
        if self.config.drafts:
            self.timer.start()

    def write_draft(self):
        self.timer.stop()
        try:
            text = self.editor.toPlainText()
            if text and self.config.drafts:
                atomic_write(
                    self.draft,
                    json.dumps({"target": self.target, "text": text}, ensure_ascii=False),
                )
                self.status.setText(_("Draft"))
                self.arrange()
            else:
                self.draft.unlink(missing_ok=True)
            return True
        except OSError as error:
            log.error("Draft not saved: %s", reason(error))
            self.tell(_("Draft not saved"))
            return False

    def write_state(self):
        try:
            atomic_write(self.state_file, json.dumps(self.state, ensure_ascii=False))
        except OSError:
            pass  # Losing the last position or the recent list is harmless.

    def recent(self) -> list[str]:
        """The default note first, then recently used ones for the same notes location."""
        place = self.config.server if self.config.remote else self.config.folder
        stored = self.state.get("recent")
        names = stored.get(place, []) if isinstance(stored, dict) else []
        names = [n for n in names if isinstance(n, str)] if isinstance(names, list) else []
        return list(dict.fromkeys([self.config.default_note, *names]))[:9]

    def remember(self, target):
        place = self.config.server if self.config.remote else self.config.folder
        names = [target, *(n for n in self.recent()[1:] if n != target)][:9]
        self.state["recent"] = {place: names}
        self.write_state()

    # Saving

    def lock(self, active):
        self.locked = active
        self.submit.set_state("busy" if active else "")
        self.editor.setReadOnly(active)
        for widget in (self.submit, self.folder, self.prefs, self.close_button):
            widget.setEnabled(not active)

    def run(self, work, done, *, lock):
        self.done = done
        self.job = Job(work)
        # A bound method of this widget is delivered on the interface thread.
        self.job.finished.connect(self.finish)
        self.lock(lock)
        self.job.start()

    def working(self) -> bool:
        return self.job is not None

    def finish(self):
        job, self.job = self.job, None
        if job is None:
            return
        job.deleteLater()
        self.lock(False)
        self.done(job)
        if self.waiting and not self.working():
            text, target, typed = self.waiting.pop(0)
            self.start_save(text, target, typed=typed)
        elif self.quitting and not self.working():
            self.quitting = False
            self.quit()

    def save(self):
        if self.locked:
            return
        text = self.editor.toPlainText()
        if not text.strip():
            self.tell(_("Write something first"))
            motion.shake(self)
            self.editor.setFocus()
            return
        self.write_draft()
        if self.job:
            self.waiting.append((text, self.target, True))
            self.tell(_("Saving…"))
            self.lock(True)
        else:
            self.start_save(text, self.target, typed=True)

    def add(self, text, target=""):
        """Save text that came from the command line, without opening the window."""
        if not text.strip():
            return
        target = note_name(target or self.config.default_note, remote=self.config.remote)
        if self.job:
            self.waiting.append((text, target, False))
        else:
            self.start_save(text, target, typed=False)

    def start_save(self, text, target, *, typed):
        config, now = self.config, datetime.now()
        entry = format_entry(config, text, now)
        name = expand_name(target, now)
        if typed:
            self.tell(_("Saving…"))
        self.run(
            lambda: self.deliver(config, entry, name),
            lambda job: self.saved(job, text, target, typed),
            lock=typed,
        )

    def deliver(self, config, entry, name) -> Receipt | None:
        """Runs on the worker thread. No receipt means the entry waits for a connection."""
        if not config.remote:
            return save_note(config, entry, name)
        try:
            try:
                self.outbox.flush(config)
            except Offline:
                raise
            except CloudError:
                pass  # An older entry is stuck. It must not hold this one back.
            return Nextcloud(config).append(name, entry)
        except Offline:
            self.outbox.add(config, name, entry)
            return None

    def explain(self, error: Exception) -> str:
        if isinstance(error, (CloudError, ValueError)) or not self.config.remote:
            return str(error) or type(error).__name__
        return _("Check the note on the server, then try again.")

    def saved(self, job, text, target, typed):
        if job.error:
            log.error("Save failed: %s", reason(job.error))
            if not typed:
                current = self.editor.toPlainText()
                self.editor.setPlainText(f"{current}\n\n{text}" if current else text)
                if not current:
                    self.target = target
            self.status.clear()
            self.write_draft()
            self.reveal()
            QMessageBox.warning(
                self,
                _("The note was not saved"),
                _("Your text is still here.") + "\n\n" + self.explain(job.error),
            )
            self.editor.setFocus()
            return
        log.info("Entry saved" if job.result else "Offline, entry queued")
        self.receipt = job.result
        self.receipt_text = text
        self.remember(target)
        name = target.removesuffix(".md")
        if self.receipt is None:
            self.notice.emit(
                "waiting",
                _("Waiting for a connection"),
                _("“{name}” gets this entry when Nextcloud is reachable.").format(name=name),
            )
        elif self.config.notify:
            self.notice.emit("saved", _("Saved"), name)
        self.schedule_retry()
        if not typed:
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

    def can_undo(self) -> bool:
        return self.receipt is not None and self.job is None

    def undo_save(self):
        """Take the last entry back out of the note and return it to the window."""
        receipt = self.receipt
        if self.job:
            return
        if receipt is None:
            self.tell(_("Nothing to undo"))
            return
        self.tell(_("Undoing…"))
        self.run(
            lambda: (
                Nextcloud(receipt.config).undo(receipt)
                if receipt.config.remote
                else undo_note(receipt)
            ),
            lambda job: self.undone(job, receipt),
            lock=True,
        )

    def undone(self, job, receipt):
        self.status.clear()
        if job.error:
            log.error("Undo failed: %s", reason(job.error))
            if not isinstance(job.error, Offline):
                self.receipt = None
            self.reveal()
            QMessageBox.warning(self, _("The save was not undone"), self.explain(job.error))
            return
        self.receipt = None
        if not self.editor.toPlainText():
            self.editor.setPlainText(self.receipt_text)
            self.editor.moveCursor(self.editor.textCursor().MoveOperation.End)
            if receipt.config.remote == self.config.remote:
                self.target = receipt.target
        self.write_draft()
        self.reveal()
        self.tell(_("Save undone"))

    # Entries waiting for Nextcloud

    def pending(self) -> int:
        return len(self.outbox.pending(self.config)) if self.config.remote else 0

    def schedule_retry(self):
        if self.pending():
            self.retry.start()
        else:
            self.retry.stop()

    def send_pending(self, *, report=False):
        if self.job or not self.pending():
            return
        config = self.config
        self.run(lambda: self.outbox.flush(config), lambda job: self.sent(job, report), lock=False)

    def sent(self, job, report):
        self.schedule_retry()
        if job.error:
            log.warning("Queue not sent: %s", reason(job.error))
        else:
            self.notice.emit(
                "sent",
                _("Entries sent"),
                _("Entries that reached Nextcloud: {count}").format(count=job.result),
            )
            return
        if not report:
            return
        self.reveal()
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Warning)
        box.setWindowTitle(_("Entries are still waiting"))
        box.setText(self.explain(job.error))
        take = box.addButton(_("Edit the first one"), QMessageBox.ButtonRole.ActionRole)
        box.addButton(QMessageBox.StandardButton.Close)
        box.exec()
        if box.clickedButton() is take:
            self.take_back()

    def take_back(self):
        if self.editor.toPlainText():
            self.tell(_("Save this text first"))
            return
        item = self.outbox.take(self.config)
        if item:
            self.target = item["target"]
            self.editor.setPlainText(item["text"])
            self.write_draft()
            self.update_target()
            self.schedule_retry()

    # Notes and settings

    def set_target(self, name):
        self.target = name
        self.update_target()
        self.write_draft()

    def jump(self, slot):
        names = self.recent()
        if not self.locked and slot <= len(names):
            self.set_target(names[slot - 1])
            announce(self.folder, self.folder.accessibleName())

    def pick_note(self):
        if self.locked:
            return
        dialog = NotePicker(self, self.config, self.target, self.recent()[1:])
        if dialog.exec() and dialog.notes.currentItem():
            target = dialog.selected()
            if dialog.default.isChecked():
                config = replace(self.config, default_note=target)
                try:
                    save_options(self.data / "settings.json", config)
                    self.config = config
                except OSError as error:
                    QMessageBox.warning(self, _("The default note was not changed"), str(error))
            self.set_target(target)
        dialog.deleteLater()
        self.editor.setFocus()

    def open_folder(self):
        try:
            if self.config.remote:
                url = QUrl(server_url(self.config.server) + "/index.php/apps/notes/")
            else:
                url = QUrl.fromLocalFile(str(prepare_folder(Path(self.config.folder))))
            if not QDesktopServices.openUrl(url):
                raise OSError(url.toDisplayString())
        except (OSError, CloudError) as error:
            QMessageBox.warning(self, _("The notes could not be opened"), str(error))

    def apply_options(self, config, login):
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
        if any(
            getattr(config, attr) != getattr(self.config, attr)
            for attr in ("folder", "default_note", "remote", "server", "username")
        ):
            self.target = config.default_note
        self.config = config
        self.write_draft()
        self.schedule_retry()

    def settings(self):
        if self.locked or QApplication.activeModalWidget():
            return
        visible = self.isVisible()
        before = self.config
        dialog = Settings(self, before, self.apply_options)
        if dialog.exec():
            if self.config.language != before.language:
                set_language(self.config.language)
                self.language_changed.emit()
            self.retranslate()
            safe = self.config.drafts or not self.editor.toPlainText()
            if self.config.scale != before.scale and safe:
                dialog.deleteLater()
                self.restart.emit()
                return
        dialog.deleteLater()
        if visible:
            self.reveal()
