from pathlib import Path

from PySide6.QtCore import QEvent, Qt, QTemporaryDir
from PySide6.QtGui import QFont, QKeySequence
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFontComboBox,
    QFormLayout,
    QHBoxLayout,
    QKeySequenceEdit,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from .desktop import WINDOWS, starts_at_login
from .storage import DEFAULT_NOTE, Options, note_name, note_names
from .style import ACCENTS, THEMES, colors, indicators, palette, sheet


def combo(items, current: str) -> QComboBox:
    control = QComboBox()
    control.addItems(list(items))
    control.setCurrentText(current)
    return control


def number(value: int, low: int, high: int, unit: str) -> QSpinBox:
    control = QSpinBox()
    control.setRange(low, high)
    control.setValue(value)
    control.setSuffix(unit)
    return control


def check(text: str, value: bool) -> QCheckBox:
    control = QCheckBox(text)
    control.setChecked(value)
    return control


def hint(text: str) -> QLabel:
    label = QLabel(text)
    label.setObjectName("secondary")
    label.setWordWrap(True)
    return label


class NotePicker(QDialog):
    def __init__(self, parent, config: Options, selected: str):
        super().__init__(parent)
        self.setWindowTitle("Not seç")
        self.resize(420, 380)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(12)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Notlarda ada göre ara…")
        self.search.setAccessibleName("Not adı ara")
        layout.addWidget(self.search)
        self.notes = QListWidget()
        self.notes.setAccessibleName("Eklenecek not")
        layout.addWidget(self.notes)
        self.empty = hint("Eşleşen not yok.")
        self.empty.hide()
        layout.addWidget(self.empty)
        self.default = check("Seçtiğim notu varsayılan yap", False)
        layout.addWidget(self.default)
        row = QHBoxLayout()
        row.addStretch()
        cancel = QPushButton("Vazgeç")
        cancel.clicked.connect(self.reject)
        row.addWidget(cancel)
        self.choose = QPushButton("Seç")
        self.choose.setObjectName("primary")
        self.choose.setDefault(True)
        self.choose.clicked.connect(self.accept)
        row.addWidget(self.choose)
        layout.addLayout(row)
        names = [config.default_note, selected, *note_names(Path(config.folder))]
        for name in dict.fromkeys(names):
            label = name + ("   ·   Varsayılan" if name == config.default_note else "")
            item = QListWidgetItem(label, self.notes)
            item.setData(Qt.ItemDataRole.UserRole, name)
            item.setToolTip(name)
            if name == selected:
                self.notes.setCurrentItem(item)
        self.notes.itemActivated.connect(self.accept)
        self.search.textChanged.connect(self.filter_notes)
        self.search.returnPressed.connect(self.accept_selection)
        self.search.installEventFilter(self)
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
        first = None
        for i in range(self.notes.count()):
            item = self.notes.item(i)
            match = query.casefold() in item.data(Qt.ItemDataRole.UserRole).casefold()
            item.setHidden(not match)
            if match and first is None:
                first = item
        if first is None:
            self.notes.setCurrentRow(-1)
        else:
            self.notes.setCurrentItem(first)
        self.empty.setVisible(first is None)
        self.choose.setEnabled(first is not None)

    def accept_selection(self):
        if self.choose.isEnabled() and self.notes.currentItem():
            self.accept()

    def selected(self):
        return self.notes.currentItem().data(Qt.ItemDataRole.UserRole)


