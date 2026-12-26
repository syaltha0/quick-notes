"""Preferences, drafts and local notes. Preferences never live in the synchronized folder."""

import json
import os
import re
import stat
import tempfile
from dataclasses import asdict, dataclass, fields, replace
from datetime import datetime
from pathlib import Path

from .i18n import N_, _

SUFFIXES = (".md", ".txt", ".markdown", ".note")
SCAN_LIMIT = 20_000

# Settings store language-neutral identifiers. The labels are translated when shown.
CHOICES: dict[str, dict[str, str]] = {
    "language": {"system": N_("System"), "tr": "Türkçe", "en": "English"},
    "position": {
        "center": N_("Center"),
        "top": N_("Top"),
        "corner": N_("Bottom right"),
        "cursor": N_("Near the pointer"),
        "last": N_("Where I left it"),
    },
    "stamp": {"off": N_("Off"), "time": N_("Time"), "datetime": N_("Date and time")},
    "stamp_place": {"above": N_("Own line"), "inline": N_("Same line")},
    "date_format": {"dmy": "%d.%m.%Y", "ymd": "%Y-%m-%d", "mdy": "%m/%d/%Y"},
    "entry": {"plain": N_("Plain"), "bullet": N_("Bullet"), "task": N_("Checkbox")},
    "gap": {"blank": N_("Blank line"), "none": N_("None"), "rule": N_("Divider")},
    "insert": {"end": N_("End"), "start": N_("Beginning")},
}
# Both languages work at all times, so switching the interface never changes the target.
DATE_TOKENS = {
    ("{date}", "{tarih}"): "%Y-%m-%d",
    ("{month}", "{ay}"): "%Y-%m",
    ("{year}", "{yıl}"): "%Y",
}
RANGES = {
    "size": (10, 40),
    "width": (360, 1200),
    "lines": (2, 16),
    "corners": (0, 28),
    "opacity": (60, 100),
    "scale": (75, 250),
}


@dataclass(frozen=True)
class Options:
    folder: str
    language: str = "system"
    hotkey: str = "Ctrl+Alt+N"
    theme: str = "laurel"
    accent: str = "auto"
    family: str = ""
    size: int = 14
    width: int = 580
    lines: int = 4
    position: str = "center"
    corners: int = 20
    opacity: int = 100
    scale: int = 100
    animate: bool = True
    hints: bool = True
    enter: bool = True
    drafts: bool = True
    on_top: bool = True
    hide_on_blur: bool = False
    notify: bool = False
    default_note: str = "Quick Notes.md"
    stamp: str = "off"
    stamp_place: str = "above"
    date_format: str = "dmy"
    clock12: bool = False
    entry: str = "plain"
    gap: str = "blank"
    insert: str = "end"
    remote: bool = False
    server: str = ""
    username: str = ""


def default_folder() -> Path:
    cloud = Path.home() / "Nextcloud"
    if cloud.is_dir():
        for name in ("Notlar", "Notes"):
            if (cloud / name).is_dir():
                return cloud / name
        return cloud / "Notes"
    return Path.home() / "Quick Notes"


def default_options() -> Options:
    return Options(str(default_folder()), default_note=_("Quick Notes") + ".md")


def load_options(path: Path) -> Options:
    """Keep every valid preference. One bad value must not cost the user the others."""
    defaults = default_options()
    if not path.exists():
        return defaults
    values = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(values, dict):
        raise ValueError("settings.json is not an object")
    valid = {}
    for field in fields(defaults):
        name, value = field.name, values.get(field.name)
        if type(value) is not type(getattr(defaults, name)):
            continue
        if name in CHOICES and value not in CHOICES[name]:
            continue
        if name in RANGES and not RANGES[name][0] <= value <= RANGES[name][1]:
            continue
        valid[name] = value
    config = Options(**(asdict(defaults) | valid))
    if not Path(config.folder).is_absolute():
        config = replace(config, folder=defaults.folder)
    try:
        note_name(config.default_note, remote=config.remote)
    except ValueError:
        config = replace(config, default_note=defaults.default_note)
    return config


