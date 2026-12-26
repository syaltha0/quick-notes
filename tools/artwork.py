"""Draw the logo files, banner and theme pictures from the real app windows.

Run from the repository root: uv run python tools/artwork.py
"""

import sys
import tempfile
from dataclasses import replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import QPointF, QRect, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QImage, QLinearGradient, QPainter, QPainterPath
from PySide6.QtWidgets import QApplication, QWidget

from quicknotes.core import i18n
from quicknotes.core.options import Options
from quicknotes.ui import fonts
from quicknotes.ui.setup import dress
from quicknotes.ui.style import logo, mark_svg
from quicknotes.ui.window import NoteWindow

ASSETS = Path("assets")
SCALE = 2
TEXT = "Bring the blue notebook tomorrow\n- [ ] Call Grandma\n- [ ] Water the plants"
SHORT = "Ask Ada for the recipe"
TAGLINE = "Press a shortcut. Type. Press Enter."
DETAIL = "Quick capture into Markdown and Nextcloud notes"


def grab(app, window: QWidget, area: QRect) -> QImage:
    window.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
    window.show()
    window.fit(area)  # ty: ignore[missing-attribute]
    for _round in range(4):
        app.processEvents()
    return window.grab().toImage()


def canvas(width: int, height: int) -> QImage:
    image = QImage(width * SCALE, height * SCALE, QImage.Format.Format_ARGB32_Premultiplied)
    image.setDevicePixelRatio(SCALE)
    image.fill(Qt.GlobalColor.transparent)
    return image


def brush(image: QImage) -> QPainter:
    painter = QPainter(image)
    painter.setRenderHints(
        QPainter.RenderHint.Antialiasing
        | QPainter.RenderHint.SmoothPixmapTransform
        | QPainter.RenderHint.TextAntialiasing
    )
    return painter


def backdrop(painter: QPainter, width: int, height: int, radius: float) -> None:
    path = QPainterPath()
    path.addRoundedRect(QRectF(0, 0, width, height), radius, radius)
    painter.setClipPath(path)
    fill = QLinearGradient(QPointF(0, 0), QPointF(width, height))
    fill.setColorAt(0, QColor("#123f31"))
    fill.setColorAt(0.55, QColor("#1c5c45"))
    fill.setColorAt(1, QColor("#3a8d6b"))
    painter.fillRect(QRectF(0, 0, width, height), fill)
    # Ruled paper, barely visible.
    painter.setPen(QColor(255, 255, 255, 13))
    for y in range(26, height, 34):
        painter.drawLine(0, y, width, y)


def write(painter: QPainter, x: float, y: float, text: str, size: int, color: str, weight) -> None:
    font = QFont(fonts.FAMILY)
    font.setPixelSize(size)
    font.setWeight(weight)
    painter.setFont(font)
    painter.setPen(QColor(color))
    painter.drawText(QPointF(x, y), text)


def place(painter: QPainter, image: QImage, x: float, y: float, zoom: float) -> None:
    size = image.deviceIndependentSize()
    painter.drawImage(QRectF(x, y, size.width() * zoom, size.height() * zoom), image)


def banner(path: Path, front: QImage, back: QImage, *, social=False) -> None:
    width, height = (1280, 640) if social else (1280, 440)
    image = canvas(width, height)
    painter = brush(image)
    backdrop(painter, width, height, 0 if social else 28)
    top = 190 if social else 92
    place(painter, back, 760, top - 58, 0.78)
    place(painter, front, 620, top + 62, 0.98)
    painter.drawPixmap(QRect(72, top, 92, 92), logo(300).pixmap(300, 300))
    weight = QFont.Weight
    write(painter, 70, top + 162, "Quick Notes", 58, "#fffdf2", weight.Bold)
    write(painter, 73, top + 206, TAGLINE, 25, "#d9f2e3", weight.DemiBold)
    write(painter, 73, top + 240, DETAIL, 19, "#b5dcc8", weight.Normal)
    painter.end()
    image.save(str(path))


def gallery(path: Path, images: list[QImage]) -> None:
    """Show the same window in several themes on one transparent sheet."""
    size = images[0].deviceIndependentSize()
    zoom = 0.72
    cell_width, cell_height = size.width() * zoom, size.height() * zoom
    rows = -(-len(images) // 3)
    image = canvas(round(cell_width * 3), round(cell_height * rows))
    painter = brush(image)
    for i, shot in enumerate(images):
        place(painter, shot, i % 3 * cell_width, i // 3 * cell_height, zoom)
    painter.end()
    image.save(str(path))


def main() -> None:
    app = QApplication(sys.argv[:1])
    dress(app)
    ASSETS.mkdir(exist_ok=True)
    (ASSETS / "logo.svg").write_text(mark_svg() + "\n", encoding="utf-8", newline="\n")
    logo(512).pixmap(512, 512).save(str(ASSETS / "logo.png"))
    area = QRect(0, 0, 1920, 1080)
    i18n.set_language("en")
    with tempfile.TemporaryDirectory() as folder:
        notes = Path(folder) / "Notes"
        config = Options(str(notes), animate=False, default_note="Quick Notes.md", lines=3)
        window = NoteWindow(config, Path(folder))

        def shot(theme: str, text: str) -> QImage:
            window.config = replace(config, theme=theme)
            window.restyle()
            window.editor.setPlainText(text)
            window.editor.moveCursor(window.editor.textCursor().MoveOperation.End)
            window.status.clear()
            return grab(app, window, area)

        front, back = shot("laurel", TEXT), shot("night", SHORT)
        banner(ASSETS / "banner.png", front, back)
        banner(ASSETS / "social-preview.png", front, back, social=True)
        themes = ("paper", "sky", "rose", "forest", "plum", "contrast")
        gallery(ASSETS / "themes.png", [shot(theme, SHORT) for theme in themes])
        window.draft_timer.stop()
        window.hide()


if __name__ == "__main__":
    main()
