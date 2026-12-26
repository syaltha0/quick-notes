"""Small things the app remembers between runs: the draft, recent notes and the last position.

Damaged files are ignored or set aside. They never stop the app.
"""

import json
from pathlib import Path

from .files import atomic_write, read_json
from .log import log, reason
from .options import Options

RECENT = 9


class State:
    """Values that are convenient to keep and harmless to lose."""

    def __init__(self, path: Path):
        self.path = path
        self.values = read_json(path, {})

    def save(self) -> None:
        try:
            atomic_write(self.path, json.dumps(self.values, ensure_ascii=False))
        except OSError as error:
            log.warning("State not saved: %s", reason(error))

    @property
    def spot(self) -> tuple[int, int] | None:
        """Where the note window was closed last."""
        value = self.values.get("spot")
        if isinstance(value, list) and len(value) == 2 and all(type(v) is int for v in value):
            return value[0], value[1]
        return None

    @spot.setter
    def spot(self, value: tuple[int, int]) -> None:
        self.values["spot"] = list(value)
        self.save()

    @staticmethod
    def place(config: Options) -> str:
        return config.server if config.remote else config.folder

    def recent(self, config: Options) -> list[str]:
        """The default note first, then the latest ones used in the same notes location."""
        stored = self.values.get("recent")
        names = stored.get(self.place(config)) if isinstance(stored, dict) else None
        names = [n for n in names if isinstance(n, str)] if isinstance(names, list) else []
        return list(dict.fromkeys([config.default_note, *names]))[:RECENT]

    def remember(self, config: Options, target: str) -> None:
        names = [target, *(n for n in self.recent(config)[1:] if n != target)][:RECENT]
        self.values["recent"] = {self.place(config): names}
        self.save()

    def number(self, name: str) -> float:
        value = self.values.get(name)
        return float(value) if isinstance(value, (int, float)) else 0.0

    def put(self, **values) -> None:
        self.values.update(values)
        self.save()


class Draft:
    """Unsaved text and the note it was meant for."""

    def __init__(self, path: Path):
        self.path = path

    def load(self) -> tuple[str, str] | None:
        if not self.path.exists():
            return None
        found = read_json(self.path, {})
        text, target = found.get("text"), found.get("target")
        if isinstance(text, str) and isinstance(target, str):
            return text, target
        # Keep a damaged draft for manual recovery.
        self.path.replace(self.path.with_name("draft.damaged.json"))
        return None

    def save(self, text: str, target: str) -> None:
        atomic_write(self.path, json.dumps({"target": target, "text": text}, ensure_ascii=False))

    def clear(self) -> None:
        self.path.unlink(missing_ok=True)
