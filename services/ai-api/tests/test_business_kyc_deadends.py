"""Number verification without dead ends (25 Dec 2026, migration 998817): the read never fails because of its retry, a stuck shop is kept for the team, a refusal names the right thing, and Stop then Start always works. VoiceLink is a fake whose
clients keep their login name and e-mail even after a delete (its documentation: a soft delete, both unique)."""

# ruff: noqa: E501

from __future__ import annotations

import base64
import json
import logging
from typing import Any

import httpx
import pytest

from app.billing.mail import FakeEmailSender
from app.business_kyc.service import BusinessKycService
from app.numbers.service import NumberService, PickerBlocked
from app.ops.staff_notices import StaffNotices
from app.telephony.voicelink_api import VoicelinkApi
from tests.fakes import TENANT_A, auth, make_client
from tests.test_business_kyc import PAN, FakeVoiceLink, Repo, T, _numbers_world

OWNER = auth("a_owner", email="owner@example.test")
PERSON = "ABCPE1234F"   # made up: the 4th letter P is a person's PAN
FIRM = "ABCFE1234F"     # made up: F is a firm's
PDF = base64.b64encode(b"%PDF-1.4 hello").decode()
DETAILS = {"account_type": "individual", "full_name": "Test Person", "phone": "9999900000", "billing_address": "12 Test Road, Test Town", "city": "Guntur", "state": "Andhra Pradesh", "pincode": "522001", "accept_terms": True}
BUSINESS = {**DETAILS, "account_type": "business", "business_name": "Test Silks"}


