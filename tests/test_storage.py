import json
import sys
from datetime import datetime
from pathlib import Path

import pytest

from quicknotes.core import i18n
from quicknotes.core.names import expand_name, note_names
from quicknotes.core.notes import format_entry, join_entry, save_note, undo_note
from quicknotes.core.options import (
    Options,
    default_folder,
    default_options,
    load_options,
    save_options,
)

NOW = datetime(2027, 2, 3, 9, 5)


def read(config, name="Quick Notes.md"):
    return (Path(config.folder) / name).read_bytes()


def test_utf8_and_append(tmp_path):
    config = Options(str(tmp_path / "Özel notlar"))
    text = "  Türkçe 🫐\n\n- [ ] Şiir oku  "
    save_note(config, text)
    assert save_note(config, "ikinci").target == "Quick Notes.md"
    assert read(config) == (text + "\n\nikinci\n").encode()
    assert not list(Path(config.folder).glob("*.tmp"))


def test_no_empty_notes(tmp_path):
    with pytest.raises(ValueError):
        save_note(Options(str(tmp_path)), " \t\n")
    assert not list(tmp_path.iterdir())


def test_nextcloud_folder_detection(tmp_path, monkeypatch):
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

    config = Options(str(tmp_path))
    save_note(config, "eski")
    monkeypatch.setattr(Path, "replace", fail)
    with pytest.raises(PermissionError):
        save_note(config, "not")
    assert len(list(tmp_path.iterdir())) == 1
    assert read(config) == b"eski\n"


def test_settings_roundtrip(tmp_path):
    path = tmp_path / "settings.json"
    config = Options(str(tmp_path), theme="night", drafts=False, default_note="Ev.txt", scale=150)
    save_options(path, config)
    assert load_options(path) == config
    save_note(config, "Selam")
    assert read(config, "Ev.txt") == b"Selam\n"


def test_one_bad_setting_does_not_reset_the_others(tmp_path):
    path = tmp_path / "settings.json"
    bad = {"default_note": "../other", "size": 900, "stamp": "never", "enter": "yes"}
    path.write_text(json.dumps(bad | {"theme": "plum", "width": 700}), encoding="utf-8")
    loaded, usual = load_options(path), default_options()
    assert (loaded.theme, loaded.width) == ("plum", 700)
    assert loaded.default_note == usual.default_note
    assert (loaded.size, loaded.stamp, loaded.enter) == (usual.size, usual.stamp, usual.enter)


def test_first_start_names_the_default_note_in_the_interface_language():
    i18n.set_language("tr")
    assert default_options().default_note == "Hızlı Notlar.md"


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX permissions")
def test_settings_are_private(tmp_path):
    path = tmp_path / "settings.json"
    save_options(path, Options(str(tmp_path)))
    assert path.stat().st_mode & 0o077 == 0


@pytest.mark.parametrize("ending", ["", "\n", "\n\n", "\n \n\n", "\n\n\t"])
def test_exactly_one_blank_line(ending):
    assert join_entry("ilk" + ending, "\n\n  ikinci\n\n") == "ilk\n\n  ikinci\n"
    assert join_entry("", "\n  deneme\n\n") == "  deneme\n"
    assert join_entry("\ufeffilk\r\n", "iki\nüç") == "\ufeffilk\r\n\r\niki\r\nüç\r\n"


@pytest.mark.parametrize(
    ("gap", "expected"),
    [("blank", "a\n\nb\n"), ("none", "a\nb\n"), ("rule", "a\n\n---\n\nb\n")],
)
def test_gap_between_entries(gap, expected):
    assert join_entry("a\n", "b", gap=gap) == expected
    assert join_entry("", "b", gap=gap) == "b\n"


def test_insert_at_the_beginning_keeps_front_matter_and_title():
    old = "---\ntags: [x]\n---\n\n# Günlük\n\neski\n"
    assert join_entry(old, "yeni", insert="start") == (
        "---\ntags: [x]\n---\n\n# Günlük\n\nyeni\n\neski\n"
    )
    assert join_entry("eski\n", "yeni", insert="start") == "yeni\n\neski\n"
    assert join_entry("# Başlık", "yeni", insert="start") == "# Başlık\n\nyeni\n"
    assert join_entry("bir\r\niki\r\n", "yeni", insert="start") == "yeni\r\n\r\nbir\r\niki\r\n"
    # A divider in the middle of the text is not front matter.
    assert join_entry("bir\n---\niki\n", "yeni", insert="start") == "yeni\n\nbir\n---\niki\n"


