"""A number with two real buttons, which show that they are being pressed."""

from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import QSpinBox, QToolButton

from ..core.i18n import _
from .style import Colors, icon

BUTTON = 28


class NumberBox(QSpinBox):
    def __init__(self, value: int, low: int, high: int, unit: str, step: int = 1):
        super().__init__()
        self.setObjectName("number")
        self.setButtonSymbols(QSpinBox.ButtonSymbols.NoButtons)
        self.setRange(low, high)
        self.setSingleStep(step)
        self.setSuffix(unit)
        self.setValue(value)
        self.theme: Colors | None = None
        self.less = self.add_button(_("Less"), self.stepDown)
        self.more = self.add_button(_("More"), self.stepUp)
        self.valueChanged.connect(self.show_limits)
        self.show_limits()

    def add_button(self, name: str, action) -> QToolButton:
        button = QToolButton(self)
        button.setObjectName("step")
        button.setAccessibleName(name)
        button.setToolTip(name)
        button.setIconSize(QSize(16, 16))
        button.setFixedSize(BUTTON, BUTTON)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        # The arrow keys already do the same, so Tab goes on to the next row.
        button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        button.setAutoRepeat(True)
        button.setAutoRepeatDelay(350)
        button.setAutoRepeatInterval(60)
        button.clicked.connect(action)
        button.pressed.connect(self.paint_buttons)
        button.released.connect(self.paint_buttons)
        return button

    def set_colors(self, theme: Colors) -> None:
        self.theme = theme
        self.paint_buttons()

    def paint_buttons(self) -> None:
        """The sign turns light on the filled button while it is held."""
        c = self.theme
        if c:
            for button, glyph in ((self.less, "minus"), (self.more, "plus")):
                tint = c.button_ink if button.isDown() else c.ink if button.isEnabled() else c.line
                button.setIcon(icon(glyph, tint))

    def show_limits(self) -> None:
        self.less.setEnabled(self.value() > self.minimum())
        self.more.setEnabled(self.value() < self.maximum())
        self.paint_buttons()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        top = (self.height() - BUTTON) // 2
        self.more.move(self.width() - BUTTON - 5, top)
        self.less.move(self.width() - 2 * BUTTON - 9, top)
