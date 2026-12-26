import sys

import pytest
from PySide6.QtWidgets import QApplication

from quicknotes.core import log
from quicknotes.core.options import Options
from quicknotes.ui.settings import Settings
from quicknotes.ui.window import NoteWindow


@pytest.fixture
def logfile(tmp_path, monkeypatch):
    monkeypatch.setattr(sys, "excepthook", sys.excepthook)
    monkeypatch.setattr(log.threading, "excepthook", log.threading.excepthook)
    monkeypatch.setattr(log.Path, "home", lambda: tmp_path / "ada")
    log.start(tmp_path)
    yield tmp_path / log.FILE
    log.stop()


def test_log_has_no_note_text_name_or_home_folder(app, tmp_path, logfile, monkeypatch):
    monkeypatch.setattr("quicknotes.ui.window.QMessageBox.warning", lambda *args: None)
    folder = tmp_path / "ada" / "missing" / "Notes"
    window = NoteWindow(Options(str(folder), animate=False), tmp_path)
    window.set_target("Secret title.md")
    window.editor.setPlainText("secret text")
    window.save()
    assert window.saver.job and window.saver.job.wait(3000)
    app.processEvents()
    log.log.error("Broken path %s and %r", folder, str(folder))
    try:
        raise RuntimeError("boom")
    except RuntimeError as error:
        sys.excepthook(type(error), error, error.__traceback__)
    text = logfile.read_text(encoding="utf-8")
    assert "Save failed: FileNotFoundError" in text and "RuntimeError: boom" in text
    assert "ecret" not in text and "ada" not in text and text.count("~") >= 2

    dialog = Settings(window, window.config, window.apply_options)
    dialog.about.copy_report()
    copied = QApplication.clipboard().text()
    assert copied.startswith("Quick Notes ") and "Screens:" in copied and "boom" in copied
    assert str(folder) not in copied
    dialog.reject()
    window.draft_timer.stop()
    window.hide()
    window.deleteLater()


def test_unwritable_log_does_not_stop_the_app(tmp_path):
    log.start(tmp_path / "missing")
    log.log.info("nothing happens")
    log.stop()
