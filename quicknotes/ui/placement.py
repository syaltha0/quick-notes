"""Where the note window opens."""

from PySide6.QtCore import QPoint, QRect
from PySide6.QtGui import QCursor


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
