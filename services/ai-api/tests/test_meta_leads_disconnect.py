"""Connect with Facebook, cutting the connection (docs/contracts/meta-lead-ads.md piece 7): Disconnect, Meta's deauthorize and data-deletion calls, the daily check behind "needs attention". Fakes only."""

# ruff: noqa: E501

from __future__ import annotations

import base64
import hashlib
import hmac
import json
from typing import Any

import pytest

from app.lead_sources.meta import MetaError
from app.lead_sources.meta_connect import signed_request_of
from app.lead_sources.service import LeadSourcesService
from tests.dr_sources_fakes import FakeLeadSourcesRepository, Receiver
from tests.fakes import TENANT_A, TENANT_B, auth, make_client
from tests.meta_leads_fakes import APP_SECRET, BASE, WORKER
from tests.test_meta_leads_receiving import PAGE_A, PAGE_B, Setup, delivery

A = f"/v1/tenants/{TENANT_A.id}/lead-sources"
HOOK = "/v1/webhooks/meta-leads"
PERSON = "9000000000001"   # the fake Meta's app-scoped id of whoever signs in


def b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def signed(payload: dict[str, Any], secret: str = APP_SECRET) -> str:
    body = b64(json.dumps(payload).encode())
    return f"{b64(hmac.new(secret.encode(), body.encode(), hashlib.sha256).digest())}.{body}"


def call(user: str = PERSON, **over: Any) -> str:
    return signed({"algorithm": "HMAC-SHA256", "issued_at": 1_790_000_000, "user_id": user, **over})


def owner(who: str = "a_owner") -> dict[str, str]:
    return auth(who, aal="aal2")


# ============================================================================ Disconnect
@pytest.mark.parametrize("path", [f"{A}/meta/disconnect", f"{A}/cards/meta/disconnect"])
def test_both_disconnect_addresses_unsubscribe_delete_the_token_and_stop_new_leads(path: str) -> None:
    s = Setup()
    assert PAGE_A in s.world.graph.subscribed
    r = s.client.post(path, headers=owner(), json={})
    assert r.status_code == 200 and (r.json()["kind"], r.json()["status"], r.json()["can_disconnect"]) == ("meta", "not_connected", False)
    assert PAGE_A not in s.world.graph.subscribed and PAGE_B in s.world.graph.subscribed
    assert f"sme-ws-{TENANT_A.id}-conn-meta-leads=" not in s.world.stored() and f"sme-ws-{TENANT_B.id}-conn-meta-leads=" in s.world.stored(), "the other business keeps its token"
    assert s.repo.rows[TENANT_A.id]["status"] == "disconnected" and s.repo.rows[TENANT_A.id]["purge_token"] is False
    assert s.repo.rows[TENANT_B.id]["status"] == "connected"
    s.post(delivery((PAGE_A, ["3001"])))
    assert s.repo.inbox == [], "a disconnected Page's leads are not taken"


def test_the_page_is_unsubscribed_while_this_business_still_holds_it() -> None:
    s = Setup(two=False)
    order: list[str] = []
    unsubscribe, disconnect = s.world.graph.unsubscribe, s.repo.disconnect
    def unsubscribing(*a: Any) -> Any:
        order.append("unsubscribe")
        return unsubscribe(*a)

    def releasing(*a: Any) -> Any:
        order.append("release")
        return disconnect(*a)

    s.world.graph.unsubscribe = unsubscribing  # type: ignore[method-assign, assignment]
    s.repo.disconnect = releasing  # type: ignore[method-assign, assignment]
    s.client.post(f"{A}/meta/disconnect", headers=owner(), json={})
    assert order == ["unsubscribe", "release"]


def test_disconnect_works_when_facebook_no_longer_accepts_the_token() -> None:
    s = Setup(two=False)
    s.world.graph.fail["unsubscribe"] = MetaError("token")
    assert s.client.post(f"{A}/meta/disconnect", headers=owner(), json={}).status_code == 200
    assert s.repo.rows[TENANT_A.id]["status"] == "disconnected" and s.world.stored() == ""


