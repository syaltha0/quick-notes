import json
from pathlib import Path

import pytest

from quicknote.storage import Options, load_options, save_note, save_options


def test_utf8_and_unique_paths(tmp_path):
    config = Options(str(tmp_path / "Özel notlar"))
    text = "  Türkçe 🫐\n\n- [ ] Şiir oku  "
    first = save_note(config, text)
    second = save_note(config, "ikinci")
    assert first != second
    assert first.read_bytes() == (text + "\n").encode()
    assert second.suffix == ".md"
    assert not list(first.parent.glob("*.tmp"))


def test_no_empty_notes(tmp_path):
    with pytest.raises(ValueError):
        save_note(Options(str(tmp_path)), " \t\n")
    assert not list(tmp_path.iterdir())


def test_missing_sync_root(tmp_path):
    with pytest.raises(FileNotFoundError):
        save_note(Options(str(tmp_path / "missing" / "notes")), "not")


def test_failed_write_leaves_no_files(tmp_path, monkeypatch):
    def fail(*args):
        raise PermissionError

    monkeypatch.setattr(Path, "replace", fail)
    with pytest.raises(PermissionError):
        save_note(Options(str(tmp_path)), "not")
    assert not list(tmp_path.iterdir())


def test_settings_roundtrip(tmp_path):
    path = tmp_path / "settings.json"
    config = Options(str(tmp_path), theme="Gece", drafts=False, suffix=".txt")
    save_options(path, config)
    assert load_options(path) == config
    assert save_note(config, "Selam").suffix == ".txt"
    path.write_text(json.dumps({"suffix": "../other"}))
    with pytest.raises(ValueError):
        load_options(path)