def atomic_write(path: Path, content: str, original: os.stat_result | None = None) -> None:
    # Create the temporary file on the same volume for an atomic rename.
    # NamedTemporaryFile creates it readable by the current user only.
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
                raise OSError(_("Another app changed this note. Try saving again."))
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


def save_options(path: Path, config: Options) -> None:
    atomic_write(path, json.dumps(asdict(config), ensure_ascii=False, indent=2))


def read_json(path: Path, default):
    """Read a disposable state file. Damaged state is ignored, never fatal."""
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default
    return value if type(value) is type(default) else default


def prepare_folder(folder: Path) -> Path:
    # Never recreate a missing sync root or a disconnected mount.
    folder.mkdir(exist_ok=True)
    return folder


def note_name(name: str, *, remote: bool = False) -> str:
    name = name.strip()
    invalid = _("Enter a valid note name.")
    if remote:
        if any(part in ("", ".", "..") for part in name.split("/")) or "\x00" in name:
            raise ValueError(invalid)
        return name if name.endswith(".md") else name + ".md"
    if not name or any(
        not part
        or part.startswith(".")
        or part.endswith((" ", "."))
        or re.search(r'[\\:*?"<>|\x00-\x1f]', part)
        or re.fullmatch(r"(?i)(con|prn|aux|nul|com[0-9]|lpt[0-9])(\..*)?", part)
        for part in name.split("/")
    ):
        raise ValueError(invalid)
    if not Path(name).suffix:
        name += ".md"
    if Path(name).suffix.lower() not in SUFFIXES:
        raise ValueError(_("The note must end in .md, .txt, .markdown or .note."))
    return name


def expand_name(name: str, now: datetime) -> str:
    """Resolve the date tokens that turn one target into a daily or monthly note."""
    for tokens, pattern in DATE_TOKENS.items():
        for token in tokens:
            name = name.replace(token, now.strftime(pattern))
    return name


def note_names(folder: Path) -> list[str]:
    """List notes below the folder. Hidden entries and links are left out."""
    names: list[str] = []
    waiting = [("", str(folder))]
    while waiting and len(names) < SCAN_LIMIT:
        prefix, path = waiting.pop()
        try:
            with os.scandir(path) as entries:
                for entry in entries:
                    if entry.name.startswith(".") or entry.is_symlink():
                        continue
                    if entry.is_dir():
                        waiting.append((f"{prefix}{entry.name}/", entry.path))
                    elif entry.name.lower().endswith(SUFFIXES):
                        names.append(prefix + entry.name)
        except OSError:
            continue  # An unreadable subfolder must not hide the other notes.
    return sorted(names[:SCAN_LIMIT], key=str.casefold)


LIST_MARK = re.compile(r"(?:[-*+] (?:\[[ xX]\] )?|\d{1,9}[.)] )")


def trim_blank_edges(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"\A(?:[ \t]*\n)+", "", text)
    return re.sub(r"(?:\n[ \t]*)+\Z", "", text)


def stamp_text(config: Options, now: datetime) -> str:
    if config.stamp == "off":
        return ""
    # %p depends on the system locale, so the day period is written here.
    clock = now.strftime("%H:%M")
    if config.clock12:
        clock = now.strftime("%I:%M ").lstrip("0") + ("AM" if now.hour < 12 else "PM")
    if config.stamp == "time":
        return clock
    return now.strftime(CHOICES["date_format"][config.date_format]) + " " + clock


