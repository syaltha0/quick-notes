"""Pictures travel with the entry, and nothing is lost or left behind on the way."""

import os
import time
from pathlib import Path
from threading import Event
from unittest.mock import patch

import pytest
from PySide6.QtCore import QMimeData, QThreadPool, QUrl
from PySide6.QtGui import QImage
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QMessageBox

from quicknotes.core.cloud import CloudError, Nextcloud, Offline
from quicknotes.core.images import FOLDER, Pasted, contains, relink, remove_link
from quicknotes.core.notes import save_entry, undo_note
from quicknotes.core.options import Options
from quicknotes.core.outbox import Outbox
from quicknotes.ui.peek import Peek, excerpt
from quicknotes.ui.thumbnails import has_pictures
from quicknotes.ui.window import NoteWindow

REMOTE = Options("", server="https://cloud.example.test", username="demo", remote=True)


@pytest.fixture
def pasted(tmp_path):
    return Pasted(tmp_path / "pasted")


@pytest.fixture
def notes(tmp_path):
    folder = tmp_path / "notes"
    folder.mkdir()
    return Options(str(folder))


def test_entry_and_picture_arrive_together_and_leave_together(notes, pasted):
    name = pasted.add(b"picture")
    receipt = save_entry(notes, f"Bak:\n![](pasted/{name})", "İş/Not.md", pasted)
    folder = Path(notes.folder) / "İş"
    assert (folder / "Not.md").read_text(encoding="utf-8") == f"Bak:\n![]({FOLDER}/{name})\n"
    assert (folder / FOLDER / name).read_bytes() == b"picture"
    undo_note(receipt)
    assert list(folder.iterdir()) == []
    assert pasted.used(f"![](pasted/{name})")  # Still there for another try.


def test_undo_keeps_other_pictures(notes, pasted):
    first, second = pasted.add(b"1"), pasted.add(b"2")
    save_entry(notes, f"![](pasted/{first})", "A.md", pasted)
    undo_note(save_entry(notes, f"![](pasted/{second})", "A.md", pasted))
    assert [p.name for p in (Path(notes.folder) / FOLDER).iterdir()] == [first]


def test_same_picture_can_be_saved_again(notes, pasted):
    text = f"![](pasted/{pasted.add(b'1')})"
    save_entry(notes, text, "A.md", pasted)
    undo_note(save_entry(notes, text, "A.md", pasted))
    # The first entry still needs the shared file.
    (stored,) = (Path(notes.folder) / FOLDER).iterdir()
    assert stored.read_bytes() == b"1"
    stored.write_bytes(b"from another device")
    save_entry(notes, text, "A.md", pasted)
    contents = {p.read_bytes() for p in (Path(notes.folder) / FOLDER).iterdir()}
    assert contents == {b"1", b"from another device"}


def test_failed_save_leaves_no_picture(notes, pasted):
    (Path(notes.folder) / "A.md").write_bytes(b"\xff\xfe\x00")
    with pytest.raises(ValueError):
        save_entry(notes, f"![](pasted/{pasted.add(b'x')})", "A.md", pasted)
    assert [p.name for p in Path(notes.folder).iterdir()] == ["A.md"]


def test_unknown_and_unsafe_links_stay_text(notes, pasted):
    text = "![](pasted/missing.png) ![](pasted/../../secret.png) ![a](https://x.test/y.png)"
    assert pasted.used(text) == [] and relink(text, {}.get) == text
    save_entry(notes, text, "A.md", pasted)
    assert not (Path(notes.folder) / FOLDER).exists()


def test_link_helpers():
    text = "bir\n![](pasted/a.png)\niki ![x](pasted/b.png) üç"
    assert remove_link(text, "a.png") == "bir\niki ![x](pasted/b.png) üç"
    assert remove_link(text, "b.png") == "bir\n![](pasted/a.png)\niki  üç"
    assert contains("önce\n\nbir\n![](.attachments.4/a%20(1.png)\niki ![x](q/b.png) üç\n", text)
    assert not contains("bir\niki", text) and contains("a (b) c", "(b)")


