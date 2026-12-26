import json
from datetime import datetime
from pathlib import Path

import pytest

from quicknote.storage import (
    Options,
    join_entry,
    load_options,
    note_names,
    save_note,
    save_options,
    stamped,
)


def test_utf8_and_append(tmp_path):
    config = Options(str(tmp_path / "Özel notlar"))
    text = "  Türkçe 🫐\n\n- [ ] Şiir oku  "
    first = save_note(config, text)
    second = save_note(config, "ikinci")
    assert first == second
    assert first.read_bytes() == (text + "\n\nikinci\n").encode()
    assert second.suffix == ".md"
    assert not list(first.parent.glob("*.tmp"))


def test_no_empty_notes(tmp_path):
    with pytest.raises(ValueError):
        save_note(Options(str(tmp_path)), " \t\n")
    assert not list(tmp_path.iterdir())


def test_nextcloud_folder_detection(tmp_path, monkeypatch):
    from quicknote.storage import default_folder

    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    assert default_folder() == tmp_path / "Quick Notes"
    (tmp_path / "Nextcloud" / "Notes").mkdir(parents=True)
    assert default_folder() == tmp_path / "Nextcloud" / "Notes"
    (tmp_path / "Nextcloud" / "Notlar").mkdir()
    assert default_folder() == tmp_path / "Nextcloud" / "Notlar"


def test_missing_sync_root(tmp_path):
    with pytest.raises(FileNotFoundError):
        save_note(Options(str(tmp_path / "missing" / "notes")), "not")


def test_failed_write_leaves_no_files(tmp_path, monkeypatch):
    def fail(*args):
        raise PermissionError

    path = save_note(Options(str(tmp_path)), "eski")
    monkeypatch.setattr(Path, "replace", fail)
    with pytest.raises(PermissionError):
        save_note(Options(str(tmp_path)), "not")
    assert list(tmp_path.iterdir()) == [path]
    assert path.read_bytes() == b"eski\n"


def test_settings_roundtrip(tmp_path):
    path = tmp_path / "settings.json"
    config = Options(str(tmp_path), theme="Gece", drafts=False, default_note="Ev.txt")
    save_options(path, config)
    assert load_options(path) == config
    assert save_note(config, "Selam").suffix == ".txt"
    path.write_text(json.dumps({"default_note": "../other"}))
    with pytest.raises(ValueError):
        load_options(path)


@pytest.mark.parametrize("ending", ["", "\n", "\n\n", "\n \n\n", "\n\n\t"])
def test_exactly_one_blank_line(ending):
    assert join_entry("ilk" + ending, "\n\n  ikinci\n\n") == "ilk\n\n  ikinci\n"
    assert join_entry("", "\n  deneme\n\n") == "  deneme\n"
    assert join_entry("\ufeffilk\r\n", "iki\nüç") == "\ufeffilk\r\n\r\niki\r\nüç\r\n"


def test_existing_and_nested_notes(tmp_path):
    (tmp_path / "Okul").mkdir()
    (tmp_path / "Okul" / "Ders.md").write_bytes(b"ders\r\n")
    (tmp_path / "b.txt").touch()
    (tmp_path / "a.js").touch()
    (tmp_path / ".secret.md").touch()
    assert note_names(tmp_path) == ["b.txt", "Okul/Ders.md"]
    config = Options(str(tmp_path))
    path = save_note(config, "not", "Okul/Ders.md")
    assert path.read_bytes() == b"ders\r\n\r\nnot\r\n"
    assert not (tmp_path / config.default_note).exists()


@pytest.mark.parametrize(
    "target", ["../x.md", "C:/x.md", ".env", "/tmp/file", "a.exe", "x\\b.md", ""]
)
def test_invalid_target(tmp_path, target):
    with pytest.raises(ValueError):
        save_note(Options(str(tmp_path)), "metin", target)


def test_concurrent_update_not_overwritten(tmp_path, monkeypatch):
    import quicknote.storage as storage

    config = Options(str(tmp_path))
    path = save_note(config, "önce")
    real_write = storage.atomic_write

    def change(*args):
        path.write_bytes(b"updated by sync")
        real_write(*args)

    monkeypatch.setattr(storage, "atomic_write", change)
    with pytest.raises(OSError):
        save_note(config, "ikinci")
    assert path.read_bytes() == b"updated by sync"


@pytest.mark.parametrize(
    ("stamp", "expected"),
    [
        ("Kapalı", "\n- bir\n- iki"),
        ("Saat", "09:05\n- bir\n- iki"),
        ("Tarih ve saat", "03.02.2027 09:05\n- bir\n- iki"),
    ],
)
def test_stamp_goes_above_the_entry(stamp, expected):
    now = datetime(2027, 2, 3, 9, 5)
    assert stamped("\n- bir\n- iki", stamp, now) == expected
