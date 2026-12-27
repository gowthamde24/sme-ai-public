"""The Chats composer queue API (owner, 19 Nov 2026): POST queues what the owner typed while the 24-hour window is closed, GET shows it, cancel, attention; every refusal is a closed word."""

# ruff: noqa: E501

from __future__ import annotations

import uuid
from typing import Any

import pytest

from app.outbox.adapter import LocalFakeAdapter
from app.outbox.errors import ComposerRefused
from tests.fakes import TENANT_A, auth, make_client
from tests.outbox_fakes import FakeOutbox

BASE = f"/v1/tenants/{TENANT_A.id}"
LEAD = "cccccccc-cccc-4ccc-8ccc-ccccccccccc1"
CLIENT = "dddddddd-dddd-4ddd-8ddd-ddddddddddd1"


class World:
    def __init__(self) -> None:
        self.db = FakeOutbox()
        self.client, _ = make_client(outbox=self.db, outbox_adapter=LocalFakeAdapter())

    def call(self, method: str, path: str, user: str | None, body: Any = None) -> Any:
        return self.client.request(
            method, BASE + path, json=body, headers=auth(user) if user else {}
        )


@pytest.fixture
def w() -> World:
    return World()


def _post(w: World, user: str = "a_owner", text: str = "Yes, the silk sarees are in stock.") -> Any:
    return w.call(
        "POST", f"/conversations/{LEAD}/queued-message", user, {"text": text, "client_id": CLIENT}
    )


def test_queue_get_and_cancel(w: World) -> None:
    r = _post(w)
    assert r.status_code == 200, r.text
    got = r.json()
    assert (
        got["status"] == "waiting_for_reply"
        and got["continue_chat"] == "sent"
        and got["text"].startswith("Yes")
    )
    args = [c for c in w.db.calls if c[0] == "queued_reply_create"][-1][2]
    assert (
        args["p_lead_id"] == LEAD
        and args["p_client_id"] == CLIENT
        and args["p_text"].startswith("Yes")
    )
    g = w.call("GET", f"/conversations/{LEAD}/queued-message", "a_owner")
    assert g.status_code == 200 and g.json()["queued"]["id"] == got["id"]
    c = w.call("POST", f"/queued-messages/{got['id']}/cancel", "a_owner")
    assert c.status_code == 200 and c.json() == {"id": got["id"], "status": "cancelled"}
    after = w.call("GET", f"/conversations/{LEAD}/queued-message", "a_owner").json()
    assert after["queued"] is None and after["hello"]["next"]["text"].startswith("Hi")


def test_the_hello_is_shown_before_send_and_its_state_after(w: World) -> None:
    before = w.call("GET", f"/conversations/{LEAD}/queued-message", "a_sales").json()
    assert before == {"queued": None, "hello": w.db.hello}
    w.db.hello = {
        "next": None,
        "why_not": "already",
        "last": {"text": "Hi", "status": "needs_approval"},
    }
    r = _post(w)
    assert r.status_code == 200 and r.json()["hello"]["last"]["status"] == "needs_approval"


def test_the_shown_hello_goes_to_the_database_only_when_the_page_sent_it(w: World) -> None:
    shown = "Hi, you contacted the shop. Reply here to continue."
    r = w.call("POST", f"/conversations/{LEAD}/queued-message", "a_owner", {"text": "Yes.", "client_id": CLIENT, "hello": shown})
    assert r.status_code == 200, r.text
    assert [c for c in w.db.calls if c[0] == "queued_reply_create"][-1][2]["p_hello"] == shown
    assert _post(w).status_code == 200, "an older page sends none"
    assert "p_hello" not in [c for c in w.db.calls if c[0] == "queued_reply_create"][-1][2]


