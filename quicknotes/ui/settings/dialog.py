"""The settings window: a list of sections, one page each, and the Apply button."""

from collections.abc import Callable
from dataclasses import replace

from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtWidgets import (
    QButtonGroup,
    QComboBox,
    QHBoxLayout,
    QMessageBox,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ...core.i18n import _
from ...core.options import Options, default_options
from ...system.desktop import starts_at_login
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
    """Every change is saved and used at once. The window stays open until it is closed."""

    def __init__(
        self,
        parent,
        config: Options,
        apply: Callable[[Options, bool], None],
        opened: tuple[Options, bool] | None = None,
    ):
        super().__init__(parent, _("Settings"), "settings", 880, 810)
        self.note_window = parent
        self.config = config
        # What "Undo changes" returns to, also after the dialog had to rebuild itself.
        self.opened = opened or (config, starts_at_login())
        self.replacement: Settings | None = None
        self.warned = False
        self.save_timer = QTimer(self, singleShot=True, interval=250)
        self.save_timer.timeout.connect(self.save_now)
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
        for page in self.sections:
            for control in page.findChildren(QWidget):
                page.follow(control)
            page.edited.connect(self.edited)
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
        self.status = hint("")
        row.addWidget(self.status, 1)
        self.revert = button(_("Undo changes"), self.undo_changes)
        row.addWidget(self.revert)
        self.close_text = button(_("Close"), self.reject, "primary")
        row.addWidget(self.close_text)
        self.root.addLayout(row)
        self.show_revert()

    # Sections

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "close_text"):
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

    # Saving

    def edited(self):
        """Wait for a pause, so holding a button does not write the file on every step."""
        self.warned = False
        self.save_timer.start()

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

    def tell(self, text: str, *, error: bool = False):
        c = self.last_colors
        self.status.setStyleSheet(f"color: {c.warning if error else c.muted};")
        self.status.setText(text)
        announce(self.status, text)

    def save_now(self) -> bool:
        """Save what the pages show. False when something on them cannot be used."""
        self.save_timer.stop()
        if self.notes.fetch:
            return True
        try:
            config = self.options()
        except ValueError as error:
            self.tell(str(error), error=True)
            return False
        login = self.general.login.isChecked()
        if config == self.config and login == starts_at_login():
            if self.status.text():
                self.tell("")
            return True
        return self.commit(config, login)

    def commit(self, config: Options, login: bool | None = None) -> bool:
        before = self.config
        if login is None:
            login = self.general.login.isChecked()
        try:
            self.apply_config(config, login)
        except (OSError, ValueError, RuntimeError) as error:
            self.tell(str(error), error=True)
            if config.hotkey != before.hotkey:
                # A shortcut that is taken must not hold back the other changes.
                self.shortcuts.show_key(before.hotkey)
            return False
        self.config = config
        self.general.show_restart()
        self.show_revert()
        self.tell(_("Saved"))
        if config.language != before.language:
            self.rebuild()
        return True

    def show_revert(self):
        self.revert.setVisible((self.config, starts_at_login()) != self.opened)

    def undo_changes(self):
        """Return to the settings from when the window was opened."""
        self.save_timer.stop()
        if self.commit(*self.opened) and self.replacement is None:
            self.rebuild()

    def rebuild(self):
        """Take the place of this dialog with one that shows other values or another language."""
        fresh = Settings(self.note_window, self.config, self.apply_config, self.opened)
        fresh.quiet = True
        fresh.resize(self.size())
        fresh.move(self.pos())
        fresh.show_section(self.pages.currentIndex())
        self.replacement = fresh
        if self.isVisible():
            fresh.show()
        super(Panel, self).done(0)

    def wait(self, active: bool):
        self.pages.setEnabled(not active)
        self.revert.setEnabled(not active)
        self.close_text.setEnabled(not active)

    def reject(self):
        # The password is being stored. Closing now would leave that half done.
        if self.notes.fetch or self.closing:
            return
        if not self.save_now() and not self.warned:
            # Show once what could not be saved. Closing again leaves it behind.
            self.warned = True
            return
        super().reject()

    def restart_app(self):
        if not self.save_now():
            return
        if self.note_window.text_is_safe():
            self.note_window.restart.emit()
        else:
            self.tell(_("Save the text in the note window first."), error=True)

    def restore(self):
        answer = QMessageBox.question(
            self,
            _("Restore defaults"),
            _("Every setting except your notes folder and account returns to its default."),
            QMessageBox.StandardButton.RestoreDefaults | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel,
        )
        if answer == QMessageBox.StandardButton.RestoreDefaults:
            kept = (
                "folder",
                "default_note",
                "note_keys",
                "note_formats",
                "remote",
                "server",
                "username",
                "language",
            )
            config = replace(
                default_options(), **{name: getattr(self.config, name) for name in kept}
            )
            if self.commit(config):
                self.rebuild()


def run_settings(note_window, section: int) -> None:
    """Show the settings until they are closed, also across a dialog that replaces itself."""
    dialog: Settings | None = Settings(note_window, note_window.config, note_window.apply_options)
    dialog.show_section(section)
    while dialog:
        dialog.exec()
        following = dialog.replacement
        dialog.deleteLater()
        dialog = following
