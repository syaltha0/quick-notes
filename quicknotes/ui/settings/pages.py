"""The settings pages that only hold a few plain choices."""

from dataclasses import replace
from datetime import datetime

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFont, QKeySequence
from PySide6.QtWidgets import (
    QComboBox,
    QFontComboBox,
    QHBoxLayout,
    QKeySequenceEdit,
    QSizePolicy,
)

from ...core.i18n import N_, _
from ...core.notes import format_entry, join_entry
from ...core.options import CHOICES, RANGES
from ...system.desktop import WINDOWS, starts_at_login
from ..controls import Segments, Switch, hint, label
from ..style import ACCENT_NAMES, active_colors
from ..swatches import FontPreview, Swatches
from .page import Page, combo, number


class EntriesPage(Page):
    title = N_("Entries")
    glyph = "pen"

    def build(self):
        config = self.config
        self.sample = label("", "sample", True)
        self.sample.setAccessibleName(_("Example"))
        self.heading(_("Example"))
        self.form.addRow(self.sample)

        def choice(name, text):
            return self.field(text, Segments(CHOICES[name], getattr(config, name), text))

        self.entry = choice("entry", _("Save entries as"))
        self.stamp = choice("stamp", _("Add the time"))
        self.stamp_place = choice("stamp_place", _("Time goes on"))
        self.date_format = self.field(
            _("Date format"), combo(CHOICES["date_format"], config.date_format)
        )
        clock = "12" if config.clock12 else "24"
        self.clock = self.field(
            _("Clock"), Segments({"24": _("24-hour"), "12": _("12-hour")}, clock, _("Clock"))
        )
        self.insert = choice("insert", _("Add entries to the"))
        self.gap = choice("gap", _("Between entries"))
        for control in (
            self.entry,
            self.stamp,
            self.stamp_place,
            self.clock,
            self.insert,
            self.gap,
        ):
            control.changed.connect(self.show_sample)
        self.date_format.currentIndexChanged.connect(self.show_sample)
        self.show_sample()

    def changes(self):
        return {
            "entry": self.entry.value(),
            "stamp": self.stamp.value(),
            "stamp_place": self.stamp_place.value(),
            "date_format": self.date_format.currentData(),
            "clock12": self.clock.value() == "12",
            "insert": self.insert.value(),
            "gap": self.gap.value(),
        }

    def show_sample(self):
        config = replace(self.config, **self.changes())
        now = datetime.now().replace(hour=14, minute=5)
        first = format_entry(config, _("Buy milk"), now)
        second = format_entry(config, _("Call Grandma"), now.replace(minute=32))
        text = join_entry(first, second, gap=config.gap, insert=config.insert)
        self.sample.setText(text.rstrip())
        # Rows without an effect would only raise questions.
        self.form.setRowVisible(self.stamp_place, config.stamp != "off")
        self.form.setRowVisible(self.clock, config.stamp != "off")
        self.form.setRowVisible(self.date_format, config.stamp == "datetime")


class AppearancePage(Page):
    title = N_("Appearance")
    glyph = "palette"
    look_changed = Signal()

    def build(self):
        config = self.config
        self.preview = FontPreview(_("What's on your mind?"))
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview.setMinimumHeight(58)
        self.preview.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.theme = Swatches(config.theme, themes=True)
        self.accent = Swatches(config.accent)
        self.family = QFontComboBox()
        self.family.setCurrentFont(QFont(config.family) if config.family else self.dialog.font())
        self.family.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
        )
        self.size_box = number("size", config.size, " pt")
        self.corners = number("corners", config.corners, " px", 2)
        self.opacity = number("opacity", config.opacity, " %", 5)
        self.form.addRow(self.preview)
        self.form.addRow(self.theme)
        self.accent_title = self.heading("")
        self.form.addRow(self.accent)
        self.field(_("Font"), self.family)
        self.field(_("Text size"), self.size_box)
        self.field(_("Rounded corners"), self.corners)
        self.field(_("Opacity"), self.opacity)
        for changed in (
            self.theme.changed,
            self.accent.changed,
            self.family.currentFontChanged,
            self.size_box.valueChanged,
            self.corners.valueChanged,
        ):
            changed.connect(self.look_changed)

    def changes(self):
        return {
            "theme": self.theme.value(),
            "accent": self.accent.value(),
            "family": self.family.currentFont().family(),
            "size": self.size_box.value(),
            "corners": self.corners.value(),
            "opacity": self.opacity.value(),
        }

    def refresh(self):
        c = active_colors(self)
        for control in (self.accent, self.accent_title):
            control.setVisible(not c.contrast)
        self.accent.setEnabled(not c.contrast)
        self.accent_title.setText(_("Accent color") + "  ·  " + _(ACCENT_NAMES[self.accent.key()]))
        size = self.size_box.value()
        self.preview.setFont(QFont(self.family.currentFont().family(), size))
        self.preview.setStyleSheet(
            f"font-size: {size}pt; color: {c.accent}; background: {c.soft}; border-radius: 12px;"
        )


