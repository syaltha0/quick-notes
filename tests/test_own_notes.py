"""Creating notes from the interface, and notes with a format of their own."""

import json
from dataclasses import replace
from datetime import datetime
from unittest.mock import patch

import pytest
from PySide6.QtCore import QThreadPool, QTimer
from PySide6.QtWidgets import QApplication

from quicknotes.core.cloud import CloudError, Nextcloud, Offline
from quicknotes.core.options import Options, for_note, load_options, save_options
from quicknotes.core.outbox import Outbox
from quicknotes.ui.note_dialog import NoteDialog
from quicknotes.ui.picker import NotePicker
from quicknotes.ui.window import NoteWindow

NOW = datetime(2026, 12, 27, 14, 5)
STAMPED = {"stamp": "time", "entry": "bullet"}


@pytest.fixture
def window(app, tmp_path, monkeypatch):
    window = NoteWindow(Options(str(tmp_path / "notes"), animate=False), tmp_path)
    monkeypatch.setattr(window.hotkey, "bind", lambda key: None)
    window.reveal()
    yield window
    window.draft_timer.stop()
    window.saver.retry.stop()
    window.hide()
    window.deleteLater()


def save(window, text):
    window.editor.setPlainText(text)
    window.save()
    assert window.saver.job.wait(3000)
    QApplication.processEvents()


def when_open(use):
    """Use the note dialog as soon as it is open, however slow this machine is."""

    def look():
        dialog = QApplication.activeModalWidget()
        if isinstance(dialog, NoteDialog):
            use(dialog)
        else:
            QTimer.singleShot(10, look)

    QTimer.singleShot(0, look)


def answer(name, *, own=False):
    def fill(dialog):
        dialog.edit.setText(name)
        if own:
            dialog.own.setChecked(True)
            dialog.page.stamp.set_value("time")
        dialog.done_button.click()

    when_open(fill)


def test_ctrl_n_creates_a_note_with_its_own_format(window):
    answer("Günlük/İş", own=True)
    window.pick_note(new=True)
    path = window.data / "notes" / "Günlük" / "İş.md"
    assert path.read_bytes() == b"" and window.target == "Günlük/İş.md"
    stored = load_options(window.data / "settings.json").note_formats
    assert stored["Günlük/İş.md"]["stamp"] == "time"
    save(window, "toplantı")
    lines = path.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 2 and ":" in lines[0] and lines[1] == "toplantı"
    save(window, "damgasız")
    assert (window.data / "notes" / "Quick Notes.md").read_text(encoding="utf-8") == "damgasız\n"


def test_one_note_stays_without_the_general_time(window):
    window.config = replace(
        window.config, stamp="datetime", note_formats={"Liste.md": {"stamp": "off"}}
    )
    window.target = "Liste.md"
    save(window, "süt")
    assert (window.data / "notes" / "Liste.md").read_text(encoding="utf-8") == "süt\n"


def test_searched_name_is_created_when_chosen(window):
    picker = NotePicker(window, window.config, window.target)
    picker.show()
    picker.search.setText("Yeni fikir")
    assert not picker.tune.isEnabled()
    picker.choose.click()
    assert (window.data / "notes" / "Yeni fikir.md").exists()
    assert picker.selected() == "Yeni fikir.md" and not picker.isVisible()


def test_taken_and_impossible_names_keep_the_dialog_open(window):
    dialog = NoteDialog(window, window.config, "", taken=["Kitap.md"])
    dialog.show()
    for name in ("kitap", "", "a:b"):
        dialog.edit.setText(name)
        dialog.accept()
        assert dialog.isVisible() and dialog.help.text()
    dialog.reject()


