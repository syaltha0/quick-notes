"""The settings window: a list of sections, one page each, and the Apply button."""

from collections.abc import Callable
from dataclasses import replace

from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import (
    QButtonGroup,
    QComboBox,
    QHBoxLayout,
    QMessageBox,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
)

from ...core.i18n import _
from ...core.options import Options, default_options
from .. import motion
from ..choices import ChoiceList
from ..controls import Glider, announce, button, hint
from ..number_box import NumberBox
from ..panel import Panel
from ..style import colors, icon
from ..swatches import Swatches
from .about import AboutPage
from .notes import NotesPage
from .page import Page
from .pages import (
    AppearancePage,
    EntriesPage,
    GeneralPage,
    WindowPage,
)
from .shortcuts import ShortcutsPage

# The section that shows updates.
ABOUT = 6


class Settings(Panel):
    def __init__(self, parent, config: Options, apply: Callable[[Options, bool], None]):
        super().__init__(parent, _("Settings"), "settings", 880, 750)
        self.config = config
        self.apply_config = apply
        self.data = parent.data
        self.updater = parent.updater
        self.last_spot = parent.state.spot
        self.notes = NotesPage(self)
        self.entries = EntriesPage(self)
        self.appearance = AppearancePage(self)
        self.placement = WindowPage(self)
        self.shortcuts = ShortcutsPage(self)
        self.general = GeneralPage(self)
        self.about = AboutPage(self)
        self.sections: list[Page] = [
            self.notes,
            self.entries,
            self.appearance,
            self.placement,
            self.shortcuts,
            self.general,
            self.about,
        ]
        self.add_sections()
        self.add_buttons()
        for choice in self.findChildren(QComboBox):
            if not isinstance(choice.view(), ChoiceList):
                ChoiceList(choice, self)
        self.notes.working.connect(self.wait)
        self.notes.signed_in.connect(self.commit)
        self.notes.mode.changed.connect(self.error.clear)
        self.appearance.look_changed.connect(self.refresh)
        self.shortcuts.key.keySequenceChanged.connect(
            lambda sequence: self.notes.keys.follow(sequence.toString())
        )
        self.refresh()
        self.arrange()

    def add_sections(self):
        middle = QHBoxLayout()
        middle.setSpacing(18)
        # The title stands above the section names, its symbol above theirs.
        self.header.setContentsMargins(8, 0, 0, 0)
        side = self.side = QVBoxLayout()
        self.nav = QButtonGroup(self)
        self.pages = QStackedWidget()
        middle.addLayout(side)
        middle.addWidget(self.pages, 1)
        self.root.addLayout(middle, 1)
        for page in self.sections:
            name = _(page.title)
            entry = QPushButton(name)
            entry.setObjectName("nav")
            entry.setAccessibleName(name)
            entry.setToolTip(name)
            entry.setCheckable(True)
            entry.setAutoDefault(False)
            entry.setIconSize(QSize(19, 19))
            entry.setCursor(Qt.CursorShape.PointingHandCursor)
            self.nav.addButton(entry, self.pages.addWidget(page))
            side.addWidget(entry)
        side.addStretch()
        self.nav.button(0).setChecked(True)
        self.nav.idToggled.connect(lambda i, checked: self.turn_page(i) if checked else None)
        self.glider = Glider(self.nav, raised=False)

    def add_buttons(self):
        row = QHBoxLayout()
        self.error = hint("")
        row.addWidget(self.error, 1)
        row.addWidget(button(_("Cancel"), self.reject))
        self.save = button(_("Apply"), self.submit, "primary")
        self.save.setDefault(True)
        row.addWidget(self.save)
        self.root.addLayout(row)

    # Sections

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "save"):
            self.arrange()

    def arrange(self):
        """Collapse the section list to icons when the display is narrow."""
        room = self.width() - self.surface.extra().width()
        compact = room < 760
        entries = self.nav.buttons()
        widest = max(e.fontMetrics().horizontalAdvance(e.toolTip()) for e in entries)
        margins = self.surface.body.contentsMargins()
        # Header, footer and the gaps around them take 78 px plus two layout spacings.
        tall = self.height() - margins.top() - margins.bottom()
        tall = (tall - 78 - 2 * self.surface.body.spacing()) // len(entries)
        self.side.setSpacing(2 if tall > 28 else 0)
        tall = max(24, min(42, tall - self.side.spacing()))
        for entry in entries:
            entry.setFixedHeight(tall)
            entry.setText("" if compact else f"  {entry.toolTip()}")
            entry.setFixedWidth(41 if compact else max(178, round(widest * 1.08) + 58))
        for page in self.sections:
            page.set_narrow(room < 460)
        self.color_nav()

    def color_nav(self):
        c = self.last_colors
        for entry, page in zip(self.nav.buttons(), self.sections, strict=True):
            entry.setIcon(icon(page.glyph, c.accent if entry.isChecked() else c.muted))

    def turn_page(self, index: int):
        layer = motion.cover(self.pages)
        self.pages.setCurrentIndex(index)
        self.color_nav()
        motion.uncover(layer, 130)

    def show_section(self, index: int):
        self.nav.button(index).setChecked(True)

    def show_page(self, page: Page):
        self.show_section(self.sections.index(page))

    def refresh(self):
        """Wear the chosen look at once, before it is applied to the app."""
        look = self.appearance.changes()
        config = replace(self.config, **{k: look[k] for k in ("theme", "accent", "corners")})
        # Only new colors are worth a transition. Moving a number has to stay immediate.
        layer = motion.cover(self) if colors(config) != self.last_colors else None
        c = self.recolor(config)
        self.error.setStyleSheet(f"color: {c.warning};")
        self.color_nav()
        for page in self.sections:
            page.refresh()
        for box in self.findChildren(NumberBox):
            box.set_colors(c)
        self.uncover_from_swatch(layer)

    def uncover_from_swatch(self, layer: motion.Cover | None):
        focus = self.focusWidget()
        picker = focus.parentWidget() if focus else None
        chosen = picker.group.checkedButton() if isinstance(picker, Swatches) else None
        origin = chosen.mapTo(self, chosen.rect().center()) if chosen else None
        motion.uncover(layer, 420, origin)

    # Applying

    def options(self) -> Options:
        """Everything the pages show. Raises ValueError and turns to the page at fault."""
        found = {}
        for page in self.sections:
            try:
                found |= page.changes()
            except ValueError:
                self.show_page(page)
                raise
        return replace(self.config, **found)

    def fail(self, message: str):
        self.error.setText(message)
        announce(self.error, message)

    def wait(self, active: bool):
        self.error.clear()
        self.pages.setEnabled(not active)
        self.save.setEnabled(not active)

    def reject(self):
        # The password is being stored. Closing now would leave that half done.
        if not self.notes.signing_in():
            super().reject()

    def submit(self):
        if self.notes.fetch:
            return
        try:
            config = self.options()
        except ValueError as error:
            self.fail(str(error))
            return
        if self.notes.needs_sign_in(config):
            self.show_page(self.notes)
            self.notes.connect_account(config, remember=True)
        else:
            self.commit(config)

    def commit(self, config: Options):
        try:
            self.apply_config(config, self.general.login.isChecked())
        except (OSError, ValueError, RuntimeError) as error:
            self.fail(str(error))
            return
        self.accept()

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