def test_a_token_that_cannot_be_deleted_now_is_deleted_by_the_worker_later() -> None:
    s = Setup(two=False)
    s.world.store.broken.add("delete")
    assert s.client.post(f"{A}/meta/disconnect", headers=owner(), json={}).status_code == 200
    assert s.repo.rows[TENANT_A.id]["status"] == "disconnected" and s.repo.rows[TENANT_A.id]["purge_token"] is True and s.world.stored() != ""
    s.world.store.broken.clear()
    s.world.service.run(WORKER)
    assert s.world.stored() == "" and s.repo.rows[TENANT_A.id]["purge_token"] is False


def test_a_second_press_changes_nothing_and_unsubscribes_nothing() -> None:
    s = Setup(two=False)
    s.client.post(f"{A}/meta/disconnect", headers=owner(), json={})
    before = s.world.graph.calls.count("unsubscribe")
    assert s.client.post(f"{A}/meta/disconnect", headers=owner(), json={}).status_code == 200
    assert s.world.graph.calls.count("unsubscribe") == before


@pytest.mark.parametrize("who", ["a_sales", "a_viewer", "b_owner"])
def test_only_this_businesses_owner_or_admin_disconnects(who: str) -> None:
    s = Setup(two=False)
    assert s.client.post(f"{A}/meta/disconnect", headers=owner(who), json={}).status_code in (403, 404)
    assert s.repo.rows[TENANT_A.id]["status"] == "connected" and "disconnect" not in s.repo.calls


def test_with_the_flag_off_there_is_nothing_to_disconnect() -> None:
    client, _ = make_client(lead_sources=LeadSourcesService(FakeLeadSourcesRepository(), receiver=Receiver()))
    assert client.post(f"{A}/meta/disconnect", headers=owner(), json={}).status_code == 404
    assert client.post(f"{A}/cards/meta/disconnect", headers=owner(), json={}).json()["error"]["code"] == "not_available"


def test_a_page_freed_by_disconnect_can_be_taken_by_another_business() -> None:
    s = Setup(two=False)
    s.client.post(f"{A}/meta/disconnect", headers=owner(), json={})
    s.world.connect_page(TENANT_B.id, page_id=PAGE_A)
    assert s.repo.rows[TENANT_B.id]["page_id"] == PAGE_A


# ============================================================================ Meta's signed calls
def test_a_signed_request_is_read_only_with_this_apps_signature() -> None:
    good = call()
    assert (signed_request_of(good, APP_SECRET) or {}).get("user_id") == PERSON
    signature, body = good.split(".")
    for bad in ("", "x", body, f"{signature}.{body}.x", f"{signature}.{b64(b'{}')}", signed({"algorithm": "HMAC-SHA256", "user_id": "1"}, "the-whatsapp-apps-secret"),
                signed({"algorithm": "none", "user_id": "1"}), signed({"user_id": "1"}), "!!!.###", "a." + "b" * 5000):
        assert signed_request_of(bad, APP_SECRET) is None, bad[:40]


@pytest.mark.parametrize("path", [f"{HOOK}/deauthorize", f"{HOOK}/data-deletion"])
def test_an_unsigned_call_changes_nothing(path: str) -> None:
    s = Setup(two=False)
    for data in ({}, {"signed_request": "junk"}, {"signed_request": signed({"algorithm": "HMAC-SHA256", "user_id": PERSON}, "wrong")}, {"signed_request": signed({"algorithm": "HMAC-SHA256"})}):
        assert s.client.post(path, data=data).status_code == 401
    assert s.repo.rows[TENANT_A.id]["status"] == "connected" and "removed" not in s.repo.calls and "delete_data" not in s.repo.calls
    assert s.client.post(path, content=b"x" * 9000).status_code == 413


def test_deauthorize_asks_the_owner_to_connect_again_and_deletes_the_token() -> None:
    s = Setup(two=False)
    r = s.client.post(f"{HOOK}/deauthorize", data={"signed_request": call()})
    assert r.status_code == 200 and r.json() == {"ok": True}
    row = s.repo.rows[TENANT_A.id]
    assert (row["status"], row["problem"], row["page_id"]) == ("needs_attention", "removed", PAGE_A), "the Page stays held"
    assert s.world.stored() == "" and s.repo.issued == ["2026-09-21T14:13:20+00:00"], "the call's own time goes with it, so an old call sent again cuts nothing newer"
    card = next(c for c in s.client.get(f"{A}/cards", headers=owner()).json()["items"] if c["kind"] == "meta")
    assert card["problem"]["code"] == "meta_removed"


