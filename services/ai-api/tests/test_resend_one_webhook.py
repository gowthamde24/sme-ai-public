"""ONE Resend webhook for the account (the plan allows one; 16 Dec 2026): POST /v1/webhooks/resend hands `email.received` to the lead e-mail door and keeps every other event for the sign-up bounces.
Both read the same signing secret. Against fakes: no network, no key."""

# ruff: noqa: E501

from __future__ import annotations

import json
import uuid
from typing import Any

from app.lead_sources import resend_inbound as ri
from app.lead_sources.service import LeadSourcesService
from app.signup_bounces.service import BounceService
from tests.dr_sources_fakes import FakeLeadSourcesRepository, Receiver
from tests.fakes import TENANT_A, auth, make_client
from tests.test_oq_lead_resend import EMAIL_ID, INDIAMART_BODY, SECRET, sign
from tests.test_signup_bounces import Repo, event

T = f"/v1/tenants/{TENANT_A.id}"
URL = "/v1/webhooks/resend"


def world(*, leads: bool = True, bounces: bool = True) -> tuple[Any, FakeLeadSourcesRepository, ri.FakeMailFetcher, Repo, str]:
    lead_repo, fetcher, mail_repo = FakeLeadSourcesRepository(), ri.FakeMailFetcher(), Repo()
    service = LeadSourcesService(lead_repo, receiver=Receiver(), inbound_domain="leads.stack19.com", public_base_url="https://api.example.test", resend=ri.ResendInbound(SECRET, fetcher))
    bounce = BounceService(mail_repo, b"k" * 32, SECRET, account=lambda: "tok")
    wanted: dict[str, Any] = {}
    if leads:
        wanted["lead_sources"] = service
    if bounces:
        wanted["signup_bounces"] = bounce
    client, _ = make_client(**wanted)
    to = "leads@leads.stack19.com"
    if leads:
        made = client.post(T + "/lead-sources", json={"source_id": str(uuid.uuid4()), "kind": "email_forward", "label": "Forwarded", "portal": "indiamart"}, headers=auth("a_owner")).json()
        to = made["secret"]["email_address"]
    fetcher.mails[EMAIL_ID] = ri.ReceivedMail(sender="leads@indiamart.com", to=(to,), subject="Buyer Enquiry for Silk Sarees", text=INDIAMART_BODY, message_id="<m>")
    return client, lead_repo, fetcher, mail_repo, to


def received() -> bytes:
    return json.dumps({"type": "email.received", "created_at": "2026-12-16T00:00:00Z", "data": {"email_id": EMAIL_ID, "from": "x@y.test", "to": ["leads@leads.stack19.com"], "subject": "s", "message_id": "<m>"}}).encode()


def bounced() -> bytes:
    return json.dumps(event("email.bounced", to=["asha@example.test"])).encode()


def post(client: Any, raw: bytes, headers: dict[str, str] | None = None) -> Any:
    return client.post(URL, content=raw, headers=sign(raw) if headers is None else headers)


def test_one_url_takes_a_lead_mail_and_a_bounce_with_the_same_secret() -> None:
    client, _, fetcher, mail_repo, _ = world()
    got = post(client, received())
    assert got.status_code == 202 and got.json()["status"] == "received" and fetcher.fetched == [EMAIL_ID]
    assert post(client, bounced()).status_code == 200 and len(mail_repo.rows) == 1


def test_a_wrong_signature_is_401_for_both_kinds_and_nothing_is_fetched_or_stored() -> None:
    client, _, fetcher, mail_repo, _ = world()
    for raw in (received(), bounced()):
        bad = sign(raw, key=b"x" * 32)
        assert post(client, raw, bad).status_code == 401
        assert post(client, raw, {"content-type": "application/json"}).status_code == 401
    assert fetcher.fetched == [] and mail_repo.rows == []


def test_an_event_we_do_not_use_is_answered_and_stores_nothing() -> None:
    client, _, fetcher, mail_repo, _ = world()
    raw = json.dumps({"type": "email.opened", "data": {"to": ["asha@example.test"]}}).encode()
    got = post(client, raw)
    assert got.status_code == 200 and got.json()["stored"] == 0 and mail_repo.rows == [] and fetcher.fetched == []


def test_a_lead_mail_that_cannot_be_fetched_is_a_retry_for_that_event_only_and_bounces_go_on() -> None:
    client, _, fetcher, mail_repo, _ = world()
    del fetcher.mails[EMAIL_ID]   # Resend has no such mail (or is down): the fetch fails
    assert post(client, received()).status_code in (502, 503)
    assert post(client, bounced()).status_code == 200 and len(mail_repo.rows) == 1, "one event is one request: the bounce path does not share the failure"
    assert post(client, bounced(), sign(bounced(), svix_id="msg_2")).status_code == 200


def test_with_the_lead_door_off_a_received_mail_is_answered_without_a_retry_and_bounces_still_work() -> None:
    client, _, _, mail_repo, _ = world(leads=False)
    got = post(client, received())
    assert got.status_code == 200 and got.json().get("ignored") == "lead_mail_off"
    assert post(client, bounced()).status_code == 200 and len(mail_repo.rows) == 1


def test_with_bounces_off_the_lead_door_still_works_and_other_events_are_404() -> None:
    client, _, fetcher, _, _ = world(bounces=False)
    assert post(client, received()).status_code == 202 and fetcher.fetched == [EMAIL_ID]
    assert post(client, bounced()).status_code == 404

