"""Shared keyboard-accessible controls for the capture and settings windows."""

from PySide6.QtCore import (
    QEvent,
    QObject,
    QRect,
    QRectF,
    QSize,
    Qt,
    QTemporaryDir,
    QThread,
    QThreadPool,
    Signal,
)
from PySide6.QtGui import (
    QAccessible,
    QAccessibleAnnouncementEvent,
    QColor,
    QCursor,
    QPainter,
    QPen,
    QPixmap,
)
from PySide6.QtWidgets import (
    QApplication,
    QBoxLayout,
    QButtonGroup,
    QCheckBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLayout,
    QPushButton,
    QSizePolicy,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from . import motion
from .cloud import CloudError, Nextcloud, credential
from .i18n import _
from .style import colors, icon, indicators, palette, sheet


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
        panel = self.window()
        assert isinstance(panel, Panel)
        c = panel.last_colors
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
        panel = self.window()
        assert isinstance(panel, Panel)
        c = panel.last_colors
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(QColor(c.line), 1) if self.raised else Qt.PenStyle.NoPen)
        p.setBrush(QColor(c.paper if self.raised else c.soft))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 8, 8)
        p.end()


class Segments(QFrame):
    """A row of exclusive choices. It becomes a column when the labels no longer fit."""

    changed = Signal(str)

    def __init__(
        self, options: dict[str, str], current: str, name: str = "", *, cards: bool = False
    ):
        super().__init__()
        self.setObjectName("segments")
        self.setAccessibleName(name)
        self.keys = list(options)
        self.group = QButtonGroup(self)
        self.row = QBoxLayout(QBoxLayout.Direction.LeftToRight, self)
        self.row.setContentsMargins(4, 4, 4, 4)
        self.row.setSpacing(3)
        for i, text in enumerate(options.values()):
            control = QPushButton(_(text))
            control.setAutoDefault(False)
            control.setCheckable(True)
            control.setCursor(Qt.CursorShape.PointingHandCursor)
            control.setObjectName("segment")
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


class Panel(QDialog):
    def __init__(self, parent, title, glyph, width, height):
        super().__init__(parent)
        self.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        self.setWindowTitle(title)
        self.setAccessibleName(title)
        self.images = QTemporaryDir()
        self.wanted = QSize(width, height)
        self.closing = False
        self.wayland = parent.wayland
        self.surface = Surface(self)
        self.root = self.surface.body
        self.glyph = glyph
        self.mark = label("")
        header = QHBoxLayout()
        header.setSpacing(10)
        header.addWidget(self.mark)
        header.addWidget(label(title, "heading"))
        header.addStretch()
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


class Job(QThread):
    """Run one blocking disk, vault or network call away from the interface."""

    def __init__(self, work):
        super().__init__()
        self.work = work
        self.result = None
        self.error: Exception | None = None

    def run(self):
        try:
            self.result = self.work()
        except Exception as error:
            self.error = error


class FetchNotes(QObject):
    """Run the blocking OS vault and HTTPS calls away from the GUI thread."""

    finished = Signal(list, str)

    def __init__(self, config, password="", remember=False):
        super().__init__()
        self.config = config
        self.password = password
        self.remember = remember

    def start(self):
        QThreadPool.globalInstance().start(self.run)

    def run(self):
        try:
            names = sorted(Nextcloud(self.config, self.password).notes(), key=str.casefold)
            if self.remember and self.password:
                credential(self.config, self.password)
        except CloudError as error:
            self.finished.emit([], str(error))
        except Exception:
            self.finished.emit([], _("The notes could not be loaded. Check your connection."))
        else:
            self.finished.emit(names, "")
        finally:
            self.password = ""
