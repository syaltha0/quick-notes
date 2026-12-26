"""Local preferences and drafts stay outside the synchronized folder."""

import json
import os
import re
import stat
import tempfile
from dataclasses import asdict, dataclass, fields
from datetime import datetime
from pathlib import Path

DEFAULT_NOTE = "Hızlı Notlar.md"
SUFFIXES = (".md", ".txt", ".markdown", ".note")
STAMPS = {"Kapalı": "", "Saat": "%H:%M", "Tarih ve saat": "%d.%m.%Y %H:%M"}


def default_folder() -> Path:
    cloud = Path.home() / "Nextcloud"
    if cloud.is_dir():
        for name in ("Notlar", "Notes"):
            if (cloud / name).is_dir():
                return cloud / name
        return cloud / "Notes"
    return Path.home() / "Quick Notes"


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
    default_note: str = DEFAULT_NOTE
    remote: bool = False
    server: str = ""
    username: str = ""
    stamp: str = "Kapalı"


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
    if not Path(config.folder).is_absolute():
        raise ValueError("Kayıt klasörü geçersiz.")
    note_name(config.default_note, remote=config.remote)
    if not (10 <= config.size <= 32 and 440 <= config.width <= 960):
        raise ValueError("Yazı veya pencere boyutu geçersiz.")
    if config.stamp not in STAMPS:
        raise ValueError("Tarih ve saat seçeneği geçersiz.")
    return config


def atomic_write(path: Path, content: str, original: os.stat_result | None = None) -> None:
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
        if original is not None:
            temp.chmod(stat.S_IMODE(original.st_mode))
            current = path.stat()
            if not os.path.samestat(original, current) or (
                original.st_mtime_ns,
                original.st_size,
            ) != (current.st_mtime_ns, current.st_size):
                raise OSError("Not başka bir uygulamada değişti. Yeniden kaydetmeyi dene.")
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


def save_options(path: Path, config: Options) -> None:
    atomic_write(path, json.dumps(asdict(config), ensure_ascii=False, indent=2))


def prepare_folder(folder: Path) -> Path:
    # Never recreate a missing sync root or a disconnected mount.
    folder.mkdir(exist_ok=True)
    return folder


def note_name(name: str, *, remote: bool = False) -> str:
    name = name.strip()
    if remote:
        if any(part in ("", ".", "..") for part in name.split("/")) or "\x00" in name:
            raise ValueError("Geçerli bir not adı gir.")
        return name if name.endswith(".md") else name + ".md"
    if not name or any(
        not part
        or part.startswith(".")
        or part.endswith((" ", "."))
        or re.search(r'[\\:*?"<>|\x00-\x1f]', part)
        for part in name.split("/")
    ):
        raise ValueError("Geçerli bir not adı gir.")
    if not Path(name).suffix:
        name += ".md"
    if Path(name).suffix.lower() not in SUFFIXES:
        raise ValueError("Not uzantısı .md, .txt, .markdown veya .note olmalı.")
    return name


def note_names(folder: Path) -> list[str]:
    names = []
    for root, dirs, files in os.walk(folder):
        dirs[:] = [d for d in dirs if not d.startswith(".") and not (Path(root) / d).is_symlink()]
        for file in files:
            path = Path(root) / file
            if (
                not file.startswith(".")
                and path.suffix.lower() in SUFFIXES
                and not path.is_symlink()
            ):
                names.append(path.relative_to(folder).as_posix())
    return sorted(names, key=str.casefold)


def stamped(text: str, stamp: str, now: datetime) -> str:
    """Put the time on its own line so lists and multi-line notes keep their layout."""
    if not STAMPS[stamp]:
        return text
    return now.strftime(STAMPS[stamp]) + "\n" + re.sub(r"\A(?:[ \t]*\r?\n)+", "", text)


def join_entry(previous: str, text: str) -> str:
    """Preserve Markdown indentation, hard breaks, a BOM and existing line endings."""
    prefix = "\ufeff" if previous.startswith("\ufeff") else ""
    previous = previous.removeprefix(prefix)
    newline = "\r\n" if "\r\n" in previous else "\n"
    body = re.sub(r"(?:\r?\n[ \t]*)+\Z", "", previous)
    entry = text.replace("\r\n", "\n").replace("\r", "\n")
    entry = re.sub(r"\A(?:[ \t]*\n)+", "", entry)
    entry = re.sub(r"(?:\n[ \t]*)+\Z", "", entry)
    return (
        prefix
        + (body + newline * 2 if body.strip() else "")
        + entry.replace("\n", newline)
        + newline
    )


def save_note(config: Options, text: str, target: str | None = None) -> Path:
    if not text.strip():
        raise ValueError("Boş not kaydedilemez.")
    name = note_name(config.default_note if target is None else target)
    folder = prepare_folder(Path(config.folder))
    path = folder / name
    if path.is_symlink() or not path.resolve().is_relative_to(folder.resolve()):
        raise ValueError("Not klasörünün dışına yazılamaz.")
    try:
        source = path.open("rb")
    except FileNotFoundError:
        # Exclusive creation avoids overwriting a note that just arrived from sync.
        with path.open("xb") as stream:
            stream.write(join_entry("", text).encode("utf-8"))
            stream.flush()
            os.fsync(stream.fileno())
        return path
    with source:
        original = os.fstat(source.fileno())
        if not original.st_mode & stat.S_IWUSR:
            raise PermissionError("Seçtiğin not salt okunur.")
        previous = source.read().decode("utf-8")
        if "\0" in previous:
            raise ValueError("Not UTF-8 metni olmalı.")
    atomic_write(path, join_entry(previous, text), original)
    return path
