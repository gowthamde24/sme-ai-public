"""What a refusal of VoiceLink becomes: its status is asked before its words, and `stuck` is the last answer (review of 25 Dec 2026)."""

# ruff: noqa: E501

from __future__ import annotations

import logging
from typing import Any

import pytest

from app.business_kyc.service import names_another_account
from app.errors import ApiError
from tests.fakes import auth
from tests.test_business_kyc import T, world
from tests.test_business_kyc_pan_dob import GOOD, OWNER, STEP, answering

EMPTY: dict[str, Any] = {"documents": {}, "kyc_status": 0}
PHOTO_REJECTED = {"documents": {"user_photo": {"status": 3, "rejection_reason": "SECRETWORDS"}}, "kyc_status": 0}
PHOTO_NONE = {"documents": {"user_photo": {"status": None, "uploaded": False}}, "kyc_status": 0}
PHOTO_PENDING = {"documents": {"user_photo": {"status": 1, "uploaded": True}}, "kyc_status": 0}
ALL_STEPS = "Please complete all steps"


@pytest.mark.parametrize(("message", "live", "word"), [
    # the reviewer's four
    ("Name does not match the registered name", {"pan_match_status": 2}, "pan_mismatch"), ("No record exists for this PAN", {}, "pan_not_accepted"),
    ("PAN verification is already in progress for the client", {"pan_match_status": 3}, "done"), ("PAN already verified for client", {"pan_verified": True}, "done"),
    # each of the four values, as a number and as text, also when the words name another account
    ("PAN already registered with another client", {"pan_match_status": 1}, "done"), ("PAN already registered with another client", {"pan_match_status": "3"}, "done"),
    ("PAN already registered with another client", {"pan_match_status": "2"}, "pan_mismatch"), ("PAN already registered with another client", {"pan_match_status": 4}, "pan_dob_mismatch"), ("Duplicate PAN", {"pan_match_status": " 4 "}, "pan_dob_mismatch"),
    # the status says nothing: only a clearly named other account is stuck
    ("PAN already registered with another client", {}, "stuck"), ("PAN already registered with another client", {"pan_match_status": 0}, "stuck"), ("PAN already verified by the client 77", {}, "stuck"), ("This PAN is in use by a different user", {}, "stuck"),
    ("Duplicate PAN", {}, "pan_not_accepted"), ("This PAN is already in use", {}, "pan_not_accepted"), ("PAN is already verified.", {}, "pan_not_accepted"), ("PAN already registered for the client", {}, "pan_not_accepted"), ("PAN already registered for client 101", {}, "pan_not_accepted"),
    ("Name does not match the registered name", {}, "pan_not_accepted"), ("PAN not found", {}, "pan_not_accepted"), ("Invalid PAN format", {}, "pan_invalid"), ("The date of birth is already registered.", {}, "pan_not_accepted"), ("", {}, "pan_not_accepted"),
])
def test_what_a_refused_pan_becomes(message: str, live: dict[str, Any], word: str) -> None:
    client, repo, vl = answering(STEP, 422, {"status": False, "message": message, "data": {}})
    vl.status_doc = {**EMPTY, **live}
    r = client.post(f"{T}/pan", json=GOOD, headers=OWNER)
    assert repo.row is not None
    if word == "done":
        assert r.status_code == 200 and repo.row["state"] == "in_progress"
    else:
        assert r.status_code == 422 and r.json()["error"]["reason"] == ("pan_already_used" if word == "stuck" else word)
        assert (repo.row["state"] == "stuck") is (word == "stuck")


@pytest.mark.parametrize("status", [200, 422])
@pytest.mark.parametrize(("match", "word"), [("2", "pan_mismatch"), ("4", "pan_dob_mismatch"), (2, "pan_mismatch"), (4, "pan_dob_mismatch")])
def test_the_match_may_be_text_or_a_number_in_the_answer_itself(status: int, match: Any, word: str) -> None:
    client, _, _ = answering(STEP, status, {"status": status == 200, "message": "x", "data": {"pan_match_status": match}})
    assert client.post(f"{T}/pan", json=GOOD, headers=OWNER).json()["error"]["reason"] == word


