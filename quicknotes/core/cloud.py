"""Nextcloud Notes API v1.2+ and per-account OS credential storage."""

import base64
import hashlib
import http.client
import json
import secrets
import ssl
import subprocess
import sys
from pathlib import Path
from urllib.parse import quote, urlsplit

from .i18n import N_, _
from .images import TYPES, Pasted, contains, relink
from .log import log
from .names import note_name
from .notes import Receipt, join_entry, trim_blank_edges
from .options import Options

MAX_RESPONSE = 16 * 1024 * 1024


class CloudError(Exception):
    """Messages are safe to display. Never include raw HTTP errors or response bodies."""

    def __init__(self, message: str, *, rejected: bool = False, status: int = 0):
        super().__init__(message)
        self.status = status
        # True when the write certainly did not happen.
        self.rejected = rejected


class Offline(CloudError):
    """The server could not be reached before anything was written."""


def server_url(value: str) -> str:
    value = value.strip().rstrip("/")
    try:
        url = urlsplit(value)
        if (
            url.scheme == "https"
            and url.hostname
            and url.username is None
            and not url.query
            and not url.fragment
            and "\\" not in value
            and not any(char.isspace() or not char.isprintable() for char in value)
            and url.port != 0
        ):
            return "https://" + url.netloc.lower() + url.path
    except ValueError:
        pass
    raise CloudError(_("Enter the full Nextcloud address, starting with https://."))


def credential(config: Options, password: str = "") -> str:
    """Store when a password was supplied, otherwise retrieve for this exact server/user."""
    identity = server_url(config.server) + "\n" + config.username
    account = hashlib.sha256(identity.encode()).hexdigest()
    try:
        if sys.platform == "win32":
            from win32ctypes.pywin32 import win32cred

            target = "QuickNotes/Nextcloud/" + account
            if password:
                win32cred.CredWrite(
                    {
                        "Type": win32cred.CRED_TYPE_GENERIC,
                        "TargetName": target,
                        "UserName": config.username,
                        "CredentialBlob": password,
                        "Persist": win32cred.CRED_PERSIST_LOCAL_MACHINE,
                    }
                )
                return password
            entry = win32cred.CredRead(target, win32cred.CRED_TYPE_GENERIC)
            return entry["CredentialBlob"].decode("utf-16-le")
        command = ["store", "--label=Quick Notes · Nextcloud"] if password else ["lookup"]
        result = subprocess.run(
            ["secret-tool", *command, "application", "quick-notes", "account", account],
            input=password.encode(),
            capture_output=True,
            timeout=30,
            check=True,
        )
        if password:
            return password
        stored = result.stdout.decode().rstrip("\n")
        if stored:
            return stored
    except Exception as error:
        log.warning("Password vault: %s", type(error).__name__)
    raise CloudError(
        _("The password vault could not be opened. Check it, then enter your app password again."),
        rejected=True,
    )


ERRORS = {
    401: N_("The username or app password is wrong."),
    403: N_("You do not have permission to change this note."),
    404: N_("Check the server address and that the Nextcloud Notes app is enabled."),
    412: N_("The note changed on another device. Try saving again."),
    423: N_("The note is locked. Try again in a moment."),
    429: N_("The server is limiting requests. Try again in a moment."),
    507: N_("Your Nextcloud storage is full."),
}


