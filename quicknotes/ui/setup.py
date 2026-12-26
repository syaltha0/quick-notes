"""What every process that shows our windows does to its application object first."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from . import fonts
from .sweep import Sweeper


def dress(app: QApplication) -> None:
    app.setStyle("Fusion")
    fonts.load(app)
    Sweeper(app)
    # Windows slides an old picture of a list across the new one. Ours fade in instead.
    for effect in (
        Qt.UIEffect.UI_AnimateCombo,
        Qt.UIEffect.UI_AnimateMenu,
        Qt.UIEffect.UI_FadeMenu,
        Qt.UIEffect.UI_AnimateTooltip,
        Qt.UIEffect.UI_FadeTooltip,
    ):
        app.setEffectEnabled(effect, False)
