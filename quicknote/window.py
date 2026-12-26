import json
from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import QSize, Qt, QThread, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QCursor, QDesktopServices, QFont, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSizePolicy,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from .desktop import Hotkey, focus, set_startup, starts_at_login
from .settings import NotePicker, Settings, hint
from .storage import Options, atomic_write, note_name, prepare_folder, save_note, save_options
from .style import colors, icon, logo, palette, sheet


class SaveJob(QThread):
    """A cloud placeholder can take time to download on first access."""

    def __init__(self, config, text, target):
        super().__init__()
        self.args = config, text, target
        self.error = ""

    def run(self):
        try:
            save_note(*self.args)
        except Exception as error:
            self.error = str(error) or type(error).__name__


class Editor(QPlainTextEdit):
    submit = Signal()
    enter_saves = True

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            mods = event.modifiers() & ~Qt.KeyboardModifier.KeypadModifier
            if mods == Qt.KeyboardModifier.ControlModifier or (
                self.enter_saves and mods == Qt.KeyboardModifier.NoModifier
            ):
                if not event.isAutoRepeat():
                    self.submit.emit()
                event.accept()
                return
        super().keyPressEvent(event)


def tool(name, callback):
    button = QToolButton()
    button.setAccessibleName(name)
    button.setToolTip(name)
    button.setIconSize(QSize(19, 19))
    button.setFixedSize(34, 34)
    button.clicked.connect(callback)
    return button