@pytest.mark.parametrize(
    ("changes", "text", "expected"),
    [
        ({}, "\nbir\niki\n", "bir\niki"),
        ({"stamp": "time"}, "- bir\n- iki", "09:05\n- bir\n- iki"),
        ({"stamp": "datetime"}, "bir", "03.02.2027 09:05\nbir"),
        ({"stamp": "datetime", "date_format": "ymd"}, "bir", "2027-02-03 09:05\nbir"),
        ({"stamp": "time", "clock12": True}, "bir", "9:05 AM\nbir"),
        ({"stamp": "time", "stamp_place": "inline"}, "bir", "09:05 bir"),
        ({"stamp": "time", "stamp_place": "inline"}, "- [ ] bir", "- [ ] 09:05 bir"),
        ({"entry": "bullet"}, "bir\n\niki", "- bir\n\n  iki"),
        ({"entry": "task"}, "bir", "- [ ] bir"),
        ({"entry": "task"}, "1. bir\n2. iki", "1. bir\n2. iki"),
        ({"entry": "task", "stamp": "time", "stamp_place": "inline"}, "bir", "- [ ] 09:05 bir"),
        ({"entry": "bullet", "stamp": "time"}, "bir", "09:05\n- bir"),
    ],
)
def test_entry_format(changes, text, expected):
    assert format_entry(Options("", **changes), text, NOW) == expected


def test_twelve_hour_clock_edges():
    config = Options("", stamp="time", clock12=True)
    assert format_entry(config, "x", NOW.replace(hour=0)).startswith("12:05 AM")
    assert format_entry(config, "x", NOW.replace(hour=12)).startswith("12:05 PM")


def test_date_tokens_work_in_both_languages():
    assert expand_name("Günlük/{date}.md", NOW) == "Günlük/2027-02-03.md"
    assert expand_name("{yıl}/{ay}.md", NOW) == "2027/2027-02.md"


def test_existing_and_nested_notes(tmp_path):
    (tmp_path / "Okul").mkdir()
    (tmp_path / "Okul" / "Ders.md").write_bytes(b"ders\r\n")
    (tmp_path / "b.txt").touch()
    (tmp_path / "a.js").touch()
    (tmp_path / ".secret.md").touch()
    assert note_names(tmp_path) == ["b.txt", "Okul/Ders.md"]
    config = Options(str(tmp_path))
    save_note(config, "not", "Okul/Ders.md")
    assert read(config, "Okul/Ders.md") == b"ders\r\n\r\nnot\r\n"
    save_note(config, "yeni", "Yeni/Alt/Not")
    assert read(config, "Yeni/Alt/Not.md") == b"yeni\n"
    assert not (tmp_path / config.default_note).exists()


@pytest.mark.parametrize(
    "target",
    ["../x.md", "C:/x.md", ".env", "/tmp/file", "a.exe", "x\\b.md", "", "CON.md", "a/nul"],
)
def test_invalid_target(tmp_path, target):
    with pytest.raises(ValueError):
        save_note(Options(str(tmp_path)), "metin", target)


def test_binary_note_is_refused(tmp_path):
    config = Options(str(tmp_path))
    (tmp_path / config.default_note).write_bytes(b"\xff\xfe\x00x")
    with pytest.raises(ValueError):
        save_note(config, "metin")
    assert read(config) == b"\xff\xfe\x00x"


def test_concurrent_update_not_overwritten(tmp_path, monkeypatch):
    import quicknotes.core.notes as storage

    config = Options(str(tmp_path))
    save_note(config, "önce")
    real_write = storage.atomic_write

    def change(*args):
        (tmp_path / config.default_note).write_bytes(b"updated by sync")
        real_write(*args)

    monkeypatch.setattr(storage, "atomic_write", change)
    with pytest.raises(OSError):
        save_note(config, "ikinci")
    assert read(config) == b"updated by sync"


def test_undo_restores_the_exact_bytes(tmp_path):
    config = Options(str(tmp_path))
    path = tmp_path / config.default_note
    path.write_bytes("\ufeffbir\r\n\r\n".encode())
    undo_note(save_note(config, "iki"))
    assert path.read_bytes() == "\ufeffbir\r\n\r\n".encode()
    created = save_note(config, "x", "Yeni.md")
    undo_note(created)
    assert not (tmp_path / "Yeni.md").exists()


def test_undo_refuses_a_note_that_changed(tmp_path):
    config = Options(str(tmp_path))
    receipt = save_note(config, "bir")
    save_note(config, "iki")
    with pytest.raises(OSError):
        undo_note(receipt)
    assert read(config) == b"bir\n\niki\n"
