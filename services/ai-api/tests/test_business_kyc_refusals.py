"""What a refusal of VoiceLink becomes: its status is asked before its words, and `stuck` is the last answer (review of 25 Dec 2026)."""

# ruff: noqa: E501

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from app.business_kyc.service import names_another_account, says_submitted
from app.errors import ApiError
from tests.fakes import auth
from tests.test_business_kyc import FakeVoiceLink, Repo, T, world
from tests.test_business_kyc_live_photo import JPG, UPLOAD, body
from tests.test_business_kyc_pan_dob import GOOD, OWNER, STEP, answering

EMPTY: dict[str, Any] = {"documents": {}, "kyc_status": 0}
PHOTO_REJECTED = {"documents": {"user_photo": {"status": 3, "rejection_reason": "SECRETWORDS"}}, "kyc_status": 0}
PHOTO_NONE = {"documents": {"user_photo": {"status": None, "uploaded": False}}, "kyc_status": 0}
PHOTO_PENDING = {"documents": {"user_photo": {"status": 1, "uploaded": True}}, "kyc_status": 0}
PHOTO_APPROVED = {"documents": {"user_photo": {"status": 2, "uploaded": True}}, "kyc_status": 0}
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
    ("PAN already registered with another person", {}, "pan_not_accepted"), ("PAN already registered with another company", {}, "pan_not_accepted"), ("PAN already registered with a different business", {}, "pan_not_accepted"), ("PAN already registered on account 77", {}, "pan_not_accepted"), ("PAN already registered with client id: 77", {}, "stuck"),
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
    ("x", EMPTY, 409, "stuck"), (ALL_STEPS, PHOTO_PENDING, 422, "photo_already_sent"), ("x", PHOTO_PENDING, 422, "photo_already_sent"), (ALL_STEPS, PHOTO_APPROVED, 409, "stuck"),
    (ALL_STEPS, {**EMPTY, "pan_verified": False}, 422, "step_order"), ("x", {**PHOTO_APPROVED, "pan_verified": True, "aadhaar_verified": False}, 422, "step_order"),
    ("KYC already submitted", {**PHOTO_PENDING, "is_complete": True}, 422, "photo_already_sent"), ("x", {**EMPTY, "is_complete": True}, 409, "stuck"), ("KYC already submitted", {**EMPTY, "is_complete": False}, 409, "stuck"),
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


@pytest.mark.parametrize(("message", "live", "state"), [
    ("x", {"documents": {}, "kyc_status": 1, "is_complete": True}, "verified"), (ALL_STEPS, {**PHOTO_REJECTED, "kyc_status": 1, "is_complete": True}, "verified"),
    ("KYC already submitted", {**EMPTY, "is_complete": True}, "submitted"), ("Your KYC has already been submitted.", {**PHOTO_APPROVED, "is_complete": True}, "submitted"), ("The KYC is under review", {**EMPTY, "is_complete": True}, "submitted"),
])
@pytest.mark.parametrize("http", [200, 422])
def test_a_submit_refused_because_it_is_done_already_is_no_failure(message: str, live: dict[str, Any], state: str, http: int) -> None:
    client, repo, vl = answering("/final-submit", http, {"status": False, "message": message, "data": {}})
    vl.status_doc = live
    r = client.post(f"{T}/submit", headers=OWNER)
    assert r.status_code == 200 and r.json()["state"] == state and repo.row is not None and repo.row["state"] == state


@pytest.mark.parametrize(("message", "said"), [
    ("KYC has already been submitted.", True), ("KYC already submitted", True), ("Your verification is under review", True), ("The application is currently under review. We will write to you when it is done, if needed.", True),
    ("Cannot submit. KYC is already under review.", True), ("Final submit not allowed: KYC already submitted", True), ("You cannot submit again. Your application is under review.", True), ("No action needed. Your KYC is under review.", True),
    ("You have already submitted your KYC", True), ("Submit failed; KYC already submitted!", True),
    ("Address verification is under review", False), ("Bank verification is under review", False), ("KYC incomplete, step 3 is under review", False), ("KYC rejected. Previously under review", False), ("KYC was previously under review", False), ("You have not already submitted your KYC", False),
    ("KYC is not open. Not under review", False),
    ("Your live photo is under review", False), ("Aadhaar document is under review", False), ("Details not already submitted", False), ("KYC is not under review", False), ("KYC isn't under review yet", False), ("KYC not already submitted", False),
    ("KYC will be under review after the last step", False), ("KYC photo already submitted", False), ("The PAN verification is under review", False), ("GST verification is under review", False), ("KYC documents are under review", False), ("Already submitted", False), ("", False),
])
def test_only_a_sentence_about_the_whole_kyc_is_a_submitted_one(message: str, said: bool) -> None:
    assert says_submitted(message) is said
    client, repo, vl = answering("/final-submit", 422, {"status": False, "message": message, "data": {}})
    vl.status_doc = {**PHOTO_APPROVED, "is_complete": True}
    r = client.post(f"{T}/submit", headers=OWNER)
    assert repo.row is not None and (r.status_code, repo.row["state"]) == ((200, "submitted") if said else (409, "stuck"))


