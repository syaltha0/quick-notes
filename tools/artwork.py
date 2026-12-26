"""Draw the logo files, banners and README screenshots from the real app windows.

Run from the repository root: uv run python tools/artwork.py
"""

import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import QPointF, QRect, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QImage, QLinearGradient, QPainter, QPainterPath
from PySide6.QtWidgets import QApplication, QWidget

from quicknotes import i18n
from quicknotes.picker import NotePicker
from quicknotes.settings import Settings
from quicknotes.storage import Options
from quicknotes.style import logo, mark_svg
from quicknotes.window import NoteWindow

ASSETS = Path("assets")
SCALE = 2
WORDS = {
    "en": {
        "notes": ["Quick Notes", "Shopping", "Ideas", "Books/To read", "Travel", "Work/Meetings"],
        "text": "Bring the blue notebook tomorrow\n- [ ] Call Grandma\n- [ ] Water the plants",
        "tagline": "Press a shortcut. Type. Press Enter.",
        "detail": "Quick capture into Markdown and Nextcloud notes",
        "short": "Ask Ada for the recipe",
    },
    "tr": {
        "notes": [
            "Hızlı Notlar",
            "Alışveriş",
            "Fikirler",
            "Kitap/Okunacaklar",
            "Seyahat",
            "İş/Toplantı",
        ],
        "text": "Yarın mavi defteri getir\n- [ ] Babaannemi ara\n- [ ] Çiçekleri sula",
        "tagline": "Kısayola bas. Yaz. Enter'la.",
        "detail": "Markdown ve Nextcloud notlarına hızlı kayıt",
        "short": "Ada'dan tarifi iste",
    },
}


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
    font = QFont("Segoe UI")
    font.setPixelSize(size)
    font.setWeight(weight)
    painter.setFont(font)
    painter.setPen(QColor(color))
    painter.drawText(QPointF(x, y), text)


def place(painter: QPainter, image: QImage, x: float, y: float, zoom: float) -> None:
    size = image.deviceIndependentSize()
    painter.drawImage(QRectF(x, y, size.width() * zoom, size.height() * zoom), image)


def banner(path: Path, words, front: QImage, back: QImage, *, social=False) -> None:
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
    write(painter, 73, top + 206, words["tagline"], 25, "#d9f2e3", weight.DemiBold)
    write(painter, 73, top + 240, words["detail"], 19, "#b5dcc8", weight.Normal)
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
    app.setStyle("Fusion")
    ASSETS.mkdir(exist_ok=True)
    (ASSETS / "logo.svg").write_text(mark_svg() + "\n", encoding="utf-8", newline="\n")
    logo(512).pixmap(512, 512).save(str(ASSETS / "logo.png"))
    area = QRect(0, 0, 1920, 1080)
    with tempfile.TemporaryDirectory() as folder:
        for language, words in WORDS.items():
            i18n.set_language(language)
            data = Path(folder) / language
            notes = data / "Notes"
            for name in words["notes"]:
                note = notes / f"{name}.md"
                note.parent.mkdir(parents=True, exist_ok=True)
                note.touch()
            # The screenshots show a tidy path instead of a temporary one.
            config = Options(str(notes), default_note=words["notes"][0] + ".md", lines=3)
            window = NoteWindow(config, data)
            window.state["recent"] = {str(notes): [f"{name}.md" for name in words["notes"][1:3]]}

            def note_shot(theme, text, window=window, config=config):
                window.config = Options(**(vars(config) | {"theme": theme}))
                window.restyle()
                window.editor.setPlainText(text)
                window.editor.moveCursor(window.editor.textCursor().MoveOperation.End)
                window.status.clear()
                return grab(app, window, area)

            front = note_shot("laurel", words["text"])
            back = note_shot("night", words["short"])
            banner(ASSETS / f"banner-{language}.png", words, front, back)
            if language == "en":
                banner(ASSETS / "social-preview.png", words, front, back, social=True)
                themes = ("paper", "sky", "rose", "forest", "plum", "contrast")
                gallery(ASSETS / "themes.png", [note_shot(t, words["short"]) for t in themes])
            window.config = config
            picker = NotePicker(window, config, window.target, window.recent()[1:])
            grab(app, picker, area).save(str(ASSETS / f"picker-{language}.png"))
            dialog = Settings(window, config, window.apply_options)
            for section, name in ((1, "entries"), (2, "appearance")):
                dialog.show_section(section)
                if name == "entries":
                    dialog.entry.set_value("task")
                    dialog.stamp.set_value("time")
                    dialog.stamp_place.set_value("inline")
                    dialog.gap.set_value("none")
                grab(app, dialog, area).save(str(ASSETS / f"{name}-{language}.png"))
            for used in (dialog, picker, window):
                used.hide()
                used.deleteLater()
            app.processEvents()


if __name__ == "__main__":
    main()
