"""Owner rule, 28 Dec 2026: what an Owner, Admin or Sales person TYPES and sends goes out at once, whatever it mentions. The policy may hold it (money, a promise): the same request then
approves it with outbox_decide, which checks every block again under lock and names the person. Only the assistant's drafts wait. Against the in-memory fake; the database half
(who may decide which row) is proven in pgTAP (supabase/tests/998863_sales_send_own_and_drafts.test.sql)."""

from __future__ import annotations

from typing import Any

import pytest

from app.outbox.errors import OutboxStateError
from app.tenancy.repository import Forbidden, MfaRequired, UpstreamError
from tests.test_outbox_routes import SUBMIT, World

HELD = {"replayed": False, "status": "needs_approval"}
MID = SUBMIT["message_id"]


@pytest.fixture
def w() -> World:
    return World()


def _decides(w: World) -> list[dict[str, Any]]:
    return [args for name, _, args in w.db.calls if name == "outbox_decide"]


@pytest.mark.parametrize("user", ["a_owner", "a_admin", "a_sales"])
def test_a_person_s_own_held_message_is_approved_in_the_same_request(w: World, user: str) -> None:
    w.db.submit_answer = dict(HELD)
    r = w.call("POST", "/outbox/messages", user, {**SUBMIT, "text": "The Kanchi silk is Rs 12,000."})
    assert r.status_code == 200, r.text
    assert _decides(w) == [{"tenant": str(w.db.messages[MID]["lead_id"] and r.json()["message"]["id"] and _tenant()), "id": MID, "decision": "approve"}]
    assert r.json()["message"]["status"] == "queued" and r.json()["message"]["reason"] == "owner_approved"


def _tenant() -> str:
    from tests.fakes import TENANT_A

    return str(TENANT_A.id)


def test_a_message_that_goes_by_itself_is_not_decided_again(w: World) -> None:
    w.db.submit_answer = {"replayed": False, "status": "queued"}
    assert w.call("POST", "/outbox/messages", "a_owner", SUBMIT).status_code == 200
    assert _decides(w) == []


def test_the_assistant_s_draft_keeps_waiting(w: World) -> None:
    w.db.submit_answer = dict(HELD)
    r = w.call("POST", "/outbox/messages", "a_owner", {**SUBMIT, "source": "assistant"})
    assert r.status_code == 200 and _decides(w) == []


def test_a_viewer_cannot_send_at_all(w: World) -> None:
    w.db.submit_answer = dict(HELD)
    r = w.call("POST", "/outbox/messages", "a_viewer", SUBMIT)
    assert r.status_code == 403 and w.db.calls == []


def test_a_double_press_sends_one_message(w: World) -> None:
    """The second press replays the same row; it no longer waits, so nothing is decided twice."""
    w.db.submit_answer = dict(HELD)
    assert w.call("POST", "/outbox/messages", "a_owner", SUBMIT).status_code == 200
    w.db.submit_answer = {"replayed": True, "status": "queued"}
    r = w.call("POST", "/outbox/messages", "a_owner", SUBMIT)
    assert r.status_code == 200 and r.json()["replayed"] is True and r.json()["dispatched"] is None
    assert len(_decides(w)) == 1


def test_two_presses_at_once_the_second_approve_finds_it_gone(w: World, monkeypatch: pytest.MonkeyPatch) -> None:
    """Both requests saw `needs_approval`; the database lets one approve and answers `state` to the other (SM501): no error, nothing twice."""
    w.db.submit_answer = {"replayed": True, "status": "needs_approval"}

    def gone(*_: Any, **__: Any) -> dict[str, Any]:
        raise OutboxStateError("SM501")

    monkeypatch.setattr(w.db, "decide", gone)
    r = w.call("POST", "/outbox/messages", "a_owner", SUBMIT)
    assert r.status_code == 200 and r.json()["dispatched"] is None


def test_a_failed_second_step_is_never_lost_and_the_retry_approves(w: World, monkeypatch: pytest.MonkeyPatch) -> None:
    w.db.submit_answer = dict(HELD)
    real = w.db.decide

    def down(*_: Any, **__: Any) -> dict[str, Any]:
        raise UpstreamError("data layer down")

    monkeypatch.setattr(w.db, "decide", down)
    r = w.call("POST", "/outbox/messages", "a_owner", SUBMIT)
    assert r.status_code == 200 and MID in w.db.messages, "the message is kept, it waits in Approvals"
    monkeypatch.setattr(w.db, "decide", real)
    w.db.submit_answer = {"replayed": True, "status": "needs_approval"}   # the same message id again: the row still waits
    r = w.call("POST", "/outbox/messages", "a_owner", SUBMIT)
    assert r.status_code == 200 and r.json()["message"]["status"] == "queued"
    assert len(_decides(w)) == 1


def test_a_second_factor_turned_on_but_not_passed_says_so(w: World, monkeypatch: pytest.MonkeyPatch) -> None:
    w.db.submit_answer = dict(HELD)

    def code(*_: Any, **__: Any) -> dict[str, Any]:
        raise MfaRequired("SM306")

    monkeypatch.setattr(w.db, "decide", code)
    r = w.call("POST", "/outbox/messages", "a_owner", SUBMIT)
    assert r.status_code == 403 and r.json()["error"]["code"] == "mfa_required"
    assert MID in w.db.messages, "it waits in Approvals and goes after the code"


def test_sales_payment_or_order_words_keep_waiting_for_an_owner(w: World, monkeypatch: pytest.MonkeyPatch) -> None:
    """The database refuses Sales a row only an Owner or Admin decides (998863: deny): the message stays waiting, the press answers normally."""
    w.db.submit_answer = dict(HELD)

    def deny(*_: Any, **__: Any) -> dict[str, Any]:
        raise Forbidden("SM403")

    monkeypatch.setattr(w.db, "decide", deny)
    r = w.call("POST", "/outbox/messages", "a_sales", {**SUBMIT, "category": "order_status"})
    assert r.status_code == 200 and r.json()["dispatched"] is None
