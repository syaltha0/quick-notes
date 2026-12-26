from dataclasses import replace
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QSize, Qt, Slot
from PySide6.QtGui import QFont, QKeySequence
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QComboBox,
    QFileDialog,
    QFontComboBox,
    QFormLayout,
    QHBoxLayout,
    QKeySequenceEdit,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSpinBox,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from .. import __version__
from ..core.cloud import CloudError, server_url
from ..core.i18n import N_, _, count_notes
from ..core.log import report
from ..core.names import note_name, note_names
from ..core.notes import format_entry, join_entry
from ..core.options import CHOICES, RANGES, Options, default_options
from ..system.desktop import WINDOWS, starts_at_login
from . import motion
from .choices import ChoiceList
from .controls import Glider, Segments, Switch, announce, button, hint, label
from .jobs import FetchNotes
from .panel import Panel
from .style import ACCENT_NAMES, colors, icon
from .swatches import FontPreview, Swatches

SHORTCUTS = [
    (N_("New line"), "Shift+Enter"),
    (N_("Save"), "Ctrl+S"),
    (N_("Hide"), "Esc"),
    (N_("Choose a note"), "Ctrl+K"),
    (N_("Switch to a recent note"), "Ctrl+1 … 9"),
    (N_("Undo the last save"), "Ctrl+Shift+Z"),
    (N_("Bold, italic"), "Ctrl+B, I"),
    (N_("Checkbox"), "Ctrl+L"),
    (N_("Text size"), "Ctrl  +  −  0"),
    (N_("Open notes"), "Ctrl+O"),
    (N_("Settings"), "Ctrl+,"),
    (N_("Quit"), "Ctrl+Q"),
]


def combo(options: dict[str, str], current: str) -> QComboBox:
    control = QComboBox()
    for key, text in options.items():
        control.addItem(_(text), key)
    control.setCurrentIndex(max(0, control.findData(current)))
    return control


def number(name: str, value: int, unit: str, step: int = 1) -> QSpinBox:
    control = QSpinBox()
    control.setRange(*RANGES[name])
    control.setValue(value)
    control.setSuffix(unit)
    control.setSingleStep(step)
    return control


