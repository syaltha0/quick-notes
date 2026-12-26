"""The app's own notification: themed, never takes the focus, and offers one useful action."""

import sys
from collections.abc import Callable

from PySide6.QtCore import QElapsedTimer, QPoint, QPointF, QRect, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QCursor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QApplication, QHBoxLayout, QVBoxLayout, QWidget

from ..core.i18n import _
from ..core.options import Options
from . import motion
from .controls import announce, button, label, tool
from .panel import Surface
from .style import colors, icon, palette, sheet

WIDTH = 340
SHOW_MS = {"saved": 3500, "sent": 3500, "waiting": 6000, "error": 9000, "update": 12000}


def welcome() -> bool:
    """False during games, presentations and quiet hours on Windows."""
    if sys.platform != "win32":
        return True
    import ctypes

    state = ctypes.c_int(5)
    ctypes.windll.shell32.SHQueryUserNotificationState(ctypes.byref(state))
    # 5: accepts notifications, 7: a full-screen Store app that allows them.
    return state.value in (5, 7)


class Mark(QWidget):
    """A round symbol. The check mark draws itself, like a pen would."""

    def __init__(self):
        super().__init__()
        self.setFixedSize(36, 36)
        self.kind = "saved"
        self.theme = colors(Options(""))
        self.progress = 1.0

    def play(self, kind, theme):
        self.kind, self.theme = kind, theme
        motion.animate(self, "draw", self.draw_to, 0.0, 1.0, ms=420)

    def draw_to(self, value):
        self.progress = value
        self.update()

    def paintEvent(self, event):
        c = self.theme
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        size = 34 * (0.7 + 0.3 * min(1.0, self.progress * 2))
        circle = QRectF(18 - size / 2, 18 - size / 2, size, size)
        tint = c.warning if self.kind == "error" else c.accent
        calm = self.kind in ("saved", "sent")
        p.setPen(Qt.PenStyle.NoPen if calm else QPen(QColor(tint), 1.4))
        p.setBrush(QColor(tint if calm else c.soft))
        p.drawEllipse(circle.adjusted(0.7, 0.7, -0.7, -0.7))
        if calm:
            path = QPainterPath(QPointF(11.5, 18.5))
            path.lineTo(16, 23)
            path.lineTo(25, 13.5)
            pen = QPen(QColor(c.button_ink), 2.6)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            drawn = max(0.0, min(1.0, (self.progress - 0.25) / 0.75))
            length = path.length() / pen.widthF()
            if drawn > 0:
                pen.setDashPattern([max(0.01, length * drawn), length * 2])
                p.setPen(pen)
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawPath(path)
        else:
            icon({"waiting": "cloud", "update": "gift"}.get(self.kind, "close"), tint).paint(
                p, QRect(9, 9, 18, 18)
            )
        p.end()


class TimeLeft(QWidget):
    """A thin line that shortens until the notification leaves."""

    def __init__(self):
        super().__init__()
        self.setFixedHeight(3)
        self.part = 1.0
        self.color = "#000000"
        self.track = "#ffffff"

    def show_part(self, part):
        self.part = part
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        for color, width in ((self.track, self.width()), (self.color, self.width() * self.part)):
            p.setBrush(QColor(color))
            p.drawRoundedRect(QRectF(0, 0, width, 3), 1.5, 1.5)
        p.end()