class Settings(QDialog):
    def __init__(self, parent, config: Options, apply):
        super().__init__(parent)
        self.setWindowTitle("Quick Note · Ayarlar")
        self.setMinimumWidth(480)
        self.apply_config = apply
        self.config = config
        self.images = QTemporaryDir()
        self.last_colors = None
        root = QVBoxLayout(self)
        root.setContentsMargins(20, 16, 20, 20)
        root.setSpacing(18)
        self.tabs = QTabWidget()
        root.addWidget(self.tabs)

        general = self.page("Genel")
        self.path = QLineEdit(config.folder)
        self.path.setAccessibleName("Not klasörü")
        browse = QPushButton("Göz at…")
        browse.clicked.connect(self.browse)
        row = QHBoxLayout()
        row.addWidget(self.path)
        row.addWidget(browse)
        general.addRow("Not klasörü", row)
        general.addRow(
            hint(
                "Eşitlemek için Nextcloud veya benzeri bir uygulamanın bilgisayarındaki klasörünü seç. Önceki notlar taşınmaz."
            )
        )
        self.default_note = QComboBox()
        self.default_note.setEditable(True)
        self.default_note.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.default_note.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
        )
        self.default_note.setEditText(config.default_note)
        self.reload_notes()
        self.path.editingFinished.connect(self.reload_notes)
        general.addRow("Varsayılan not", self.default_note)
        general.addRow(
            hint(
                "Bir not seç veya yeni bir ad yaz. Kayıtlar arada bir boş satır bırakılarak aynı nota eklenir."
            )
        )
        self.drafts = check("Taslağı bu cihazda sakla", config.drafts)
        general.addRow(self.drafts)
        general.addRow(
            hint(
                "Esc pencereyi gizler. Bu seçenek kapalıysa taslak yalnızca uygulama açıkken korunur."
            )
        )
        self.login = check("Oturum açıldığında arka planda başlat", starts_at_login())
        general.addRow(self.login)
        self.on_top = check("Not penceresini üstte tut", config.on_top)
        general.addRow(self.on_top)

        appearance = self.page("Görünüm")
        self.theme = combo([*THEMES, "Sistem"], config.theme)
        self.accent = combo(["Otomatik", *ACCENTS], config.accent)
        self.family = QFontComboBox()
        self.family.setCurrentFont(QFont(config.family) if config.family else parent.font())
        self.size_box = number(config.size, 10, 32, " pt")
        self.width_box = number(config.width, 440, 960, " px")
        self.width_box.setSingleStep(20)
        self.position = combo(["Ortada", "Üstte", "Sağ altta"], config.position)
        appearance.addRow("Tema", self.theme)
        appearance.addRow("Vurgu rengi", self.accent)
        appearance.addRow("Yazı tipi", self.family)
        appearance.addRow("Yazı boyutu", self.size_box)
        appearance.addRow("Pencere genişliği", self.width_box)
        if not parent.wayland:
            appearance.addRow("Ekrandaki konum", self.position)
        self.preview = QLabel("Aklında ne var?")
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview.setMinimumHeight(70)
        appearance.addRow(self.preview)

        keyboard = self.page("Kısayollar")
        self.key = QKeySequenceEdit(QKeySequence(config.hotkey))
        self.key.setMaximumSequenceLength(1)
        if WINDOWS:
            keyboard.addRow("Notu aç", self.key)
            keyboard.addRow(hint("Kutuyu seç ve yeni tuşlara birlikte bas. Örneğin Ctrl+Alt+N."))
        else:
            keyboard.addRow(
                hint(
                    "Masaüstü kısayollarından Quick Note uygulamasına bir tuş ata. KDE Plasma’da Sistem Ayarları → Klavye → Kısayollar bölümünü kullan."
                )
            )
        self.enter = combo(["Enter", "Ctrl+Enter"], "Enter" if config.enter else "Ctrl+Enter")
        keyboard.addRow("Kaydet ve gizle", self.enter)
        for name, key in [
            ("Yeni satır", "Shift+Enter"),
            ("Gizle", "Esc"),
            ("Ayarlar", "Ctrl+,"),
            ("Not seç", "Ctrl+K"),
            ("Not klasörünü aç", "Ctrl+O"),
            ("Kaydet", "Ctrl+S"),
        ]:
            keyboard.addRow(name, QLabel(key))

        buttons = QHBoxLayout()
        buttons.addStretch()
        cancel = QPushButton("Vazgeç")
        cancel.clicked.connect(self.reject)
        buttons.addWidget(cancel)
        save = QPushButton("Uygula")
        save.setObjectName("primary")
        save.setDefault(True)
        save.clicked.connect(self.submit)
        buttons.addWidget(save)
        root.addLayout(buttons)
        self.theme.currentIndexChanged.connect(self.refresh)
        self.accent.currentIndexChanged.connect(self.refresh)
        self.family.currentFontChanged.connect(self.refresh)
        self.size_box.valueChanged.connect(self.refresh)
        self.refresh()

    def page(self, name):
        page = QWidget()
        self.tabs.addTab(page, name)
        layout = QFormLayout(page)
        layout.setContentsMargins(4, 18, 4, 6)
        layout.setSpacing(13)
        layout.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        return layout

    def browse(self):
        path = QFileDialog.getExistingDirectory(self, "Not klasörünü seç", self.path.text())
        if path:
            self.path.setText(path)
            self.reload_notes()

    def reload_notes(self):
        current = self.default_note.currentText()
        folder = Path(self.path.text().strip())
        names = note_names(folder) if folder.is_absolute() else []
        self.default_note.clear()
        self.default_note.addItems(list(dict.fromkeys([DEFAULT_NOTE, *names])))
        self.default_note.setEditText(current)

    def options(self):
        return Options(
            folder=str(Path(self.path.text().strip()).expanduser()),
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
            default_note=self.default_note.currentText(),
        )

    def refresh(self):
        config = self.options()
        c = colors(config)
        if self.last_colors != c:
            self.last_colors = c
            self.setPalette(palette(c))
            extra = indicators(c, self.images.path()) if self.images.isValid() else ""
            self.setStyleSheet(sheet(c) + extra)
        self.accent.setEnabled(config.theme != "Yüksek kontrast")
        self.preview.setFont(QFont(config.family, config.size))
        self.preview.setStyleSheet(f"color: {c.accent}; background: {c.soft}; border-radius: 10px;")

    def submit(self):
        try:
            config = self.options()
            self.default_note.setEditText(note_name(config.default_note))
            config = self.options()
            if not Path(config.folder).is_absolute():
                raise ValueError("Notlar için tam bir klasör yolu seç.")
            self.apply_config(config, self.login.isChecked())
        except (OSError, ValueError, RuntimeError) as error:
            QMessageBox.warning(self, "Ayarlar kaydedilemedi", str(error))
            return
        self.accept()
