"""A bucket name becomes part of an address on the storage service: every call refuses one that is
not a plain bucket name, before anything is sent."""

from __future__ import annotations

from collections.abc import Callable

import httpx
import pytest

from app.catalogue.storage import HttpStorageClient


def _client(sent: list[str]) -> HttpStorageClient:
    def answer(request: httpx.Request) -> httpx.Response:
        sent.append(str(request.url))
        return httpx.Response(200, json=[])

    transport = httpx.MockTransport(answer)
    return HttpStorageClient("https://s.example.test/storage/v1", "k", client=httpx.Client(
        transport=transport))


CALLS: list[Callable[[HttpStorageClient, str], object]] = [
    lambda c, b: c.upload("t", b, "a/b.jpg", b"x", "image/jpeg"),
    lambda c, b: c.sign("t", b, ["a/b.jpg"]),
    lambda c, b: c.remove("t", b, ["a/b.jpg"]),
    lambda c, b: c.remove_checked("t", b, ["a/b.jpg"]),
]


@pytest.mark.parametrize("call", CALLS, ids=["upload", "sign", "remove", "remove_checked"])
@pytest.mark.parametrize("bucket", ["../object", "a/b", "photos?x=1", "", "A b"])
def test_only_a_plain_bucket_name_reaches_the_service(
    call: Callable[[HttpStorageClient, str], object], bucket: str
) -> None:
    sent: list[str] = []
    with pytest.raises(ValueError, match="refused"):
        call(_client(sent), bucket)
    assert sent == []


@pytest.mark.parametrize("path", ["../x", "a/../../x", "a\\b", "a?x", "a#x", ""])
def test_an_upload_path_cannot_leave_its_bucket(path: str) -> None:
    sent: list[str] = []
    with pytest.raises(ValueError, match="refused"):
        _client(sent).upload("t", "photos", path, b"x", "image/jpeg")
    assert sent == []