def test_another_persons_removal_touches_nothing() -> None:
    s = Setup(two=False)
    s.client.post(f"{HOOK}/deauthorize", data={"signed_request": call("1234567")})
    assert s.repo.rows[TENANT_A.id]["status"] == "connected" and s.world.stored() != ""


def test_data_deletion_answers_metas_shape_removes_what_we_hold_and_shows_the_state() -> None:
    s = Setup(two=False)
    r = s.client.post(f"{HOOK}/data-deletion", data={"signed_request": call()})
    assert r.status_code == 200 and set(r.json()) == {"url", "confirmation_code"}
    code = r.json()["confirmation_code"]
    assert len(code) == 32 and r.json()["url"] == f"{BASE}{HOOK}/data-deletion/{code}"
    row = s.repo.rows[TENANT_A.id]
    assert (row["status"], row["page_id"], row["fb_user_hash"], row["page_name"]) == ("disconnected", None, None, None) and s.world.stored() == ""
    status = s.client.get(f"{HOOK}/data-deletion/{code}")
    assert status.status_code == 200 and status.json() == {"confirmation_code": code, "status": "completed", "requested_at": "2026-12-01T00:00:00+00:00"} and PERSON not in status.text


def test_a_deletion_still_waiting_for_the_key_store_says_so() -> None:
    s = Setup(two=False)
    s.world.store.broken.add("delete")
    code = s.client.post(f"{HOOK}/data-deletion", data={"signed_request": call()}).json()["confirmation_code"]
    assert s.client.get(f"{HOOK}/data-deletion/{code}").json()["status"] == "in_progress"
    s.world.store.broken.clear()
    s.world.service.run(WORKER)
    assert s.client.get(f"{HOOK}/data-deletion/{code}").json()["status"] == "completed"


@pytest.mark.parametrize("code", ["0" * 32, "short", "Z" * 32])
def test_an_unknown_confirmation_code_is_404(code: str) -> None:
    s = Setup(two=False)
    assert s.client.get(f"{HOOK}/data-deletion/{code}").status_code == 404


@pytest.mark.parametrize(("method", "path"), [("post", f"{HOOK}/deauthorize"), ("post", f"{HOOK}/data-deletion"), ("get", f"{HOOK}/data-deletion/{'0' * 32}")])
def test_with_the_flag_off_the_calls_are_404(method: str, path: str) -> None:
    client, _ = make_client(lead_sources=LeadSourcesService(FakeLeadSourcesRepository(), receiver=Receiver()))
    assert getattr(client, method)(path).status_code == 404


# ============================================================================ is it still working?
def checked(change: Any) -> Setup:
    s = Setup(two=False)
    change(s)
    s.world.service.run(WORKER)
    return s


def test_a_healthy_page_stays_connected_and_is_looked_at_once() -> None:
    s = checked(lambda s: None)
    s.world.service.run(WORKER)
    assert s.repo.rows[TENANT_A.id]["status"] == "connected" and s.world.graph.calls.count("is_subscribed") == 1


def test_a_lost_subscription_needs_attention() -> None:
    s = checked(lambda s: s.world.graph.subscribed.clear())
    assert (s.repo.rows[TENANT_A.id]["status"], s.repo.rows[TENANT_A.id]["problem"]) == ("needs_attention", "subscription")


@pytest.mark.parametrize(("reason", "problem"), [("token", "token"), ("permission", "permission"), ("unreachable", None), ("rate", None), ("refused", None)])
def test_only_a_real_problem_needs_attention(reason: str, problem: str | None) -> None:
    s = checked(lambda s: s.world.graph.fail.update(is_subscribed=MetaError(reason)))
    assert s.repo.rows[TENANT_A.id].get("problem") == problem


def test_a_missing_token_needs_attention_and_a_silent_key_store_does_not() -> None:
    assert checked(lambda s: s.world.store.secrets.clear()).repo.rows[TENANT_A.id]["problem"] == "token"
    assert checked(lambda s: s.world.store.broken.add("access")).repo.rows[TENANT_A.id].get("problem") is None
