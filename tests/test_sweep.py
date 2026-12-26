"""Closed windows are only ever destroyed on the interface thread."""

import gc
from threading import Thread, get_ident

from quicknotes.ui.setup import dress
from quicknotes.ui.sweep import ENOUGH, Sweeper


class Loop:
    """Garbage that reference counting alone cannot free."""

    def __init__(self, seen: list[int]):
        self.me = self
        self.seen = seen

    def __del__(self):
        self.seen.append(get_ident())


def test_only_the_interface_thread_collects(app):
    dress(app)
    assert not gc.isenabled()
    gc.collect()
    seen: list[int] = []
    Loop(seen)
    kept: list[list] = []
    worker = Thread(target=lambda: kept.extend([] for _number in range(ENOUGH * 20)))
    worker.start()
    worker.join()
    assert seen == []
    app.findChildren(Sweeper)[0].sweep()
    assert seen == [get_ident()]


def test_idle_app_does_not_collect(app, monkeypatch):
    calls = []
    monkeypatch.setattr(gc, "get_count", lambda: (ENOUGH, 0, 0))
    monkeypatch.setattr(gc, "collect", lambda: calls.append(1))
    app.findChildren(Sweeper)[0].sweep()
    assert calls == []