class Settings(Panel):
    def __init__(self, parent, config: Options, apply):
        super().__init__(parent, _("Settings"), "settings", 712, 588)
        self.config = config
        self.apply_config = apply
        self.data = parent.data
        self.fetch = None
        self.forms: list[QFormLayout] = []
        middle = QHBoxLayout()
        middle.setSpacing(14)
        side = QVBoxLayout()
        side.setSpacing(2)
        self.nav = QButtonGroup(self)
        self.pages = QStackedWidget()
        middle.addLayout(side)
        middle.addWidget(self.pages, 1)
        self.root.addLayout(middle, 1)

        for name, glyph, build in [
            (_("Notes"), "folder", self.notes_page),
            (_("Entries"), "pen", self.entries_page),
            (_("Appearance"), "palette", self.appearance_page),
            (_("Window"), "note", self.window_page),
            (_("Accessibility"), "person", self.accessibility_page),
            (_("Shortcuts"), "keyboard", self.shortcuts_page),
            (_("General"), "settings", self.general_page),
        ]:
            entry = QPushButton(name)
            entry.setObjectName("nav")
            entry.setProperty("glyph", glyph)
            entry.setAccessibleName(name)
            entry.setToolTip(name)
            entry.setCheckable(True)
            entry.setAutoDefault(False)
            entry.setIconSize(QSize(19, 19))
            entry.setCursor(Qt.CursorShape.PointingHandCursor)
            self.nav.addButton(entry, self.pages.count())
            side.addWidget(entry)
            build(self.page())
        side.addStretch()
        self.nav.idToggled.connect(lambda i, checked: self.turn_page(i) if checked else None)
        self.nav.button(0).setChecked(True)
        self.glider = Glider(self.nav, raised=False)
        self.nav.idToggled.connect(self.color_nav)

        row = QHBoxLayout()
        self.error = hint("")
        row.addWidget(self.error, 1)
        row.addWidget(button(_("Cancel"), self.reject))
        self.save = button(_("Apply"), self.submit, "primary")
        self.save.setDefault(True)
        row.addWidget(self.save)
        self.root.addLayout(row)

        for choice in self.findChildren(QComboBox):
            ChoiceList(choice, self)
        self.theme.changed.connect(self.refresh)
        self.accent.changed.connect(self.refresh)
        self.family.currentFontChanged.connect(self.refresh)
        self.size_box.valueChanged.connect(self.refresh)
        self.corners.valueChanged.connect(self.refresh)
        self.change_mode()
        self.show_sample()
        self.refresh()
        self.arrange()

    # Pages

    def page(self):
        scroll = QScrollArea()
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        scroll.setWidgetResizable(True)
        # Page keys still scroll, because controls pass them on to the page.
        scroll.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        content = QWidget()
        content.setObjectName("page")
        form = QFormLayout(content)
        self.form_style(form)
        form.setContentsMargins(3, 3, 8, 5)
        scroll.setWidget(content)
        self.pages.addWidget(scroll)
        return form

    def form_style(self, form):
        self.forms.append(form)
        form.setContentsMargins(0, 0, 0, 0)
        form.setSpacing(10)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)

    def title(self, form, text, *, first=False):
        heading = label(text, "field", True)
        heading.setContentsMargins(0, 0 if first else 10, 0, 0)
        form.addRow(heading)
        return heading

    def field(self, form, text, control):
        caption = label(text)
        caption.setBuddy(control)
        caption.setMinimumWidth(112)
        caption.setMinimumHeight(control.sizeHint().height())
        control.setAccessibleName(text)
        form.addRow(caption, control)
        return control

    def notes_page(self, form):
        config = self.config
        self.mode = Segments(
            {"local": _("Folder"), "remote": "Nextcloud API"},
            "remote" if config.remote else "local",
            _("Where notes are kept"),
            cards=True,
        )
        self.mode.setObjectName("destinations")
        self.mode.row.setContentsMargins(0, 0, 0, 0)
        self.mode.row.setSpacing(10)
        for control in self.mode.group.buttons():
            control.setObjectName("destination")
            control.setIconSize(QSize(19, 19))
            # Qt fixes the icon gap at 4px, so the visible text carries the extra space.
            control.setAccessibleName(control.text())
            control.setText(f" {control.text()}")
        form.addRow(self.mode)

        self.local = QWidget()
        local = QVBoxLayout(self.local)
        local.setContentsMargins(0, 5, 0, 0)
        local.setSpacing(9)
        location = QHBoxLayout()
        location.addWidget(label(_("Notes folder"), "field"))
        location.addStretch()
        self.file_count = label("", "secondary")
        location.addWidget(self.file_count)
        local.addLayout(location)
        self.path = QLineEdit(config.folder)
        self.path.setAccessibleName(_("Notes folder"))
        row = QHBoxLayout()
        row.addWidget(self.path)
        row.addWidget(button(_("Browse…"), self.browse))
        local.addLayout(row)
        local.addWidget(
            hint(_("To sync your notes, pick a folder from Nextcloud or another cloud app."))
        )
        form.addRow(self.local)

        self.cloud = QWidget()
        cloud = QFormLayout(self.cloud)
        self.form_style(cloud)
        self.server = QLineEdit(config.server)
        self.server.setPlaceholderText("https://cloud.example.com")
        self.username = QLineEdit(config.username)
        self.password = QLineEdit()
        self.password.setEchoMode(QLineEdit.EchoMode.Password)
        self.password.setPlaceholderText(_("Use the saved password") if config.server else "")
        self.field(cloud, _("Server"), self.server)
        self.field(cloud, _("Username"), self.username)
        self.field(cloud, _("App password"), self.password)
        cloud.addRow(
            hint(
                _(
                    "Create an app password in Nextcloud under Personal settings → Security. "
                    "It is kept in this device's password vault."
                )
            )
        )
        self.test = button(_("Test the connection"), self.probe)
        self.connection = hint("")
        line = QHBoxLayout()
        line.addWidget(self.test)
        line.addStretch()
        cloud.addRow(line)
        cloud.addRow(self.connection)
        form.addRow(self.cloud)

        self.default_note = QComboBox()
        self.default_note.setEditable(True)
        self.default_note.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.default_note.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
        )
        self.default_note.setEditText(config.default_note)
        self.default_note.setAccessibleName(_("Default note"))
        self.title(form, _("Default note")).setBuddy(self.default_note)
        form.addRow(self.default_note)
        form.addRow(
            hint(
                _(
                    "Pick a note or type a new name. "
                    "Add {date} to the name to start a new note every day."
                )
            )
        )
        self.mode.changed.connect(self.change_mode)
        self.path.editingFinished.connect(self.reload_notes)
        for control in (self.server, self.username, self.password):
            control.textChanged.connect(self.connection.clear)

    def entries_page(self, form):
        self.entries = form
        config = self.config
        self.sample = label("", "sample", True)
        self.sample.setAccessibleName(_("Example"))
        self.title(form, _("Example"), first=True)
        form.addRow(self.sample)
        self.entry = Segments(CHOICES["entry"], config.entry, _("Save entries as"))
        self.stamp = Segments(CHOICES["stamp"], config.stamp, _("Add the time"))
        self.stamp_place = Segments(CHOICES["stamp_place"], config.stamp_place, _("Time goes on"))
        now = datetime(2026, 1, 31)
        self.date_format = combo(
            {key: now.strftime(value) for key, value in CHOICES["date_format"].items()},
            config.date_format,
        )
        self.clock12 = Switch(_("Use a 12-hour clock"), config.clock12)
        self.insert = Segments(CHOICES["insert"], config.insert, _("Add entries to the"))
        self.gap = Segments(CHOICES["gap"], config.gap, _("Between entries"))
        self.field(form, _("Save entries as"), self.entry)
        self.field(form, _("Add the time"), self.stamp)
        self.field(form, _("Time goes on"), self.stamp_place)
        self.field(form, _("Date format"), self.date_format)
        form.addRow(self.clock12)
        self.field(form, _("Add entries to the"), self.insert)
        self.field(form, _("Between entries"), self.gap)
        for control in (self.entry, self.stamp, self.stamp_place, self.insert, self.gap):
            control.changed.connect(self.show_sample)
        self.date_format.currentIndexChanged.connect(self.show_sample)
        self.clock12.toggled.connect(self.show_sample)

    def appearance_page(self, form):
        config = self.config
        parent = self.parentWidget()
        assert parent is not None
        self.preview = FontPreview(_("What's on your mind?"))
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview.setMinimumHeight(58)
        self.preview.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.theme = Swatches(config.theme, themes=True)
        self.accent = Swatches(config.accent)
        self.family = QFontComboBox()
        self.family.setCurrentFont(QFont(config.family) if config.family else parent.font())
        self.family.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
        )
        self.size_box = number("size", config.size, " pt")
        self.corners = number("corners", config.corners, " px", 2)
        self.opacity = number("opacity", config.opacity, " %", 5)
        form.addRow(self.preview)
        form.addRow(self.theme)
        self.accent_title = self.title(form, "")
        form.addRow(self.accent)
        self.field(form, _("Font"), self.family)
        self.field(form, _("Text size"), self.size_box)
        self.field(form, _("Rounded corners"), self.corners)
        self.field(form, _("Opacity"), self.opacity)

    def window_page(self, form):
        config = self.config
        self.width_box = number("width", config.width, " px", 20)
        self.lines = number("lines", config.lines, _(" lines"))
        self.position = combo(CHOICES["position"], config.position)
        self.title(form, _("Size and place"), first=True)
        self.field(form, _("Width"), self.width_box)
        self.field(form, _("Height"), self.lines)
        if self.wayland:
            form.addRow(hint(_("On Wayland, the desktop decides where the window opens.")))
        else:
            self.field(form, _("Position"), self.position)
        self.title(form, _("Behavior"))
        self.on_top = Switch(_("Keep the note window on top"), config.on_top)
        self.hide_on_blur = Switch(_("Hide when I click elsewhere"), config.hide_on_blur)
        form.addRow(self.on_top)
        form.addRow(self.hide_on_blur)
        form.addRow(hint(_("Hiding never deletes your text. It is there when you come back.")))

    def accessibility_page(self, form):
        config = self.config
        steps = range(RANGES["scale"][0], RANGES["scale"][1] + 1, 25)
        self.title(form, _("Readability"), first=True)
        self.scale = self.field(
            form,
            _("Interface size"),
            combo({str(value): f"{value} %" for value in steps}, str(config.scale)),
        )
        form.addRow(hint(_("Scales every button and label. The app restarts to change the size.")))
        form.addRow(
            hint(
                _(
                    "Appearance has two high-contrast themes. "
                    "“Match the system” switches to them when your system asks for more contrast."
                )
            )
        )
        self.title(form, _("Motion and guidance"))
        self.animate = Switch(_("Animate the interface"), config.animate)
        self.show_hints = Switch(_("Show key reminders in the note window"), config.hints)
        form.addRow(self.animate)
        form.addRow(self.show_hints)

    def shortcuts_page(self, form):
        config = self.config
        self.key = QKeySequenceEdit(QKeySequence(config.hotkey))
        self.key.setMaximumSequenceLength(1)
        self.enter = Segments(
            {"enter": "Enter", "ctrl": "Ctrl+Enter"},
            "enter" if config.enter else "ctrl",
            _("Save and hide"),
        )
        if WINDOWS:
            self.field(form, _("Open Quick Notes"), self.key)
            form.addRow(hint(_("Click the box, then press the keys you want.")))
        else:
            form.addRow(hint(_("Assign a key to Quick Notes in your desktop's shortcut settings.")))
        self.field(form, _("Save and hide"), self.enter)
        self.title(form, _("In the note window"))
        for name, key in SHORTCUTS:
            row = QHBoxLayout()
            row.addWidget(label(_(name), wrap=True), 1)
            row.addWidget(label(key, "keycap"))
            form.addRow(row)

    def general_page(self, form):
        config = self.config
        self.language = combo(CHOICES["language"], config.language)
        self.login = Switch(_("Start in the background when I sign in"), starts_at_login())
        self.notify = Switch(_("Show a notification after saving"), config.notify)
        self.drafts = Switch(_("Keep drafts on this device"), config.drafts)
        self.title(form, _("Language and startup"), first=True)
        self.field(form, _("Language"), self.language)
        form.addRow(self.login)
        form.addRow(self.notify)
        self.title(form, _("Privacy"))
        form.addRow(self.drafts)
        form.addRow(
            hint(
                _(
                    "Drafts let unsaved text survive a restart. "
                    "When this is off, text is kept only while the app is open."
                )
            )
        )
        self.title(form, _("About"))
        form.addRow(label(f"Quick Notes {__version__}"))
        for text, action in (
            (_("Copy report"), self.copy_report),
            (_("Restore defaults"), self.restore),
        ):
            row = QHBoxLayout()
            row.addWidget(button(text, action))
            row.addStretch()
            form.addRow(row)
            if action == self.copy_report:
                self.report_hint = hint(
                    _("Copies version details and the recent log. Your notes are not in it.")
                )
                form.addRow(self.report_hint)

    # Behavior

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "save"):
            self.arrange()

    def arrange(self):
        """Collapse the section list to icons when the display is narrow."""
        room = self.width() - self.surface.extra().width()
        compact = room < 690
        entries = self.nav.buttons()
        widest = max(e.fontMetrics().horizontalAdvance(e.toolTip()) for e in entries)
        margins = self.surface.body.contentsMargins()
        # Header, footer and the gaps around them take 74 px plus two layout spacings.
        tall = self.height() - margins.top() - margins.bottom()
        tall = (tall - 78 - 2 * self.surface.body.spacing()) // len(entries) - 2
        for entry in entries:
            entry.setFixedHeight(max(24, min(39, tall)))
            entry.setText("" if compact else f"  {entry.toolTip()}")
            entry.setFixedWidth(41 if compact else round(widest * 1.08) + 58)
        # A very narrow display puts every control below its label.
        policy = QFormLayout.RowWrapPolicy
        for form in self.forms:
            form.setRowWrapPolicy(policy.WrapAllRows if room < 420 else policy.WrapLongRows)
        self.color_nav()

    def color_nav(self):
        c = self.last_colors
        for entry in self.nav.buttons():
            tint = c.accent if entry.isChecked() else c.muted
            entry.setIcon(icon(entry.property("glyph"), tint))

    def turn_page(self, index: int):
        layer = motion.cover(self.pages)
        self.pages.setCurrentIndex(index)
        motion.uncover(layer, 130)

    def show_section(self, index: int):
        self.nav.button(index).setChecked(True)

    def change_mode(self):
        remote = self.mode.value() == "remote"
        if hasattr(self, "error"):
            self.error.clear()
        self.connection.clear()
        self.local.setVisible(not remote)
        self.cloud.setVisible(remote)
        self.reload_notes()

    def reload_notes(self):
        folder = Path(self.path.text().strip())
        self.path.setToolTip(str(folder))
        local = self.mode.value() == "local" and folder.is_absolute()
        names = note_names(folder) if local else []
        self.file_count.setText(count_notes(len(names)) if names else "")
        self.fill_names(names)

    def fill_names(self, names):
        current = self.default_note.currentText()
        self.default_note.clear()
        usual = default_options().default_note
        self.default_note.addItems(list(dict.fromkeys([usual, *names])))
        index = self.default_note.findText(current)
        self.default_note.setCurrentIndex(index)
        if index < 0:
            self.default_note.setEditText(current)

    def browse(self):
        path = QFileDialog.getExistingDirectory(self, _("Notes folder"), self.path.text())
        if path:
            self.path.setText(path)
            self.reload_notes()

    def entry_options(self):
        return replace(
            self.config,
            entry=self.entry.value(),
            stamp=self.stamp.value(),
            stamp_place=self.stamp_place.value(),
            date_format=self.date_format.currentData(),
            clock12=self.clock12.isChecked(),
            insert=self.insert.value(),
            gap=self.gap.value(),
        )

    def show_sample(self):
        config = self.entry_options()
        now = datetime.now().replace(hour=14, minute=5)
        first = format_entry(config, _("Buy milk"), now)
        second = format_entry(config, _("Call Grandma"), now.replace(minute=32))
        text = join_entry(first, second, gap=config.gap, insert=config.insert)
        self.sample.setText(text.rstrip())
        form = self.entries
        form.setRowVisible(self.stamp_place, config.stamp != "off")
        form.setRowVisible(self.clock12, config.stamp != "off")
        form.setRowVisible(self.date_format, config.stamp == "datetime")

    def options(self):
        remote = self.mode.value() == "remote"
        return replace(
            self.entry_options(),
            folder=self.config.folder
            if remote
            else str(Path(self.path.text().strip()).expanduser()),
            language=self.language.currentData(),
            hotkey=self.key.keySequence().toString() if WINDOWS else self.config.hotkey,
            theme=self.theme.value(),
            accent=self.accent.value(),
            family=self.family.currentFont().family(),
            size=self.size_box.value(),
            width=self.width_box.value(),
            lines=self.lines.value(),
            corners=self.corners.value(),
            opacity=self.opacity.value(),
            scale=int(self.scale.currentData()),
            position=self.position.currentData(),
            animate=self.animate.isChecked(),
            hints=self.show_hints.isChecked(),
            drafts=self.drafts.isChecked(),
            on_top=self.on_top.isChecked(),
            hide_on_blur=self.hide_on_blur.isChecked(),
            notify=self.notify.isChecked(),
            enter=self.enter.value() == "enter",
            default_note=note_name(self.default_note.currentText(), remote=remote),
            remote=remote,
            server=server_url(self.server.text()) if remote else self.config.server,
            username=self.username.text().strip() if remote else self.config.username,
        )

    def refresh(self):
        config = replace(
            self.config,
            theme=self.theme.value(),
            accent=self.accent.value(),
            corners=self.corners.value(),
        )
        # Only a new look is worth a fade. Moving a number has to stay immediate.
        changed = colors(config) != self.last_colors
        layer = motion.cover(self) if changed else None
        c = self.recolor(config)
        self.mode.group.button(0).setIcon(icon("folder", c.accent))
        self.mode.group.button(1).setIcon(icon("cloud", c.accent))
        self.color_nav()
        self.error.setStyleSheet(f"color: {c.warning};")
        self.accent.setEnabled(not c.contrast)
        self.accent.setVisible(not c.contrast)
        self.accent_title.setVisible(not c.contrast)
        self.accent_title.setText(_("Accent color") + "  ·  " + _(ACCENT_NAMES[self.accent.key()]))
        self.preview.setFont(QFont(self.family.currentFont().family(), self.size_box.value()))
        self.preview.setStyleSheet(
            f"font-size: {self.size_box.value()}pt; color: {c.accent}; "
            f"background: {c.soft}; border-radius: 12px;"
        )
        picker = self.sender()
        chosen = picker.group.checkedButton() if isinstance(picker, Swatches) else None
        origin = chosen.mapTo(self, chosen.rect().center()) if chosen else None
        motion.uncover(layer, 420, origin)

    def probe(self):
        self.connect_cloud(False)

    def connection_status(self, text, *, error=False):
        c = self.last_colors
        self.connection.setStyleSheet(f"color: {c.warning if error else c.accent};")
        self.connection.setText(text)
        announce(self.connection, text)
        page = self.pages.widget(0)
        if error and isinstance(page, QScrollArea):
            page.ensureWidgetVisible(self.connection)

    def fail(self, message, section=0):
        self.show_section(section)
        self.error.setText(message)
        announce(self.error, message)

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
                raise CloudError(_("Enter your Nextcloud username."))
        except (ValueError, CloudError, RuntimeError) as error:
            self.connection_status(str(error), error=True)
            return
        self.error.clear()
        self.connection_status(_("Connecting…"))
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
            self.show_section(0)
            self.connection_status(error, error=True)
            return
        self.connection_status(f"{_('Connected')} · {count_notes(len(names))}")
        self.fill_names(names)
        if job and job.remember:
            self.commit(job.config)

    def commit(self, config):
        try:
            self.apply_config(config, self.login.isChecked())
        except (OSError, ValueError, RuntimeError) as error:
            self.fail(str(error), self.pages.currentIndex())
            return
        self.accept()

    def copy_report(self):
        QApplication.clipboard().setText(report(self.data, self.config))
        self.report_hint.setText(_("Copied. Paste it into your bug report."))
        announce(self.report_hint, self.report_hint.text())

    def restore(self):
        answer = QMessageBox.question(
            self,
            _("Restore defaults"),
            _("Every setting except your notes folder and account returns to its default."),
            QMessageBox.StandardButton.RestoreDefaults | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel,
        )
        if answer == QMessageBox.StandardButton.RestoreDefaults:
            kept = ("folder", "default_note", "remote", "server", "username", "language")
            self.commit(
                replace(default_options(), **{name: getattr(self.config, name) for name in kept})
            )

    def submit(self):
        if self.fetch:
            return
        try:
            config = self.options()
            if not config.remote and not Path(config.folder).is_absolute():
                raise ValueError(_("Enter the full path of the notes folder."))
        except (ValueError, CloudError, RuntimeError) as error:
            self.fail(str(error))
            return
        if config.remote and (
            not self.config.remote
            or self.password.text()
            or (config.server, config.username) != (self.config.server, self.config.username)
        ):
            self.show_section(0)
            self.connect_cloud(True)
            return
        self.commit(config)