def test_a_photo_under_review_that_the_status_does_not_name_was_sent() -> None:
    client, repo, vl = answering("/final-submit", 422, {"status": False, "message": "Your live photo is under review", "data": {}})
    vl.status_doc = {**EMPTY, "is_complete": True}
    r = client.post(f"{T}/submit", headers=OWNER)
    assert r.status_code == 422 and r.json()["error"]["reason"] == "photo_already_sent" and repo.row is not None and repo.row["state"] == "created"


@pytest.mark.parametrize(("live", "code", "word"), [({"documents": {}, "kyc_status": 1, "is_complete": True}, 200, None), (PHOTO_NONE, 422, "live_photo_needed"), (EMPTY, 409, "stuck")])
def test_an_empty_missing_list_is_no_list(live: dict[str, Any], code: int, word: str | None) -> None:
    client, _, vl = answering("/final-submit", 422, {"status": False, "message": "x", "data": {"missing_documents": []}})
    vl.status_doc = live
    r = client.post(f"{T}/submit", headers=OWNER)
    assert (r.status_code, r.json().get("error", {}).get("reason")) == (code, word)


@pytest.mark.parametrize(("account_type", "docs", "missing"), [
    (None, {"aadhaar": {"uploaded": False}, "pan": {"uploaded": True}}, ["Aadhaar"]), ("individual", {"aadhaar": {"uploaded": False}, "gst": {"uploaded": False}}, ["Aadhaar"]), ("business", {"aadhaar": {"uploaded": True}, "gst": {"uploaded": False}}, ["GST Certificate"]),
])
def test_a_document_the_status_names_as_not_uploaded_is_said(account_type: str | None, docs: dict[str, Any], missing: list[str]) -> None:
    client, repo, vl = answering("/final-submit", 422, {"status": False, "message": ALL_STEPS, "data": {}})
    assert repo.row is not None
    repo.row["account_type"] = account_type
    vl.status_doc = {"documents": {**PHOTO_APPROVED["documents"], **docs}, "kyc_status": 0}   # type: ignore[dict-item]
    r = client.post(f"{T}/submit", headers=OWNER)
    assert r.status_code == 422 and (r.json()["error"]["reason"], r.json()["error"]["missing"]) == ("missing_documents", missing) and repo.row["state"] != "stuck"


@pytest.mark.parametrize("data", [{}, {"missing_documents": ["Live Photo"]}])
def test_a_stuck_shop_that_sends_its_photo_is_not_asked_again(data: dict[str, Any]) -> None:
    client, repo, vl = answering("/final-submit", 422, {"status": False, "message": ALL_STEPS, "data": data})
    assert repo.row is not None
    repo.row.update(state="stuck", reason="submit_refused")
    r = photo(client)
    assert r.status_code == 200 and (r.json()["state"], r.json()["reason"]) == ("stuck", "submit_refused") and repo.row["reason"] == "photo_sent"
    for _ in range(2):
        assert client.post(f"{T}/submit", headers=OWNER).status_code == 409 and (repo.row["state"], repo.row["reason"]) == ("stuck", "photo_sent")
    vl.fail[UPLOAD] = (422, {})
    assert photo(client).json()["error"]["reason"] == "photo_already_sent"


