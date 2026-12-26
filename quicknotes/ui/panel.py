"""The rounded card and the dialog frame built on it."""

from PySide6.QtCore import (
    QRectF,
    QSize,
    Qt,
    QTemporaryDir,
)
from PySide6.QtGui import (
    QColor,
    QCursor,
    QPainter,
    QPen,
    QPixmap,
)
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLayout,
    QVBoxLayout,
)

from ..core.i18n import _
from . import motion
from .controls import Heading, label, tool, watch_focus
from .style import colors, icon, indicators, palette, sheet


class Surface(QFrame):
    """The rounded card and its shadow, painted once per size instead of on every repaint."""

    def __init__(self, parent):
        super().__init__(parent)
        parent.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        outer = QVBoxLayout(parent)
        outer.setContentsMargins(0, 0, 0, 0)
        # The screen, not the content, limits how small a window may get.
        outer.setSizeConstraint(QLayout.SizeConstraint.SetNoConstraint)
        outer.addWidget(self)
        self.theme = None
        self.radius = 20
        self.cache = None
        self.body = QVBoxLayout(self)
        self.set_compact(False)

    def set_compact(self, compact: bool):
        if compact == getattr(self, "compact", None):
            return
        self.compact = compact
        self.shadow = (4, 4, 4, 6) if compact else (18, 14, 18, 22)
        inner = (14, 10, 14, 10) if compact else (22, 18, 22, 18)
        self.body.setContentsMargins(*(a + b for a, b in zip(self.shadow, inner, strict=True)))
        self.body.setSpacing(8 if compact else 14)
        self.cache = None
        self.update()

    def extra(self) -> QSize:
        left, top, right, bottom = self.shadow
        return QSize(left + right, top + bottom)

    def set_look(self, theme, radius):
        self.theme, self.radius = theme, radius
        self.cache = None
        self.update()

    def paintEvent(self, event):
        ratio = self.devicePixelRatioF()
        key = (self.size(), ratio)
        if self.cache is None or self.cache[0] != key:
            self.cache = key, self.draw(ratio)
        painter = QPainter(self)
        painter.drawPixmap(0, 0, self.cache[1])
        painter.end()

    def draw(self, ratio):
        pixmap = QPixmap(self.size() * ratio)
        pixmap.setDevicePixelRatio(ratio)
        pixmap.fill(Qt.GlobalColor.transparent)
        if self.theme is None:
            return pixmap
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        left, top, right, bottom = self.shadow
        card = QRectF(self.rect()).adjusted(left, top, -right, -bottom)
        painter.setPen(Qt.PenStyle.NoPen)
        spread = min(left, right, top + 5, bottom - 5)
        for step in range(spread, 0, -1):
            painter.setBrush(QColor(7, 16, 31, 1 + round(5 * (1 - step / spread) ** 2)))
            corner = self.radius + step
            painter.drawRoundedRect(card.adjusted(-step, -step + 4, step, step + 4), corner, corner)
        painter.setPen(QPen(QColor(self.theme.line), 1))
        painter.setBrush(QColor(self.theme.paper))
        painter.drawRoundedRect(card.adjusted(0.5, 0.5, -0.5, -0.5), self.radius, self.radius)
        painter.end()
        return pixmap


class Panel(QDialog):
    def __init__(self, parent, title, glyph, width, height):
        super().__init__(parent)
        self.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        self.setWindowTitle(title)
        self.setAccessibleName(title)
        self.images = QTemporaryDir()
        self.wanted = QSize(width, height)
        self.closing = False
        # Appears without an animation, in place of another dialog.
        self.quiet = False
        self.wayland = parent.wayland
        self.surface = Surface(self)
        self.root = self.surface.body
        self.glyph = glyph
        self.mark = label("")
        header = self.header = QHBoxLayout()
        header.setSpacing(10)
        header.addWidget(self.mark)
        header.addWidget(Heading(title), 1)
        self.close_button = tool(_("Close (Esc)"), self.reject)
        header.addWidget(self.close_button)
        self.root.addLayout(header)
        self.last_colors = self.recolor(parent.config)
        display = QApplication.screenAt(QCursor.pos()) or QApplication.primaryScreen()
        self.fit(display.availableGeometry())

    def fit(self, area):
        """Use the wanted size, or as much of it as this display can show."""
        self.surface.set_compact(
            area.width() < self.wanted.width() + 60 or area.height() < self.wanted.height() + 60
        )
        self.resize((self.wanted + self.surface.extra()).boundedTo(area.size()))
        if not self.wayland:
            frame = self.rect()
            frame.moveCenter(area.center())
            self.move(max(frame.left(), area.left()), max(frame.top(), area.top()))

    def refit(self):
        motion.stop(self, "float")
        if not self.wayland:
            self.setWindowOpacity(1)
        self.fit(self.screen().availableGeometry())

    def showEvent(self, event):
        super().showEvent(event)
        display = self.screen()
        display.availableGeometryChanged.connect(self.refit, Qt.ConnectionType.UniqueConnection)
        watch_focus(self)
        if not self.quiet:
            motion.enter(self)

    def done(self, result):
        if not self.closing:
            self.closing = True
            motion.leave(self, lambda: super(Panel, self).done(result))

    def recolor(self, config):
        c = colors(config)
        if c != getattr(self, "last_colors", None):
            self.last_colors = c
            self.setPalette(palette(c))
            extra = indicators(c, self.images.path()) if self.images.isValid() else ""
            self.setStyleSheet(sheet(c) + extra)
            self.close_button.setIcon(icon("close", c.muted))
            self.mark.setPixmap(icon(self.glyph, c.accent, 24).pixmap(24, 24))
        self.surface.set_look(c, config.corners)
        return c

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.windowHandle():
            self.windowHandle().startSystemMove()
        super().mousePressEvent(event)
