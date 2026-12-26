"""Shared keyboard-accessible controls for the capture and settings windows."""

from PySide6.QtCore import QObject, QRect, QRectF, QSize, Qt, QTemporaryDir, QThreadPool, Signal
from PySide6.QtGui import QColor, QCursor, QPainter, QPen
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QCheckBox,
    QDialog,
    QFrame,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QToolButton,
    QVBoxLayout,
)

from .cloud import CloudError, Nextcloud, credential
from .style import colors, icon, indicators, palette, sheet


def label(text, role="", wrap=False):
    widget = QLabel(text)
    widget.setTextFormat(Qt.TextFormat.PlainText)
    widget.setWordWrap(wrap)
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


def card(parent):
    parent.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
    frame = QVBoxLayout(parent)
    frame.setContentsMargins(18, 14, 18, 22)
    surface = QFrame()
    surface.setObjectName("card")
    shadow = QGraphicsDropShadowEffect(surface)
    shadow.setOffset(0, 5)
    shadow.setBlurRadius(30)
    shadow.setColor(QColor(7, 16, 31, 78))
    surface.setGraphicsEffect(shadow)
    frame.addWidget(surface)
    layout = QVBoxLayout(surface)
    layout.setContentsMargins(22, 18, 22, 18)
    layout.setSpacing(14)
    return layout


class Switch(QCheckBox):
    """Native checkbox semantics, a full-row hit target and an inset keyboard focus ring."""

    def __init__(self, text, checked=False):
        super().__init__(text)
        self.setChecked(checked)
        self.keyboard_focus = False
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        policy = QSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        policy.setHeightForWidth(True)
        self.setSizePolicy(policy)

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
        track = QRectF(self.width() - 44, (self.height() - 21) / 2, 38, 21)
        if not self.isEnabled():
            p.setOpacity(0.6)
        p.setPen(QColor(c.ink))
        p.drawText(
            self.rect().adjusted(2, 0, -56, 0),
            Qt.AlignmentFlag.AlignVCenter | Qt.TextFlag.TextWordWrap,
            self.text(),
        )
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(c.accent if self.isChecked() else c.muted))
        p.drawRoundedRect(track, 10.5, 10.5)
        p.setBrush(QColor(c.button_ink if self.isChecked() else c.paper))
        thumb_x = track.x() + (20 if self.isChecked() else 3)
        p.drawEllipse(QRectF(thumb_x, track.y() + 3, 15, 15))
        if self.hasFocus() and self.keyboard_focus:
            p.setPen(QPen(QColor(c.accent), 1.6))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(track.adjusted(-3, -3, 3, 3), 13.5, 13.5)
        p.end()


class Segments(QFrame):
    changed = Signal(int)

    def __init__(self, options, index=0):
        super().__init__()
        self.setObjectName("segments")
        self.group = QButtonGroup(self)
        row = QHBoxLayout(self)
        row.setContentsMargins(4, 4, 4, 4)
        row.setSpacing(3)
        for i, text in enumerate(options):
            control = QPushButton(text)
            control.setAutoDefault(False)
            control.setCheckable(True)
            control.setCursor(Qt.CursorShape.PointingHandCursor)
            control.setObjectName("segment")
            control.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
            self.group.addButton(control, i)
            row.addWidget(control, 1)
        self.group.button(index).setChecked(True)
        self.group.idClicked.connect(self.changed.emit)

    def currentIndex(self):
        return self.group.checkedId()

    def setCurrentIndex(self, index):
        self.group.button(index).click()


class Panel(QDialog):
    def __init__(self, parent, title, glyph, width, height):
        super().__init__(parent)
        self.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        self.setWindowTitle(title)
        self.setAccessibleName(title)
        self.images = QTemporaryDir()
        self.root = card(self)
        self.glyph = glyph
        self.mark = label("")
        header = QHBoxLayout()
        header.setSpacing(10)
        header.addWidget(self.mark)
        header.addWidget(label(title, "heading"))
        header.addStretch()
        self.close_button = tool("Kapat (Esc)", self.reject)
        header.addWidget(self.close_button)
        self.root.addLayout(header)
        area = (
            QApplication.screenAt(QCursor.pos()) or QApplication.primaryScreen()
        ).availableGeometry()
        if area.height() < height + 36:
            self.root.setContentsMargins(20, 12, 20, 12)
            self.root.setSpacing(9)
        self.resize(min(area.width(), width + 36), min(area.height(), height + 36))
        if not parent.wayland:
            self.move(area.center() - self.rect().center())
        self.last_colors = self.recolor(parent.config)

    def recolor(self, config):
        c = colors(config)
        if c != getattr(self, "last_colors", None):
            self.last_colors = c
            self.setPalette(palette(c))
            extra = indicators(c, self.images.path()) if self.images.isValid() else ""
            self.setStyleSheet(sheet(c) + extra)
            self.close_button.setIcon(icon("close", c.muted))
            self.mark.setPixmap(icon(self.glyph, c.accent, 24).pixmap(24, 24))
        return c

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.windowHandle():
            self.windowHandle().startSystemMove()
        super().mousePressEvent(event)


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
            self.finished.emit([], "Notlar alınamadı. Bağlantı ayarlarını kontrol et.")
        else:
            self.finished.emit(names, "")
        finally:
            self.password = ""
