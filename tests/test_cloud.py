import json
from dataclasses import asdict, replace
from unittest.mock import Mock, patch

import pytest

from quicknotes.core.cloud import CloudError, Nextcloud, Offline, server_url
from quicknotes.core.options import Options
from quicknotes.core.outbox import Outbox

CONFIG = Options("", server="https://cloud.example.test/nextcloud/", username="demo", remote=True)
NOTE = {"id": 12, "category": "Okul", "title": "Ders", "etag": "v3", "content": "ilk\n"}


def client():
    return Nextcloud(CONFIG, "test-only")


@pytest.mark.parametrize(
    "url",
    [
        "http://example.test",
        "https://user:pw@example.test",
        "cloud",
        "https://foo:bad",
        "https://foo?param=1",
        "https://foo\r\nX-Injected: 1",
    ],
)
def test_reject_invalid_endpoint(url):
    with pytest.raises(CloudError):
        server_url(url)


def test_append_and_precondition():
    api = client()
    updated = NOTE | {"content": "ilk\n\nson\n"}
    with patch.object(api, "request", side_effect=[[NOTE], NOTE, updated]) as req:
        receipt = api.append("Okul/Ders.md", "son")
        assert req.call_args_list[0].args == ("GET", "?exclude=content")
        assert req.call_args_list[1].args == ("GET", "/12")
        assert req.call_args.args == ("PUT", "/12", {"content": updated["content"]}, "v3")
    with patch.object(api, "request", side_effect=[updated | {"etag": "v4"}, NOTE]) as req:
        api.undo(receipt)
        assert req.call_args.args == ("PUT", "/12", {"content": "ilk\n"}, "v4")
    changed = updated | {"content": "başka"}
    with patch.object(api, "request", side_effect=[changed]) as req, pytest.raises(CloudError):
        api.undo(receipt)


def test_create_and_credentials_not_in_settings():
    api = client()
    with patch.object(api, "request", side_effect=[[], NOTE]) as req:
        api.append("Okul/Ders.md", "ilk")
        req.assert_called_with(
            "POST", "", {"category": "Okul", "title": "Ders", "content": "ilk\n"}
        )
    assert "test-only" not in json.dumps(asdict(CONFIG))


@pytest.mark.parametrize(
    "change",
    [{"readonly": True}, {"error": True}, {"etag": ""}, {"title": "Başka"}, {"content": None}],
)
def test_no_unsafe_update(change):
    api = client()
    with (
        patch.object(api, "request", side_effect=[[NOTE], NOTE | change]) as req,
        pytest.raises(CloudError),
    ):
        api.append("Okul/Ders.md", "son")
    assert req.call_count == 2


def test_duplicate_names_block_only_that_note():
    api = client()
    other = NOTE | {"id": 14, "title": "Diğer"}
    with patch.object(api, "request", side_effect=[[NOTE, NOTE | {"id": 13}, other]] * 2):
        assert api.notes()["Okul/Diğer.md"] == 14
        with pytest.raises(CloudError) as error:
            api.append("Okul/Ders.md", "son")
    assert error.value.rejected


@pytest.mark.parametrize("status", [302, 401, 412, 500])
def test_https_does_not_retry_or_redirect(status):
    with patch("quicknotes.core.cloud.http.client.HTTPSConnection") as connect:
        conn = connect.return_value
        conn.getresponse.return_value = Mock(status=status)
        with pytest.raises(CloudError) as exc:
            client().request("PUT", "/12", {"content": "not"}, "v1")
        assert "test-only" not in str(exc.value)
        assert exc.value.rejected == (status < 500)
        assert conn.request.call_count == 1
        assert conn.request.call_args.args[1] == "/nextcloud/index.php/apps/notes/api/v1/notes/12"
        assert conn.request.call_args.args[3]["If-Match"] == '"v1"'
        conn.close.assert_called_once()


def test_only_reads_count_as_offline():
    with patch("quicknotes.core.cloud.http.client.HTTPSConnection") as connect:
        connect.return_value.request.side_effect = OSError
        with pytest.raises(Offline):
            client().request("GET", "")
        with pytest.raises(CloudError) as error:
            client().request("PUT", "/1", {})
    # A write that got no answer may have arrived, so it is not safe to repeat.
    assert not isinstance(error.value, Offline) and not error.value.rejected


@pytest.fixture
def outbox(tmp_path, monkeypatch):
    monkeypatch.setattr("quicknotes.core.cloud.credential", lambda config: "fake")
    box = Outbox(tmp_path / "outbox.json")
    box.add(CONFIG, "A.md", "bir")
    box.add(CONFIG, "A.md", "iki")
    return box


def test_outbox_sends_in_order_and_empties(outbox):
    other = replace(CONFIG, username="someone")
    outbox.add(other, "A.md", "başkasının")
    with patch.object(Nextcloud, "append") as append:
        assert outbox.flush(CONFIG) == 2
    assert [call.args for call in append.call_args_list] == [("A.md", "bir"), ("A.md", "iki")]
    assert not outbox.pending(CONFIG) and len(outbox.pending(other)) == 1


@pytest.mark.parametrize(
    ("error", "tried"),
    [
        (Offline("x"), False),
        (CloudError("x", rejected=True), False),
        (CloudError("x"), True),
    ],
)
def test_outbox_only_doubts_a_write_that_got_no_answer(outbox, error, tried):
    with patch.object(Nextcloud, "append", side_effect=error), pytest.raises(CloudError):
        outbox.flush(CONFIG)
    assert [bool(item.get("tried")) for item in outbox.items()] == [tried, False]
    with patch.object(Nextcloud, "append") as append:
        outbox.flush(CONFIG)
    assert [c.kwargs["skip_existing"] for c in append.call_args_list] == [tried, False]


def test_entry_that_already_arrived_is_not_repeated():
    api = client()
    arrived = NOTE | {"content": "ilk\n\nson\n"}
    with patch.object(api, "request", side_effect=[[NOTE], arrived]) as req:
        api.append("Okul/Ders.md", "son", skip_existing=True)
    assert req.call_count == 2


def test_outbox_survives_damage_and_returns_entries(outbox):
    item = outbox.take(CONFIG)
    assert item and item["text"] == "bir"
    assert [i["text"] for i in outbox.items()] == ["iki"]
    outbox.path.write_text('[{"target": 3}, 5]', encoding="utf-8")
    assert outbox.items() == []