class SoftVoiceLink(FakeVoiceLink):
    """Clients with a unique login name and e-mail; a deleted one leaves the list and keeps both. `say`: a refusal of a path in VoiceLink's own words."""

    def __init__(self) -> None:
        super().__init__()
        self.clients: list[dict[str, Any]] = []
        self.say: dict[str, tuple[int, dict[str, Any]]] = {}

    def handler(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path.replace("/api/v1", "")
        for end, (status, body) in self.say.items():
            if path.endswith(end):
                self.calls.append((request.method, path, None))
                return httpx.Response(status, json={"status": False, "data": {}, **body})
        if path == "/reseller/clients":
            return httpx.Response(200, json={"status": True, "data": [c for c in self.clients if not c["deleted"]]})
        if path.startswith("/reseller/client/delete/"):
            self.calls.append((request.method, path, None))
            for c in self.clients:
                c["deleted"] = c["deleted"] or c["id"] == int(path.rsplit("/", 1)[1])
            return httpx.Response(200, json={"status": True, "data": []})
        if path == "/reseller/client/create" and path not in self.fail and self.free_channels != 0:
            body = json.loads(request.content)
            self.calls.append((request.method, path, body))
            if any(c["username"] == body["username"] or c["email"] == body["email"] for c in self.clients):
                return httpx.Response(422, json={"status": False, "message": "The email has already been taken.", "data": {}})
            self.clients.append({"id": 101 + len(self.clients), "username": body["username"], "email": body["email"], "is_active": 1, "deleted": False})
            return httpx.Response(200, json={"status": True, "data": {"client_id": self.clients[-1]["id"]}})
        return super().handler(request)

    def made(self) -> int:
        return len([c for c in self.calls if c[1] == "/reseller/client/create"])


def world() -> tuple[Any, Repo, SoftVoiceLink, BusinessKycService]:
    repo, vl = Repo(), SoftVoiceLink()
    api = VoicelinkApi("u", "p", base_url="https://vl.test/api/v1", client=httpx.Client(base_url="https://vl.test/api/v1", transport=httpx.MockTransport(vl.handler)))
    service = BusinessKycService(repo, api, return_url="https://stack19.test/kyc/done")
    return make_client(business_kyc=service)[0], repo, vl, service


def reason(r: Any) -> Any:
    return r.status_code, r.json()["error"].get("reason")


# ------------------------------------------------------------------------------------------------ 1. the read never fails because of its retry
def waiting() -> tuple[Any, Repo, SoftVoiceLink, BusinessKycService]:
    w = world()
    w[2].free_channels = 0
    assert w[0].post(f"{T}/start", headers=OWNER).json()["state"] == "waiting_for_line"
    w[2].free_channels = 1
    return w


def test_a_waiting_shop_without_the_credits_reads_not_started_and_continues_by_itself_after_a_top_up() -> None:
    client, repo, _, _ = waiting()
    repo.balance = 1000
    got = client.get(T, headers=OWNER)
    assert got.status_code == 200, got.text
    assert got.json()["state"] == "not_started" and got.json()["can_afford"] is False and got.json()["hold_paise"] == 49900 and got.json()["words"] is None
    repo.balance = 100000
    assert client.get(T, headers=OWNER).json()["state"] == "created" and repo.waiting is False


def test_a_waiting_shop_keeps_waiting_while_voicelink_is_down() -> None:
    client, repo, vl, _ = waiting()
    vl.fail["/reseller/client/create"] = (500, {})
    got = client.get(T, headers=OWNER)
    assert got.status_code == 200 and got.json()["state"] == "waiting_for_line" and repo.balance == 100000, "nothing stays held"


def test_a_waiting_shop_whose_email_is_used_reads_not_started_and_start_says_why() -> None:
    client, _, vl, _ = waiting()
    vl.clients.append({"id": 9, "username": "somebody", "email": "owner@example.test", "is_active": 1, "deleted": False})
    got = client.get(T, headers=OWNER)
    assert got.status_code == 200 and got.json()["state"] == "not_started"
    assert reason(client.post(f"{T}/start", headers=OWNER)) == (422, "email_in_use")


def test_a_retry_that_breaks_never_breaks_the_read(monkeypatch: pytest.MonkeyPatch) -> None:
    client, repo, _, _ = waiting()

    def broken(*a: Any) -> Any:
        raise RuntimeError("no")

    monkeypatch.setattr(repo, "reserve_place", broken)
    got = client.get(T, headers=OWNER)
    assert got.status_code == 200 and got.json()["state"] == "waiting_for_line"


# ------------------------------------------------------------------------------------------------ 2. the team is told, the shop is kept, the money goes back
def test_the_staff_get_one_mail_a_day_about_shops_that_are_stuck_and_never_a_name_or_id() -> None:
    a, b = str(TENANT_A.id), "00000000-0000-4000-8000-00000000000b"
    due: dict[str, Any] = {"kyc_stuck_ids": [a]}

    class Rpc:
        def object(self, token: str, function: str, args: dict[str, Any]) -> dict[str, Any]:
            return due if function == "scheduler_staff_notice_due" else {"emails": ["owner@example.test"]}

        def call(self, *x: Any) -> Any:
            raise AssertionError("nothing to mark")

    mail = FakeEmailSender()
    notices = StaffNotices(Rpc(), mail)
    assert [notices.run("t"), notices.run("t")] == [1, 0]
    assert "1 business" in mail.sent[0].subject and a not in mail.sent[0].body + mail.sent[0].subject + str(mail.sent[0].idempotency_key)
    due["kyc_stuck_ids"] = [a, b]
    assert notices.run("t") == 1 and "2 businesses" in mail.sent[1].subject, "another shop: told again"

    class Down:
        name = "down"

        def send(self, message: Any) -> bool:
            return False

    failed = StaffNotices(Rpc(), Down())
    assert failed.run("t") == 0
    failed._sender = mail
    assert failed.run("t") == 1, "a mail that failed is tried again"


def test_the_worker_gives_the_money_back_and_deletes_nothing_at_voicelink() -> None:
    client, _, vl, kyc = world()
    client.post(f"{T}/start", headers=OWNER)
    done: list[str] = []

    class Rpc:
        def call(self, token: str, fn: str, args: dict[str, Any]) -> Any:
            done.append(fn)
            return [{"tenant_id": str(TENANT_A.id), "client_id": 101}] if fn == "scheduler_line_reserves_due" else {"refunded": True}

    assert kyc.release_due("sys", Rpc()) == 1 and "scheduler_line_reserve_refund" in done
    assert not [c for c in vl.calls if c[0] == "DELETE"]


def test_a_stuck_shop_always_has_words() -> None:
    client, repo, vl, _ = world()
    client.post(f"{T}/start", headers=OWNER)
    vl.fail["/reseller/kyc/final-submit"] = (422, {})
    assert reason(client.post(f"{T}/submit", headers=OWNER)) == (409, "stuck")
    assert client.get(T, headers=OWNER).json()["words"].startswith("We could not finish")


@pytest.mark.parametrize("balance", [100000, 1000])
def test_the_first_number_is_not_free_when_the_first_month_went_back_meanwhile(balance: int) -> None:
    import app.numbers.service as svc

    client, repo, vl, kyc = world()
    client.post(f"{T}/start", headers=OWNER)
    repo.reserve_close("t", TENANT_A.id, "refunded")   # the 14 days were over
    vl.status_doc = {"documents": {}, "kyc_status": 1, "is_complete": True}
    repo.balance = balance
    service, restore, bought = _numbers_world(kyc)
    service._repo.listing = lambda *a: []
    try:
        if balance < repo.price:
            with pytest.raises(PickerBlocked) as err:
                service.claim("t", TENANT_A.id, "+919876543211", "mobile")
            assert err.value.reason == "credits_needed" and bought == []
        else:
            service.claim("t", TENANT_A.id, "+919876543211", "mobile")
            assert repo.reserve == {"state": "applied", "amount": 49900} and repo.balance == balance - 49900
    finally:
        svc.buy = restore[0]  # type: ignore[attr-defined]


def test_a_month_held_again_goes_back_when_the_number_is_not_bought_and_a_further_number_holds_nothing() -> None:
    import app.numbers.service as svc
    from app.numbers.buyer import PickerRefused

    def taken(*a: Any) -> Any:
        raise PickerRefused("number_taken")

    client, repo, vl, kyc = world()
    client.post(f"{T}/start", headers=OWNER)
    repo.reserve_close("t", TENANT_A.id, "refunded")
    vl.status_doc = {"documents": {}, "kyc_status": 1, "is_complete": True}
    service, restore, _ = _numbers_world(kyc, taken)
    assert isinstance(service, NumberService)
    try:
        with pytest.raises(PickerBlocked):   # (the fake lists one number: a further one, which the claim charges)
            service.claim("t", TENANT_A.id, "+919876543211", "mobile")
        assert repo.refunds == 1
        service._repo.listing = lambda *a: []  # type: ignore[method-assign]
        with pytest.raises(PickerBlocked):
            service.claim("t", TENANT_A.id, "+919876543211", "mobile")
        assert repo.refunds == 2 and repo.balance == 100000
    finally:
        svc.buy = restore[0]  # type: ignore[attr-defined]


# ------------------------------------------------------------------------------------------------ 3. a refusal names the right thing
def test_refused_details_ask_to_check_the_details_and_only_the_field_name_is_logged(caplog: pytest.LogCaptureFixture) -> None:
    client, _, vl, _ = world()
    client.post(f"{T}/start", headers=OWNER)
    vl.say["/step-1-register-details"] = (422, {"message": "The phone field SECRETVALUE must be between 7 and 15 digits.", "errors": {"billing_address": ["SECRETVALUE"], "SECRETVALUE": ["x"]}})
    with caplog.at_level(logging.INFO):
        assert reason(client.post(f"{T}/details", json=DETAILS, headers=OWNER)) == (422, "refused")
    assert "fields=phone,billing_address" in caplog.text and "SECRETVALUE" not in caplog.text and "9999900000" not in caplog.text


def test_a_refused_upload_says_the_file_could_not_be_read_unless_the_step_before_is_really_open() -> None:
    client, _, vl, _ = world()
    client.post(f"{T}/start", headers=OWNER)
    vl.say["/upload-document"] = (422, {"message": "The document failed to upload."})
    aadhaar = {"document_type": "aadhaar", "content_type": "application/pdf", "content_base64": PDF}
    vl.status_doc = {"documents": {}, "kyc_status": 0, "aadhaar_verified": True}
    assert reason(client.post(f"{T}/documents", json=aadhaar, headers=OWNER)) == (422, "file_unreadable")
    vl.status_doc = {"documents": {}, "kyc_status": 0, "aadhaar_verified": False}
    assert reason(client.post(f"{T}/documents", json=aadhaar, headers=OWNER)) == (422, "step_order")
    vl.say["/upload-document"] = (413, {})
    assert reason(client.post(f"{T}/documents", json=aadhaar, headers=OWNER)) == (422, "file_too_big")


# ------------------------------------------------------------------------------------------------ 4. the same PAN sent again
@pytest.mark.parametrize(("message", "verified", "stuck"), [
    ("PAN is already verified.", True, False), ("This PAN is already registered.", True, False),
    ("This PAN is already verified with another account.", True, True), ("PAN is already verified.", False, True),
])
def test_a_pan_already_verified_for_this_client_is_done_and_not_a_duplicate(message: str, verified: bool, stuck: bool) -> None:
    client, repo, vl, _ = world()
    client.post(f"{T}/start", headers=OWNER)
    vl.say["/step-2-pan-verify"] = (422, {"message": message})
    vl.status_doc = {"documents": {}, "kyc_status": 0, "current_step": "pan", "pan_verified": verified}
    r = client.post(f"{T}/pan", json={"pan_number": PERSON, "holder_name": "A B"}, headers=OWNER)
    assert repo.row is not None
    if stuck:
        assert reason(r) == (422, "pan_already_used") and repo.row["state"] == "stuck"
    else:
        assert r.status_code == 200 and repo.row["state"] == "in_progress" and PERSON not in r.text


# ------------------------------------------------------------------------------------------------ 5. a firm's PAN on an individual account
def test_a_business_pan_on_an_individual_account_is_said_before_voicelink_is_asked() -> None:
    client, _, vl, _ = world()
    client.post(f"{T}/start", headers=OWNER)
    client.post(f"{T}/details", json=DETAILS, headers=OWNER)
    r = client.post(f"{T}/pan", json={"pan_number": FIRM, "holder_name": "Test Silks"}, headers=OWNER)
    assert reason(r) == (422, "pan_is_business") and FIRM not in r.text and not [c for c in vl.calls if c[1].endswith("pan-verify")]
    assert client.post(f"{T}/pan", json={"pan_number": PERSON, "holder_name": "A B"}, headers=OWNER).status_code == 200
    assert client.post(f"{T}/details", json=BUSINESS, headers=OWNER).status_code == 200
    for pan in (FIRM, PERSON, PAN):   # a proprietor's business has a person's PAN
        assert client.post(f"{T}/pan", json={"pan_number": pan, "holder_name": "Test Silks"}, headers=OWNER).status_code == 200


# ------------------------------------------------------------------------------------------------ 6. the account type
def test_start_keeps_the_account_type_and_an_empty_body_works_as_before() -> None:
    client, repo, vl, _ = world()
    assert client.post(f"{T}/start", json={}, headers=OWNER).json()["account_type"] is None
    assert client.post(f"{T}/start", json={"account_type": "business"}, headers=OWNER).json()["account_type"] == "business"   # chosen a moment later
    assert client.get(T, headers=OWNER).json()["account_type"] == "business" and vl.made() == 1
    bad = client.post(f"{T}/start", json={"account_type": "trust"}, headers=OWNER)
    assert bad.status_code == 422 and bad.json()["error"]["reasons"] == {"account_type": "account_type_required"}
    client.post(f"{T}/details", json=DETAILS, headers=OWNER)
    client.post(f"{T}/start", json={"account_type": "business"}, headers=OWNER)
    assert repo.row is not None and repo.row["account_type"] == "individual" and repo.row["state"] == "in_progress", "after the details only the details change it"


def test_the_first_start_keeps_the_account_type() -> None:
    client, *_ = world()
    assert client.post(f"{T}/start", json={"account_type": "individual"}, headers=OWNER).json()["account_type"] == "individual"


def test_details_sent_again_change_the_type_and_the_missing_documents_until_the_pan_is_verified() -> None:
    client, repo, vl, _ = world()
    client.post(f"{T}/start", headers=OWNER)
    vl.status_doc = {"documents": {"pan": {"uploaded": False}}, "kyc_status": 0, "current_step": "pan", "pan_verified": False}
    one = client.post(f"{T}/details", json=DETAILS, headers=OWNER).json()
    assert one["account_type"] == "individual" and one["missing"] == ["PAN Card", "Aadhaar"]
    two = client.post(f"{T}/details", json=BUSINESS, headers=OWNER).json()
    assert two["account_type"] == "business" and two["missing"] == ["PAN Card", "Aadhaar", "GST Certificate"]
    vl.status_doc = {"documents": {"pan": {"uploaded": True}}, "kyc_status": 0, "current_step": "aadhaar", "pan_verified": True}
    sent = len([c for c in vl.calls if c[1].endswith("register-details")])
    assert reason(client.post(f"{T}/details", json=DETAILS, headers=OWNER)) == (422, "account_type_fixed")
    assert repo.row is not None and repo.row["account_type"] == "business" and len([c for c in vl.calls if c[1].endswith("register-details")]) == sent
    assert client.post(f"{T}/details", json=BUSINESS, headers=OWNER).json()["missing"] == ["Aadhaar", "GST Certificate"], "the same type may still be corrected"


# ------------------------------------------------------------------------------------------------ 7. Stop, then Start
@pytest.mark.parametrize("free", [None, 1, 0])
def test_stop_then_start_uses_the_same_client_also_with_another_type_and_refunds_once(free: int | None) -> None:
    client, repo, vl, _ = world()
    client.post(f"{T}/start", json={"account_type": "individual"}, headers=OWNER)
    client.post(f"{T}/details", json=DETAILS, headers=OWNER)
    vl.status_doc = {"documents": {}, "kyc_status": 0, "pan_verified": True}
    for _ in range(2):
        assert client.post(f"{T}/cancel", headers=OWNER).json()["state"] == "not_started"
    assert repo.refunds == 1 and repo.balance == 100000
    vl.free_channels = free   # its own channel is still with the client: none has to be free
    again = client.post(f"{T}/start", json={"account_type": "business"}, headers=OWNER)
    assert again.status_code == 201 and again.json()["state"] == "created" and again.json()["account_type"] == "business", again.text
    assert repo.row is not None and repo.row["client_id"] == 101 and vl.made() == 1 and repo.balance == 100000 - 49900
    assert client.post(f"{T}/details", json=BUSINESS, headers=OWNER).status_code == 200


def test_a_client_whose_answer_was_lost_is_found_at_the_next_start() -> None:
    client, repo, vl, _ = world()
    vl.clients.append({"id": 77, "username": "s19-" + TENANT_A.id.hex[:12], "email": "owner@example.test", "is_active": 1, "deleted": False})
    assert client.post(f"{T}/start", headers=OWNER).status_code == 201 and repo.row is not None and repo.row["client_id"] == 77 and vl.made() == 0


def test_a_client_that_is_switched_off_or_somebody_elses_is_never_taken() -> None:
    client, repo, vl, _ = world()
    vl.clients += [{"id": 77, "username": "s19-" + TENANT_A.id.hex[:12], "email": "x@example.test", "is_active": 0, "deleted": False}, {"id": 78, "username": "s19-other", "email": "owner@example.test", "is_active": 1, "deleted": False}]
    assert reason(client.post(f"{T}/start", headers=OWNER)) == (422, "email_in_use") and repo.row is None and repo.balance == 100000


def test_a_start_while_the_list_of_clients_does_not_answer_is_a_plain_503_and_costs_nothing() -> None:
    client, repo, vl, _ = world()
    vl.say["/reseller/clients"] = (500, {})
    assert client.post(f"{T}/start", headers=OWNER).status_code == 503 and repo.balance == 100000 and vl.made() == 0
