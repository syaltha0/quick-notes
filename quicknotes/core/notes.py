"""Format entries and add them to local Markdown notes."""

import os
import re
import stat
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path

from .files import atomic_write
from .i18n import _
from .images import FOLDER, Pasted, discard, relink, store_beside
from .names import note_name
from .options import DATE_PATTERNS, Options


def prepare_folder(folder: Path) -> Path:
    # Never recreate a missing sync root or a disconnected mount.
    folder.mkdir(exist_ok=True)
    return folder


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
    return now.strftime(DATE_PATTERNS[config.date_format]) + " " + clock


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
    # Pictures that were stored next to a local note for this entry.
    files: tuple[Path, ...] = ()


def locate(config: Options, target: str) -> Path:
    name = note_name(target)
    folder = prepare_folder(Path(config.folder))
    path = folder / name
    if path.is_symlink() or not path.resolve().is_relative_to(folder.resolve()):
        raise ValueError(_("Notes can only be saved inside the notes folder."))
    return path


def save_entry(config: Options, text: str, target: str, pasted: Pasted) -> Receipt:
    """Save an entry with its pictures. Either both arrive or neither does."""
    pictures = pasted.used(text)
    if not pictures:
        return save_note(config, text, target)
    root = Path(config.folder)
    places, new = store_beside(locate(config, target), root, pictures)
    names = {name: f"{FOLDER}/{path.name}" for name, path in places.items()}
    try:
        receipt = save_note(config, relink(text, names.get), target)
    except Exception:
        discard(new)
        raise
    return replace(receipt, files=tuple(new))


def read_note(config: Options, target: str) -> str | None:
    """The text of a local note, or nothing when it does not exist yet."""
    try:
        return locate(config, target).read_text(encoding="utf-8")
    except FileNotFoundError:
        return None
    except UnicodeDecodeError:
        raise ValueError(_("This note is not UTF-8 text.")) from None


def create_note(config: Options, target: str) -> None:
    """Add an empty local note. Never touches one that exists."""
    path = locate(config, target)
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        path.open("xb").close()
    except FileExistsError:
        raise ValueError(_("A note with this name already exists.")) from None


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
    discard(list(receipt.files))