class WindowPage(Page):
    title = N_("Window")
    glyph = "note"

    def build(self):
        config = self.config
        self.width_box = number("width", config.width, " px", 20)
        self.lines = number("lines", config.lines, _(" lines"))
        self.position = combo(CHOICES["position"], config.position)
        self.on_top = Switch(_("Keep the note window on top"), config.on_top)
        self.hide_on_blur = Switch(_("Hide when I click elsewhere"), config.hide_on_blur)
        self.heading(_("Size and place"))
        self.field(_("Width"), self.width_box)
        self.field(_("Height"), self.lines)
        if self.dialog.wayland:
            self.form.addRow(hint(_("On Wayland, the desktop decides where the window opens.")))
        else:
            self.field(_("Position"), self.position)
        self.heading(_("Behavior"))
        self.form.addRow(self.on_top)
        self.form.addRow(self.hide_on_blur)
        self.form.addRow(hint(_("Hiding never deletes your text. It is there when you come back.")))

    def changes(self):
        return {
            "width": self.width_box.value(),
            "lines": self.lines.value(),
            "position": self.position.currentData(),
            "on_top": self.on_top.isChecked(),
            "hide_on_blur": self.hide_on_blur.isChecked(),
        }


class AccessibilityPage(Page):
    title = N_("Accessibility")
    glyph = "person"

    def build(self):
        config = self.config
        low, high = RANGES["scale"]
        sizes = {str(value): f"{value} %" for value in range(low, high + 1, 25)}
        self.scale = combo(sizes, str(config.scale))
        self.animate = Switch(_("Animate the interface"), config.animate)
        self.show_hints = Switch(_("Show key reminders in the note window"), config.hints)
        self.heading(_("Readability"))
        self.field(_("Interface size"), self.scale)
        self.form.addRow(
            hint(_("Scales every button and label. The app restarts to change the size."))
        )
        self.form.addRow(
            hint(
                _(
                    "Appearance has two high-contrast themes. "
                    "“Match the system” switches to them when your system asks for more contrast."
                )
            )
        )
        self.heading(_("Motion and guidance"))
        self.form.addRow(self.animate)
        self.form.addRow(self.show_hints)

    def changes(self):
        return {
            "scale": int(self.scale.currentData()),
            "animate": self.animate.isChecked(),
            "hints": self.show_hints.isChecked(),
        }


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


class ShortcutsPage(Page):
    title = N_("Shortcuts")
    glyph = "keyboard"

    def build(self):
        config = self.config
        self.key = QKeySequenceEdit(QKeySequence(config.hotkey))
        self.key.setMaximumSequenceLength(1)
        self.enter = Segments(
            {"enter": "Enter", "ctrl": "Ctrl+Enter"},
            "enter" if config.enter else "ctrl",
            _("Save and hide"),
        )
        if WINDOWS:
            self.field(_("Open Quick Notes"), self.key)
            self.form.addRow(hint(_("Click the box, then press the keys you want.")))
        else:
            self.form.addRow(
                hint(_("Assign a key to Quick Notes in your desktop's shortcut settings."))
            )
        self.field(_("Save and hide"), self.enter)
        self.heading(_("In the note window"))
        for name, key in SHORTCUTS:
            row = QHBoxLayout()
            row.addWidget(label(_(name), wrap=True), 1)
            row.addWidget(label(key, "keycap"))
            self.form.addRow(row)

    def changes(self):
        found: dict[str, object] = {"enter": self.enter.value() == "enter"}
        if WINDOWS:
            found["hotkey"] = self.key.keySequence().toString()
        return found


class GeneralPage(Page):
    title = N_("General")
    glyph = "settings"

    def build(self):
        config = self.config
        self.language = combo(CHOICES["language"], config.language)
        self.login = Switch(_("Start in the background when I sign in"), starts_at_login())
        self.notify = Switch(_("Show a notification after saving"), config.notify)
        self.drafts = Switch(_("Keep drafts on this device"), config.drafts)
        self.heading(_("Language and startup"))
        self.field(_("Language"), self.language)
        self.form.addRow(self.login)
        self.form.addRow(self.notify)
        self.heading(_("Privacy"))
        self.form.addRow(self.drafts)
        self.form.addRow(
            hint(
                _(
                    "Drafts let unsaved text survive a restart. "
                    "When this is off, text is kept only while the app is open."
                )
            )
        )

    def changes(self):
        return {
            "language": self.language.currentData(),
            "notify": self.notify.isChecked(),
            "drafts": self.drafts.isChecked(),
        }
