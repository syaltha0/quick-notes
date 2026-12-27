"""The settings pages that only hold a few plain choices."""

from dataclasses import replace
from datetime import datetime

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QComboBox,
    QFontComboBox,
    QSizePolicy,
)

from ...core.i18n import N_, _
from ...core.notes import format_entry, join_entry
from ...core.options import CHOICES, RANGES
from ...system.desktop import starts_at_login
from ..controls import Segments, Switch, button, hint, label
from ..fonts import FAMILY, chosen
from ..screen_sketch import ScreenSketch
from ..style import ACCENT_NAMES, active_colors
from ..swatches import FontPreview, Swatches
from .page import Page, combo, number


class FormatPage(Page):
    """The format of entries, for all notes or for a single one."""

    def build(self):
        config = self.config
        self.sample = label("", "sample", True)
        self.sample.setAccessibleName(_("Example"))
        self.fixed.addWidget(self.sample)

        def choice(name, text):
            return self.field(text, Segments(CHOICES[name], getattr(config, name), text))

        self.heading(_("Format"))
        self.entry = choice("entry", _("Save entries as"))
        self.gap = choice("gap", _("Between entries"))
        self.insert = choice("insert", _("Add entries to the"))
        self.heading(_("Date and time"))
        self.stamp = choice("stamp", _("Add the time"))
        self.stamp_place = choice("stamp_place", _("Time goes on"))
        self.date_format = choice("date_format", _("Date format"))
        clock = "12" if config.clock12 else "24"
        self.clock = self.field(
            _("Clock"), Segments({"24": _("24-hour"), "12": _("12-hour")}, clock, _("Clock"))
        )
        for control in self.findChildren(Segments):
            control.changed.connect(self.show_sample)
        self.show_sample()

    def changes(self):
        return {
            "entry": self.entry.value(),
            "stamp": self.stamp.value(),
            "stamp_place": self.stamp_place.value(),
            "date_format": self.date_format.value(),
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
        self.show_row(self.stamp_place, config.stamp != "off")
        self.show_row(self.clock, config.stamp != "off")
        self.show_row(self.date_format, config.stamp == "datetime")


class EntriesPage(FormatPage):
    title = N_("Entries")
    glyph = "pen"

    def build(self):
        super().build()
        self.bare(
            hint(_("For a single note, press Ctrl+K in the note window and open “Note settings”."))
        )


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
        self.family.setCurrentFont(chosen(config.family))
        self.family.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
        )
        self.size_box = number("size", config.size, " pt")
        self.corners = number("corners", config.corners, " px", 2)
        self.opacity = number("opacity", config.opacity, " %", 5)
        self.fixed.addWidget(self.preview)
        self.heading(_("Theme"))
        self.form.addRow(self.theme)
        self.accent_title = label("", wrap=True)
        self.form.addRow(self.accent_title)
        self.form.addRow(self.accent)
        self.heading(_("Text and shape"))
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
        family = self.family.currentFont().family()
        return {
            "theme": self.theme.value(),
            "accent": self.accent.value(),
            # An untouched choice follows the app, also when its font changes one day.
            "family": "" if family == FAMILY else family,
            "size": self.size_box.value(),
            "corners": self.corners.value(),
            "opacity": self.opacity.value(),
        }

    def refresh(self):
        c = active_colors(self)
        for control in (self.accent, self.accent_title):
            self.show_row(control, not c.contrast)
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
        self.show_hints = Switch(_("Show key reminders in the note window"), config.hints)
        self.sketch = ScreenSketch(self.dialog.last_spot)
        if not self.dialog.wayland:
            self.fixed.addWidget(self.sketch)
        self.width_box.valueChanged.connect(self.show_sketch)
        self.lines.valueChanged.connect(self.show_sketch)
        self.position.currentIndexChanged.connect(self.show_sketch)
        self.show_sketch()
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
        self.form.addRow(self.show_hints)
        self.form.addRow(hint(_("Hiding never deletes your text. It is there when you come back.")))

    def changes(self):
        return {
            "width": self.width_box.value(),
            "lines": self.lines.value(),
            "position": self.position.currentData(),
            "on_top": self.on_top.isChecked(),
            "hide_on_blur": self.hide_on_blur.isChecked(),
            "hints": self.show_hints.isChecked(),
        }

    def show_sketch(self):
        self.sketch.set_window(
            self.width_box.value(), self.lines.value(), self.position.currentData()
        )


class GeneralPage(Page):
    title = N_("General")
    glyph = "settings"

    def build(self):
        config = self.config
        self.language = combo(CHOICES["language"], config.language)
        self.login = Switch(_("Start in the background when I sign in"), starts_at_login())
        self.notify = Switch(_("Show a notification after saving"), config.notify)
        self.heading(_("Language and startup"))
        self.field(_("Language"), self.language)
        self.form.addRow(self.login)
        self.form.addRow(self.notify)

        low, high = RANGES["scale"]
        sizes = {str(value): f"{value} %" for value in range(low, high + 1, 25)}
        self.scale = combo(sizes, str(config.scale))
        self.animate = Switch(_("Animate the interface"), config.animate)
        self.heading(_("Accessibility"))
        self.field(_("Interface size"), self.scale)
        self.form.addRow(
            hint(_("Scales every button and label. It takes effect when the app starts."))
        )
        self.restart = button(_("Restart now"), self.dialog.restart_app)
        self.left(self.restart)
        self.form.addRow(self.animate)
        self.form.addRow(
            hint(
                _(
                    "Appearance has two high-contrast themes. "
                    "“Automatic” switches to them when your system asks for more contrast."
                )
            )
        )

        self.show_restart()
        self.drafts = Switch(_("Keep drafts on this device"), config.drafts)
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
            "scale": int(self.scale.currentData()),
            "animate": self.animate.isChecked(),
            "drafts": self.drafts.isChecked(),
        }

    def show_restart(self):
        """Offered only while the running size differs from the chosen one."""
        self.restart.setVisible(self.config.scale != self.dialog.note_window.running_scale)
