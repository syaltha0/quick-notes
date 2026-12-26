"""Exercise the API client against a disposable Nextcloud server. CI starts the server.

This is a script, not a pytest module, because it needs a real account:
QN_SERVER, QN_USER and QN_PASSWORD.
"""

import base64
import os
import tempfile
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from quicknotes.core import cloud
from quicknotes.core.cloud import CloudError, Nextcloud, Offline
from quicknotes.core.images import Pasted
from quicknotes.core.options import Options
from quicknotes.core.outbox import Outbox

PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
)
PASSWORD = os.environ["QN_PASSWORD"]
CONFIG = Options(
    "",
    remote=True,
    server=cloud.server_url(os.environ["QN_SERVER"]),
    username=os.environ["QN_USER"],
)


def content(api: Nextcloud, name: str) -> str:
    return api.read(api.notes()[name], name)["content"]


def refused(action) -> CloudError:
    try:
        action()
    except CloudError as error:
        return error
    raise AssertionError("the server accepted a request that must fail")


def main() -> None:
    api = Nextcloud(CONFIG, PASSWORD)
    print("notes at the start:", len(api.notes()))

    name = "Günlük/Çalışma notu.md"
    first = api.append(name, "ilk satır 🫐\n- [ ] iş")
    second = api.append(name, "ikinci")
    assert content(api, name) == "ilk satır 🫐\n- [ ] iş\n\nikinci\n"
    print("create and append: ok")

    api.undo(second)
    assert content(api, name) == "ilk satır 🫐\n- [ ] iş\n"
    refused(lambda: api.undo(second))
    api.undo(first)
    assert content(api, name) == ""
    api.append(name, "yeniden")
    assert content(api, name) == "yeniden\n"
    print("undo: ok")

    top = Nextcloud(replace(CONFIG, insert="start", gap="none"), PASSWORD)
    top.append(name, "üstte")
    assert content(api, name) == "üstte\nyeniden\n"
    print("insert at the beginning: ok")

    # Another device writes between our read and our write.
    real_read = api.read

    def read_then_change(note_id, title):
        note = real_read(note_id, title)
        Nextcloud(CONFIG, PASSWORD).request(
            "PUT", f"/{note_id}", {"content": "başka cihaz\n"}, note["etag"]
        )
        return note

    with patch.object(api, "read", read_then_change):
        error = refused(lambda: api.append(name, "çakışma"))
    assert error.rejected, error
    assert content(api, name) == "başka cihaz\n"
    print("conflict is refused:", error)

    error = refused(lambda: Nextcloud(CONFIG, "wrong").notes())
    assert error.rejected, error
    print("wrong password:", error)

    away = replace(CONFIG, server="https://localhost:9")
    assert isinstance(refused(lambda: Nextcloud(away, "x").notes()), Offline)

    with tempfile.TemporaryDirectory() as folder:
        pasted = Pasted(Path(folder) / "pasted")
        picture = pasted.add(PNG)
        api.append("Günlük/Görselli.md", f"önce\n![](pasted/{picture})", pasted=pasted)
        text = content(api, "Günlük/Görselli.md")
        address = text.split("](")[1].split(")")[0]
        assert text == f"önce\n![]({address})\n" and address.endswith(picture), text
        print("picture:", address)
        # The same entry again, as after a lost reply.
        api.append(
            "Günlük/Görselli.md",
            f"önce\n![](pasted/{picture})",
            pasted=pasted,
            skip_existing=True,
        )
        assert content(api, "Günlük/Görselli.md") == text
        api.append("Günlük/Görselli.md", f"![](pasted/{picture})", pasted=pasted)
        assert content(api, "Günlük/Görselli.md").count("![](") == 2
        print("picture in an existing note: ok")

    with tempfile.TemporaryDirectory() as folder:
        outbox = Outbox(Path(folder) / "outbox.json")
        for text in ("sıra 1", "sıra 2"):
            outbox.add(CONFIG, "Kuyruk.md", text)
        with patch.object(cloud, "credential", lambda config: PASSWORD):
            assert outbox.flush(CONFIG) == 2
        # The reply to the last entry was lost, so it is queued again as uncertain.
        outbox.add(CONFIG, "Kuyruk.md", "sıra 2")
        items = outbox.items()
        items[0]["tried"] = True
        outbox.write(items)
        with patch.object(cloud, "credential", lambda config: PASSWORD):
            outbox.flush(CONFIG)
    assert content(api, "Kuyruk.md") == "sıra 1\n\nsıra 2\n"
    print("queue: ok")


if __name__ == "__main__":
    main()
