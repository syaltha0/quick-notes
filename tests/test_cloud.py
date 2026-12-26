import json
from dataclasses import asdict
from unittest.mock import Mock, patch

import pytest

from quicknote.cloud import CloudError, Nextcloud, server_url
from quicknote.storage import Options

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
    ],
)
def test_reject_invalid_endpoint(url):
    with pytest.raises(CloudError):
        server_url(url)


def test_append_and_precondition():
    api = client()
    updated = NOTE | {"content": "ilk\n\nson\n"}
    with patch.object(api, "request", side_effect=[[NOTE], NOTE, updated]) as req:
        api.append("Okul/Ders.md", "son")
        assert req.call_args_list[0].args == ("GET", "?exclude=content")
        assert req.call_args_list[1].args == ("GET", "/12")
        assert req.call_args.args == ("PUT", "/12", {"content": updated["content"]}, "v3")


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


@pytest.mark.parametrize("status", [302, 401, 412, 500])
def test_https_does_not_retry_or_redirect(status):
    with patch("quicknote.cloud.http.client.HTTPSConnection") as connect:
        conn = connect.return_value
        conn.getresponse.return_value = Mock(status=status)
        with pytest.raises(CloudError) as exc:
            client().request("PUT", "/12", {"content": "not"}, "v1")
        assert "test-only" not in str(exc.value)
        assert conn.request.call_count == 1
        assert conn.request.call_args.args[1] == "/nextcloud/index.php/apps/notes/api/v1/notes/12"
        assert conn.request.call_args.args[3]["If-Match"] == "v1"
        conn.close.assert_called_once()
