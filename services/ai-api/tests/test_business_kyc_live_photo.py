"""The live photo (VoiceLink, Dec 2026): its own route, its own size and types, and where it stands in the status."""

# ruff: noqa: E501

from __future__ import annotations

import base64
import logging
from typing import Any

import pytest

from tests.fakes import auth
from tests.test_business_kyc import FakeVoiceLink, T, world

OWNER = auth("a_owner")
JPG = b"\xff\xd8\xff" + b"x" * 40
WEBP = b"RIFF\x10\x00\x00\x00WEBPVP8 "
UPLOAD = "/reseller/kyc/upload-document"


def body(content: bytes, content_type: str, document_type: str | None = None) -> dict[str, str]:
    return {**({"document_type": document_type} if document_type else {}), "content_type": content_type, "content_base64": base64.b64encode(content).decode()}


def started() -> tuple[Any, FakeVoiceLink]:
    client, _, vl, _ = world()
    client.post(f"{T}/start", headers=OWNER)
    return client, vl


@pytest.mark.parametrize(("content", "kind"), [(JPG, "image/jpeg"), (b"\x89PNG\r\n\x1a\nx", "image/png"), (WEBP, "image/webp")])
def test_a_photo_goes_to_voicelink(content: bytes, kind: str) -> None:
    client, vl = started()
    assert client.post(f"{T}/live-photo", json=body(content, kind), headers=OWNER).status_code == 200
    assert [c for c in vl.calls if c[1] == UPLOAD]


def test_a_pdf_is_no_photo_and_a_webp_is_no_document() -> None:
    client, vl = started()
    pdf = client.post(f"{T}/live-photo", json=body(b"%PDF-1.4 x", "application/pdf"), headers=OWNER)
    assert pdf.status_code == 422 and pdf.json()["error"]["reasons"] == {"content_type": "photo_type_invalid"}
    webp = client.post(f"{T}/documents", json=body(WEBP, "image/webp", "pan"), headers=OWNER)
    assert webp.status_code == 422 and webp.json()["error"]["reasons"] == {"content_type": "file_type_invalid"}
    sound = client.post(f"{T}/live-photo", json=body(b"RIFF\x10\x00\x00\x00WAVEfmt ", "image/webp"), headers=OWNER)
    assert sound.json()["error"]["reason"] == "file_unreadable" and not [c for c in vl.calls if c[1] == UPLOAD]


def test_a_photo_may_have_5_mb_and_a_document_still_10() -> None:
    client, _ = started()
    big = JPG + b"x" * (5 * 1024 * 1024)
    assert client.post(f"{T}/live-photo", json=body(big, "image/jpeg"), headers=OWNER).json()["error"]["reason"] == "photo_too_big"
    assert client.post(f"{T}/documents", json=body(big, "image/jpeg", "pan"), headers=OWNER).status_code == 200


@pytest.mark.parametrize(("doc", "word"), [
    ({"documents": {"user_photo": {"status": None, "uploaded": False}}}, "none"), ({"documents": {"user_photo": {"status": 1, "uploaded": True}}}, "pending"), ({"user_photo": {"status": "2"}}, "approved"),
    ({"documents": {"user_photo": {"status": 3, "rejection_reason": "SECRETWORDS"}}}, "rejected:other"), ({"user_photo": {"status": 3, "rejection_reason": "Photo is BLURRED"}}, "rejected:unclear"),
    ({"user_photo": {"status": 3, "rejection_reason": "Face not visible"}}, "rejected:face_not_visible"), ({"user_photo": {"status": 3, "rejection_reason": "Does not match the Aadhaar"}}, "rejected:no_match"), ({"user_photo": {"status": 3, "rejection_reason": None}}, "rejected:other"), ({"documents": {"user_photo": {"uploaded": True}}}, "pending"),
])
def test_the_status_says_where_the_photo_stands_and_never_voicelinks_text(doc: dict[str, Any], word: str, caplog: pytest.LogCaptureFixture) -> None:
    state, _, why = word.partition(":")
    client, vl = started()
    vl.status_doc = {"kyc_status": 0, "documents": {}, **doc}
    got = client.get(T, headers=OWNER)
    assert got.json()["live_photo"] == {"state": state, "reason": why or None} and got.json()["state"] != "verified" and "SECRETWORDS" not in got.text + caplog.text


def test_a_status_without_the_photo_leaves_the_field_out_and_logs_known_names_only(caplog: pytest.LogCaptureFixture) -> None:
    client, vl = started()
    vl.status_doc = {"kyc_status": 0, "SECRETKEY": "SECRETVALUE", "documents": {"pan": {"document_number": "ABCPE1234F"}, "OTHERKEY": 1}}
    with caplog.at_level(logging.INFO, logger="app.business_kyc"):
        got = client.get(T, headers=OWNER)
    assert "live_photo" not in got.json()
    assert [r.getMessage() for r in caplog.records if "status_keys" in r.getMessage()] == ["business_kyc status_keys data=documents,kyc_status data_unknown=1 documents=pan documents_unknown=1"]
    assert not [x for x in ("SECRET", "OTHERKEY", "ABCPE1234F") if x in caplog.text]


def test_no_answer_leaves_the_field_out() -> None:
    client, vl = started()
    vl.fail["/reseller/kyc/status"] = (500, {})
    got = client.get(T, headers=OWNER)
    assert got.status_code == 200 and "live_photo" not in got.json() and got.json()["pan_check"] is None


@pytest.mark.parametrize(("state", "word"), [(1, "photo_already_sent"), (2, "photo_already_sent"), (3, "file_unreadable"), (None, "file_unreadable")])
def test_a_refused_photo_says_why(state: int | None, word: str) -> None:
    client, vl = started()
    vl.fail[UPLOAD] = (422, {})
    vl.status_doc = {"kyc_status": 0, "documents": {"user_photo": {"status": state}}}
    r = client.post(f"{T}/live-photo", json=body(JPG, "image/jpeg"), headers=OWNER)
    assert r.status_code == 422 and r.json()["error"]["reason"] == word
