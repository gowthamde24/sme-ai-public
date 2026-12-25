"""VoiceLink's PAN step since Dec 2026: the date of birth (or incorporation) is mandatory, a date that does not match is 4, and 3 (their source does not answer now) is no failure. A refusal is logged in words of a fixed list."""

# ruff: noqa: E501

from __future__ import annotations

import base64
import logging
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import pytest

from app.business_kyc.service import BusinessKycService, log_words
from app.telephony.voicelink_api import VoicelinkApi
from tests.fakes import auth, make_client
from tests.test_business_kyc import DOB, PAN, FakeVoiceLink, Repo, T, world

OWNER = auth("a_owner")
STEP = "/reseller/kyc/step-2-pan-verify"
GOOD = {"pan_number": PAN, "holder_name": "Test Person", "pan_dob": DOB}


def answering(path: str, status: int, answer: dict[str, Any]) -> tuple[Any, Repo, FakeVoiceLink]:
    """The fake, with VoiceLink's whole answer of one path given by the test."""
    repo, vl = Repo(), FakeVoiceLink()

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(status, json=answer) if request.url.path.endswith(path) else vl.handler(request)

    api = VoicelinkApi("u", "p", base_url="https://vl.test/api/v1", client=httpx.Client(base_url="https://vl.test/api/v1", transport=httpx.MockTransport(handler)))
    client = make_client(business_kyc=BusinessKycService(repo, api, return_url="https://stack19.test/kyc/done"))[0]
    client.post(f"{T}/start", headers=OWNER)
    return client, repo, vl


@pytest.mark.parametrize(("dob", "word"), [
    (None, "dob_required"), ("", "dob_required"), ("05-06-1987", "dob_invalid"), ("1987-02-30", "dob_invalid"), ("19870605", "dob_invalid"), ("1899-12-31", "dob_invalid"), ("1987-W10-1", "dob_invalid"),
    ((datetime.now(UTC) + timedelta(days=2)).date().isoformat(), "dob_invalid"),
])
def test_a_missing_or_impossible_date_is_said_and_voicelink_is_not_asked(dob: str | None, word: str) -> None:
    client, _, vl, _ = world()
    client.post(f"{T}/start", headers=OWNER)
    r = client.post(f"{T}/pan", json={**GOOD, "pan_dob": dob}, headers=OWNER)
    assert r.status_code == 422 and r.json()["error"]["code"] == "kyc_fields_invalid" and r.json()["error"]["reasons"] == {"pan_dob": word}
    assert not [c for c in vl.calls if c[1] == STEP] and (not dob or dob not in r.text)


def test_the_date_is_sent_on() -> None:
    client, _, vl, _ = world()
    client.post(f"{T}/start", headers=OWNER)
    assert client.post(f"{T}/pan", json=GOOD, headers=OWNER).status_code == 200
    assert next(c[2] for c in vl.calls if c[1] == STEP) == {"client_id": 101, "pan_number": PAN, "pan_holder_name": "Test Person", "pan_dob": DOB}


@pytest.mark.parametrize(("match", "word"), [(2, "pan_mismatch"), (4, "pan_dob_mismatch")])
def test_a_name_and_a_date_that_do_not_match_each_have_their_reason(match: int, word: str) -> None:
    client, repo, _ = answering(STEP, 422, {"status": False, "message": "Verification failed: name or date already differs.", "data": {"pan_match_status": match}})
    r = client.post(f"{T}/pan", json=GOOD, headers=OWNER)
    assert r.status_code == 422 and r.json()["error"]["reason"] == word and "exactly as on the card" in r.json()["error"]["message"]
    assert repo.row is not None and repo.row["state"] != "stuck"


