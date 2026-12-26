"""Footer actions shared by local and remote capture."""

from PySide6.QtCore import QEvent, QPointF, QRect, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QPushButton, QSizePolicy

from . import motion
from .style import Colors, icon


class CaptureButton(QPushButton):
    def __init__(self, primary=False):
        super().__init__()
        self.primary = primary
        self.ctrl = False
        self.compact = False
        self.caption = ""
        self.warmth = 0.0
        self.state = ""
        self.angle = 0
        # A save that takes a moment shows a turning arc instead of the key.
        self.spinner = QTimer(self, interval=16)
        self.spinner.timeout.connect(self.turn)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setSizePolicy(
            QSizePolicy.Policy.Fixed if primary else QSizePolicy.Policy.Maximum,
            QSizePolicy.Policy.Fixed,
        )

    def configure(self, theme: Colors, *, remote=False, ctrl=False):
        self.theme = theme
        self.ctrl = ctrl
        self.glyph = icon("cloud" if remote else "note", theme.accent)
        self.chevron = icon("down", theme.accent)
        self.enter = icon("enter", theme.button_ink)
        self.updateGeometry()
        self.update()

    def set_caption(self, text):
        self.caption = text
        self.setText(text.replace("&", "&&"))
        self.updateGeometry()

    def set_compact(self, compact):
        """Drop the key reminder on displays where the target name needs the space."""
        self.compact = compact
        self.updateGeometry()

    def set_state(self, state):
        """Empty, "busy" while saving, or "done" once the entry is stored."""
        self.state = state
        self.angle = 0
        if state == "busy" and motion.active():
            self.spinner.start()
        else:
            self.spinner.stop()
        self.update()

    def turn(self):
        self.angle = (self.angle + 7) % 360
        self.update()

    def warm(self, value):
        self.warmth = value
        self.update()

    def event(self, event):
        if event.type() in (QEvent.Type.Enter, QEvent.Type.Leave):
            hot = float(event.type() == QEvent.Type.Enter)
            motion.animate(self, "warm", self.warm, self.warmth, hot, ms=130)
        return super().event(event)

    def label_font(self):
        font = QFont(self.font())
        font.setPixelSize(14 if self.primary else 13)
        font.setWeight(QFont.Weight.DemiBold)
        return font

    def sizeHint(self):
        width = QFontMetrics(self.label_font()).horizontalAdvance(self.caption)
        extra = 66
        if self.primary:
            extra = 28 if self.compact else 92 if self.ctrl else 63
        return QSize(width + extra, 38)

    def minimumSizeHint(self):
        return self.sizeHint() if self.primary else QSize(94, 38)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        c = self.theme
        background = QColor(c.accent if self.primary else c.soft)
        hot = 1.0 if self.isDown() else self.warmth
        if self.primary:
            lifted = background.lighter(108) if c.dark else background.darker(110)
            background = motion.blend(background, lifted, hot)
        elif not c.contrast:
            background = motion.blend(background, c.line, hot)
        if not self.isEnabled() and not self.state:
            p.setOpacity(0.55)
        p.setBrush(background)
        p.setPen(QPen(QColor(c.line), 1) if c.contrast else Qt.PenStyle.NoPen)
        area = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        p.drawRoundedRect(area, 10, 10)
        if self.hasFocus():
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(QColor(c.button_ink if self.primary else c.accent), 1.6))
            p.drawRoundedRect(area.adjusted(2, 2, -2, -2), 8, 8)
        p.setFont(self.label_font())
        p.setPen(QColor(c.button_ink if self.primary else c.accent))
        if self.primary:
            p.drawText(
                self.rect().adjusted(14, 0, 0, 0), Qt.AlignmentFlag.AlignVCenter, self.caption
            )
            if self.state:
                self.draw_state(p)
            elif not self.compact:
                self.draw_shortcut(p)
        else:
            self.glyph.paint(p, QRect(11, 10, 18, 18))
            self.chevron.paint(p, QRect(self.width() - 25, 11, 16, 16))
            text_area = self.rect().adjusted(35, 0, -30, 0)
            text = p.fontMetrics().elidedText(
                self.caption, Qt.TextElideMode.ElideMiddle, text_area.width()
            )
            p.drawText(text_area, Qt.AlignmentFlag.AlignVCenter, text)
        p.end()

    def draw_state(self, p):
        if self.compact:
            return
        center = QPointF(self.width() - 22, self.height() / 2)
        pen = QPen(QColor(self.theme.button_ink), 2.2)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        if self.state == "busy":
            arc = QRectF(center.x() - 7, center.y() - 7, 14, 14)
            p.drawArc(arc, -self.angle * 16, 250 * 16)
        else:
            path = QPainterPath(center + QPointF(-6, 0.5))
            path.lineTo(center + QPointF(-1.5, 5))
            path.lineTo(center + QPointF(7, -4.5))
            p.drawPath(path)

    def draw_shortcut(self, p):
        right = self.width() - 9
        left = right - (55 if self.ctrl else 26)
        tint = QColor(self.theme.button_ink)
        tint.setAlpha(36)
        p.setBrush(tint)
        p.setPen(Qt.PenStyle.NoPen)
        p.drawRoundedRect(QRectF(left, 7, right - left, 24), 6, 6)
        self.enter.paint(p, QRect(right - 21, 11, 16, 16))
        if self.ctrl:
            font = self.label_font()
            font.setPixelSize(11)
            p.setFont(font)
            p.setPen(QColor(self.theme.button_ink))
            p.drawText(QRect(left + 6, 0, 29, 38), Qt.AlignmentFlag.AlignVCenter, "Ctrl+")