class Nextcloud:
    def __init__(self, config: Options, password: str = ""):
        self.config = config
        self.url = urlsplit(server_url(config.server))
        if not config.username.strip() or ":" in config.username:
            raise CloudError(_("Enter your Nextcloud username."), rejected=True)
        login = f"{config.username}:{password or credential(config)}"
        self.auth = "Basic " + base64.b64encode(login.encode()).decode("ascii")
        self.prefix = quote(self.url.path, safe="/%") + "/index.php/apps/notes/api/v1/notes"

    def request(self, method: str, suffix: str, body=None, etag=None):
        headers = {}
        payload = None
        if body is not None:
            payload = json.dumps(body, ensure_ascii=False).encode()
            headers["Content-Type"] = "application/json"
        if etag:
            # HTTP entity tags are quoted. Without the quotes, Notes answers 412 every time.
            headers["If-Match"] = f'"{etag}"'
        return self.call(method, self.prefix + suffix, payload, headers)

    def call(self, method: str, path: str, payload: bytes | None, headers: dict, timeout=12):
        headers = {"Authorization": self.auth, "Accept": "application/json"} | headers
        # Redirects are never followed, so the login stays with the server the user typed.
        connection = http.client.HTTPSConnection(self.url.netloc, timeout=timeout)
        try:
            connection.request(method, path, payload, headers)
            response = connection.getresponse()
            log.info("Nextcloud %s: HTTP %s", method, response.status)
            if response.status not in (200, 201):
                message = (
                    _(ERRORS[response.status])
                    if response.status in ERRORS
                    else _("Nextcloud refused the request (HTTP {status}).")
                )
                raise CloudError(
                    message.format(status=response.status),
                    rejected=300 <= response.status < 500,
                    status=response.status,
                )
            data = response.read(MAX_RESPONSE + 1)
            if len(data) > MAX_RESPONSE:
                raise CloudError(_("The server's reply is over the 16 MB limit."))
            return json.loads(data)
        except ssl.SSLCertVerificationError as error:
            log.warning("Nextcloud %s: certificate refused (%s)", method, error.verify_message)
            raise CloudError(
                _("The server's TLS certificate could not be verified."), rejected=True
            ) from None
        except (http.client.HTTPException, OSError, ValueError) as error:
            log.warning("Nextcloud %s: %s", method, type(error).__name__)
            if method != "GET":
                raise CloudError(
                    _("The save could not be confirmed. Check the note before trying again.")
                ) from None
            message = _("Nextcloud could not be reached. Check the address and your connection.")
            raise (CloudError if isinstance(error, ValueError) else Offline)(message) from None
        finally:
            connection.close()

    def notes(self) -> dict[str, int]:
        items = self.request("GET", "?exclude=content")
        if not isinstance(items, list):
            raise CloudError(_("This address did not return a Nextcloud Notes list."))
        result = {}
        for item in items:
            if (
                not isinstance(item, dict)
                or type(item.get("id")) is not int
                or not isinstance(item.get("title"), str)
                or not isinstance(item.get("category", ""), str)
            ):
                raise CloudError(_("The server's note list could not be read."))
            # Names can repeat on the server. append() refuses such a target.
            name = self.name(item)
            result[name] = -1 if name in result else item["id"]
        return result

    @staticmethod
    def name(item):
        category = item.get("category", "")
        return (category + "/" if category else "") + item["title"] + ".md"

    def read(self, note_id: int, name: str) -> dict:
        note = self.request("GET", f"/{note_id}")
        if (
            not isinstance(note, dict)
            or note.get("id") != note_id
            or not isinstance(note.get("content"), str)
        ):
            raise CloudError(_("The note's current text could not be read."), rejected=True)
        if note.get("error") or note.get("readonly"):
            raise CloudError(_("This note cannot be edited right now."), rejected=True)
        if not note.get("etag") or not isinstance(note["etag"], str):
            raise CloudError(
                _("Safe updates need Nextcloud Notes API 1.2 or newer."), rejected=True
            )
        if self.name(note) != name:
            raise CloudError(
                _("The note was moved or renamed. Refresh the note list."), rejected=True
            )
        return note

    @staticmethod
    def confirm(result, content: str, note_id: int | None) -> int:
        if (
            not isinstance(result, dict)
            or result.get("error")
            or result.get("content") != content
            or type(result.get("id")) is not int
            or (note_id is not None and result["id"] != note_id)
        ):
            raise CloudError(
                _("The save could not be confirmed. Check the note before trying again.")
            )
        return result["id"]

    def find(self, name: str) -> int | None:
        """The id of a note, or nothing when it does not exist yet."""
        note_id = self.notes().get(name)
        if note_id == -1:
            raise CloudError(
                _("Two notes share this name in the same folder. Rename one of them."),
                rejected=True,
            )
        return note_id

    def add_note(self, name: str) -> str:
        """Add an empty note and return its name, which the server may have adjusted."""
        if self.find(name) is not None:
            raise CloudError(_("A note with this name already exists."), rejected=True)
        result = self.post(name, "")
        return self.name(result) if isinstance(result.get("title"), str) else name

    def create(self, name: str, content: str) -> int:
        return self.post(name, content)["id"]

    def post(self, name: str, content: str) -> dict:
        category, _sep, title = name.removesuffix(".md").rpartition("/")
        result = self.request(
            "POST", "", {"category": category, "title": title, "content": content}
        )
        self.confirm(result, content, None)
        return result

    def upload(self, note_id: int, picture: Path) -> str:
        """Store a picture with the note and return the address for its link."""
        boundary = secrets.token_hex(16)
        kind = TYPES.get(picture.suffix, "application/octet-stream")
        head = (
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="file"; filename="{picture.name}"\r\n'
            f"Content-Type: {kind}\r\n\r\n"
        )
        payload = head.encode() + picture.read_bytes() + f"\r\n--{boundary}--\r\n".encode()
        path = f"{self.prefix.removesuffix('/notes')}/attachment/{note_id}"
        headers = {"Content-Type": f"multipart/form-data; boundary={boundary}"}
        try:
            result = self.call("POST", path, payload, headers, timeout=60)
        except CloudError as error:
            if error.status in (400, 404, 405):
                raise CloudError(
                    _("Pictures need Nextcloud Notes 4.12.3 or newer on the server."),
                    rejected=True,
                ) from None
            raise
        name = result.get("filename") if isinstance(result, dict) else None
        if not isinstance(name, str) or not name:
            raise CloudError(_("The server did not accept the picture."), rejected=True)
        return quote(name, safe="/")

    def append(
        self, name: str, text: str, *, skip_existing: bool = False, pasted: Pasted | None = None
    ) -> Receipt:
        if not text.strip():
            raise CloudError(_("An empty note cannot be saved."), rejected=True)
        name = note_name(name, remote=True)
        note_id = self.find(name)
        pictures = pasted.used(text) if pasted else []
        created = note_id is None
        if note_id is None:
            # Pictures can only be stored with a note that exists.
            content = "" if pictures else join_entry("", text)
            note_id = self.create(name, content)
            if not pictures:
                return Receipt(name, None, content, self.config, note_id)
        note = self.read(note_id, name)
        before = note["content"]
        if skip_existing and contains(before.replace("\r\n", "\n"), trim_blank_edges(text)):
            return Receipt(name, before, before, self.config, note_id)
        links = {picture.name: self.upload(note_id, picture) for picture in pictures}
        if links:
            text = relink(text, links.get)
            # Storing a picture may count as a change of the note.
            note = self.read(note_id, name)
            before = note["content"]
        content = join_entry(before, text, gap=self.config.gap, insert=self.config.insert)
        result = self.request("PUT", f"/{note_id}", {"content": content}, note["etag"])
        self.confirm(result, content, note_id)
        return Receipt(name, None if created else before, content, self.config, note_id)

    def undo(self, receipt: Receipt) -> None:
        assert receipt.note_id is not None
        note = self.read(receipt.note_id, receipt.target)
        if note["content"] != receipt.after:
            raise CloudError(_("The note has changed since. Nothing was undone."), rejected=True)
        content = receipt.before or ""
        result = self.request("PUT", f"/{receipt.note_id}", {"content": content}, note["etag"])
        self.confirm(result, content, receipt.note_id)