def test_big_pictures_are_refused(pasted, monkeypatch):
    monkeypatch.setattr("quicknotes.core.images.MAX_IMAGE", 3)
    with pytest.raises(ValueError):
        pasted.add(b"1234")
    assert not pasted.folder.exists()


def test_old_pictures_are_cleaned_unless_needed(pasted):
    old, needed, new = (pasted.add(bytes([i])) for i in range(3))
    for name in (old, needed):
        os.utime(pasted.folder / name, (0.0, time.time() - 30 * 86400))
    pasted.clean(f"![](pasted/{needed})")
    assert sorted(p.name for p in pasted.folder.iterdir()) == sorted([needed, new])


def test_nextcloud_gets_the_picture_before_the_text(pasted):
    name = pasted.add(b"png bytes")
    api = Nextcloud(REMOTE, "fake")
    note = {"id": 7, "title": "A", "category": "", "etag": "e", "content": "eski\n"}
    after = f"eski\n\n![](.attachments.7/{name})\n"
    replies = [[note], note, note, note | {"content": after}]
    with (
        patch.object(api, "request", side_effect=replies) as request,
        patch.object(api, "call", return_value={"filename": f".attachments.7/{name}"}) as call,
    ):
        api.append("A.md", f"![](pasted/{name})", pasted=pasted)
    method, path, payload, headers = call.call_args.args
    assert (method, path) == ("POST", "/index.php/apps/notes/api/v1/attachment/7")
    assert b"png bytes" in payload and f'filename="{name}"'.encode() in payload
    assert headers["Content-Type"].startswith("multipart/form-data; boundary=")
    assert request.call_args.args[2] == {"content": after}


def test_old_server_explains_missing_picture_support(pasted):
    api = Nextcloud(REMOTE, "fake")
    path = pasted.folder / pasted.add(b"x")
    with (
        patch.object(api, "call", side_effect=CloudError("x", rejected=True, status=400)),
        pytest.raises(CloudError, match="4.12.3"),
    ):
        api.upload(1, path)


def test_queued_entry_keeps_its_picture(tmp_path, pasted, monkeypatch):
    monkeypatch.setattr("quicknotes.core.cloud.credential", lambda config: "fake")
    name = pasted.add(b"x")
    box = Outbox(tmp_path / "outbox.json", pasted)
    box.add(REMOTE, "A.md", f"![](pasted/{name})")
    with patch.object(Nextcloud, "append") as append:
        box.flush(REMOTE)
    assert append.call_args.kwargs["pasted"].used(append.call_args.args[1])


# In the window


@pytest.fixture
def window(app, tmp_path):
    (tmp_path / "notes").mkdir()
    window = NoteWindow(Options(str(tmp_path / "notes"), animate=False), tmp_path)
    window.reveal()
    app.processEvents()
    yield window
    window.draft_timer.stop()
    window.hide()
    window.deleteLater()
    app.processEvents()


def screenshot() -> QMimeData:
    image = QImage(400, 300, QImage.Format.Format_RGB32)
    image.fill(0x336699)
    data = QMimeData()
    data.setImageData(image)
    return data


def test_paste_show_remove_and_save(app, window):
    window.editor.setPlainText("önce")
    window.editor.moveCursor(window.editor.textCursor().MoveOperation.End)
    height = window.height()
    window.editor.insertFromMimeData(screenshot())
    window.editor.insertFromMimeData(screenshot())
    app.processEvents()
    strip = window.thumbnails
    assert len(strip.items) == 2 and strip.isVisible() and window.height() > height
    assert not strip.items[0].picture.isNull()
    strip.items[0].click()
    assert len(strip.items) == 1 and window.editor.toPlainText().count("pasted/") == 1
    window.editor.undo()
    assert len(strip.items) == 2
    window.save()
    assert window.saver.job and window.saver.job.wait(3000)
    app.processEvents()
    folder = Path(window.config.folder)
    text = (folder / "Quick Notes.md").read_text(encoding="utf-8")
    assert text.startswith("önce\n![](attachments/") and "pasted/" not in text
    assert len(list((folder / FOLDER).iterdir())) == 2
    assert not strip.items and not strip.isVisible()


