from dataclasses import replace
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QEvent, QSize, Qt, Slot
from PySide6.QtGui import QFont, QKeySequence
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFontComboBox,
    QFormLayout,
    QHBoxLayout,
    QKeySequenceEdit,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QScrollArea,
    QSizePolicy,
    QSpinBox,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from .appearance import FontPreview, Swatches
from .choices import ChoiceList
from .cloud import CloudError, server_url
from .components import FetchNotes, Panel, Segments, Switch, button, hint, label
from .desktop import WINDOWS, starts_at_login
from .notelist import NoteRow
from .storage import DEFAULT_NOTE, STAMPS, Options, note_name, note_names
from .style import icon


def combo(items, current):
    control = QComboBox()
    control.addItems(list(items))
    control.setCurrentText(current)
    return control


def number(value, low, high, unit):
    control = QSpinBox()
    control.setRange(low, high)
    control.setValue(value)
    control.setSuffix(unit)
    return control


class NotePicker(Panel):
    def __init__(self, parent, config: Options, selected: str):
        super().__init__(parent, "Not seç", "note", 462, 488)
        self.config = config
        self.target = selected
        self.search = QLineEdit()
        self.search.setObjectName("search")
        self.search.setPlaceholderText("Not adı veya klasör ara")
        self.search.setAccessibleName("Not ara")
        self.search.addAction(
            icon("search", self.last_colors.muted), QLineEdit.ActionPosition.LeadingPosition
        )
        self.search.setClearButtonEnabled(True)
        self.root.addWidget(self.search)
        self.content = QStackedWidget()
        self.root.addWidget(self.content, 1)
        self.notes = QListWidget()
        self.notes.setObjectName("notes")
        self.notes.setAccessibleName("Eklenecek not")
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
        self.retry = button("Yeniden dene", self.fetch_notes)
        blank.addWidget(self.retry, 0, Qt.AlignmentFlag.AlignCenter)
        blank.addStretch()
        self.content.addWidget(self.blank)
        self.default = Switch("Seçimi varsayılan yap")
        self.root.addWidget(self.default)
        row = QHBoxLayout()
        self.count = label("", "secondary")
        row.addWidget(self.count)
        row.addStretch()
        row.addWidget(button("Vazgeç", self.reject))
        self.choose = button("Seç", self.accept_selection, "primary")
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
        self.show_message("Notlar alınıyor…", "Nextcloud", "cloud")
        self.fetch = FetchNotes(self.config)
        self.fetch.finished.connect(self.populate)
        self.fetch.start()

    @Slot(list, str)
    def populate(self, names, error):
        if error:
            self.show_message("Notlar alınamadı", error, "cloud", retry=True)
            return
        self.search.setEnabled(True)
        self.notes.clear()
        self.notes.setUpdatesEnabled(False)
        for name in dict.fromkeys([self.config.default_note, self.target, *names]):
            default = name == self.config.default_note
            title = name.removesuffix(".md")
            item = QListWidgetItem(title + ("   ·   Varsayılan" if default else ""), self.notes)
            item.setData(Qt.ItemDataRole.UserRole, name)
            item.setToolTip(name)
        self.notes.setUpdatesEnabled(True)
        self.filter_notes(self.search.text())
        self.search.setFocus()

    def eventFilter(self, obj, event):
        if (
            obj is self.search
            and event.type() == QEvent.Type.KeyPress
            and event.key() in (Qt.Key.Key_Down, Qt.Key.Key_Up)
        ):
            self.notes.setFocus()
            self.notes.keyPressEvent(event)
            return True
        return super().eventFilter(obj, event)

    def filter_notes(self, query):
        query_key = query.casefold().replace("\u0307", "")
        matches = []
        preferred = None
        for i in range(self.notes.count()):
            item = self.notes.item(i)
            name = item.data(Qt.ItemDataRole.UserRole)
            match = query_key in name.casefold().replace("\u0307", "")
            item.setHidden(not match)
            if match:
                matches.append(i)
                if name == self.target and not query:
                    preferred = i
        self.notes.setCurrentRow(
            preferred if preferred is not None else (matches[0] if matches else -1)
        )
        self.count.setText(f"{len(matches)} not")
        if not matches:
            self.show_message("Eşleşen not yok", "Başka bir not veya klasör adı dene.", "search")
            return
        self.content.setCurrentWidget(self.notes)
        self.choose.setEnabled(True)
        self.default.setEnabled(True)
        self.notes.scrollToItem(self.notes.currentItem())

    def accept_selection(self):
        if self.choose.isEnabled() and self.notes.currentItem():
            self.accept()

    def selected(self):
        return self.notes.currentItem().data(Qt.ItemDataRole.UserRole)