@pytest.mark.parametrize(("path", "message", "data", "reason"), [
    ("/final-submit", "x", {"missing_documents": ["PAN Card"]}, "missing_documents"), ("/final-submit", "Your live image was rejected", {}, "live_photo_needed"), (STEP, "Invalid PAN format", {}, "pan_invalid"), (STEP, "SECRETWORDS", {"pan_match_status": 4}, "pan_dob_mismatch"),
])
def test_a_refusal_in_a_200_says_as_much_as_a_422(path: str, message: str, data: dict[str, Any], reason: str, caplog: pytest.LogCaptureFixture) -> None:
    client, _, _ = answering(path, 200, {"status": False, "message": message, "data": data})
    with caplog.at_level(logging.DEBUG):
        r = client.post(f"{T}/submit", headers=OWNER) if path == "/final-submit" else client.post(f"{T}/pan", json=GOOD, headers=OWNER)
    assert r.status_code == 422 and r.json()["error"]["reason"] == reason
    assert message == "x" or message not in caplog.text


@pytest.mark.parametrize("message", ["PAN already registered with another client", "PAN is already verified."])
@pytest.mark.parametrize("answer", [(200, {}), (200, {"SECRETKEY": 1}), (422, {}), (500, {})])
def test_a_refused_pan_without_a_readable_status_is_try_again_and_never_stuck(message: str, answer: tuple[int, dict[str, Any]], caplog: pytest.LogCaptureFixture) -> None:
    client, repo, vl = answering(STEP, 422, {"status": False, "message": message, "data": {}})
    vl.status_doc = answer[1]
    if answer[0] != 200:
        vl.fail["/reseller/kyc/status"] = answer
    r = client.post(f"{T}/pan", json=GOOD, headers=OWNER)
    assert r.status_code == 503 and r.json()["error"]["reason"] == "unavailable" and "SECRET" not in caplog.text
    assert repo.row is not None and repo.row["state"] != "stuck"


def photo(client: Any) -> Any:
    return client.post(f"{T}/live-photo", json=body(JPG, "image/jpeg"), headers=OWNER)


def sent(message: str) -> tuple[Any, Repo, FakeVoiceLink]:
    client, repo, vl = answering("/final-submit", 422, {"status": False, "message": message, "data": {}})
    r = photo(client)
    assert r.status_code == 200 and (r.json()["state"], r.json()["reason"], r.json()["words"]) == ("in_progress", None, None)
    assert repo.row is not None and (repo.row["state"], repo.row["reason"]) == ("in_progress", "photo_sent")
    return client, repo, vl


@pytest.mark.parametrize(("message", "hours", "live", "code", "word"), [
    (ALL_STEPS, 1, EMPTY, 422, "photo_already_sent"), ("Please upload your photo", 23, EMPTY, 422, "photo_already_sent"), ("x", 1, EMPTY, 422, "photo_already_sent"),
    (ALL_STEPS, 25, EMPTY, 409, "stuck"), ("Please upload your photo", 25, EMPTY, 409, "stuck"),
    (ALL_STEPS, 25, PHOTO_REJECTED, 422, "live_photo_needed"), (ALL_STEPS, 25, PHOTO_PENDING, 422, "photo_already_sent"), (ALL_STEPS, 25, {**EMPTY, "aadhaar_verified": False}, 422, "step_order"), (ALL_STEPS, 25, {}, 503, "unavailable"),
])
def test_a_photo_that_was_sent_is_not_asked_for_again(message: str, hours: int, live: dict[str, Any], code: int, word: str) -> None:
    client, repo, vl = sent(message)
    assert repo.row is not None
    repo.row["updated_at"] = (datetime.now(UTC) - timedelta(hours=hours)).isoformat()
    vl.status_doc = live
    r = client.post(f"{T}/submit", headers=OWNER)
    assert (r.status_code, r.json()["error"]["reason"]) == (code, word) and (repo.row["state"] == "stuck") is (word == "stuck")


@pytest.mark.parametrize(("hours", "live", "code", "word"), [
    (1, EMPTY, 422, "photo_already_sent"), (25, EMPTY, 409, "stuck"), (1, PHOTO_REJECTED, 422, "live_photo_needed"), (25, PHOTO_PENDING, 422, "photo_already_sent"), (25, {**EMPTY, "aadhaar_verified": False}, 422, "step_order"), (1, {}, 503, "unavailable"),
])
def test_a_missing_list_with_only_the_photo_does_not_ask_twice(hours: int, live: dict[str, Any], code: int, word: str) -> None:
    client, repo, vl = answering("/final-submit", 422, {"status": False, "message": "x", "data": {"missing_documents": ["Live Photo"]}})
    vl.status_doc = live
    assert client.post(f"{T}/submit", headers=OWNER).json()["error"]["reason"] == "live_photo_needed", "none was sent yet"
    vl.status_doc = EMPTY
    assert photo(client).status_code == 200 and repo.row is not None
    repo.row["updated_at"] = (datetime.now(UTC) - timedelta(hours=hours)).isoformat()
    vl.status_doc = live
    r = client.post(f"{T}/submit", headers=OWNER)
    assert (r.status_code, r.json()["error"]["reason"]) == (code, word) and (repo.row["state"] == "stuck") is (word == "stuck")