def test_a_hello_that_did_not_arrive_says_so_and_a_person_tries_again(w: World) -> None:
    qid = _post(w).json()["id"]
    w.db.hello = {"next": {"text": "Hi", "language": "en", "needs_approval": False}, "why_not": None, "last": {"text": "Hi", "status": "failed", "reason": "payment_needed", "tries_used": False}}
    path = f"/conversations/{LEAD}/queued-message"
    assert w.call("GET", path, "a_owner").json()["hello"] == w.db.hello
    r = w.call("POST", f"{path}/{qid}/hello", "a_sales", {"hello": "Hi"})
    assert r.status_code == 200, r.text
    assert r.json()["id"] == qid and r.json()["hello"]["last"]["status"] == "sending"
    args = [c for c in w.db.calls if c[0] == "queued_reply_hello_again"][-1][2]
    assert args == {"p_tenant_id": str(TENANT_A.id), "p_id": qid, "p_hello": "Hi"}
    assert w.call("POST", f"{path}/{qid}/hello", "a_viewer", {"hello": "Hi"}).status_code == 403
    w.db.raise_next = ComposerRefused("SM993")
    again = w.call("POST", f"{path}/{qid}/hello", "a_owner", {})
    assert again.status_code == 429 and again.json()["error"]["code"] == "daily_limit"


@pytest.mark.parametrize("why", ["already", "stopped", "consent", "daily_limit", "unavailable", "hello_not_approved", "marketing_blocked"])
def test_why_no_hello_goes_is_a_closed_word(w: World, why: str) -> None:
    w.db.hello = {"next": None, "why_not": why, "last": {"text": "Hi", "status": "cancelled"}}
    g = w.call("GET", f"/conversations/{LEAD}/queued-message", "a_owner").json()
    assert g["hello"]["why_not"] == why and g["hello"]["last"]["status"] == "cancelled"


def test_a_hello_that_cannot_be_read_never_breaks_the_queue(w: World) -> None:
    w.db.hello = RuntimeError("the function is not there yet")
    r = _post(w)
    assert r.status_code == 200 and r.json()["hello"] is None
    g = w.call("GET", f"/conversations/{LEAD}/queued-message", "a_owner")
    assert g.status_code == 200 and g.json()["queued"]["id"] == r.json()["id"]
    assert g.json()["hello"] is None


def test_the_attention_list_and_who_may(w: World) -> None:
    _post(w)
    a = w.call("GET", "/queued-messages/attention", "a_owner")
    assert (
        a.status_code == 200
        and a.json()["items"][0]["status"] == "expired"
        and a.json()["items"][0]["lead_id"] == LEAD
    )
    assert _post(w, user="").status_code in (401, 403)


@pytest.mark.parametrize(
    ("sqlstate", "status", "code"),
    [
        ("SM990", 409, "window_open"),
        ("SM991", 409, "stopped_by_customer"),
        ("SM992", 409, "consent_required"),
        ("SM993", 429, "daily_limit"),
        ("SM994", 409, "no_whatsapp"),
        ("SM995", 409, "already_queued"),
        ("SM997", 409, "hello_not_approved"),
        ("SM998", 409, "marketing_blocked"),
    ],
)
def test_every_refusal_is_a_closed_word_with_a_fixed_sentence(
    w: World, sqlstate: str, status: int, code: str
) -> None:
    w.db.raise_next = ComposerRefused(sqlstate)
    r = _post(w)
    assert r.status_code == status and r.json()["error"]["code"] == code
    assert "SM9" not in r.text and r.json()["error"]["message"], (
        "no data-layer text, only our sentence"
    )


def test_not_waiting_on_cancel_and_a_bad_text_is_refused(w: World) -> None:
    w.db.raise_next = ComposerRefused("SM996")
    r = w.call("POST", f"/queued-messages/{uuid.uuid4()}/cancel", "a_owner")
    assert r.status_code == 409 and r.json()["error"]["code"] == "not_waiting"
    assert _post(w, text="").status_code == 422
    assert _post(w, text="x" * 1001).status_code == 422
