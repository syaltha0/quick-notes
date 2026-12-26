"""Local preferences and drafts stay outside the synchronized folder."""

import json
import os
import tempfile
from dataclasses import asdict, dataclass, fields
from datetime import datetime
from pathlib import Path
from uuid import uuid4


def default_folder() -> Path:
    cloud = Path.home() / "Nextcloud"
    return (cloud if cloud.is_dir() else Path.home()) / "Quick Notes"


@dataclass(frozen=True)
class Options:
    folder: str
    hotkey: str = "Ctrl+Alt+N"
    theme: str = "Defne"
    accent: str = "Otomatik"
    family: str = ""
    size: int = 14
    width: int = 580
    position: str = "Ortada"
    enter: bool = True
    drafts: bool = True
    on_top: bool = True
    suffix: str = ".md"


def load_options(path: Path) -> Options:
    defaults = Options(str(default_folder()))
    if not path.exists():
        return defaults
    values = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(values, dict):
        raise ValueError("Ayar dosyası geçersiz.")
    valid = {
        f.name: values[f.name]
        for f in fields(defaults)
        if type(values.get(f.name)) is type(getattr(defaults, f.name))
    }
    config = Options(**(asdict(defaults) | valid))
    if not Path(config.folder).is_absolute() or config.suffix not in (".md", ".txt"):
        raise ValueError("Kayıt klasörü veya dosya türü geçersiz.")
    if not (10 <= config.size <= 32 and 440 <= config.width <= 960):
        raise ValueError("Yazı veya pencere boyutu geçersiz.")
    return config


def atomic_write(path: Path, content: str) -> None:
    # Create the temporary file on the same volume for an atomic rename.
    with tempfile.NamedTemporaryFile(
        dir=path.parent, prefix=".qn-", suffix=".tmp", delete=False
    ) as stream:
        temp = Path(stream.name)
        try:
            stream.write(content.encode("utf-8"))
            stream.flush()
            os.fsync(stream.fileno())
        except BaseException:
            stream.close()
            temp.unlink(missing_ok=True)
            raise
    try:
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


def save_options(path: Path, config: Options) -> None:
    atomic_write(path, json.dumps(asdict(config), ensure_ascii=False, indent=2))


def prepare_folder(folder: Path) -> Path:
    # Never recreate a missing sync root or a disconnected mount.
    folder.mkdir(exist_ok=True)
    return folder


def save_note(config: Options, text: str) -> Path:
    if not text.strip():
        raise ValueError("Boş not kaydedilemez.")
    if config.suffix not in (".md", ".txt"):
        raise ValueError("Geçersiz dosya türü.")
    folder = prepare_folder(Path(config.folder))
    stamp = datetime.now().strftime("%Y-%m-%d %H.%M.%S")
    path = folder / f"{stamp} - {uuid4().hex[:12]}{config.suffix}"
    atomic_write(path, text if text.endswith("\n") else text + "\n")
    return path
