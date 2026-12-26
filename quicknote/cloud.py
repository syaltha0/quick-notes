"""Nextcloud Notes API v1.2+ and per-account OS credential storage."""

import base64
import hashlib
import http.client
import json
import ssl
import subprocess
import sys
from urllib.parse import quote, urlsplit

from .storage import Options, join_entry, note_name


class CloudError(Exception):
    """Messages are safe to display. Never include raw HTTP errors or response bodies."""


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
            and not any(char.isspace() for char in value)
            and url.port != 0
        ):
            return "https://" + url.netloc.lower() + url.path
    except ValueError:
        pass
    raise CloudError("Nextcloud adresini https:// ile başlayan tam adres olarak gir.")


def credential(config: Options, password: str = "") -> str:
    """Store when a password was supplied, otherwise retrieve for this exact server/user."""
    identity = server_url(config.server) + "\n" + config.username
    account = hashlib.sha256(identity.encode()).hexdigest()
    try:
        if sys.platform == "win32":
            from win32ctypes.pywin32 import win32cred

            target = "QuickNote/Nextcloud/" + account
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
        command = ["store", "--label=Quick Note · Nextcloud"] if password else ["lookup"]
        result = subprocess.run(
            ["secret-tool", *command, "application", "quick-note", "account", account],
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
    except Exception:
        pass
    raise CloudError("Parola kasası açılamadı. Kasayı kontrol et ve uygulama parolanı yeniden gir.")


ERRORS = {
    401: "Kullanıcı adı veya uygulama parolası hatalı.",
    403: "Bu işlem için yazma izni yok.",
    404: "Sunucu adresini ve Nextcloud Notes uygulamasının etkin olduğunu kontrol et.",
    412: "Not başka bir cihazda değişti. Tekrar kaydetmeyi dene.",
    423: "Not kilitli. Biraz sonra tekrar dene.",
    429: "Sunucu istekleri sınırlandırdı. Biraz sonra tekrar dene.",
    507: "Nextcloud depolama alanı dolu.",
}


class Nextcloud:
    def __init__(self, config: Options, password: str = ""):
        self.url = urlsplit(server_url(config.server))
        if not config.username.strip() or ":" in config.username:
            raise CloudError("Nextcloud kullanıcı adını gir.")
        login = f"{config.username}:{password or credential(config)}"
        self.auth = "Basic " + base64.b64encode(login.encode()).decode("ascii")
        self.prefix = quote(self.url.path, safe="/%") + "/index.php/apps/notes/api/v1/notes"

    def request(self, method: str, suffix: str, body=None, etag=None):
        headers = {"Authorization": self.auth, "Accept": "application/json"}
        payload = None
        if body is not None:
            payload = json.dumps(body, ensure_ascii=False).encode()
            headers["Content-Type"] = "application/json"
        if etag:
            headers["If-Match"] = etag
        connection = http.client.HTTPSConnection(self.url.netloc, timeout=12)
        try:
            connection.request(method, self.prefix + suffix, payload, headers)
            response = connection.getresponse()
            if response.status not in (200, 201):
                raise CloudError(
                    ERRORS.get(
                        response.status, f"Nextcloud isteği reddetti (HTTP {response.status})."
                    )
                )
            data = response.read(16 * 1024 * 1024 + 1)
            if len(data) > 16 * 1024 * 1024:
                raise CloudError("Sunucunun yanıtı 16 MB sınırını aşıyor.")
            return json.loads(data)
        except ssl.SSLCertVerificationError:
            raise CloudError("Sunucunun TLS sertifikası doğrulanamadı.") from None
        except (http.client.HTTPException, OSError, ValueError):
            message = "Nextcloud’a ulaşılamadı. Adresi ve bağlantını kontrol et."
            if method != "GET":
                message = "Kayıt doğrulanamadı. Tekrar denemeden önce sunucudaki notu kontrol et."
            raise CloudError(message) from None
        finally:
            connection.close()

    def notes(self) -> dict[str, int]:
        items = self.request("GET", "?exclude=content")
        if not isinstance(items, list):
            raise CloudError("Adres bir Nextcloud Notes listesi döndürmedi.")
        result = {}
        for item in items:
            if (
                not isinstance(item, dict)
                or type(item.get("id")) is not int
                or not isinstance(item.get("title"), str)
                or not isinstance(item.get("category", ""), str)
            ):
                raise CloudError("Sunucudaki not listesi okunamadı.")
            name = self.name(item)
            if name in result:
                raise CloudError("Aynı klasörde aynı adlı iki not var. Birinin adını değiştir.")
            result[name] = item["id"]
        return result

    @staticmethod
    def name(item):
        category = item.get("category", "")
        return (category + "/" if category else "") + item["title"] + ".md"

    def append(self, name: str, text: str):
        if not text.strip():
            raise CloudError("Boş not kaydedilemez.")
        name = note_name(name, remote=True)
        note_id = self.notes().get(name)
        if note_id is None:
            category, _, title = name.removesuffix(".md").rpartition("/")
            content = join_entry("", text)
            result = self.request(
                "POST", "", {"category": category, "title": title, "content": content}
            )
        else:
            suffix = f"/{note_id}"
            note = self.request("GET", suffix)
            if (
                not isinstance(note, dict)
                or note.get("id") != note_id
                or not isinstance(note.get("content"), str)
            ):
                raise CloudError("Notun güncel içeriği alınamadı.")
            if note.get("error") or note.get("readonly"):
                raise CloudError("Bu not şu anda düzenlenemiyor.")
            if not note.get("etag") or not isinstance(note["etag"], str):
                raise CloudError(
                    "Güvenli güncelleme için Nextcloud Notes API 1.2 veya üstü gerekli."
                )
            if self.name(note) != name:
                raise CloudError("Not taşındı veya adı değişti. Not listesini yenile.")
            content = join_entry(note["content"], text)
            result = self.request("PUT", suffix, {"content": content}, note["etag"])
        if (
            not isinstance(result, dict)
            or result.get("error")
            or result.get("content") != content
            or type(result.get("id")) is not int
            or (note_id is not None and result["id"] != note_id)
        ):
            raise CloudError(
                "Kayıt doğrulanamadı. Tekrar denemeden önce sunucudaki notu kontrol et."
            )
