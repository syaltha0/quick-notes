"""Small keyboard-accessible controls shared by every window."""

from PySide6.QtCore import (
    QEvent,
    QObject,
    QRect,
    QRectF,
    QSize,
    Qt,
    Signal,
)
from PySide6.QtGui import (
    QAccessible,
    QAccessibleAnnouncementEvent,
    QColor,
    QPainter,
    QPen,
)
from PySide6.QtWidgets import (
    QBoxLayout,
    QButtonGroup,
    QCheckBox,
    QFrame,
    QLabel,
    QPushButton,
    QSizePolicy,
    QToolButton,
    QWidget,
)

from ..core.i18n import _
from . import motion
from .style import active_colors


class Paragraph(QLabel):
    """Wrapped text that reserves its real height. Nested form layouts guess it too low."""

    def __init__(self, text):
        super().__init__(text)
        self.setWordWrap(True)

    def minimumSizeHint(self):
        return QSize(60, super().minimumSizeHint().height())

    def reserve(self):
        if self.wordWrap():
            # Qt counts the old minimum in, so a shorter text would keep the old height.
            self.setMinimumHeight(0)
            self.setMinimumHeight(self.heightForWidth(self.width()) if self.text() else 0)

    def setText(self, text):
        super().setText(text)
        self.reserve()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.reserve()


class Heading(QLabel):
    """A title of any length. What does not fit is left out in the middle."""

    def __init__(self, text: str):
        super().__init__(text)
        self.full = text
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setObjectName("heading")
        self.setAccessibleName(text)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        shown = self.fontMetrics().elidedText(self.full, Qt.TextElideMode.ElideMiddle, self.width())
        if shown != self.text():
            self.setText(shown)
            self.setToolTip(self.full if shown != self.full else "")


def label(text, role="", wrap=False):
    widget = Paragraph(text) if wrap else QLabel(text)
    widget.setTextFormat(Qt.TextFormat.PlainText)
    widget.setObjectName(role)
    return widget


def hint(text):
    return label(text, "secondary", True)


def button(text, callback, role=""):
    b = QPushButton(text)
    b.setAutoDefault(False)
    b.setObjectName(role)
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    b.clicked.connect(callback)
    return b


def tool(name, callback):
    b = QToolButton()
    b.setAccessibleName(name)
    b.setToolTip(name)
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    b.setIconSize(QSize(19, 19))
    b.setFixedSize(34, 34)
    b.clicked.connect(callback)
    return b


def announce(widget, text):
    """Let screen readers speak a status change that does not move the focus."""
    if text and QAccessible.isActive():
        QAccessible.updateAccessibility(QAccessibleAnnouncementEvent(widget, text))


