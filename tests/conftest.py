import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtGui import QFontDatabase
from PySide6.QtWidgets import QApplication

from quicknotes import i18n


@pytest.fixture(scope="session")
def app():
    app = QApplication.instance() or QApplication([])
    assert isinstance(app, QApplication)
    if not QFontDatabase.families() and os.name == "nt":
        # The Windows offscreen plugin does not enumerate system fonts.
        for filename in ("segoeui.ttf", "segoeuib.ttf", "arial.ttf"):
            QFontDatabase.addApplicationFont(os.path.join(os.environ["WINDIR"], "Fonts", filename))
    app.setStyle("Fusion")
    return app


@pytest.fixture(autouse=True)
def english():
    i18n.set_language("en")
    yield
    i18n.set_language("en")
