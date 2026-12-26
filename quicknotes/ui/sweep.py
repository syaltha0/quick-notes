"""Collects Python's garbage on the interface thread only.

Python collects on whichever thread happens to allocate. When that is a worker saving a note, the
windows of a closed dialog would be destroyed there, and Qt ends the process without a message.
"""

import gc

from PySide6.QtCore import QObject, QTimer

PAUSE_MS = 5000
# New objects since the last time. An idle app stays below this and does no work.
ENOUGH = 2000


class Sweeper(QTimer):
    def __init__(self, parent: QObject):
        super().__init__(parent, interval=PAUSE_MS)
        gc.disable()
        self.timeout.connect(self.sweep)
        self.start()

    def sweep(self) -> None:
        if gc.get_count()[0] > ENOUGH:
            gc.collect()
