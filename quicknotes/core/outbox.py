"""Entries waiting for the server. Order is kept and an uncertain write is never repeated blindly."""

import json
from dataclasses import replace
from pathlib import Path

from .cloud import CloudError, Nextcloud, Offline
from .files import atomic_write, read_json
from .images import Pasted
from .options import CHOICES, Options


class Outbox:
    def __init__(self, path: Path, pasted: Pasted | None = None):
        self.path = path
        self.pasted = pasted

    def items(self) -> list[dict]:
        keys = ("server", "username", "target", "text")
        return [
            item
            for item in read_json(self.path, [])
            if isinstance(item, dict) and all(isinstance(item.get(k), str) for k in keys)
        ]

    def pending(self, config: Options) -> list[dict]:
        """Only entries for the connected account. Another account's entries stay on disk."""
        account = (config.server, config.username)
        return [item for item in self.items() if (item["server"], item["username"]) == account]

    def write(self, items: list[dict]) -> None:
        if items:
            atomic_write(self.path, json.dumps(items, ensure_ascii=False, indent=1))
        else:
            self.path.unlink(missing_ok=True)

    def add(self, config: Options, target: str, text: str) -> None:
        item = {"server": config.server, "username": config.username}
        # The note may have its own format, so its place in the note is kept as well.
        item |= {"gap": config.gap, "insert": config.insert}
        self.write([*self.items(), item | {"target": target, "text": text}])

    def take(self, config: Options) -> dict | None:
        """Hand the oldest entry back to the user."""
        pending = self.pending(config)
        if not pending:
            return None
        items = self.items()
        items.remove(pending[0])
        self.write(items)
        return pending[0]

    def flush(self, config: Options) -> int:
        """Send in order. Stops at the first problem and leaves the rest queued."""
        pending = self.pending(config)
        if not pending:
            return 0
        api = Nextcloud(config)
        for item in pending:
            items = self.items()
            index = items.index(item)
            # Recorded before sending: after a crash or a lost reply, the next attempt
            # first checks whether this entry already reached the note.
            items[index] = item | {"tried": True}
            self.write(items)
            place = {k: item[k] for k in ("gap", "insert") if item.get(k) in list(CHOICES[k])}
            api.config = replace(config, **place)
            try:
                api.append(
                    item["target"],
                    item["text"],
                    skip_existing=bool(item.get("tried")),
                    pasted=self.pasted,
                )
            except CloudError as error:
                if isinstance(error, Offline) or error.rejected:
                    # Nothing was written, so the earlier state is still accurate.
                    items[index] = item
                    self.write(items)
                raise
            items.pop(index)
            self.write(items)
        return len(pending)
