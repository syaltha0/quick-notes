"""A server that fails at random moments must neither lose nor repeat an entry."""

import json
import random

import pytest

from quicknotes.core import cloud
from quicknotes.core.cloud import CloudError, Offline
from quicknotes.core.options import Options
from quicknotes.ui.saving import Saver

CONFIG = Options("", server="https://cloud.example.test", username="demo", remote=True)


class Server:
    """Notes in memory, behind a connection that breaks before or after a write."""

    def __init__(self, seed: int):
        self.random = random.Random(seed)
        self.notes: dict[int, dict] = {}
        self.faults = True

    def call(self, method, path, payload, headers, timeout=12):
        fault = self.random.random() if self.faults else 1
        if method == "GET" and fault < 0.15:
            raise Offline("offline")
        if method != "GET" and fault < 0.1:
            raise CloudError("lost before it arrived")
        if fault > 0.92 and self.faults:
            raise CloudError("busy", rejected=True, status=423)
        reply = self.answer(method, path.rpartition("/notes")[2], payload, headers)
        if method != "GET" and fault < 0.2:
            raise CloudError("reply lost")
        return json.loads(json.dumps(reply))

    def answer(self, method, suffix, payload, headers):
        if method == "GET" and suffix.startswith("?"):
            return list(self.notes.values())
        if method == "POST":
            number = len(self.notes) + 1
            self.notes[number] = json.loads(payload) | {"id": number, "etag": "1"}
            return self.notes[number]
        note = self.notes[int(suffix[1:])]
        if method == "PUT":
            if headers["If-Match"] != f'"{note["etag"]}"':
                raise CloudError("changed", rejected=True, status=412)
            note |= json.loads(payload) | {"etag": str(int(note["etag"]) + 1)}
        return note

    def text(self) -> str:
        return "\n".join(note["content"] for note in self.notes.values())


@pytest.mark.parametrize("seed", range(12))
def test_no_entry_is_lost_or_repeated(app, tmp_path, monkeypatch, seed):
    server = Server(seed)
    monkeypatch.setattr(cloud, "credential", lambda *args: "secret")
    monkeypatch.setattr(cloud.Nextcloud, "call", lambda api, *args, **more: server.call(*args))
    saver = Saver(CONFIG, tmp_path)
    failed = set()
    for number in range(30):
        entry = f"<entry {number}>"
        try:
            saver.deliver(CONFIG, entry, f"Note {number % 3}.md")
        except CloudError:
            failed.add(entry)  # The window keeps the text and says why.
    server.faults = False
    saver.outbox.flush(CONFIG)
    assert saver.outbox.items() == []
    text = server.text()
    for number in range(30):
        entry = f"<entry {number}>"
        assert text.count(entry) <= 1
        assert text.count(entry) == 1 or entry in failed
