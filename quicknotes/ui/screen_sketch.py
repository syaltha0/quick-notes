"""A small drawing of the display that shows where the note window will open, and how big."""

from PySide6.QtCore import QPointF, QRect, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QSizePolicy, QWidget

from . import motion
from .placement import place
from .style import active_colors


class ScreenSketch(QWidget):
    def __init__(self, spot: tuple[int, int] | None):
        super().__init__()
        self.setFixedHeight(168)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.spot = spot
        self.position = "center"
        self.frame = QRectF()
        self.wanted = QRectF()

    def area(self) -> QRect:
        return self.screen().availableGeometry()

    def set_window(self, width: int, lines: int, position: str) -> None:
        """Move the little window to where the real one would open with these settings."""
        area = self.area()
        size = QSize(width, 130 + lines * 24).boundedTo(area.size())
        frame = QRect(area.topLeft(), size)
        pointer = self.pointer(area).toPoint()
        frame.moveTopLeft(place(position, frame, area, self.spot, pointer))
        self.position = position
        self.wanted = QRectF(frame.translated(-area.topLeft()))
        start = self.frame if self.frame.isValid() else self.wanted
        motion.animate(self, "frame", self.show_frame, start, self.wanted, ms=220)

    @staticmethod
    def pointer(area: QRect) -> QPointF:
        """An example place for the mouse."""
        return QPointF(area.x() + area.width() * 0.32, area.y() + area.height() * 0.38)

    def show_frame(self, frame) -> None:
        self.frame = QRectF(frame)
        self.update()

    def paintEvent(self, event):
        c = active_colors(self)
        area = self.area()
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(c.soft))
        p.drawRoundedRect(QRectF(self.rect()), 14, 14)

        room = QRectF(self.rect()).adjusted(16, 14, -16, -24)
        zoom = min(room.width() / area.width(), room.height() / area.height())
        display = QRectF(0, 0, area.width() * zoom, area.height() * zoom)
        display.moveCenter(room.center())
        stand = QRectF(display.center().x() - 22, display.bottom() + 7, 44, 4)
        p.setBrush(QColor(c.muted))
        p.drawRoundedRect(stand, 2, 2)
        p.setPen(QPen(QColor(c.muted), 2))
        p.setBrush(QColor(c.paper))
        p.drawRoundedRect(display.adjusted(-2, -2, 2, 2), 7, 7)

        window = QRectF(
            display.x() + self.frame.x() * zoom,
            display.y() + self.frame.y() * zoom,
            self.frame.width() * zoom,
            self.frame.height() * zoom,
        )
        p.setPen(QPen(QColor(c.accent), 1.6))
        p.setBrush(QColor(c.soft))
        p.drawRoundedRect(window, 4, 4)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(c.accent))
        inset = min(6.0, window.height() / 5)
        button = QRectF(window.right() - inset - 12, window.bottom() - inset - 4, 12, 4)
        p.drawRoundedRect(button, 2, 2)
        p.setBrush(QColor(c.muted))
        line = QRectF(window.x() + inset, window.y() + inset, window.width() * 0.45, 2)
        p.drawRoundedRect(line, 1, 1)
        if self.position == "cursor":
            tip = (self.pointer(area) - QPointF(area.topLeft())) * zoom + display.topLeft()
            self.draw_pointer(p, tip, c)
        p.end()

    @staticmethod
    def draw_pointer(p: QPainter, tip: QPointF, c) -> None:
        arrow = QPainterPath(tip)
        for x, y in ((0, 14), (3.6, 10.8), (6.2, 16.4), (8.6, 15.2), (6, 10), (10.4, 9.6)):
            arrow.lineTo(tip + QPointF(x, y))
        arrow.closeSubpath()
        p.setPen(QPen(QColor(c.paper), 1.2))
        p.setBrush(QColor(c.ink))
        p.drawPath(arrow)
