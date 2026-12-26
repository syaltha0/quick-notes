"""Short, interruptible animations. One switch turns all of them off.

Every helper ends in the same state with animations on or off, so callers never need to check.
"""

import math
from collections.abc import Callable

from PySide6.QtCore import QEasingCurve, QPoint, QPointF, QRect, QRectF, Qt, QVariantAnimation
from PySide6.QtGui import QColor, QPainter, QPainterPath
from PySide6.QtWidgets import QApplication, QWidget

from ..core.options import Options
from ..system.desktop import reduced_motion

FAST = 110
USUAL = 170
SLIDE = 12
OUT = QEasingCurve.Type.OutCubic
IN = QEasingCurve.Type.InCubic

_active = False


def configure(config: Options) -> None:
    global _active
    _active = config.animate and not reduced_motion()


def active() -> bool:
    return _active


def stop(owner: QWidget, name: str) -> None:
    """Drop a running animation without calling its end action."""
    running = owner.__dict__.get("_motions", {}).pop(name, None)
    if running is not None:
        running.stop()
        running.deleteLater()


def animate(
    owner: QWidget,
    name: str,
    step: Callable,
    start,
    end,
    *,
    ms: int = USUAL,
    curve: QEasingCurve.Type = OUT,
    done: Callable[[], object] | None = None,
) -> None:
    """Call step with values from start to end. A new animation replaces one of the same name."""
    stop(owner, name)
    if not _active or not owner.isVisible():
        step(end)
        if done:
            done()
        return
    animation = QVariantAnimation(owner)
    animation.setStartValue(start)
    animation.setEndValue(end)
    animation.setDuration(ms)
    animation.setEasingCurve(curve)
    animation.valueChanged.connect(step)

    def finish():
        stop(owner, name)
        step(end)
        if done:
            done()

    animation.finished.connect(finish)
    owner.__dict__.setdefault("_motions", {})[name] = animation
    step(start)
    animation.start()


def running(owner: QWidget, name: str) -> bool:
    return name in owner.__dict__.get("_motions", {})


def blend(a: str | QColor, b: str | QColor, amount: float) -> QColor:
    first, second = QColor(a), QColor(b)
    amount = max(0.0, min(1.0, amount))
    return QColor.fromRgbF(
        first.redF() + (second.redF() - first.redF()) * amount,
        first.greenF() + (second.greenF() - first.greenF()) * amount,
        first.blueF() + (second.blueF() - first.blueF()) * amount,
    )


class Cover(QWidget):
    """A picture of a widget that lies on top of it and fades away."""

    def __init__(self, target: QWidget):
        # Taken from the window: alone, a widget without a background of its own is drawn on the
        # system's window color, which is dark when the system is.
        window = target.window()
        self.picture = window.grab(QRect(target.mapTo(window, QPoint()), target.size()))
        super().__init__(target)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.strength = 1.0
        self.hole: QPointF | None = None
        self.setGeometry(target.rect())
        self.show()
        self.raise_()

    def fade(self, value):
        self.strength = value
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        if self.hole is None:
            painter.setOpacity(self.strength)
        else:
            # A growing circle shows the new look, so text never blends into the old one.
            reach = math.hypot(self.width(), self.height()) * (1 - self.strength)
            old, seen = QPainterPath(), QPainterPath()
            old.addRect(QRectF(self.rect()))
            seen.addEllipse(self.hole, reach, reach)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setClipPath(old.subtracted(seen))
        painter.drawPixmap(0, 0, self.picture)
        painter.end()


def cover(target: QWidget) -> Cover | None:
    """Keep showing the current look while the widget changes underneath."""
    return Cover(target) if _active and target.isVisible() else None


def uncover(layer: Cover | None, ms: int = USUAL, origin: QPoint | None = None) -> None:
    """Fade the old look away, or open a circle in it that starts at the origin."""
    if layer is not None:
        # A stack puts the page it turns to on top of everything.
        layer.raise_()
        layer.hole = None if origin is None else QPointF(origin)
        animate(layer, "fade", layer.fade, 1.0, 0.0, ms=ms, done=layer.deleteLater)


def can_float() -> bool:
    """Wayland lets no app move its own windows or change their opacity."""
    return _active and not QApplication.platformName().startswith("wayland")


def prepare(window: QWidget) -> None:
    """Hide the first frame of a window that is about to enter."""
    if can_float():
        window.setWindowOpacity(0)


def enter(window: QWidget, opacity: float = 1.0, offset: QPoint | None = None) -> None:
    """Fade a window in while it settles into its place. Call it right after showing."""
    if not can_float():
        return
    place = window.pos()
    shift = QPoint(0, SLIDE) if offset is None else offset

    def step(value):
        window.setWindowOpacity(opacity * value)
        window.move(place + shift * (1 - value))

    animate(window, "float", step, 0.0, 1.0)


def leave(
    window: QWidget,
    done: Callable[[], object],
    opacity: float = 1.0,
    offset: QPoint | None = None,
) -> None:
    """Fade a window out, hide it through done, then restore its place and opacity."""
    if not can_float() or not window.isVisible():
        done()
        return
    stop(window, "float")
    place = window.pos()
    shift = QPoint(0, SLIDE) if offset is None else offset

    def step(value):
        window.setWindowOpacity(opacity * value)
        window.move(place + shift * (1 - value))

    def finish():
        done()
        window.move(place)
        window.setWindowOpacity(opacity)

    animate(window, "float", step, 1.0, 0.0, ms=FAST, curve=IN, done=finish)


def shake(window: QWidget) -> None:
    """A small side-to-side refusal, for an action that cannot be done."""
    if not can_float() or running(window, "float"):
        return
    place = window.pos()
    offsets = (0, -7, 6, -4, 2, 0)

    def step(value):
        index = min(int(value), len(offsets) - 2)
        part = value - index
        window.move(
            place + QPoint(round(offsets[index] * (1 - part) + offsets[index + 1] * part), 0)
        )

    animate(
        window,
        "float",
        step,
        0.0,
        float(len(offsets) - 1),
        ms=260,
        curve=QEasingCurve.Type.Linear,
        done=lambda: window.move(place),
    )
