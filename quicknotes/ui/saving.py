"""The way of an entry from the window into a note, one at a time and in order."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QObject, QTimer, Signal

from ..core.cloud import CloudError, Nextcloud, Offline
from ..core.i18n import _
from ..core.images import Pasted
from ..core.log import log, reason
from ..core.names import expand_name, note_name
from ..core.notes import Receipt, format_entry, save_entry, undo_note
from ..core.options import Options, for_note
from ..core.outbox import Outbox
from .jobs import Job

RETRY_MS = 120_000


@dataclass(frozen=True)
class Entry:
    text: str
    target: str
    # Typed in the window, as opposed to sent from the command line.
    typed: bool = True


def explain(error: Exception, *, remote: bool) -> str:
    if isinstance(error, (CloudError, ValueError)) or not remote:
        return str(error) or type(error).__name__
    return _("Check the note on the server, then try again.")


class Saver(QObject):
    """Owns the only worker that writes notes. The window just listens."""

    # True while the user waits. Background work never blocks typing.
    locked_changed = Signal(bool)
    saved = Signal(object)
    failed = Signal(object, object)
    undone = Signal(object, str)
    undo_failed = Signal(object)
    queue_sent = Signal(int)
    queue_stuck = Signal(object)
    idle = Signal()

    def __init__(self, config: Options, data: Path):
        super().__init__()
        self.config = config
        self.pasted = Pasted(data / "pasted")
        self.outbox = Outbox(data / "outbox.json", self.pasted)
        self.job: Job | None = None
        self.after: Callable[[Job], None] = lambda job: None
        self.locked = False
        self.waiting: list[Entry] = []
        self.receipt: Receipt | None = None
        self.last: Entry | None = None
        self.retry = QTimer(self, interval=RETRY_MS)
        self.retry.timeout.connect(self.send_pending)
        self.schedule()

    def use(self, config: Options) -> None:
        self.config = config
        self.schedule()

    def busy(self) -> bool:
        return self.job is not None

    def lock(self, active: bool) -> None:
        if self.locked != active:
            self.locked = active
            self.locked_changed.emit(active)

    def run(self, work: Callable, after: Callable[[Job], None], *, lock: bool) -> None:
        self.after = after
        self.job = Job(work)
        # A bound method of this object is delivered on the interface thread.
        self.job.finished.connect(self.finish)
        self.lock(lock)
        self.job.start()

    def finish(self) -> None:
        job, self.job = self.job, None
        if job is None:
            return
        job.deleteLater()
        self.lock(False)
        self.after(job)
        if self.waiting and not self.busy():
            self.start(self.waiting.pop(0))
        elif not self.busy():
            self.idle.emit()

    # Entries

    def submit(self, entry: Entry) -> None:
        if self.busy():
            self.waiting.append(entry)
            self.lock(self.locked or entry.typed)
        else:
            self.start(entry)

    def add(self, text: str, target: str = "") -> None:
        """Accept text from outside the window. An impossible note name raises ValueError."""
        if text.strip():
            name = note_name(target or self.config.default_note, remote=self.config.remote)
            self.submit(Entry(text, name, typed=False))

    def start(self, entry: Entry) -> None:
        now = datetime.now()
        config = for_note(self.config, entry.target, now)
        text = format_entry(config, entry.text, now)
        name = expand_name(entry.target, now)
        self.run(
            lambda: self.deliver(config, text, name),
            lambda job: self.delivered(job, entry),
            lock=entry.typed,
        )

    def deliver(self, config: Options, text: str, name: str) -> Receipt | None:
        """Runs on the worker thread. No receipt means the entry waits for a connection."""
        if not config.remote:
            return save_entry(config, text, name, self.pasted)
        try:
            try:
                self.outbox.flush(config)
            except Offline:
                raise
            except CloudError:
                pass  # An older entry is stuck. It must not hold this one back.
            return Nextcloud(config).append(name, text, pasted=self.pasted)
        except Offline:
            self.outbox.add(config, name, text)
            return None

    def delivered(self, job: Job, entry: Entry) -> None:
        if job.error:
            log.error("Save failed: %s", reason(job.error))
            self.failed.emit(entry, job.error)
            return
        log.info("Entry saved" if job.result else "Offline, entry queued")
        self.receipt, self.last = job.result, entry
        self.schedule()
        self.saved.emit(entry)

    # Undo

    def can_undo(self) -> bool:
        return self.receipt is not None and not self.busy()

    def undo(self) -> None:
        receipt = self.receipt
        if receipt is None or self.busy():
            return
        self.run(
            lambda: (
                Nextcloud(receipt.config).undo(receipt)
                if receipt.config.remote
                else undo_note(receipt)
            ),
            self.reverted,
            lock=True,
        )

    def reverted(self, job: Job) -> None:
        receipt = self.receipt
        if job.error:
            log.error("Undo failed: %s", reason(job.error))
            if not isinstance(job.error, Offline):
                self.receipt = None
            self.undo_failed.emit(job.error)
            return
        self.receipt = None
        self.undone.emit(receipt, self.last.text if self.last else "")

    # Entries waiting for Nextcloud

    def pending(self) -> int:
        return len(self.outbox.pending(self.config)) if self.config.remote else 0

    def schedule(self) -> None:
        if self.pending():
            self.retry.start()
        else:
            self.retry.stop()

    def send_pending(self) -> None:
        if self.busy() or not self.pending():
            return
        config = self.config
        self.run(lambda: self.outbox.flush(config), self.flushed, lock=False)

    def flushed(self, job: Job) -> None:
        self.schedule()
        if job.error:
            log.warning("Queue not sent: %s", reason(job.error))
            self.queue_stuck.emit(job.error)
        else:
            self.queue_sent.emit(job.result)

    def clean_pictures(self) -> None:
        """Forget old pictures, except those of the draft and of waiting entries."""
        draft = self.outbox.path.with_name("draft.json")
        text = draft.read_text(encoding="utf-8") if draft.exists() else ""
        self.pasted.clean(text, *(item["text"] for item in self.outbox.items()))

    def take_back(self) -> tuple[str, str] | None:
        """Remove the oldest waiting entry and return its text and target."""
        item = self.outbox.take(self.config)
        self.schedule()
        return (item["text"], item["target"]) if item else None
