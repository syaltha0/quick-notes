import gc
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QCoreApplication, QEvent
from PySide6.QtGui import QFontDatabase
from PySide6.QtWidgets import QApplication

from quicknotes.core import i18n
from quicknotes.core.options import Options
from quicknotes.ui import motion
from quicknotes.ui.setup import dress
from quicknotes.ui.sweep import ENOUGH


@pytest.fixture(scope="session")
def app():
    app = QApplication.instance() or QApplication([])
    assert isinstance(app, QApplication)
    if not QFontDatabase.families() and os.name == "nt":
        # The Windows offscreen plugin does not enumerate system fonts.
        for filename in ("segoeui.ttf", "segoeuib.ttf", "arial.ttf"):
            QFontDatabase.addApplicationFont(os.path.join(os.environ["WINDIR"], "Fonts", filename))
    dress(app)
    return app


@pytest.fixture(autouse=True)
def still(request, monkeypatch):
    """Tests look at final states. Those about motion ask for the moving fixture."""
    if "moving" not in request.fixturenames:
        monkeypatch.setattr(motion, "reduced_motion", lambda: True)
    motion.configure(Options(""))


@pytest.fixture
def moving(monkeypatch):
    monkeypatch.setattr(motion, "reduced_motion", lambda: False)
    motion.configure(Options(""))
    assert motion.active()


@pytest.fixture(autouse=True)
def english():
    i18n.set_language("en")
    yield
    i18n.set_language("en")


@pytest.fixture(autouse=True)
def tidy():
    """Really delete closed windows. Outside the app's main loop, processEvents() keeps them."""
    yield
    if QApplication.instance():
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    if gc.get_count()[0] > ENOUGH:
        gc.collect()