def test_picture_files_and_office_text(window, tmp_path):
    path = tmp_path / "Fotoğraf 1.JPG"
    screenshot().imageData().save(str(path), "JPG")
    data = QMimeData()
    data.setUrls([QUrl.fromLocalFile(str(path)), QUrl.fromLocalFile(str(tmp_path / "x.txt"))])
    assert has_pictures(data)
    window.editor.insertFromMimeData(data)
    assert len(window.thumbnails.items) == 1
    office = screenshot()
    office.setText("hücre")
    assert not has_pictures(office)


def test_draft_brings_its_picture_back(app, window):
    window.editor.insertFromMimeData(screenshot())
    window.dismiss()
    again = NoteWindow(window.config, window.data)
    assert len(again.thumbnails.items) == 1
    window.saver.clean_pictures()
    assert again.saver.pasted.used(again.editor.toPlainText())
    again.deleteLater()


def test_picture_that_cannot_be_kept_is_reported(window, monkeypatch):
    def full(*args):
        raise OSError(28, "disk full")

    monkeypatch.setattr(Pasted, "add", full)
    window.editor.insertFromMimeData(screenshot())
    assert window.status.text() == "Picture not added" and not window.editor.toPlainText()


# Looking at the note


def peek(app, window):
    dialog = Peek(window, window.config, window.target)
    dialog.show()
    assert QThreadPool.globalInstance().waitForDone(3000)
    app.processEvents()
    return dialog


def test_peek_shows_where_the_entry_goes(app, window):
    dialog = peek(app, window)
    assert "first entry" in dialog.status.text() and not dialog.open_button.isEnabled()
    dialog.reject()
    path = Path(window.config.folder) / "Quick Notes.md"
    path.write_text("\n".join(f"satır {i}" for i in range(1000)), encoding="utf-8")
    dialog = peek(app, window)
    text = dialog.view.toPlainText()
    assert text.startswith("…") and text.endswith("satır 999") and dialog.view.isReadOnly()
    assert dialog.view.verticalScrollBar().value() == dialog.view.verticalScrollBar().maximum()
    assert dialog.url and dialog.url.toLocalFile().endswith("Quick Notes.md")
    dialog.reject()
    assert excerpt("a\nb", start=True) == "a\nb"
    assert excerpt("\n".join("x" * 900), start=True).endswith("…")
    assert len(excerpt("x" * 1_000_000, start=False)) < 5000


def test_peek_closes_without_waiting_for_the_answer(app, window, monkeypatch):
    gate = Event()
    monkeypatch.setattr("quicknotes.ui.peek.look_up", lambda config, name: gate.wait(5))
    dialog = Peek(window, window.config, window.target)
    dialog.show()
    start = time.monotonic()
    dialog.reject()
    dialog.deleteLater()
    app.processEvents()
    assert time.monotonic() - start < 1 and not dialog.isVisible()
    gate.set()
    assert QThreadPool.globalInstance().waitForDone(3000)
    app.processEvents()


def test_peek_reports_a_missing_connection(app, window, monkeypatch):
    def offline(*args):
        raise Offline("No connection.")

    monkeypatch.setattr("quicknotes.core.cloud.credential", lambda config: "fake")
    monkeypatch.setattr(Nextcloud, "notes", offline)
    window.config = REMOTE
    dialog = peek(app, window)
    assert dialog.status.text() == "No connection."
    dialog.reject()


def test_default_change_leaves_the_picked_note_alone(window, monkeypatch):
    monkeypatch.setattr(QMessageBox, "warning", lambda *args: None)
    monkeypatch.setattr(window.hotkey, "bind", lambda key: None)
    from dataclasses import replace

    window.set_target("İş.md")
    login = False
    monkeypatch.setattr("quicknotes.ui.storing.starts_at_login", lambda: login)
    window.apply_options(replace(window.config, default_note="Ev.md"), login)
    assert window.target == "İş.md"
    window.set_target("Ev.md")
    window.apply_options(replace(window.config, default_note="Okul.md"), login)
    assert window.target == "Okul.md"
    QTest.qWait(1)