def test_format_can_be_given_and_taken_back(window):
    notes = window.data / "notes"
    notes.mkdir()
    (notes / "Kitap.md").touch()
    picker = NotePicker(window, window.config, window.target)
    picker.formats_changed.connect(window.give_format)
    picker.show()
    picker.search.setText("kitap")

    def switch(dialog, on):
        assert dialog.own.isChecked() != on
        dialog.own.setChecked(on)
        dialog.accept()

    when_open(lambda dialog: switch(dialog, True))
    picker.tune.click()
    assert "Kitap.md" in window.config.note_formats
    when_open(lambda dialog: switch(dialog, False))
    picker.tune.click()
    assert window.config.note_formats == {}
    picker.reject()


def test_daily_note_uses_the_format_of_its_pattern():
    config = Options("", note_formats={"Gün {tarih}.md": STAMPED})
    assert for_note(config, "Gün {tarih}.md", NOW).stamp == "time"
    assert for_note(config, "Gün 2026-12-27.md", NOW).stamp == "time"
    assert for_note(config, "Gün 2026-12-26.md", NOW).stamp == "off"


def test_damaged_formats_are_dropped(tmp_path):
    path = tmp_path / "settings.json"
    save_options(path, Options(str(tmp_path)))
    values = json.loads(path.read_text(encoding="utf-8"))
    values["note_formats"] = {
        "A.md": {"stamp": "time", "gap": 3, "folder": "/", "clock12": "yes"},
        "B.md": {"entry": "?"},
        "C.md": 5,
        "../D.md": STAMPED,
    }
    path.write_text(json.dumps(values), encoding="utf-8")
    assert load_options(path).note_formats == {"A.md": {"stamp": "time"}}


CLOUD = Options("", server="https://cloud.example.test", username="demo", remote=True)


def test_new_note_on_the_server():
    api = Nextcloud(CLOUD, "test-only")
    made = {"id": 4, "category": "İş", "title": "Ders (2)", "content": ""}
    with patch.object(api, "request", side_effect=[[], made]) as request:
        assert api.add_note("İş/Ders.md") == "İş/Ders (2).md"
        assert request.call_args.args[:2] == ("POST", "")
    with patch.object(api, "request", side_effect=[[made]]), pytest.raises(CloudError):
        api.add_note("İş/Ders (2).md")


@pytest.mark.parametrize(
    ("result", "chosen"),
    [("A.md", "A.md"), ("A (2).md", "A (2).md"), (Offline("yok"), "A.md"), (CloudError("ret"), "")],
)
def test_picker_waits_for_the_server(window, monkeypatch, result, chosen):
    monkeypatch.setattr("quicknotes.core.cloud.credential", lambda c: "fake")
    monkeypatch.setattr(Nextcloud, "notes", lambda self: {})

    def add(self, name):
        if isinstance(result, Exception):
            raise result
        return result

    monkeypatch.setattr(Nextcloud, "add_note", add)

    def deliver():
        QThreadPool.globalInstance().waitForDone(3000)
        QApplication.processEvents()

    picker = NotePicker(window, CLOUD, "Quick Notes.md")
    picker.show()
    deliver()
    picker.search.setText("A")
    picker.choose.click()
    assert picker.creating and not picker.new.isEnabled()
    deliver()
    assert picker.made == chosen and picker.isVisible() == (not chosen)
    if not chosen:
        assert picker.key_help.text() == "ret" and picker.choose.isEnabled()
    picker.reject()


def test_waiting_entries_keep_their_place_in_the_note(tmp_path, monkeypatch):
    monkeypatch.setattr("quicknotes.core.cloud.credential", lambda c: "fake")
    box = Outbox(tmp_path / "outbox.json")
    box.add(replace(CLOUD, insert="start", gap="none"), "A.md", "bir")
    box.add(CLOUD, "B.md", "iki")
    places = []
    monkeypatch.setattr(
        Nextcloud,
        "append",
        lambda self, *args, **kw: places.append((self.config.insert, self.config.gap)),
    )
    assert box.flush(replace(CLOUD, gap="rule")) == 2
    assert places == [("start", "none"), ("end", "blank")]
