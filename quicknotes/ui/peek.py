"""A look at the note that gets the entry, to see what is in it already."""

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices, QTextCursor
from PySide6.QtWidgets import QHBoxLayout, QPlainTextEdit

from ..core.cloud import Nextcloud, server_url
from ..core.i18n import _
from ..core.log import log, reason
from ..core.names import expand_name, note_name
from ..core.notes import read_note
from ..core.options import Options, for_note
from .controls import announce, button, hint
from .fonts import chosen
from .jobs import Question
from .markdown import Highlighter
from .panel import Panel
from .saving import explain

LINES = 400
WIDEST = 4000


@dataclass(frozen=True)
class Found:
    text: str
    url: QUrl


def look_up(config: Options, name: str) -> Found | None:
    """Runs on a worker thread. Nothing means that the note does not exist yet."""
    if not config.remote:
        text = read_note(config, name)
        path = Path(config.folder) / name
        return None if text is None else Found(text, QUrl.fromLocalFile(str(path)))
    api = Nextcloud(config)
    note_id = api.find(note_name(name, remote=True))
    if note_id is None:
        return None
    address = f"{server_url(config.server)}/index.php/apps/notes/note/{note_id}"
    return Found(api.read(note_id, name)["content"], QUrl(address))


def excerpt(text: str, *, start: bool) -> str:
    """The part of a long note where entries are added."""
    lines = text.replace("\r\n", "\n").strip("\n").split("\n")
    if len(lines) > LINES:
        lines = [*lines[:LINES], "…"] if start else ["…", *lines[-LINES:]]
    return "\n".join(line if len(line) <= WIDEST else line[:WIDEST] + "…" for line in lines)


class Peek(Panel):
    def __init__(self, parent, config: Options, target: str):
        now = datetime.now()
        name = expand_name(target, now)
        super().__init__(parent, name.removesuffix(".md").rpartition("/")[2], "eye", 620, 520)
        self.config = for_note(config, target, now)
        self.url: QUrl | None = None
        self.view = QPlainTextEdit()
        self.view.setObjectName("peek")
        self.view.setReadOnly(True)
        self.view.setFont(chosen(config.family, config.size))
        self.view.viewport().setFont(self.view.font())
        self.colored = Highlighter(self.view.document(), self.last_colors)
        self.colored.dress(self.last_colors, config.size)
        self.view.setAccessibleName(_("Note text"))
        self.view.setTabChangesFocus(True)
        self.root.addWidget(self.view, 1)
        self.status = hint(_("Loading…"))
        self.root.addWidget(self.status)
        row = QHBoxLayout()
        row.addStretch()
        self.open_button = button(_("Open the note"), self.open_note)
        self.open_button.setEnabled(False)
        row.addWidget(self.open_button)
        row.addWidget(button(_("Close"), self.reject, "primary"))
        self.root.addLayout(row)
        self.question = Question(lambda: look_up(config, name))
        self.question.answered.connect(self.arrived)
        self.question.ask()

    def arrived(self, found: Found | None, error: Exception | None):
        if error:
            log.warning("Look at note: %s", reason(error))
            self.say(explain(error, remote=self.config.remote))
        elif found is None:
            self.say(_("This note is created with your first entry."))
        else:
            start = self.config.insert == "start"
            self.view.setPlainText(excerpt(found.text, start=start))
            if not start:
                self.view.moveCursor(QTextCursor.MoveOperation.End)
            self.url = found.url
            self.open_button.setEnabled(True)
            self.say("" if found.text.strip() else _("This note is empty."))
        self.view.setFocus()

    def say(self, text: str):
        self.status.setText(text)
        self.status.setVisible(bool(text))
        announce(self.status, text)

    def open_note(self):
        if self.url and not QDesktopServices.openUrl(self.url):
            self.say(_("The note could not be opened"))
