"""Updates are found, verified and installed without ever losing the working copy."""

import hashlib
import io
import json
import tarfile
import time
import urllib.error
import zipfile

import pytest
from PySide6.QtTest import QTest

from quicknotes.core import updates
from quicknotes.core.options import Options
from quicknotes.core.state import State
from quicknotes.core.updates import Release, UpdateError
from quicknotes.ui.settings import ABOUT, Settings
from quicknotes.ui.updater import Updater
from quicknotes.ui.window import NoteWindow


def windows_archive(extra: str = "") -> bytes:
    file = io.BytesIO()
    with zipfile.ZipFile(file, "w") as archive:
        archive.writestr("QuickNotes/QuickNotes.exe", "new program")
        archive.writestr("QuickNotes/_internal/library.dll", "library")
        if extra:
            archive.writestr(extra, "outside")
    return file.getvalue()


@pytest.fixture
def github(monkeypatch):
    """A pretend GitHub that serves one release."""
    monkeypatch.setattr(updates, "install_kind", lambda: "portable")
    content = windows_archive()
    asset = {
        "name": "QuickNotes-Portable.zip",
        "browser_download_url": "https://github.com/file.zip",
        "digest": "sha256:" + hashlib.sha256(content).hexdigest(),
        "size": len(content),
    }
    replies = {
        updates.API: {"tag_name": "v99.1.0", "assets": [asset]},
        asset["browser_download_url"]: content,
    }

    def fetch(url, timeout=0):
        reply = replies[url]
        if isinstance(reply, Exception):
            raise reply
        return io.BytesIO(reply if isinstance(reply, bytes) else json.dumps(reply).encode())

    monkeypatch.setattr(updates, "fetch", fetch)
    return replies


def test_version_order():
    order = ["0.9.0", "v0.9.1", "0.10.0", "1.0", "1.0.1"]
    assert sorted(order, key=updates.number) == order
    assert updates.number("1.0-beta") == updates.number("main") == ()


@pytest.mark.parametrize("tag", ["v0.1.0", "v1.0.0-beta", "nightly", "v" + updates.__version__])
def test_only_newer_finished_versions_count(github, tag):
    github[updates.API]["tag_name"] = tag
    assert updates.find() is None


def test_nothing_released_yet_is_not_an_error(github):
    github[updates.API] = urllib.error.HTTPError(updates.API, 404, "", {}, None)  # ty: ignore
    assert updates.find() is None
    github[updates.API] = urllib.error.HTTPError(updates.API, 500, "", {}, None)  # ty: ignore
    with pytest.raises(UpdateError):
        updates.find()


def test_release_without_a_checksum_only_offers_its_page(github):
    github[updates.API]["assets"][0]["digest"] = None
    found = updates.find()
    assert found and not found.url and found.page.endswith("/releases/tag/v99.1.0")


def test_plain_http_is_refused():
    with pytest.raises(UpdateError):
        updates.fetch("http://github.com/file.zip")


def test_download_verify_and_unpack(github, tmp_path):
    release = updates.find()
    assert release
    seen = []
    ready = updates.prepare(release, tmp_path, seen.append)
    assert (ready / "QuickNotes.exe").read_text() == "new program" and seen[-1] == 100
    assert not list((tmp_path / "update").glob("*.zip"))
    updates.clean(tmp_path)
    assert not (tmp_path / "update").exists()


def test_changed_download_is_deleted(github, tmp_path):
    release = updates.find()
    assert release
    github[release.url] += b"tampered"
    with pytest.raises(UpdateError):
        updates.prepare(release, tmp_path, lambda percent: None)
    assert not [p for p in tmp_path.rglob("*") if p.is_file()]


def test_archive_cannot_write_outside(tmp_path):
    archive = tmp_path / "in" / "file.zip"
    archive.parent.mkdir()
    archive.write_bytes(windows_archive("../../evil.txt"))
    with pytest.raises(UpdateError):
        updates.unpack(archive)
    assert not (tmp_path / "evil.txt").exists() and not (archive.parent / "evil.txt").exists()


