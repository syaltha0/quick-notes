"""Version, updates, links and help."""

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QApplication, QGridLayout, QHBoxLayout, QLabel, QVBoxLayout

from ... import __version__
from ...core.i18n import N_, _
from ...core.log import report
from ...core.updates import REPOSITORY, install_kind
from ..controls import Switch, announce, button, hint, label
from ..style import active_colors, icon, logo
from .page import Page

LINKS = [
    ("code", N_("Source code"), REPOSITORY),
    ("scale", N_("MIT License"), f"{REPOSITORY}/blob/main/LICENSE"),
    ("list", N_("What's new"), f"{REPOSITORY}/blob/main/CHANGELOG.md"),
    ("bug", N_("Report a problem"), f"{REPOSITORY}/issues/new/choose"),
]


class AboutPage(Page):
    title = N_("About")
    glyph = "info"

    def build(self):
        self.updater = self.dialog.updater
        head = QHBoxLayout()
        head.setSpacing(12)
        self.mark = QLabel()
        head.addWidget(self.mark)
        names = QVBoxLayout()
        names.setSpacing(0)
        names.addWidget(label("Quick Notes", "brand"))
        names.addWidget(label(_("Version {version}").format(version=__version__), "secondary"))
        head.addLayout(names)
        head.addStretch()
        self.form.addRow(head)

        self.heading(_("Updates"))
        self.auto = Switch(_("Look for updates once a day"), self.config.updates)
        self.form.addRow(self.auto)
        self.action = button("", self.act)
        self.left(self.action)
        self.status = hint("")
        self.form.addRow(self.status)
        self.updater.changed.connect(self.show_update)
        self.show_update()

        self.heading(_("Links"))
        self.links = []
        for glyph, name, url in LINKS:
            link = button(
                _(name), lambda _checked=False, url=url: QDesktopServices.openUrl(QUrl(url))
            )
            link.setObjectName("link")
            link.setToolTip(url)
            # Qt fixes the icon gap at 4px, so the visible text carries the extra space.
            link.setAccessibleName(link.text())
            link.setText(f" {link.text()}")
            self.links.append((link, glyph))
        self.grid = QGridLayout()
        self.grid.setSpacing(4)
        self.form.addRow(self.grid)
        self.set_narrow(False)

        self.heading(_("Help"))
        self.copy = button(_("Copy report"), self.copy_report)
        self.reset = button(_("Restore defaults"), self.dialog.restore)
        self.left(self.copy)
        self.copied = hint(
            _("Copies version details and the recent log. Your notes are not in it.")
        )
        self.form.addRow(self.copied)
        self.left(self.reset)

    def refresh(self):
        c = active_colors(self)
        self.mark.setPixmap(logo(44, c).pixmap(44, 44))
        for link, glyph in self.links:
            link.setIcon(icon(glyph, c.accent))

    def set_narrow(self, narrow):
        super().set_narrow(narrow)
        columns = 1 if narrow else 2
        for i, (link, _glyph) in enumerate(self.links):
            self.grid.addWidget(
                link, i // columns, i % columns, alignment=Qt.AlignmentFlag.AlignLeft
            )

    def changes(self):
        return {"updates": self.auto.isChecked()}

    def show_update(self):
        updater = self.updater
        text = _("Check now")
        if updater.phase == "available":
            automatic = updater.can_install() and install_kind() != "manual"
            text = _("Update and restart") if automatic else _("Open the download page")
        self.action.setText(text)
        self.action.setEnabled(updater.phase not in ("checking", "downloading", "ready"))
        self.status.setText(updater.describe())
        self.status.setVisible(bool(updater.describe()))
        if updater.phase != "downloading":
            announce(self.status, updater.describe())

    def act(self):
        if self.updater.phase == "available":
            self.updater.install()
        else:
            self.updater.check(asked=True)

    def copy_report(self):
        QApplication.clipboard().setText(report(self.dialog.data, self.config))
        self.copied.setText(_("Copied. Paste it into your bug report."))
        announce(self.copied, self.copied.text())
