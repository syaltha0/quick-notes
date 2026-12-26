"""Every kind of package has to find itself again after an update or a login."""

import sys
from pathlib import Path

import pytest

from quicknotes.core import packaged, updates


@pytest.fixture
def linux(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    program = tmp_path / "mount/usr/lib/quick-notes/quick-notes"
    monkeypatch.setattr(sys, "executable", str(program))
    monkeypatch.setenv("APPDIR", str(tmp_path / "mount"))
    monkeypatch.setenv("APPIMAGE", str(tmp_path / "Quick Notes.AppImage"))
    return tmp_path


@pytest.fixture
def windows(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(tmp_path / "QuickNotes.exe"))
    return tmp_path


def test_source_copy_starts_an_existing_file():
    assert Path(packaged.launch_args()[1]).is_file()


def test_appimage_starts_and_replaces_the_file_itself(linux, monkeypatch):
    image = linux / "Quick Notes.AppImage"
    image.write_text("old")
    assert packaged.launch_args() == [str(image)]
    assert updates.install_kind() == "appimage"
    started = []
    monkeypatch.setattr(updates, "start", lambda command, folder: started.append(command))
    ready = linux / "ready"
    ready.write_text("new")
    updates.hand_over(ready)
    assert image.read_text() == "new" and started == [[str(image), "--background"]]
    assert not list(linux.glob("*.new"))


def test_other_appimage_around_us_is_not_ours(linux, monkeypatch):
    monkeypatch.setenv("APPDIR", str(linux / "another"))
    assert packaged.launch_args() == [sys.executable]
    assert updates.install_kind() == "manual"


def test_programs_get_the_system_libraries(linux, monkeypatch):
    monkeypatch.setenv("LD_LIBRARY_PATH", "/bundle")
    monkeypatch.setenv("LD_LIBRARY_PATH_ORIG", "/mine")
    packaged.settle_environment()
    assert packaged.os.environ["LD_LIBRARY_PATH"] == "/mine"
    monkeypatch.delenv("LD_LIBRARY_PATH_ORIG", raising=False)
    packaged.settle_environment()
    assert "LD_LIBRARY_PATH" not in packaged.os.environ


def test_windows_copies(windows, monkeypatch):
    assert updates.install_kind() == "portable" and packaged.portable_data() is None
    (windows / "Data").mkdir()
    assert packaged.portable_data() == windows / "Data"
    assert not updates.staging(windows / "Data").is_relative_to(windows)
    (windows / "Data").rmdir()
    (windows / "unins000.exe").touch()
    assert updates.install_kind() == "setup"
    started = []
    monkeypatch.setattr(updates, "start", lambda command, folder: started.append(command))
    updates.hand_over(windows / "QuickNotes-Setup.exe")
    assert "/UPDATE" in started[0]


def test_portable_data_survives_an_update(tmp_path):
    new, old = tmp_path / "new", tmp_path / "app"
    for folder, text in ((new, "empty"), (old, "mine")):
        (folder / "Data").mkdir(parents=True)
        (folder / "Data/settings.json").write_text(text)
    updates.replace_folder(new, old)
    assert (old / "Data/settings.json").read_text() == "mine"
    assert sorted(p.name for p in tmp_path.iterdir()) == ["app", "new"]


def test_data_left_by_an_interrupted_update_is_kept(tmp_path):
    kept = tmp_path / "app.old"
    (kept / "Data").mkdir(parents=True)
    updates.drop(kept)
    (moved,) = tmp_path.iterdir()
    assert (moved / "Data").is_dir()
