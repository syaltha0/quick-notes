"""Safe reading and writing of small text files."""

import json
import os
import stat
import tempfile
from pathlib import Path

from .i18n import _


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


def read_json(path: Path, default):
    """Read a disposable state file. Damaged state is ignored, never fatal."""
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default
    return value if type(value) is type(default) else default