def test_a_pan_still_being_checked_is_saved_and_the_shop_goes_on_but_is_not_verified() -> None:
    client, repo, vl = answering(STEP, 200, {"status": True, "data": {"pan_match_status": 3, "pan_verification_in_progress": True, "pan_verified": False}})
    vl.status_doc = {"documents": {}, "kyc_status": 0, "is_complete": False, "pan_verified": False, "pan_verification_in_progress": True, "current_step": "pan"}
    r = client.post(f"{T}/pan", json=GOOD, headers=OWNER)
    assert r.status_code == 200 and r.json()["state"] == "in_progress" and r.json()["reason"] is None
    pdf = {"document_type": "pan", "content_type": "application/pdf", "content_base64": base64.b64encode(b"%PDF-1.4 x").decode()}
    assert client.post(f"{T}/documents", json=pdf, headers=OWNER).status_code == 200
    assert client.post(f"{T}/aadhaar", headers=OWNER).status_code == 200
    assert repo.row is not None and repo.row["state"] == "in_progress"
    vl.status_doc = {**vl.status_doc, "is_complete": True}
    assert client.get(T, headers=OWNER).json()["state"] == "in_progress", "only kyc_status 1 and is_complete is verified"


def test_checking_again_while_their_source_is_down_is_a_plain_503() -> None:
    client, _, _ = answering(STEP, 503, {"status": False, "message": "x"})
    assert client.post(f"{T}/pan", json=GOOD, headers=OWNER).status_code == 503


@pytest.mark.parametrize(("message", "word"), [("PAN verification failed.", "pan_not_accepted"), ("", "pan_not_accepted"), ("PAN not found in the record.", "pan_not_accepted"), ("Invalid PAN format", "pan_invalid")])
def test_pan_invalid_is_said_only_when_voicelink_says_so_and_the_shop_may_try_again(message: str, word: str) -> None:
    client, repo, _ = answering(STEP, 422, {"status": False, "message": message, "data": {}})
    r = client.post(f"{T}/pan", json=GOOD, headers=OWNER)
    assert r.status_code == 422 and r.json()["error"]["reason"] == word and repo.row is not None and repo.row["state"] != "stuck"


def test_the_log_has_words_of_the_list_only(caplog: pytest.LogCaptureFixture) -> None:
    message = f"PAN verification failed for {PAN} (Ravi Company, First Choice Support Services, 9848012345) born {DOB}. Please try again later."
    client, _, _ = answering(STEP, 422, {"status": False, "message": message, "errors": {"pan_dob": [DOB], "Ravi": ["x"], "pan_number": [PAN]}, "data": {}})
    with caplog.at_level(logging.DEBUG):
        client.post(f"{T}/pan", json=GOOD, headers=OWNER)
    line = next(r.getMessage() for r in caplog.records if "pan_refused" in r.getMessage())
    assert line == "business_kyc pan_refused=other status=422 words=verification failed try again later fields=pan_number,pan_dob"
    for secret in (PAN, "Ravi", "Choice", "9848012345", DOB):
        assert secret not in caplog.text


def test_a_name_that_is_made_of_listed_words_does_not_pass() -> None:
    assert log_words("Verification failed: first company support is not a match", {"pan_holder_name": "First Company Support"}) == "verification failed not match"
    assert log_words("FIRST COMPANY does not match Government Service", {}) == "not match"
    assert log_words("Firsthand matching supporter", {}) == "none" and log_words("", {}) == "none"


@pytest.mark.parametrize("answer", [{"message": "x", "data": {"missing_documents": ["Live Photo"]}}, {"message": "Please upload your user_photo first.", "data": {}}])
def test_a_submit_that_lacks_only_the_live_photo_is_no_dead_end(answer: dict[str, Any], caplog: pytest.LogCaptureFixture) -> None:
    client, repo, _ = answering("/final-submit", 422, {"status": False, **answer})
    r = client.post(f"{T}/submit", headers=OWNER)
    assert r.status_code == 422 and r.json()["error"]["reason"] == "live_photo_needed" and repo.row is not None and repo.row["state"] != "stuck"
    assert "submit_missing=photo" in caplog.text


def test_other_missing_documents_come_first_and_only_known_labels_are_logged(caplog: pytest.LogCaptureFixture) -> None:
    client, _, _ = answering("/final-submit", 422, {"status": False, "message": "x", "data": {"missing_documents": ["PAN Card", "Live Photo", "SECRET"]}})
    r = client.post(f"{T}/submit", headers=OWNER)
    assert r.json()["error"]["reason"] == "missing_documents" and r.json()["error"]["missing"] == ["PAN Card", "Live Photo", "SECRET"]
    assert "submit_missing=other,pan,photo" in caplog.text and "SECRET" not in caplog.text


