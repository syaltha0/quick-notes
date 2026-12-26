"""The bundled typeface. It looks the same on every system and covers Turkish."""

from pathlib import Path

from PySide6.QtGui import QFont, QFontDatabase
from PySide6.QtWidgets import QApplication

from ..core.log import log

FAMILY = "Figtree"
FOLDER = Path(__file__).resolve().parents[1] / "fonts"


def load(app: QApplication) -> None:
    """Use Figtree everywhere. Letters it lacks come from the system's own fonts."""
    loaded = [QFontDatabase.addApplicationFont(str(path)) for path in FOLDER.glob("*.ttf")]
    if not loaded or min(loaded) < 0:
        log.warning("The bundled font could not be loaded")
        return
    font = QFont(FAMILY, 10)
    # Hinting distorts its round shapes on displays with a fractional scale.
    font.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
    app.setFont(font)


def chosen(family: str, size: int = 10) -> QFont:
    """The user's font, or the app's own when none was picked."""
    font = QFont(QApplication.font())
    if family:
        font.setFamily(family)
    font.setPointSize(size)
    return font
