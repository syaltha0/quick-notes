"""Note names: validation, date tokens and listing a folder."""

import os
import re
from datetime import datetime
from pathlib import Path

from .i18n import _

SUFFIXES = (".md", ".txt", ".markdown", ".note")


SCAN_LIMIT = 20_000


# Both languages work at all times, so switching the interface never changes the target.
DATE_TOKENS = {
    ("{date}", "{tarih}"): "%Y-%m-%d",
    ("{month}", "{ay}"): "%Y-%m",
    ("{year}", "{yıl}"): "%Y",
}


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