@pytest.mark.parametrize("live", [{"pan_match_status": 3}, {"pan_verification_in_progress": True, "pan_match_status": 0}])
def test_a_submit_while_the_pan_is_being_checked_is_never_stuck(live: dict[str, Any]) -> None:
    client, repo, vl = answering("/final-submit", 422, {"status": False, "message": "x", "data": {}})
    client.post(f"{T}/pan", json=GOOD, headers=OWNER)
    vl.status_doc = {"documents": {}, "kyc_status": 0, **live}
    r = client.post(f"{T}/submit", headers=OWNER)
    assert r.status_code == 422 and r.json()["error"]["reason"] == "pan_still_checking" and "try again later" in r.json()["error"]["message"]
    assert repo.row is not None and repo.row["state"] == "in_progress" and client.get(T, headers=OWNER).json()["pan_check"] == "checking"


def test_a_submit_refused_while_the_status_does_not_answer_is_a_503_and_not_stuck() -> None:
    client, repo, vl = answering("/final-submit", 422, {"status": False, "message": "x", "data": {}})
    vl.fail["/reseller/kyc/status"] = (500, {})
    assert client.post(f"{T}/submit", headers=OWNER).status_code == 503 and repo.row is not None and repo.row["state"] != "stuck"


@pytest.mark.parametrize(("match", "check", "word"), [(2, "name_mismatch", "pan_mismatch"), (4, "date_mismatch", "pan_dob_mismatch")])
@pytest.mark.parametrize("submitted", [False, True])
def test_a_check_that_ends_badly_opens_the_pan_step_again(match: int, check: str, word: str, submitted: bool) -> None:
    client, repo, vl, _ = world()
    client.post(f"{T}/start", headers=OWNER)
    vl.status_doc = {"documents": {}, "kyc_status": 0, "pan_match_status": 3}
    first = client.post(f"{T}/pan", json=GOOD, headers=OWNER).json()
    assert (first["state"], first["pan_check"], first["reason"]) == ("in_progress", "checking", None)
    if submitted:
        assert client.post(f"{T}/submit", headers=OWNER).json()["state"] == "submitted"
    vl.status_doc = {"documents": {}, "kyc_status": 0, "pan_match_status": match}
    got = client.get(T, headers=OWNER).json()
    assert (got["state"], got["pan_check"], got["reason"]) == ("in_progress", check, word) and "exactly as on the card" in got["words"]
    assert repo.row is not None and repo.row["state"] == "in_progress"
    vl.status_doc = {"documents": {}, "kyc_status": 0, "pan_match_status": 1}
    again = client.post(f"{T}/pan", json=GOOD, headers=OWNER).json()
    assert (again["state"], again["pan_check"], again["reason"]) == ("in_progress", "matched", None)


@pytest.mark.parametrize("live", [{"pan_verified": True}, {"pan_match_status": 3}])
@pytest.mark.parametrize("message", ["PAN is already verified.", "PAN verification is already in progress.", "This PAN is already registered."])
def test_a_pan_that_was_taken_before_is_done_and_never_stuck(message: str, live: dict[str, Any]) -> None:
    client, repo, vl = answering(STEP, 422, {"status": False, "message": message, "data": {}})
    vl.status_doc = {"documents": {}, "kyc_status": 0, **live}
    assert client.post(f"{T}/pan", json=GOOD, headers=OWNER).status_code == 200
    assert repo.row is not None and repo.row["state"] == "in_progress"


@pytest.mark.parametrize("message", ["PAN is already verified.", "PAN verification is already in progress.", "The date of birth is already registered."])
def test_these_words_never_make_a_shop_stuck(message: str) -> None:
    client, repo, _ = answering(STEP, 422, {"status": False, "message": message, "data": {}})
    r = client.post(f"{T}/pan", json=GOOD, headers=OWNER)
    assert r.json()["error"]["reason"] == "pan_not_accepted" and repo.row is not None and repo.row["state"] != "stuck"