@pytest.mark.parametrize(("account_type", "gst", "word"), [("business", False, "step_order"), ("business", "0", "step_order"), ("business", True, "live_photo_needed"), ("business", None, "live_photo_needed"), ("individual", False, "live_photo_needed")])
def test_only_a_business_must_have_its_gst_verified(account_type: str, gst: Any, word: str) -> None:
    client, repo, vl = answering("/final-submit", 422, {"status": False, "message": ALL_STEPS, "data": {}})
    assert repo.row is not None
    repo.row["account_type"] = account_type
    vl.status_doc = {**EMPTY, "pan_verified": True, "aadhaar_verified": True, "gst_verified": gst}
    r = client.post(f"{T}/submit", headers=OWNER)
    assert (r.status_code, r.json()["error"]["reason"]) == (422, word) and repo.row["state"] != "stuck"


@pytest.mark.parametrize("when", [None, "x", "2026-12-25T10:00:00"])
def test_an_unreadable_time_never_makes_it_stuck(when: str | None) -> None:
    client, repo, _ = sent(ALL_STEPS)
    assert repo.row is not None
    repo.row["updated_at"] = when
    assert client.post(f"{T}/submit", headers=OWNER).json()["error"]["reason"] == "photo_already_sent"


@pytest.mark.parametrize(("live", "word"), [(EMPTY, "photo_already_sent"), (PHOTO_PENDING, "photo_already_sent"), (PHOTO_REJECTED, "file_unreadable")])
def test_a_second_photo_refused_says_that_the_first_was_sent(live: dict[str, Any], word: str) -> None:
    client, _, vl = sent("x")
    vl.fail[UPLOAD] = (422, {})
    vl.status_doc = live
    r = photo(client)
    assert r.status_code == 422 and r.json()["error"]["reason"] == word


def test_later_steps_keep_the_note_and_nobody_sees_it() -> None:
    client, repo, vl, _ = world()
    client.post(f"{T}/start", headers=OWNER)
    photo(client)
    for path, sent_body in (("pan", GOOD), ("aadhaar", None), ("submit", None)):
        r = client.post(f"{T}/{path}", json=sent_body, headers=OWNER)
        assert r.status_code == 200 and "photo_sent" not in r.text and repo.row is not None and repo.row["reason"] == "photo_sent", path
    vl.status_doc = {**EMPTY, "pan_match_status": 2}   # opened again by a bad PAN check: the reason shown is the PAN's, the note stays
    got = client.get(T, headers=OWNER).json()
    assert (got["state"], got["reason"]) == ("in_progress", "pan_mismatch") and repo.row is not None and (repo.row["state"], repo.row["reason"]) == ("in_progress", "photo_sent")


@pytest.mark.parametrize(("state", "reason"), [("stuck", "pan_already_used"), ("verified", None)])
def test_the_note_never_replaces_a_stuck_or_verified_state(state: str, reason: str | None) -> None:
    client, repo, _, _ = world()
    client.post(f"{T}/start", headers=OWNER)
    assert repo.row is not None
    repo.row.update(state=state, reason=reason)
    assert photo(client).status_code == 200 and (repo.row["state"], repo.row["reason"]) == (state, reason)


def test_a_note_that_cannot_be_saved_does_not_fail_the_photo(monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture) -> None:
    client, repo, _, _ = world()
    client.post(f"{T}/start", headers=OWNER)

    def refuse(*_: Any) -> dict[str, Any]:
        raise RuntimeError("SECRETWORDS")

    monkeypatch.setattr(repo, "put", refuse)
    assert photo(client).status_code == 200 and "photo_not_recorded RuntimeError" in caplog.text and "SECRETWORDS" not in caplog.text
