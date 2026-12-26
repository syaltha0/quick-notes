"""The two rows of controls around the text of the note window."""

from collections.abc import Callable

from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import QHBoxLayout, QLabel

from ..core.i18n import _
from ..core.options import Options
from .capture_button import CaptureButton
from .controls import label, tool
from .style import Colors, icon, logo


class Header(QHBoxLayout):
    """Name, status and the buttons at the top."""

    def __init__(self, peek: Callable, settings: Callable, dismiss: Callable):
        super().__init__()
        self.setSpacing(5)
        self.mark = QLabel()
        self.title = label("", "brand")
        self.badge = label("Nextcloud", "badge")
        self.status = label("", "secondary")
        self.peek = tool("", peek)
        self.prefs = tool("", settings)
        self.close_button = tool("", dismiss)
        self.addWidget(self.mark)
        self.addSpacing(5)
        self.addWidget(self.title)
        self.addSpacing(5)
        self.addWidget(self.badge, 0, Qt.AlignmentFlag.AlignVCenter)
        self.addStretch()
        self.addWidget(self.status)
        for button in (self.peek, self.prefs, self.close_button):
            self.addWidget(button)

    def retranslate(self):
        self.title.setText(_("Quick note"))
        for control, name in (
            (self.peek, _("Look at the note (Ctrl+P)")),
            (self.prefs, _("Settings (Ctrl+,)")),
            (self.close_button, _("Hide (Esc)")),
        ):
            control.setToolTip(name)
            control.setAccessibleName(name)

    def dress(self, c: Colors):
        self.peek.setIcon(icon("eye", c.muted))
        self.prefs.setIcon(icon("settings", c.muted))
        self.close_button.setIcon(icon("close", c.muted))
        self.mark.setPixmap(logo(30, c).pixmap(QSize(30, 30)))

    def arrange(self, room: int, *, remote: bool):
        """Give up the title first, then the symbol. Status and buttons stay whole."""
        left = room - 30 - 3 * 39 - 57 - self.status.sizeHint().width()
        # Ctrl+P still works where the button has no room.
        self.peek.setVisible(left >= -39)
        if left < -39:
            left += 39
        title = self.title.sizeHint().width()
        self.title.setVisible(left >= title)
        self.mark.setVisible(left >= 0)
        self.badge.setVisible(remote and left >= title + self.badge.sizeHint().width() + 12)


class Footer(QHBoxLayout):
    """The target note, a key reminder and the save button."""

    def __init__(self, pick: Callable, save: Callable):
        super().__init__()
        self.setSpacing(10)
        self.folder = CaptureButton()
        self.folder.clicked.connect(pick)
        self.help = label("", "secondary")
        self.submit = CaptureButton(primary=True)
        self.submit.clicked.connect(save)
        self.addWidget(self.folder)
        self.addStretch()
        self.addWidget(self.help)
        self.addSpacing(2)
        self.addWidget(self.submit)

    def dress(self, c: Colors, config: Options):
        self.folder.configure(c, remote=config.remote)
        self.submit.configure(c, ctrl=not config.enter)
        self.submit.set_caption(_("Save"))
        key = "Enter" if config.enter else "Ctrl+Enter"
        self.submit.setToolTip(_("Save and hide ({key})").format(key=key))
        self.help.setText(
            _("Shift+Enter  ·  New line") if config.enter else _("Enter  ·  New line")
        )

    def arrange(self, room: int, *, hints: bool):
        self.submit.set_compact(room < 340 or not hints)
        actions = self.submit.sizeHint().width() + self.folder.sizeHint().width()
        self.help.setVisible(hints and room >= actions + self.help.sizeHint().width() + 56)