class Toast(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowFlags(
            Qt.WindowType.Tool
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.WindowDoesNotAcceptFocus
            | Qt.WindowType.NoDropShadowWindowHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.surface = Surface(self)
        body = self.surface.body
        left, top, right, bottom = self.surface.shadow
        body.setContentsMargins(left + 14, top + 13, right + 10, bottom + 10)
        body.setSpacing(9)
        row = QHBoxLayout()
        row.setSpacing(12)
        self.mark = Mark()
        row.addWidget(self.mark, 0, Qt.AlignmentFlag.AlignVCenter)
        words = QVBoxLayout()
        words.setSpacing(1)
        self.title = label("", "toastTitle", True)
        self.text = label("", "secondary", True)
        words.addStretch()
        words.addWidget(self.title)
        words.addWidget(self.text)
        words.addStretch()
        row.addLayout(words, 1)
        self.on_open: Callable[[], object] = lambda: None
        self.on_action: Callable[[], object] = lambda: None
        self.action = button("", self.act)
        self.action.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        row.addWidget(self.action, 0, Qt.AlignmentFlag.AlignVCenter)
        self.close_button = tool("", self.dismiss)
        self.close_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.close_button.setIconSize(QSize(14, 14))
        self.close_button.setFixedSize(26, 26)
        row.addWidget(self.close_button, 0, Qt.AlignmentFlag.AlignTop)
        body.addLayout(row)
        self.line = TimeLeft()
        body.addWidget(self.line)
        # The line follows the time that really passed, so a late frame never shows as a jump.
        self.clock = QTimer(self, interval=8, timerType=Qt.TimerType.PreciseTimer)
        self.passed = QElapsedTimer()
        self.clock.timeout.connect(self.tick)
        self.total = self.left = 1

    def present(
        self,
        kind: str,
        title: str,
        text: str,
        config: Options,
        *,
        opens: Callable[[], object] | None = None,
        action: tuple[str, Callable[[], object]] | None = None,
    ):
        """Show a message. A click opens what it is about, the button does one more thing."""
        self.on_open = opens or (lambda: None)
        if action:
            self.on_action = action[1]
        c = colors(config)
        self.setPalette(palette(c))
        self.setStyleSheet(
            sheet(c) + f"QLabel#toastTitle {{ font-size: 14px; font-weight: 600; color: {c.ink}; }}"
        )
        self.surface.set_look(c, min(config.corners, 18))
        self.title.setText(title)
        self.text.setText(text)
        self.action.setText(action[0] if action else "")
        self.action.setVisible(action is not None)
        self.close_button.setToolTip(_("Close"))
        self.close_button.setAccessibleName(_("Close"))
        self.close_button.setIcon(icon("close", c.muted))
        self.line.color, self.line.track = c.accent, c.soft
        self.total = self.left = SHOW_MS[kind]
        self.line.show_part(1.0)
        display = QApplication.screenAt(QCursor.pos()) or QApplication.primaryScreen()
        returning = self.isVisible() and not motion.running(self, "float")
        self.fit(display.availableGeometry())
        if not returning:
            motion.prepare(self)
        self.show()
        if not returning:
            motion.enter(self, offset=QPoint(28, 0))
        self.mark.play(kind, c)
        self.passed.start()
        self.clock.start()
        announce(self, f"{title}. {text}")

    def fit(self, area: QRect):
        motion.stop(self, "float")
        self.setWindowOpacity(1)
        extra = self.surface.extra()
        width = min(WIDTH + extra.width(), area.width())
        margins = self.surface.body.contentsMargins()
        # Measured here, because layouts of a hidden window still hold the previous text.
        room = width - margins.left() - margins.right() - self.mark.width() - 26 - 2 * 12
        if not self.action.isHidden():
            self.action.ensurePolished()
            room -= self.action.sizeHint().width() + 12
        tall = 1
        for words in (self.title, self.text):
            words.ensurePolished()
            words.setMinimumSize(0, 0)
            words.setFixedSize(room, words.heightForWidth(room))
            tall += words.height()
        tall = max(tall, self.mark.height()) + self.surface.body.spacing() + self.line.height()
        self.setFixedSize(width, min(tall + margins.top() + margins.bottom(), area.height()))
        self.move(area.right() + 1 - self.width(), area.bottom() + 1 - self.height())

    def tick(self):
        if self.underMouse():
            # Reading or reaching for a button takes as long as it takes.
            self.left = self.total
        else:
            self.left -= self.passed.elapsed()
        self.passed.restart()
        self.line.show_part(max(0.0, self.left / self.total))
        if self.left <= 0:
            self.dismiss()

    def dismiss(self):
        self.clock.stop()
        motion.leave(self, self.hide, offset=QPoint(28, 0))

    def act(self):
        self.dismiss()
        self.on_action()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.rect().contains(
            event.position().toPoint()
        ):
            self.dismiss()
            self.on_open()
        super().mouseReleaseEvent(event)
