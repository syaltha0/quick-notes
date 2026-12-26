"""Blocking work that runs away from the interface thread."""

from PySide6.QtCore import (
    QObject,
    QThread,
    QThreadPool,
    Signal,
)

from ..core.cloud import CloudError, Nextcloud, credential
from ..core.i18n import _


class Job(QThread):
    """Run one blocking disk, vault or network call away from the interface."""

    def __init__(self, work):
        super().__init__()
        self.work = work
        self.result = None
        self.error: Exception | None = None

    def run(self):
        try:
            self.result = self.work()
        except Exception as error:
            self.error = error


class FetchNotes(QObject):
    """Run the blocking OS vault and HTTPS calls away from the GUI thread."""

    finished = Signal(list, str)

    def __init__(self, config, password="", remember=False):
        super().__init__()
        self.config = config
        self.password = password
        self.remember = remember

    def start(self):
        QThreadPool.globalInstance().start(self.run)

    def run(self):
        try:
            names = sorted(Nextcloud(self.config, self.password).notes(), key=str.casefold)
            if self.remember and self.password:
                credential(self.config, self.password)
        except CloudError as error:
            self.finished.emit([], str(error))
        except Exception:
            self.finished.emit([], _("The notes could not be loaded. Check your connection."))
        else:
            self.finished.emit(names, "")
        finally:
            self.password = ""