class Settings(Panel):
    def __init__(self, parent, config: Options, apply):
        super().__init__(parent, "Ayarlar", "settings", 566, 604)
        self.config = config
        self.apply_config = apply
        self.tabs = Segments(["Notlar", "Görünüm", "Kısayollar", "Genel"])
        self.root.addWidget(self.tabs)
        self.pages = QStackedWidget()
        self.root.addWidget(self.pages, 1)
        self.tabs.changed.connect(self.pages.setCurrentIndex)

        notes = self.page()
        self.mode = Segments(["Yerel klasör", "Nextcloud API"], int(config.remote))
        self.mode.setObjectName("destinations")
        row = self.mode.layout()
        assert row is not None
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(10)
        for control in self.mode.group.buttons():
            control.setObjectName("destination")
            control.setIconSize(QSize(19, 19))
            # Qt fixes the icon gap at 4px, so the visible text carries the extra space.
            control.setAccessibleName(control.text())
            control.setText(f" {control.text()}")
        notes.addRow(self.mode)
        self.local = QWidget()
        local = QVBoxLayout(self.local)
        local.setContentsMargins(0, 0, 0, 0)
        local.setSpacing(9)
        local.addSpacing(5)
        location = QHBoxLayout()
        location.addWidget(label("Not klasörü", "field"))
        location.addStretch()
        self.file_count = label("", "secondary")
        location.addWidget(self.file_count)
        local.addLayout(location)
        self.path = QLineEdit(config.folder)
        self.path.setAccessibleName("Not klasörü")
        self.path.setToolTip(config.folder)
        row = QHBoxLayout()
        row.addWidget(self.path)
        row.addWidget(button("Göz at…", self.browse))
        local.addLayout(row)
        local.addWidget(
            hint("Eşitlemek için Nextcloud veya başka bir bulut uygulamasının klasörünü seç.")
        )
        notes.addRow(self.local)

        self.cloud = QWidget()
        cloud = QFormLayout(self.cloud)
        self.form_style(cloud)
        self.server = QLineEdit(config.server)
        self.server.setPlaceholderText("https://bulut.ornek.com")
        self.username = QLineEdit(config.username)
        self.password = QLineEdit()
        self.password.setEchoMode(QLineEdit.EchoMode.Password)
        self.password.setPlaceholderText(
            "Kayıtlı parolayı kullan" if config.server else "Uygulama parolası"
        )
        cloud.addRow("Sunucu", self.server)
        cloud.addRow("Kullanıcı adı", self.username)
        cloud.addRow("Uygulama parolası", self.password)
        cloud.addRow(
            hint(
                "Nextcloud → Kişisel ayarlar → Güvenlik bölümünde bir uygulama parolası oluştur. Parola bu cihazın kasasında saklanır."
            )
        )
        self.test = button("Bağlantıyı sına", self.probe)
        self.connection = hint("")
        line = QHBoxLayout()
        line.addWidget(self.test)
        line.addWidget(self.connection, 1)
        cloud.addRow(line)
        notes.addRow(self.cloud)
        self.default_note = QComboBox()
        self.default_note.setEditable(True)
        self.default_note.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.default_note.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
        )
        self.default_note.setEditText(config.default_note)
        default_label = label("Varsayılan not", "field")
        default_label.setBuddy(self.default_note)
        default_label.setContentsMargins(0, 8, 0, 0)
        self.default_note.setAccessibleName("Varsayılan not")
        notes.addRow(default_label)
        notes.addRow(self.default_note)
        notes.addRow(
            hint("Bir not seç veya yeni bir ad yaz. Kayıtlar arasında bir boş satır bırakılır.")
        )
        self.mode.changed.connect(self.change_mode)
        self.path.editingFinished.connect(self.reload_notes)
        for field in (self.server, self.username, self.password):
            field.textChanged.connect(self.credentials_changed)
        self.change_mode()

        appearance = self.page()
        self.theme = Swatches(config.theme, themes=True)
        self.accent = Swatches(config.accent)
        self.family = QFontComboBox()
        self.family.setCurrentFont(QFont(config.family) if config.family else parent.font())
        self.family.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
        )
        self.size_box = number(config.size, 10, 32, " pt")
        self.width_box = number(config.width, 440, 960, " px")
        self.width_box.setSingleStep(20)
        self.position = combo(["Ortada", "Üstte", "Sağ altta"], config.position)
        for choice in (self.default_note, self.family, self.position):
            ChoiceList(choice, self)
        self.preview = FontPreview("Aklında ne var?")
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview.setMinimumHeight(62)
        self.preview.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        appearance.addRow(self.preview)
        appearance.addRow(self.theme)
        accent_row = QHBoxLayout()
        accent_row.addWidget(self.accent)
        self.accent_name = hint("")
        self.accent_name.setWordWrap(False)
        accent_row.addWidget(self.accent_name)
        accent_row.addStretch()
        appearance.addRow("Vurgu rengi", accent_row)
        appearance.addRow("Yazı tipi", self.family)
        appearance.addRow("Yazı boyutu", self.size_box)
        appearance.addRow("Pencere genişliği", self.width_box)
        if not parent.wayland:
            appearance.addRow("Ekrandaki konum", self.position)

        keyboard = self.page()
        self.key = QKeySequenceEdit(QKeySequence(config.hotkey))
        self.key.setMaximumSequenceLength(1)
        if WINDOWS:
            keyboard.addRow("Hızlı notu aç", self.key)
            keyboard.addRow(hint("Kutuyu seçip kullanmak istediğin tuşlara birlikte bas."))
        else:
            keyboard.addRow(
                hint("Masaüstünün kısayol ayarlarında Quick Note başlatıcısına tuş ata.")
            )
        self.enter = Segments(["Enter", "Ctrl+Enter"], int(not config.enter))
        enter_label = label("Kaydet ve gizle")
        enter_label.setMinimumHeight(self.enter.sizeHint().height())
        keyboard.addRow(enter_label, self.enter)
        for name, key in [
            ("Yeni satır", "Shift+Enter"),
            ("Gizle", "Esc"),
            ("Ayarlar", "Ctrl+,"),
            ("Not seç", "Ctrl+K"),
            ("Notları aç", "Ctrl+O"),
            ("Kaydet", "Ctrl+S"),
        ]:
            row = QHBoxLayout()
            row.addWidget(label(name))
            row.addStretch()
            row.addWidget(label(key, "keycap"))
            keyboard.addRow(row)

        general = self.page()
        self.login = Switch("Oturum açıldığında arka planda başlat", starts_at_login())
        self.on_top = Switch("Not penceresini üstte tut", config.on_top)
        self.drafts = Switch("Taslağı bu cihazda sakla", config.drafts)
        general.addRow(label("Notun başına ekle", "field"))
        self.stamp = Segments(list(STAMPS), list(STAMPS).index(config.stamp))
        self.stamp.setAccessibleName("Notun başına ekle")
        general.addRow(self.stamp)
        self.stamp_hint = hint("")
        general.addRow(self.stamp_hint)
        self.stamp.changed.connect(self.show_stamp)
        self.show_stamp()
        startup = label("Başlangıç ve pencere", "field")
        startup.setContentsMargins(0, 14, 0, 0)
        general.addRow(startup)
        general.addRow(self.login)
        general.addRow(self.on_top)
        privacy = label("Gizlilik", "field")
        privacy.setContentsMargins(0, 14, 0, 0)
        general.addRow(privacy)
        general.addRow(self.drafts)
        general.addRow(
            hint(
                "Esc pencereyi gizler. Taslak kaydı kapalıysa metin yalnızca uygulama açıkken korunur."
            )
        )

        row = QHBoxLayout()
        self.error = hint("")
        row.addWidget(self.error, 1)
        row.addWidget(button("Vazgeç", self.reject))
        self.save = button("Uygula", self.submit, "primary")
        self.save.setDefault(True)
        row.addWidget(self.save)
        self.root.addLayout(row)
        self.theme.currentIndexChanged.connect(self.refresh)
        self.accent.currentIndexChanged.connect(self.refresh)
        self.family.currentFontChanged.connect(self.refresh)
        self.size_box.valueChanged.connect(self.refresh)
        self.fetch = None
        self.refresh()

    def show_stamp(self):
        pattern = STAMPS[list(STAMPS)[self.stamp.currentIndex()]]
        self.stamp_hint.setText(
            f"Metnin üstündeki satıra yazılır. Örnek: {datetime.now().strftime(pattern)}"
            if pattern
            else "Not, yazdığın gibi eklenir."
        )

    def form_style(self, form):
        form.setContentsMargins(0, 0, 0, 0)
        form.setSpacing(10)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)

    def page(self):
        scroll = QScrollArea()
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        scroll.setWidgetResizable(True)
        content = QWidget()
        content.setObjectName("page")
        form = QFormLayout(content)
        self.form_style(form)
        form.setContentsMargins(3, 5, 9, 5)
        scroll.setWidget(content)
        self.pages.addWidget(scroll)
        return form

    def change_mode(self):
        remote = bool(self.mode.currentIndex())
        if hasattr(self, "error"):
            self.error.clear()
        self.connection.clear()
        self.local.setVisible(not remote)
        self.cloud.setVisible(remote)
        self.reload_notes()

    def credentials_changed(self):
        self.connection.clear()
        self.reload_notes()

    def reload_notes(self):
        folder = Path(self.path.text().strip())
        self.path.setToolTip(str(folder))
        names = note_names(folder) if not self.mode.currentIndex() and folder.is_absolute() else []
        self.file_count.setText(f"{len(names)} not" if names else "")
        self.fill_names(names)

    def fill_names(self, names):
        current = self.default_note.currentText()
        self.default_note.clear()
        self.default_note.addItems(list(dict.fromkeys([DEFAULT_NOTE, *names])))
        index = self.default_note.findText(current)
        self.default_note.setCurrentIndex(index)
        if index < 0:
            self.default_note.setEditText(current)

    def browse(self):
        path = QFileDialog.getExistingDirectory(self, "Not klasörünü seç", self.path.text())
        if path:
            self.path.setText(path)
            self.reload_notes()

    def options(self):
        remote = bool(self.mode.currentIndex())
        return replace(
            self.config,
            folder=self.config.folder
            if remote
            else str(Path(self.path.text().strip()).expanduser()),
            hotkey=self.key.keySequence().toString() if WINDOWS else self.config.hotkey,
            theme=self.theme.currentText(),
            accent=self.accent.currentText(),
            family=self.family.currentFont().family(),
            size=self.size_box.value(),
            width=self.width_box.value(),
            position=self.position.currentText(),
            drafts=self.drafts.isChecked(),
            on_top=self.on_top.isChecked(),
            enter=self.enter.currentIndex() == 0,
            stamp=list(STAMPS)[self.stamp.currentIndex()],
            default_note=note_name(self.default_note.currentText(), remote=remote),
            remote=remote,
            server=server_url(self.server.text()) if remote else self.config.server,
            username=self.username.text().strip() if remote else self.config.username,
        )

    def refresh(self):
        config = replace(
            self.config, theme=self.theme.currentText(), accent=self.accent.currentText()
        )
        c = self.recolor(config)
        self.mode.group.button(0).setIcon(icon("folder", c.accent))
        self.mode.group.button(1).setIcon(icon("cloud", c.accent))
        self.error.setStyleSheet(f"color: {c.warning};")
        self.accent.setEnabled(config.theme != "Yüksek kontrast")
        self.accent.setVisible(self.accent.isEnabled())
        self.preview.setFont(QFont(self.family.currentFont().family(), self.size_box.value()))
        self.preview.setStyleSheet(
            f"font-size: {self.size_box.value()}pt; color: {c.accent}; background: {c.soft}; border-radius: 12px;"
        )
        self.accent_name.setText(
            config.accent if self.accent.isEnabled() else "Sarı · Yüksek kontrast"
        )

    def probe(self):
        self.connect_cloud(False)

    def connection_status(self, text, *, error=False):
        c = self.last_colors
        self.connection.setStyleSheet(f"color: {c.warning if error else c.accent};")
        self.connection.setText(text)
        if error:
            page = self.pages.widget(0)
            if isinstance(page, QScrollArea):
                page.ensureWidgetVisible(self.connection)

    def reject(self):
        if self.fetch and self.fetch.remember:
            return
        super().reject()

    def connect_cloud(self, remember):
        if self.fetch:
            return
        try:
            config = self.options()
            if not config.username:
                raise CloudError("Kullanıcı adını gir.")
        except (ValueError, CloudError, RuntimeError) as error:
            self.connection_status(str(error), error=True)
            return
        self.error.clear()
        self.connection_status("Bağlanıyor…")
        self.pages.setEnabled(False)
        self.save.setEnabled(False)
        self.fetch = FetchNotes(config, self.password.text(), remember)
        self.fetch.finished.connect(self.connected)
        self.fetch.start()

    @Slot(list, str)
    def connected(self, names, error):
        job = self.fetch
        self.fetch = None
        self.pages.setEnabled(True)
        self.save.setEnabled(True)
        if error:
            self.tabs.setCurrentIndex(0)
            self.connection_status(error, error=True)
            return
        self.connection_status(f"Bağlandı · {len(names)} not")
        self.fill_names(names)
        if job and job.remember:
            self.commit(job.config)

    def commit(self, config):
        try:
            self.apply_config(config, self.login.isChecked())
        except (OSError, ValueError, RuntimeError) as error:
            self.error.setText(str(error))
            return
        self.accept()

    def submit(self):
        if self.fetch:
            return
        try:
            config = self.options()
            if not config.remote and not Path(config.folder).is_absolute():
                raise ValueError("Notlar için tam bir klasör yolu seç.")
        except (ValueError, CloudError, RuntimeError) as error:
            self.tabs.setCurrentIndex(0)
            self.error.setText(str(error))
            return
        if config.remote and (
            not self.config.remote
            or self.password.text()
            or (config.server, config.username) != (self.config.server, self.config.username)
        ):
            self.tabs.setCurrentIndex(0)
            self.connect_cloud(True)
            return
        self.commit(config)
