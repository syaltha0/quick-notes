"""Small views of the pictures in the entry. A click takes one out again."""

from pathlib import Path

from PySide6.QtCore import (
    QBuffer,
    QByteArray,
    QIODevice,
    QMimeData,
    QRect,
    QRectF,
    QSize,
    Qt,
    Signal,
)
from PySide6.QtGui import (
    QColor,
    QImage,
    QImageReader,
    QImageWriter,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
)
from PySide6.QtWidgets import QHBoxLayout, QToolButton, QWidget

from ..core.i18n import _
from ..core.images import TYPES, Pasted
from ..core.options import Options
from .style import Colors, colors, icon

SIZE = QSize(64, 46)


def picture_files(data: QMimeData) -> list[Path]:
    """Local picture files on the clipboard or in a drag."""
    files = [Path(url.toLocalFile()) for url in data.urls() if url.isLocalFile()]
    return [path for path in files if path.suffix.lower() in TYPES and path.is_file()]


def has_pictures(data: QMimeData) -> bool:
    # Office apps add a picture of copied text. The text is what the user wants then.
    return bool(picture_files(data)) or (data.hasImage() and not data.hasText())


def png(image: QImage) -> bytes:
    buffer = QBuffer()
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    QImageWriter(buffer, QByteArray(b"png")).write(image)
    return bytes(buffer.data().data())


def keep_pictures(pasted: Pasted, data: QMimeData) -> list[str]:
    """Store the pictures of a paste or drop and return their names."""
    files = picture_files(data)
    if files:
        return [pasted.add_file(path) for path in files]
    return [pasted.add(png(QImage(data.imageData())))]


def load(path: Path) -> QPixmap:
    """Decode only as many pixels as the small view needs."""
    reader = QImageReader(str(path))
    reader.setAutoTransform(True)
    full = reader.size()
    if full.isValid():
        wanted = full.scaled(SIZE * 3, Qt.AspectRatioMode.KeepAspectRatioByExpanding)
        if wanted.width() < full.width():
            reader.setScaledSize(wanted)
    return QPixmap.fromImage(reader.read())


class Thumbnail(QToolButton):
    def __init__(self, path: Path, theme: Colors):
        super().__init__()
        self.path = path
        self.theme = theme
        self.picture = load(path)
        self.setFixedSize(SIZE)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAccessibleName(_("Remove the picture"))
        self.setToolTip(_("Remove the picture"))

    def paintEvent(self, event):
        c = self.theme
        p = QPainter(self)
        p.setRenderHints(
            QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform
        )
        area = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        shape = QPainterPath()
        shape.addRoundedRect(area, 8, 8)
        p.setClipPath(shape)
        p.fillRect(self.rect(), QColor(c.soft))
        if self.picture.isNull():
            icon("image", c.muted).paint(p, QRect(self.width() // 2 - 11, 12, 22, 22))
        else:
            size = self.picture.size().scaled(
                self.size(), Qt.AspectRatioMode.KeepAspectRatioByExpanding
            )
            spot = QRect(0, 0, size.width(), size.height())
            spot.moveCenter(self.rect().center())
            p.drawPixmap(spot, self.picture)
        active = self.underMouse() or self.hasFocus()
        if active:
            veil = QColor(c.paper)
            veil.setAlpha(170)
            p.fillRect(self.rect(), veil)
            icon("close", c.ink).paint(p, QRect(self.width() // 2 - 10, 13, 20, 20))
        p.setClipping(False)
        p.setPen(QPen(QColor(c.accent if self.hasFocus() else c.line), 1.6 if active else 1))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(shape)
        p.end()


class Thumbnails(QWidget):
    removed = Signal(str)

    def __init__(self):
        super().__init__()
        self.theme = colors(Options(""))
        self.shown: list[Path] = []
        self.items: list[Thumbnail] = []
        self.row = QHBoxLayout(self)
        self.row.setContentsMargins(0, 0, 0, 0)
        self.row.setSpacing(8)
        self.row.addStretch()
        self.setFixedHeight(SIZE.height())
        self.hide()

    def dress(self, theme: Colors):
        self.theme = theme
        for item in self.items:
            item.theme = theme
            item.update()

    def show_pictures(self, paths: list[Path]) -> bool:
        """Show these pictures. True when the strip appeared or went away."""
        if paths == self.shown:
            return False
        before = bool(self.shown)
        for item in self.items:
            self.row.removeWidget(item)
            item.hide()
            item.deleteLater()
        self.shown = paths
        self.items = [Thumbnail(path, self.theme) for path in paths]
        for index, item in enumerate(self.items):
            item.clicked.connect(
                lambda _checked=False, name=item.path.name: self.removed.emit(name)
            )
            self.row.insertWidget(index, item)
        self.setVisible(bool(paths))
        self.arrange()
        return before != bool(paths)

    def arrange(self):
        """Leave out what does not fit. The text still names every picture."""
        room = (self.width() + self.row.spacing()) // (SIZE.width() + self.row.spacing())
        for index, item in enumerate(self.items):
            item.setVisible(index < max(1, room))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.arrange()