class Switch(QCheckBox):
    """Native checkbox semantics, a full-row hit target and an inset keyboard focus ring."""

    def __init__(self, text, checked=False):
        super().__init__(text)
        self.setChecked(checked)
        self.keyboard_focus = False
        self.slide = float(checked)
        self.toggled.connect(
            lambda on: motion.animate(self, "slide", self.slide_to, self.slide, float(on), ms=150)
        )
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        policy = QSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        policy.setHeightForWidth(True)
        self.setSizePolicy(policy)

    def slide_to(self, value):
        self.slide = value
        self.update()

    def sizeHint(self):
        return QSize(
            self.fontMetrics().horizontalAdvance(self.text()) + 58,
            max(self.fontMetrics().height() + 14, 38),
        )

    def minimumSizeHint(self):
        return QSize(146, self.sizeHint().height())

    def heightForWidth(self, width):
        box = QRect(0, 0, max(1, width - 58), 1000)
        label = self.fontMetrics().boundingRect(box, Qt.TextFlag.TextWordWrap, self.text())
        return max(self.sizeHint().height(), label.height() + 10)

    def focusInEvent(self, event):
        self.keyboard_focus = event.reason() != Qt.FocusReason.MouseFocusReason
        super().focusInEvent(event)

    def mousePressEvent(self, event):
        self.keyboard_focus = False
        super().mousePressEvent(event)

    def keyPressEvent(self, event):
        self.keyboard_focus = True
        super().keyPressEvent(event)

    def hitButton(self, pos):
        return self.rect().contains(pos)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        c = active_colors(self)
        track = QRectF(self.width() - 45, (self.height() - 22) // 2, 40, 22)
        if not self.isEnabled():
            p.setOpacity(0.6)
        p.setPen(QColor(c.ink))
        p.drawText(
            self.rect().adjusted(0, 0, -58, 0),
            Qt.AlignmentFlag.AlignVCenter | Qt.TextFlag.TextWordWrap,
            self.text(),
        )
        # Position and fill both change, so the state never depends on color alone.
        on = self.slide
        p.setPen(QPen(motion.blend(c.muted, c.accent, on), 1.6))
        p.setBrush(motion.blend(c.paper, c.accent, on))
        p.drawRoundedRect(track.adjusted(0.8, 0.8, -0.8, -0.8), 10.2, 10.2)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(motion.blend(c.muted, c.button_ink, on))
        thumb = 12 + 4 * on
        start, end = track.x() + 5, track.right() - 3 - thumb
        x = start + (end - start) * on
        p.drawEllipse(QRectF(x, track.y() + (22 - thumb) / 2, thumb, thumb))
        if self.hasFocus() and self.keyboard_focus:
            p.setPen(QPen(QColor(c.accent), 1.6))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(track.adjusted(-3, -3, 3, 3), 14, 14)
        p.end()


class FocusWatch(QObject):
    """Mark focus that came from the keyboard. A ring after a mouse click is only noise."""

    KEYBOARD = (
        Qt.FocusReason.TabFocusReason,
        Qt.FocusReason.BacktabFocusReason,
        Qt.FocusReason.ShortcutFocusReason,
    )
    KEEP = (Qt.FocusReason.PopupFocusReason, Qt.FocusReason.ActiveWindowFocusReason)

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Type.FocusIn and event.reason() not in self.KEEP:
            self.mark(obj, event.reason() in self.KEYBOARD)
        elif event.type() == QEvent.Type.KeyPress and obj.hasFocus():
            # Arrow keys move inside a group without a focus reason of their own.
            self.mark(obj, True)
        return False

    @staticmethod
    def mark(widget, active):
        if bool(widget.property("keyboard")) != active:
            widget.setProperty("keyboard", active)
            widget.style().unpolish(widget)
            widget.style().polish(widget)
            widget.update()


def watch_focus(root: QWidget) -> None:
    watch = root.findChild(FocusWatch) or FocusWatch(root)
    for widget in root.findChildren(QWidget):
        if widget.focusPolicy() != Qt.FocusPolicy.NoFocus:
            # Installing the same filter again only moves it to the front.
            widget.installEventFilter(watch)


class Glider(QWidget):
    """The highlight behind the chosen button. It slides to the next choice."""

    def __init__(self, group: QButtonGroup, *, raised: bool):
        self.raised = raised
        self.target = group.checkedButton() or group.buttons()[0]
        super().__init__(self.target.parentWidget())
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        for control in group.buttons():
            control.installEventFilter(self)
        group.buttonToggled.connect(self.follow)
        self.snap()
        self.lower()

    def snap(self):
        motion.stop(self, "glide")
        self.setGeometry(self.target.geometry())

    def follow(self, control, checked):
        if checked:
            self.target = control
            motion.animate(self, "glide", self.setGeometry, self.geometry(), control.geometry())

    def eventFilter(self, obj, event):
        if obj is self.target and event.type() in (QEvent.Type.Move, QEvent.Type.Resize):
            self.snap()
        return False

    def paintEvent(self, event):
        c = active_colors(self)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(QColor(c.line), 1) if self.raised else Qt.PenStyle.NoPen)
        p.setBrush(QColor(c.soft))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 8, 8)
        p.end()


class Segments(QFrame):
    """A row of exclusive choices. It becomes a column when the labels no longer fit."""

    changed = Signal(str)

    def __init__(
        self, options: dict[str, str], current: str, name: str = "", *, cards: bool = False
    ):
        super().__init__()
        self.setObjectName("cards" if cards else "segments")
        self.setAccessibleName(name)
        self.keys = list(options)
        self.group = QButtonGroup(self)
        self.row = QBoxLayout(QBoxLayout.Direction.LeftToRight, self)
        self.row.setContentsMargins(*([0] * 4 if cards else [4] * 4))
        self.row.setSpacing(10 if cards else 3)
        for i, text in enumerate(options.values()):
            control = QPushButton(_(text))
            control.setAutoDefault(False)
            control.setCheckable(True)
            control.setCursor(Qt.CursorShape.PointingHandCursor)
            control.setObjectName("card" if cards else "segment")
            if name:
                control.setAccessibleDescription(name)
            control.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
            self.group.addButton(control, i)
            self.row.addWidget(control, 1)
        self.group.button(self.keys.index(current)).setChecked(True)
        if not cards:
            self.glider = Glider(self.group, raised=True)
        # Arrow keys toggle a button without clicking it.
        self.group.idToggled.connect(
            lambda i, checked: self.changed.emit(self.keys[i]) if checked else None
        )

    def value(self) -> str:
        return self.keys[self.group.checkedId()]

    def set_value(self, key: str):
        self.group.button(self.keys.index(key)).setChecked(True)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        buttons = self.group.buttons()
        widest = max(
            b.fontMetrics().horizontalAdvance(b.text()) * 1.08
            + (0 if b.icon().isNull() else b.iconSize().width() + 4)
            for b in buttons
        )
        stacked = (widest + 18) * len(buttons) + 14 > self.width()
        direction = QBoxLayout.Direction.TopToBottom if stacked else self.row.Direction.LeftToRight
        if self.row.direction() != direction:
            self.row.setDirection(direction)
            self.updateGeometry()
