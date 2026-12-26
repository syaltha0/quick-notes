"""Where the note window opens, and how big."""

from typing import TYPE_CHECKING

from PySide6.QtCore import QPoint, QRect, QSize
from PySide6.QtGui import QCursor

if TYPE_CHECKING:
    from .window import NoteWindow

# How many lines the window may grow beyond the chosen height before it scrolls.
GROWTH = 8


def note_size(window: "NoteWindow", area: QRect) -> QSize:
    """The chosen width, and room for the text up to a limit and to the display."""
    config, surface = window.config, window.surface
    line = window.editor.fontMetrics().height()
    bars = window.header.sizeHint().height() + window.footer.sizeHint().height() + 1
    least = line * config.lines + 6
    surface.set_compact(area.width() < config.width + 60 or area.height() < bars + least + 130)
    margins, gap = surface.body.contentsMargins(), surface.body.spacing()
    bars += margins.top() + margins.bottom() + 3 * gap
    if window.thumbnails.shown:
        bars += window.thumbnails.height() + gap
    # A plain text document measures its height in lines, wrapped ones included.
    rows = min(round(window.editor.document().size().height()), config.lines + GROWTH)
    size = QSize(config.width + surface.extra().width(), bars + max(line * rows + 6, least, 48))
    return size.boundedTo(area.size())


def place(
    position: str,
    frame: QRect,
    area: QRect,
    spot: tuple[int, int] | None,
    pointer: QPoint | None = None,
) -> QPoint:
    """The top left corner for the chosen position, always inside the visible area."""
    frame = QRect(frame)
    frame.moveCenter(area.center())
    if position == "top":
        frame.moveTop(area.top() + 12)
    elif position == "corner":
        frame.moveBottomRight(area.bottomRight())
    elif position == "cursor":
        frame.moveCenter((pointer or QCursor.pos()) + QPoint(0, frame.height() // 3))
    elif position == "last" and spot:
        frame.moveTopLeft(QPoint(*spot))
    return QPoint(
        max(area.left(), min(frame.left(), area.right() + 1 - frame.width())),
        max(area.top(), min(frame.top(), area.bottom() + 1 - frame.height())),
    )