def test_linux_archive(tmp_path):
    archive = tmp_path / "QuickNotes-Linux.tar.gz"
    with tarfile.open(archive, "w:gz") as file:
        info = tarfile.TarInfo("quick-notes/install_linux.py")
        file.addfile(info, io.BytesIO())
    assert (updates.unpack(archive) / "install_linux.py").is_file()


def folders(tmp_path):
    new, old = tmp_path / "new", tmp_path / "app"
    for folder, text in ((new, "new"), (old, "old")):
        folder.mkdir()
        (folder / "QuickNotes.exe").write_text(text)
    (old / "leftover.dll").touch()
    return new, old


def test_program_folder_is_replaced(tmp_path):
    new, old = folders(tmp_path)
    updates.replace_folder(new, old)
    assert [p.name for p in old.iterdir()] == ["QuickNotes.exe"]
    assert (old / "QuickNotes.exe").read_text() == "new"
    assert sorted(p.name for p in tmp_path.iterdir()) == ["app", "new"]


def test_locked_leftovers_go_with_the_next_start(tmp_path, monkeypatch):
    _new, old = folders(tmp_path)
    left = updates.beside(old)
    left.mkdir()
    monkeypatch.setattr(updates, "install_kind", lambda: "portable")
    monkeypatch.setattr(updates.sys, "executable", str(old / "QuickNotes.exe"))
    updates.clean(tmp_path)
    assert not left.exists() and old.exists()


def test_failed_copy_brings_the_old_version_back(tmp_path, monkeypatch):
    new, old = folders(tmp_path)

    def full(source, target):
        target.mkdir()
        (target / "half").touch()
        raise OSError("disk full")

    monkeypatch.setattr(updates.shutil, "copytree", full)
    with pytest.raises(OSError):
        updates.replace_folder(new, old)
    assert (old / "QuickNotes.exe").read_text() == "old" and (old / "leftover.dll").exists()
    assert not (old / "half").exists()


def settle(updater):
    for _attempt in range(300):
        QTest.qWait(10)
        if updater.job is None:
            return
    raise AssertionError("still working")


@pytest.fixture
def updater(app, tmp_path):
    updater = Updater(tmp_path, State(tmp_path / "state.json"))
    yield updater
    updater.clock.stop()


def test_daily_check_tells_once(github, updater):
    told = []
    updater.found.connect(told.append)
    updater.look()
    assert updater.job is None  # The setting is off.
    updater.clock.start()
    updater.look()
    settle(updater)
    updater.look()
    assert updater.job is None  # Already checked today.
    updater.state.put(update_checked=time.time() - 90_000)
    updater.look()
    settle(updater)
    assert told == ["99.1.0"] and updater.phase == "available"


def test_failed_daily_check_stays_quiet(github, updater):
    github[updates.API] = OSError("no network")
    updater.clock.start()
    updater.look()
    settle(updater)
    assert updater.phase == "idle" and not updater.describe()
    updater.check(asked=True)
    settle(updater)
    assert updater.phase == "failed" and "GitHub" in updater.describe()


def test_about_page_checks_and_installs(app, github, tmp_path, monkeypatch):
    monkeypatch.setattr("quicknotes.ui.settings.about.install_kind", lambda: "portable")
    window = NoteWindow(Options(str(tmp_path)), tmp_path)
    ready = []
    window.updater.ready.connect(lambda: ready.append(window.updater.folder))
    dialog = Settings(window, window.config, window.apply_options)
    dialog.show()
    dialog.show_section(ABOUT)
    about = dialog.about
    assert about.action.text() == "Check now" and not about.status.isVisible()
    about.action.click()
    assert not about.action.isEnabled()
    settle(window.updater)
    assert about.action.text() == "Update and restart" and "99.1.0" in about.status.text()
    about.action.click()
    settle(window.updater)
    assert len(ready) == 1 and (ready[0] / "QuickNotes.exe").is_file()
    dialog.reject()
    dialog.deleteLater()
    window.deleteLater()


def test_source_checkout_opens_the_page(updater, monkeypatch):
    opened = []
    monkeypatch.setattr(
        "quicknotes.ui.updater.QDesktopServices.openUrl", lambda url: opened.append(url.toString())
    )
    updater.release = Release("2.0", "https://github.com/page")
    updater.install()
    assert opened == ["https://github.com/page"] and updater.job is None
