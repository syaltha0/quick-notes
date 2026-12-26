"""Looks for new releases once a day and installs one when the user asks for it."""

import time
from pathlib import Path

from PySide6.QtCore import QObject, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices

from ..core import updates
from ..core.i18n import _
from ..core.log import log, reason
from ..core.state import State
from ..core.updates import Release, UpdateError
from .jobs import Job

DAY = 24 * 3600
FIRST_LOOK_MS = 20_000


class Updater(QObject):
    # The state or the progress changed.
    changed = Signal()
    # A version the user has not been told about yet.
    found = Signal(str)
    # Verified and unpacked. The app has to close now, so the files can be replaced.
    ready = Signal()
    progress = Signal(int)

    def __init__(self, data: Path, state: State):
        super().__init__()
        self.data = data
        self.state = state
        self.job: Job | None = None
        self.release: Release | None = None
        self.folder: Path | None = None
        self.phase = "idle"
        self.message = ""
        self.percent = 0
        self.asked = False
        self.clock = QTimer(self, interval=3600 * 1000)
        self.clock.timeout.connect(self.look)
        self.progress.connect(self.advance)

    def schedule(self, wanted: bool) -> None:
        """Follow the setting. The first look waits until the app has settled."""
        if not wanted:
            self.clock.stop()
        elif not self.clock.isActive():
            self.clock.start()
            QTimer.singleShot(FIRST_LOOK_MS, self.look)

    def look(self) -> None:
        if self.clock.isActive() and time.time() - self.state.number("update_checked") > DAY:
            self.check()

    def enter(self, phase: str, message: str = "") -> None:
        self.phase, self.message = phase, message
        self.changed.emit()

    def check(self, *, asked: bool = False) -> None:
        self.asked = self.asked or asked
        if self.job:
            return
        self.job = Job(updates.find)
        self.job.finished.connect(self.checked)
        self.enter("checking")
        self.job.start()

    def end_job(self) -> Job:
        job, self.job = self.job, None
        assert job is not None
        job.deleteLater()
        return job

    def checked(self) -> None:
        job = self.end_job()
        asked, self.asked = self.asked, False
        if job.error:
            log.info("Update check failed: %s", reason(job.error))
            # A check nobody asked for fails silently and is repeated an hour later.
            self.enter("failed" if asked else "idle", str(job.error) if asked else "")
            return
        self.state.put(update_checked=time.time())
        self.release = job.result
        if self.release is None:
            self.enter("current")
            return
        log.info("Version %s is available", self.release.version)
        self.enter("available")
        if not asked and self.state.values.get("update_told") != self.release.version:
            self.state.put(update_told=self.release.version)
            self.found.emit(self.release.version)

    def can_install(self) -> bool:
        return self.release is not None and bool(self.release.url)

    def install(self) -> None:
        """Download and unpack. Copies that cannot replace themselves open the web page."""
        release = self.release
        if self.job or release is None:
            return
        if not release.url:
            QDesktopServices.openUrl(QUrl(release.page))
            return
        self.percent = 0
        self.job = Job(lambda: updates.prepare(release, self.data, self.progress.emit))
        self.job.finished.connect(self.prepared)
        self.enter("downloading")
        self.job.start()

    def advance(self, percent: int) -> None:
        if percent != self.percent:
            self.percent = percent
            self.changed.emit()

    def prepared(self) -> None:
        job = self.end_job()
        if job.error:
            log.error("Update failed: %s", reason(job.error))
            known = isinstance(job.error, UpdateError)
            text = _("The update could not be installed. Try again later.")
            self.enter("failed", str(job.error) if known else text)
            return
        self.folder = job.result
        self.enter("ready")
        self.ready.emit()

    def describe(self) -> str:
        """One line for the About page."""
        version = self.release.version if self.release else ""
        return {
            "idle": "",
            "checking": _("Checking…"),
            "current": _("You have the latest version."),
            "available": _("Version {version} is available.").format(version=version),
            "downloading": _("Downloading… {percent} %").format(percent=self.percent),
            "ready": _("Restarting…"),
            "failed": self.message,
        }[self.phase]
