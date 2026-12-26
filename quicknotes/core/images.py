"""Pictures pasted into an entry.

They wait in the app's own folder, and the text points to them there. Saving copies them next to
the note and points the text to the copy, so a draft or a queued entry never loses its pictures.
"""

import filecmp
import re
import secrets
import shutil
import time
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from .i18n import _

LINK = re.compile(r"!\[([^\]\n]*)\]\(pasted/([\w-]+\.[a-z]+)\)")
TYPES = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".gif": "image/gif",
    ".webp": "image/webp",
}
MAX_IMAGE = 25 * 1024 * 1024
KEEP_DAYS = 14
FOLDER = "attachments"


class Pasted:
    """The waiting pictures."""

    def __init__(self, folder: Path):
        self.folder = folder

    def new_path(self, suffix: str) -> Path:
        self.folder.mkdir(exist_ok=True, mode=0o700)
        # Readable in a file list, and unique without looking at the note's folder.
        stamp = datetime.now().strftime("%Y-%m-%d-%H%M%S")
        return self.folder / f"{stamp}-{secrets.token_hex(2)}{suffix}"

    def add(self, content: bytes, suffix: str = ".png") -> str:
        """Keep a picture and return its name."""
        if len(content) > MAX_IMAGE:
            raise ValueError(_("Pictures can be up to 25 MB."))
        path = self.new_path(suffix)
        path.write_bytes(content)
        return path.name

    def add_file(self, source: Path) -> str:
        if source.stat().st_size > MAX_IMAGE:
            raise ValueError(_("Pictures can be up to 25 MB."))
        path = self.new_path(source.suffix.lower())
        shutil.copyfile(source, path)
        return path.name

    def used(self, text: str) -> list[Path]:
        """The pictures a text points to, in order and without repeats."""
        names = dict.fromkeys(match.group(2) for match in LINK.finditer(text))
        return [path for name in names if (path := self.folder / name).is_file()]

    def clean(self, *texts: str) -> None:
        """Forget old pictures that no draft or waiting entry needs."""
        needed = {path.name for text in texts for path in self.used(text)}
        limit = time.time() - KEEP_DAYS * 24 * 3600
        if not self.folder.is_dir():
            return
        for path in self.folder.iterdir():
            try:
                if path.name not in needed and path.stat().st_mtime < limit:
                    path.unlink()
            except OSError:
                continue  # It is tried again at the next start.


def relink(text: str, place: Callable[[str], str | None]) -> str:
    """Point the links to where the pictures went. Unknown ones stay as they are."""

    def replace(match: re.Match) -> str:
        found = place(match.group(2))
        return f"![{match.group(1)}]({found})" if found else match.group()

    return LINK.sub(replace, text)


def remove_link(text: str, name: str) -> str:
    """Take one picture out of a text, with the line it had for itself."""
    link = rf"!\[[^\]\n]*\]\(pasted/{re.escape(name)}\)"
    text = re.sub(rf"(?m)^{link}(?:\n|\Z)", "", text)
    return re.sub(link, "", text)


def contains(note: str, entry: str) -> bool:
    """Whether an entry already arrived, wherever its pictures were stored."""
    parts, last = [], 0
    for match in LINK.finditer(entry):
        parts.append(re.escape(entry[last : match.start()]))
        parts.append(rf"!\[{re.escape(match.group(1))}\]\([^)\n]+\)")
        last = match.end()
    parts.append(re.escape(entry[last:]))
    return re.search("".join(parts), note) is not None


def store_beside(
    note: Path, root: Path, pictures: list[Path]
) -> tuple[dict[str, Path], list[Path]]:
    """Copy pictures into the attachments folder next to a local note.

    Returns where each picture is, and which of these files are new.
    """
    folder = note.parent / FOLDER
    if folder.is_symlink() or not folder.resolve().is_relative_to(root.resolve()):
        raise ValueError(_("Notes can only be saved inside the notes folder."))
    folder.mkdir(parents=True, exist_ok=True)
    places: dict[str, Path] = {}
    new: list[Path] = []
    try:
        for picture in pictures:
            target = folder / picture.name
            if target.is_file() and not filecmp.cmp(picture, target, shallow=False):
                target = folder / f"{picture.stem}-{secrets.token_hex(2)}{picture.suffix}"
            places[picture.name] = target
            if target.is_file():
                continue  # An earlier entry already brought this picture.
            # Exclusive, so a file that came from another device is never overwritten.
            with picture.open("rb") as source, target.open("xb") as copy:
                new.append(target)
                shutil.copyfileobj(source, copy)
    except OSError:
        discard(new)
        raise
    return places, new


def discard(files: list[Path]) -> None:
    """Remove copies again, and their folder when nothing else is in it."""
    for path in files:
        path.unlink(missing_ok=True)
    for folder in {path.parent for path in files}:
        try:
            folder.rmdir()
        except OSError:
            continue  # Other pictures live here.