class NoteWindow(QWidget):
    def __init__(self, config: Options, data: Path):
        super().__init__()
        self.config = config
        self.data = data
        self.draft = data / "draft.json"
        self.target = config.default_note
        self.job: SaveJob | None = None
        self.wayland = QApplication.platformName().startswith("wayland")
        self.setWindowTitle("Quick Note")
        self.setAccessibleName("Hızlı not")
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.hotkey = Hotkey(self.reveal)
        self.timer = QTimer(self, singleShot=True, interval=500)
        self.timer.timeout.connect(self.write_draft)

        frame = QVBoxLayout(self)
        frame.setContentsMargins(18, 14, 18, 22)
        card = QFrame()
        card.setObjectName("card")
        shadow = QGraphicsDropShadowEffect(card)
        shadow.setOffset(0, 5)
        shadow.setBlurRadius(30)
        shadow.setColor(QColor(0, 10, 15, 70))
        card.setGraphicsEffect(shadow)
        frame.addWidget(card)
        content = QVBoxLayout(card)
        content.setContentsMargins(22, 15, 18, 16)
        content.setSpacing(12)

        top = QHBoxLayout()
        top.setSpacing(5)
        mark = QLabel()
        mark.setPixmap(logo(28).pixmap(QSize(28, 28)))
        top.addWidget(mark)
        top.addSpacing(5)
        title = QLabel("Hızlı not")
        title.setObjectName("brand")
        top.addWidget(title)
        top.addStretch()
        self.status = hint("")
        self.status.setWordWrap(False)
        top.addWidget(self.status)
        self.prefs = tool("Ayarlar (Ctrl+,)", self.settings)
        self.close_button = tool("Gizle (Esc)", self.dismiss)
        top.addWidget(self.prefs)
        top.addWidget(self.close_button)
        content.addLayout(top)

        self.editor = Editor()
        self.editor.setAccessibleName("Not metni")
        self.editor.setPlaceholderText("Aklında ne var?")
        self.editor.setTabChangesFocus(True)
        self.editor.setFrameShape(QFrame.Shape.NoFrame)
        self.editor.document().setDocumentMargin(2)
        self.editor.submit.connect(self.save)
        content.addWidget(self.editor, 1)
        rule = QFrame()
        rule.setObjectName("rule")
        rule.setFixedHeight(1)
        content.addWidget(rule)
        footer = QHBoxLayout()
        footer.setSpacing(10)
        self.folder = QPushButton()
        self.folder.setObjectName("folder")
        self.folder.setIconSize(QSize(17, 17))
        self.folder.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.folder.clicked.connect(self.pick_note)
        footer.addWidget(self.folder)
        footer.addStretch()
        self.help = hint("Shift+Enter  ·  Yeni satır")
        self.help.setWordWrap(False)
        footer.addWidget(self.help)
        footer.addSpacing(2)
        self.submit = QPushButton("Kaydet")
        self.submit.setObjectName("primary")
        self.submit.setIconSize(QSize(17, 17))
        self.submit.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        self.submit.clicked.connect(self.save)
        footer.addWidget(self.submit)
        content.addLayout(footer)

        for key, callback in [
            ("Esc", self.dismiss),
            ("Ctrl+,", self.settings),
            ("Ctrl+O", self.open_folder),
            ("Ctrl+K", self.pick_note),
            ("Ctrl+S", self.save),
            ("Ctrl+Q", self.quit),
        ]:
            QShortcut(QKeySequence(key), self, callback)
        QWidget.setTabOrder(self.editor, self.folder)
        QWidget.setTabOrder(self.folder, self.submit)
        QWidget.setTabOrder(self.submit, self.prefs)
        QWidget.setTabOrder(self.prefs, self.close_button)
        self.restyle()
        if self.config.drafts and self.draft.exists():
            draft = json.loads(self.draft.read_text(encoding="utf-8"))
            if (
                not isinstance(draft, dict)
                or not isinstance(draft.get("text"), str)
                or not isinstance(draft.get("target"), str)
            ):
                raise ValueError("Taslak dosyası geçersiz.")
            self.target = note_name(draft["target"])
            self.editor.setPlainText(draft["text"])
            self.editor.moveCursor(self.editor.textCursor().MoveOperation.End)
            self.status.setText("Taslak")
        self.editor.textChanged.connect(self.changed)
        QApplication.styleHints().colorSchemeChanged.connect(self.restyle)

    def restyle(self):
        flags = Qt.WindowType.Window | Qt.WindowType.FramelessWindowHint
        if self.config.on_top:
            flags |= Qt.WindowType.WindowStaysOnTopHint
        if self.windowFlags() != flags:
            self.setWindowFlags(flags)
        c = colors(self.config)
        self.setPalette(palette(c))
        self.setStyleSheet(sheet(c))
        self.prefs.setIcon(icon("settings", c.muted))
        self.close_button.setIcon(icon("close", c.muted))
        self.folder.setIcon(icon("note", c.accent))
        self.editor.setPalette(palette(c))
        font = QFont(self.config.family) if self.config.family else QFont(self.font())
        font.setPointSize(self.config.size)
        self.editor.setFont(font)
        self.editor.enter_saves = self.config.enter
        key = "Enter" if self.config.enter else "Ctrl+Enter"
        self.submit.setIcon(icon("enter", c.button_ink))
        self.submit.setText("Kaydet " if self.config.enter else "Kaydet (Ctrl+Enter)")
        self.submit.setIconSize(QSize(17, 17) if self.config.enter else QSize(0, 0))
        self.submit.setToolTip(f"Kaydet ve gizle ({key})")
        self.editor.setAccessibleDescription(
            f"{key} kaydeder. Shift+Enter yeni satır açar. Esc gizler."
        )

    def reveal(self):
        modal = QApplication.activeModalWidget()
        if modal:
            focus(modal)
            return
        screen = QApplication.screenAt(QCursor.pos()) or QApplication.primaryScreen()
        area = screen.availableGeometry()
        width = min(self.config.width, area.width() - 48)
        height = min(max(260, self.editor.fontMetrics().height() * 5 + 152), area.height() - 48)
        self.setFixedSize(width + 36, height + 36)
        self.help.setVisible(width >= 510)
        self.update_target()
        if not self.wayland:
            pos = area.center() - self.rect().center()
            if self.config.position == "Üstte":
                pos.setY(area.top() + 30)
            elif self.config.position == "Sağ altta":
                pos = area.bottomRight() - self.rect().bottomRight()
            self.move(pos)
        focus(self)
        self.editor.setFocus(Qt.FocusReason.ShortcutFocusReason)

    def update_target(self):
        width = self.width() - 36
        label = self.target.removesuffix(".md")
        budget = max(50, width - self.submit.sizeHint().width() - (278 if width >= 510 else 125))
        text = self.folder.fontMetrics().elidedText(label, Qt.TextElideMode.ElideMiddle, budget)
        self.folder.setText(" " + text + "  ▾")
        self.folder.setFixedWidth(
            self.folder.fontMetrics().horizontalAdvance(self.folder.text()) + 42
        )
        self.folder.setToolTip(f"Not seç (Ctrl+K)\n{Path(self.config.folder) / self.target}")
        self.folder.setAccessibleName(f"Not seç, geçerli hedef {self.target}")

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.windowHandle():
            self.windowHandle().startSystemMove()
        super().mousePressEvent(event)

    def changed(self):
        self.status.clear()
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
                self.status.setText("Taslak")
            else:
                self.draft.unlink(missing_ok=True)
            return True
        except OSError:
            self.status.setText("Taslak yazılamadı")
            return False

    def dismiss(self):
        if self.job:
            return
        if not self.editor.toPlainText():
            self.target = self.config.default_note
        if self.write_draft() or not self.config.drafts:
            self.hide()

    def closeEvent(self, event):
        event.ignore()
        self.dismiss()

    def quit(self):
        if self.job:
            self.reveal()
            return
        if self.editor.toPlainText() and (not self.config.drafts or not self.write_draft()):
            self.reveal()
            answer = QMessageBox.question(
                self,
                "Quick Note",
                "Taslak diske kaydedilmedi. Yine de çıkılsın mı?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
                return
        QApplication.quit()

    def save(self):
        if self.job:
            return
        text = self.editor.toPlainText()
        if not text.strip():
            self.status.setText("Notunu yaz")
            self.editor.setFocus()
            return
        self.write_draft()
        self.job = SaveJob(self.config, text, self.target)
        self.job.finished.connect(self.saved)
        self.editor.setReadOnly(True)
        self.status.setText("Kaydediliyor…")
        for widget in (self.submit, self.folder, self.prefs, self.close_button):
            widget.setEnabled(False)
        self.job.start()

    def saved(self):
        if self.job is None:
            return
        error = self.job.error
        self.job.deleteLater()
        self.job = None
        self.editor.setReadOnly(False)
        for widget in (self.submit, self.folder, self.prefs, self.close_button):
            widget.setEnabled(True)
        if error:
            self.status.clear()
            self.write_draft()
            QMessageBox.warning(
                self,
                "Not kaydedilemedi",
                f"Metnin burada duruyor. Notun cihazda erişilebilir olduğunu kontrol et veya başka bir not seç.\n\n{error}",
            )
            self.editor.setFocus()
            return
        self.editor.clear()
        self.target = self.config.default_note
        if not self.write_draft():
            QMessageBox.warning(
                self,
                "Not kaydedildi",
                "Yerel taslak silinemedi. Sonraki açılışta yeniden görünebilir.",
            )
        self.hide()

    def pick_note(self):
        if self.job:
            return
        dialog = NotePicker(self, self.config, self.target)
        if dialog.exec() and dialog.notes.currentItem():
            target = dialog.selected()
            if dialog.default.isChecked():
                config = replace(self.config, default_note=target)
                try:
                    save_options(self.data / "settings.json", config)
                    self.config = config
                except OSError as error:
                    QMessageBox.warning(self, "Varsayılan not değiştirilemedi", str(error))
            self.target = target
            self.update_target()
            self.write_draft()
        dialog.deleteLater()
        self.editor.setFocus()

    def open_folder(self):
        try:
            path = prepare_folder(Path(self.config.folder))
            if not QDesktopServices.openUrl(QUrl.fromLocalFile(str(path))):
                raise OSError(str(path))
        except OSError as error:
            QMessageBox.warning(self, "Klasör açılamadı", str(error))

    def apply_options(self, config, login):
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
        if config.folder != self.config.folder or config.default_note != self.config.default_note:
            self.target = config.default_note
        self.config = config
        self.write_draft()

    def settings(self):
        if self.job or QApplication.activeModalWidget():
            return
        visible = self.isVisible()
        dialog = Settings(self, self.config, self.apply_options)
        if dialog.exec():
            self.restyle()
        dialog.deleteLater()
        if visible:
            self.reveal()
