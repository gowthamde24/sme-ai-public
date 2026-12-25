# ruff: noqa: E501
"""Same person, second workspace (18 Dec 2026): the verified VoiceLink client of the Owner's other workspace is reused (no second verification, no second client, no channel); a PAN refused as already used gets plain words and
the team's stuck state, and VoiceLink's own text is never logged. Fakes only."""

from __future__ import annotations

import logging
from typing import Any

import httpx
import pytest

from app.business_kyc.service import BusinessKycService, pan_refusal_class
from app.telephony.voicelink_api import VoicelinkApi
from tests.fakes import auth, make_client
from tests.test_business_kyc import PAN, FakeVoiceLink, Repo, T


class ReuseRepo(Repo):
    def __init__(self, reusable: int | None) -> None:
        super().__init__()
        self._reusable = reusable

    def reusable(self, token: str, tenant_id: Any) -> int | None:
        return self._reusable


def build(repo: Repo, handler: Any) -> Any:
    api = VoicelinkApi("u", "p", base_url="https://vl.test/api/v1", client=httpx.Client(base_url="https://vl.test/api/v1", transport=httpx.MockTransport(handler)))
    client, _ = make_client(business_kyc=BusinessKycService(repo, api, return_url="https://stack19.test/kyc/done"))
    return client


def test_the_same_persons_second_workspace_reuses_the_verified_client_without_a_new_one() -> None:
    vl = FakeVoiceLink()
    vl.status_doc = {"documents": {}, "current_step": "complete", "kyc_status": 1, "is_complete": True}
    repo = ReuseRepo(5911)
    client = build(repo, vl.handler)
    out = client.post(f"{T}/start", headers=auth("a_owner")).json()
    assert out["reason"] == "pan_reused" and out["words"].startswith("We use the verification") and out["state"] == "verified"
    assert repo.row is not None and repo.row["client_id"] == 5911
    assert not any(p == "/reseller/client/create" for _, p, _ in vl.calls), "no second client at VoiceLink"
    assert repo.reserve is not None and repo.reserve["state"] == "held", "the first month of this workspace's first number is still held"


def test_reuse_still_needs_the_credits_for_the_first_month() -> None:
    repo = ReuseRepo(5911)
    repo.balance = 100
    client = build(repo, FakeVoiceLink().handler)
    r = client.post(f"{T}/start", headers=auth("a_owner"))
    assert r.status_code == 402 and repo.row is None
    extra = r.json()["error"]
    assert extra["needed"] == {"text": "₹499", "paise": 49900} and extra["needed_text"] == "₹499" and extra["needed_paise"] == 49900, "the amount is under every key the web may read"


def test_without_another_verified_workspace_a_new_client_is_made_as_before() -> None:
    vl, repo = FakeVoiceLink(), ReuseRepo(None)
    out = build(repo, vl.handler).post(f"{T}/start", headers=auth("a_owner")).json()
    assert out["state"] == "created" and out.get("reason") != "pan_reused"
    assert any(p == "/reseller/client/create" for _, p, _ in vl.calls)


@pytest.mark.parametrize(("message", "kind"), [
    ("PAN already registered with another client", "duplicate"), ("Duplicate PAN", "duplicate"), ("This PAN is already in use", "duplicate"),
    ("Name does not match", "mismatch"), ("Name does not match the registered name", "mismatch"), ("PAN verification is already in progress for the client", "repeat"), ("PAN already verified for client", "repeat"), ("Invalid PAN format", "invalid"), ("PAN not found", "other"), ("PAN is already verified.", "repeat"), ("PAN verification already in progress", "repeat"), ("PAN already verified with another client", "duplicate"),
    ("Date of birth already registered", "other"), ("PAN already verified by the client 77", "duplicate"), ("The pan dob field must match the format Y-m-d", "other"), ("Something else", "other"), ("", "other"),
])
def test_the_pan_refusal_is_read_into_a_closed_class(message: str, kind: str) -> None:
    assert pan_refusal_class(message) == kind


def test_a_pan_already_used_gets_its_own_words_the_stuck_state_and_no_text_in_the_log(caplog: pytest.LogCaptureFixture) -> None:
    vl, repo = FakeVoiceLink(), ReuseRepo(None)

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/reseller/kyc/step-2-pan-verify"):
            return httpx.Response(422, json={"status": False, "data": {}, "message": "PAN SECRETWORDS already registered with client 77"})
        return vl.handler(request)

    client = build(repo, handler)
    client.post(f"{T}/start", headers=auth("a_owner"))
    with caplog.at_level(logging.INFO):
        r = client.post(f"{T}/pan", json={"pan_number": PAN, "holder_name": "A B", "pan_dob": "1987-06-05"}, headers=auth("a_owner"))
    assert r.status_code == 422 and r.json()["error"]["reason"] == "pan_already_used" and "already registered with another account" in r.json()["error"]["message"]
    assert repo.row is not None and repo.row["state"] == "stuck" and repo.row["reason"] == "pan_already_used"
    assert "pan_refused=duplicate" in caplog.text and "SECRETWORDS" not in caplog.text and PAN not in caplog.text and "client 77" not in caplog.text