def format_entry(config: Options, text: str, now: datetime) -> str:
    """Apply the chosen list marker and time without breaking lists the user typed."""
    body = trim_blank_edges(text)
    stamp = stamp_text(config, now)
    typed = LIST_MARK.match(body)
    mark = "" if typed else {"plain": "", "bullet": "- ", "task": "- [ ] "}[config.entry]
    if stamp and config.stamp_place == "inline":
        lead = typed.group() if typed else ""
        body = f"{lead}{stamp} {body[len(lead) :]}"
    if mark:
        first, *rest = body.split("\n")
        body = "\n".join([mark + first, *("  " + line if line.strip() else "" for line in rest)])
    if stamp and config.stamp_place == "above":
        body = f"{stamp}\n{body}"
    return body


def split_head(text: str) -> tuple[str, str]:
    """Keep YAML front matter and a leading title above entries added to the beginning."""
    match = re.match(r"(?:---\n.*?\n---(?:\n|\Z)\n*)?(?:# [^\n]*(?:\n|\Z)\n*)?", text, re.S)
    head = match.group() if match else ""
    return head.rstrip("\n"), text[len(head) :]


def join_entry(previous: str, text: str, *, gap: str = "blank", insert: str = "end") -> str:
    """Preserve Markdown indentation, hard breaks, a BOM and existing line endings."""
    prefix = "﻿" if previous.startswith("﻿") else ""
    previous = previous.removeprefix(prefix)
    newline = "\r\n" if "\r\n" in previous else "\n"
    entry = trim_blank_edges(text)
    between = {"blank": "\n\n", "none": "\n", "rule": "\n\n---\n\n"}[gap]
    if insert == "start" and previous.strip():
        head, rest = split_head(previous.replace("\r\n", "\n"))
        rest = re.sub(r"\A(?:[ \t]*\n)+", "", rest)
        result = (head + "\n\n" if head else "") + entry
        result += between + rest if rest.strip() else "\n"
        return prefix + result.replace("\n", newline)
    body = re.sub(r"(?:\r?\n[ \t]*)+\Z", "", previous)
    lead = body + between.replace("\n", newline) if body.strip() else ""
    return prefix + lead + entry.replace("\n", newline) + newline


@dataclass(frozen=True)
class Receipt:
    """What a save replaced, so it can be undone if nobody touched the note since."""

    target: str
    before: str | None
    after: str
    config: Options
    note_id: int | None = None


def locate(config: Options, target: str) -> Path:
    name = note_name(target)
    folder = prepare_folder(Path(config.folder))
    path = folder / name
    if path.is_symlink() or not path.resolve().is_relative_to(folder.resolve()):
        raise ValueError(_("Notes can only be saved inside the notes folder."))
    return path


def save_note(config: Options, text: str, target: str | None = None) -> Receipt:
    if not text.strip():
        raise ValueError(_("An empty note cannot be saved."))
    target = note_name(config.default_note if target is None else target)
    path = locate(config, target)
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        source = path.open("rb")
    except FileNotFoundError:
        # Exclusive creation avoids overwriting a note that just arrived from sync.
        content = join_entry("", text)
        with path.open("xb") as stream:
            stream.write(content.encode("utf-8"))
            stream.flush()
            os.fsync(stream.fileno())
        return Receipt(target, None, content, config)
    with source:
        original = os.fstat(source.fileno())
        if not original.st_mode & stat.S_IWUSR:
            raise PermissionError(_("This note is read-only."))
        try:
            previous = source.read().decode("utf-8")
        except UnicodeDecodeError:
            previous = "\0"
        if "\0" in previous:
            raise ValueError(_("This note is not UTF-8 text."))
    content = join_entry(previous, text, gap=config.gap, insert=config.insert)
    atomic_write(path, content, original)
    return Receipt(target, previous, content, config)


def undo_note(receipt: Receipt) -> None:
    path = locate(receipt.config, receipt.target)
    with path.open("rb") as source:
        original = os.fstat(source.fileno())
        if source.read() != receipt.after.encode("utf-8"):
            raise OSError(_("The note has changed since. Nothing was undone."))
    if receipt.before is None:
        path.unlink()
    else:
        atomic_write(path, receipt.before, original)