def test_our_own_client_number_is_not_another_account() -> None:
    assert not names_another_account("already registered for client 101", 101) and names_another_account("already registered for client 101", 5)
    assert not names_another_account("a different name") and not names_another_account("for the client") and names_another_account("with some other VoiceLink account")


@pytest.mark.parametrize(("message", "live", "code", "word"), [
    (ALL_STEPS, PHOTO_REJECTED, 422, "live_photo_needed"), (ALL_STEPS, PHOTO_NONE, 422, "live_photo_needed"), (ALL_STEPS, EMPTY, 422, "live_photo_needed"), ("x", PHOTO_REJECTED, 422, "live_photo_needed"),
    ("Your live image was rejected", PHOTO_REJECTED, 422, "live_photo_needed"), ("Your live image was rejected", EMPTY, 422, "live_photo_needed"), ("Your photo is under review", PHOTO_PENDING, 422, "photo_already_sent"),
    (ALL_STEPS, {}, 503, "unavailable"), ("x", {"SECRETKEY": 1}, 503, "unavailable"), ("Your live image was rejected", {}, 503, "unavailable"),
    (ALL_STEPS, {**PHOTO_REJECTED, "pan_match_status": "2"}, 422, "pan_mismatch"), (ALL_STEPS, {**PHOTO_PENDING, "pan_match_status": 3}, 422, "pan_still_checking"), (ALL_STEPS, {**EMPTY, "pan_match_status": 3}, 422, "pan_still_checking"),
    ("x", EMPTY, 409, "stuck"), (ALL_STEPS, PHOTO_PENDING, 409, "stuck"),
])
def test_what_a_refused_submit_becomes(message: str, live: dict[str, Any], code: int, word: str, caplog: pytest.LogCaptureFixture) -> None:
    client, repo, vl = answering("/final-submit", 422, {"status": False, "message": message, "data": {}})
    vl.status_doc = live
    before = len([c for c in vl.calls if c[1] == "/reseller/kyc/status"])
    r = client.post(f"{T}/submit", headers=OWNER)
    assert (r.status_code, r.json()["error"]["reason"]) == (code, word) and "SECRET" not in r.text + caplog.text
    assert repo.row is not None and (repo.row["state"] == "stuck") is (word == "stuck")
    assert len([c for c in vl.calls if c[1] == "/reseller/kyc/status"]) == before + 1


def test_a_status_that_voicelink_refuses_is_never_stuck() -> None:
    client, repo, vl = answering("/final-submit", 422, {"status": False, "message": ALL_STEPS, "data": {}})
    vl.fail["/reseller/kyc/status"] = (422, {})
    assert client.post(f"{T}/submit", headers=OWNER).status_code == 503 and repo.row is not None and repo.row["state"] != "stuck"


@pytest.mark.parametrize(("live", "state"), [({**EMPTY, "pan_match_status": 2}, "in_progress"), ({"documents": {}, "kyc_status": 1, "is_complete": True}, "verified")])
@pytest.mark.parametrize("error", [ApiError(403, "forbidden", "SECRETWORDS"), RuntimeError("SECRETWORDS")])
def test_an_admins_look_answers_although_only_the_owner_may_write(live: dict[str, Any], state: str, error: Exception, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture) -> None:
    client, repo, vl, _ = world()
    client.post(f"{T}/start", headers=OWNER)
    client.post(f"{T}/submit", headers=OWNER)

    def refuse(*_: Any) -> dict[str, Any]:
        raise error

    monkeypatch.setattr(repo, "put", refuse)
    vl.status_doc = live
    with caplog.at_level(logging.WARNING):
        r = client.get(T, headers=auth("a_admin"))
    assert r.status_code == 200 and r.json()["state"] == state and repo.row is not None and repo.row["state"] == "submitted"
    assert "status_not_recorded" in caplog.text and "SECRETWORDS" not in caplog.text
