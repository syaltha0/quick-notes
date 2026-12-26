"""Find controls that are cut off, squeezed or overlapping in a rendered window."""

from itertools import combinations

from PySide6.QtCore import QPoint, QRect
from PySide6.QtWidgets import QAbstractButton, QLabel, QLineEdit, QScrollArea, QWidget

from quicknotes.ui.capture_button import CaptureButton
from quicknotes.ui.controls import Switch
from quicknotes.ui.swatches import FontPreview, Swatch


def box(widget: QWidget, root: QWidget) -> QRect:
    return QRect(widget.mapTo(root, QPoint(0, 0)), widget.size())


def scroll_parent(widget: QWidget) -> QScrollArea | None:
    parent = widget.parentWidget()
    while parent:
        if isinstance(parent, QScrollArea):
            return parent
        parent = parent.parentWidget()
    return None


def caption(widget: QLabel | QAbstractButton) -> str:
    return f"{type(widget).__name__} {(widget.text() or widget.accessibleName())[:30]!r}"


def squeezed(w: QLabel | QAbstractButton) -> list[str]:
    text = w.text()
    if isinstance(w, FontPreview):
        return []
    if isinstance(w, (Swatch, CaptureButton)):
        needed = w.minimumSizeHint().width()
        return [f"is {w.width()} wide, needs {needed}"] if w.width() < needed else []
    if isinstance(w, Switch) or (isinstance(w, QLabel) and w.wordWrap()):
        found = []
        if w.height() + 1 < w.heightForWidth(w.width()):
            found.append(f"is {w.height()} high, needs {w.heightForWidth(w.width())}")
        word = max(text.split() or [""], key=len)
        if w.fontMetrics().horizontalAdvance(word) > w.width():
            found.append("breaks inside a word")
        return found
    if isinstance(w, QLabel):
        needed = w.sizeHint()
        if w.width() < needed.width() or w.height() < needed.height():
            return [f"is {w.size().toTuple()}, needs {needed.toTuple()}"]
        return []
    if w.height() < 24:
        return [f"is only {w.height()} high"]
    space = w.width() - 6 - (0 if w.icon().isNull() else w.iconSize().width())
    if text and w.fontMetrics().horizontalAdvance(text) > space:
        return [f"needs more than {space} for its text"]
    return []


def problems(root: QWidget) -> list[str]:
    found = []
    controls: list[QLabel | QAbstractButton] = [
        w
        for w in root.findChildren(QWidget)
        if isinstance(w, (QLabel, QAbstractButton))
        and w.isVisible()
        and w.window() is root
        # The clear button inside a search box is drawn by Qt.
        and not isinstance(w.parentWidget(), QLineEdit)
    ]
    controls = [w for w in controls if not isinstance(w, QLabel) or w.text() or w.pixmap()]
    boxes = {w: box(w, root) for w in controls}
    for w, area in boxes.items():
        scroll = scroll_parent(w)
        limit = box(scroll.viewport(), root) if scroll else root.rect()
        if area.left() < limit.left() or area.right() > limit.right():
            found.append(f"{caption(w)} leaves its container sideways")
        if not scroll and (area.top() < 0 or area.bottom() > root.height()):
            found.append(f"{caption(w)} leaves the window vertically")
        found += [f"{caption(w)} {problem}" for problem in squeezed(w)]
    for a, b in combinations(controls, 2):
        if a.parentWidget() is b.parentWidget() and boxes[a].intersects(boxes[b]):
            found.append(f"{caption(a)} overlaps {caption(b)}")
    return found
