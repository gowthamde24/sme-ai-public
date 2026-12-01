"""Send on request inside the automatic reply (app/autoreply/send_on_request.py): off means off, money and unsaved-price quotes hold the reply for the Owner, nothing is ever claimed as sent, a failing read changes nothing."""

# ruff: noqa: E501

from __future__ import annotations

import uuid
from typing import Any

import pytest

from app.autoreply.drafter import Draft
from app.autoreply.runner import AutoReplyRunner
from app.autoreply.send_on_request import SendOnRequestFlow
from app.tenancy.repository import RepositoryError, TokenRejected
from tests.test_dy_auto_reply import CONTEXT, FakeDrafter, FakeRepo

TENANT, LEAD = str(uuid.uuid4()), str(uuid.uuid4())
DRAFT = Draft("Sure, one moment.", "en", "Sure.", 0.9, False)


class SorRepo:
    def __init__(self, on: tuple[str, ...] = (), sent: int = 0) -> None:
        self.types = {k: {"on": k in on} for k in ("photos", "catalogue", "booking_details", "quote")}
        self.sent, self.logged = sent, []
        self.fail: str | None = None

    def worker_settings(self, token: str, tenant: uuid.UUID) -> dict[str, Any]:
        if self.fail == "settings":
            raise RepositoryError("down")
        if self.fail == "token":
            raise TokenRejected("no")
        return {"types": self.types, "daily_limit_per_customer": 5}

    def worker_sent_today(self, token: str, tenant: uuid.UUID, lead: uuid.UUID) -> int:
        return self.sent

    def worker_log(self, token: str, tenant: uuid.UUID, lead: uuid.UUID, kind: str, what: list[str], outcome: str, reason: str | None) -> dict[str, Any]:
        if self.fail == "log":
            raise RepositoryError("down")
        self.logged.append((kind, what, outcome, reason))
        return {"id": str(uuid.uuid4())}


def msg(text: str, lead: str | None = LEAD) -> dict[str, Any]:
    return {**CONTEXT, "enquiry_id": str(uuid.uuid4()), "text": text, "tenant_id": TENANT, "lead_id": lead}


def run(items: list[dict[str, Any]], sor: SorRepo | None) -> tuple[FakeRepo, Any]:
    repo = FakeRepo(items)
    flow = SendOnRequestFlow(sor) if sor is not None else None   # type: ignore[arg-type]
    result = AutoReplyRunner(repo, FakeDrafter(DRAFT), send_on_request=flow).run("tok")
    return repo, result


def test_with_the_flag_off_nothing_changes() -> None:
    repo, result = run([msg("please send photos of the maroon saree")], None)
    assert (result.answered, result.held) == (1, 0) and [s[4] for s in repo.submitted] == [False]
    repo, result = run([msg("Please send a quote for 3 sarees")], None)
    assert result.held == 1, "a quote is a question about money: the standing rule of the automatic reply already holds it for the Owner (the new step is a second guard, with a log row)"


def test_switches_off_means_the_usual_reply_and_a_log_row_that_says_why() -> None:
    sor = SorRepo()
    repo, result = run([msg("please send photos of the maroon saree")], sor)
    assert (result.answered, result.held) == (1, 0) and sor.logged == [("photos", [], "not_sent", "type_off")]


def test_a_quote_request_is_held_for_the_owner_because_no_price_is_resolved_from_saved_prices() -> None:
    sor = SorRepo(on=("quote",))
    repo, result = run([msg("Can you send a quote for 3 sarees")], sor)
    assert (result.answered, result.held) == (0, 1) and [s[4] for s in repo.submitted] == [True]
    assert sor.logged == [("quote", [], "asked_you", "quote_needs_you")]


def test_money_in_the_request_holds_the_reply_and_is_logged_as_money() -> None:
    sor = SorRepo(on=("photos",))
    repo, result = run([msg("send photos and the best price please")], sor)
    assert result.held == 1 and sor.logged == [("photos", [], "asked_you", "money")]


def test_a_plain_photo_request_with_the_switch_on_sends_nothing_and_never_says_sent() -> None:
    sor = SorRepo(on=("photos", "catalogue"))
    repo, result = run([msg("please send photos of the maroon saree"), msg("send me your catalogue")], sor)
    assert result.answered == 2 and [s[4] for s in repo.submitted] == [False, False]
    assert sor.logged == [("photos", [], "not_sent", "nothing_to_send"), ("catalogue", [], "not_sent", "nothing_to_send")]
    assert not [row for row in sor.logged if row[2] in ("sent", "queued", "waiting_for_window")]


def test_the_gate_order_nothing_to_send_comes_before_the_daily_limit() -> None:
    sor = SorRepo(on=("photos",), sent=5)
    run([msg("please send photos of the sofa")], sor)
    assert sor.logged[-1][2:] == ("not_sent", "nothing_to_send"), "nothing is resolved to send, so the limit is moot; the order is the gate's (tests/test_send_on_request_gate.py)"


def test_an_ordinary_message_or_a_message_with_no_lead_is_not_looked_at() -> None:
    sor = SorRepo(on=("photos", "quote"))
    run([msg("Do you open on Sunday?"), msg("send a quote please", lead=None)], sor)
    assert sor.logged == []


def test_a_failing_read_or_log_leaves_the_reply_exactly_as_it_would_have_been() -> None:
    sor = SorRepo(on=("photos",))
    sor.fail = "settings"
    repo, result = run([msg("please send photos of the maroon saree")], sor)
    assert (result.answered, result.held, result.skipped) == (1, 0, 0) and sor.logged == [], "a read that fails: the usual reply"
    sor = SorRepo(on=("quote",))
    sor.fail = "log"
    repo, result = run([msg("Can you send a quote for 3 sarees")], sor)
    assert (result.held, result.skipped) == (1, 0), "a log that fails: the decision (held) still stands"


def test_a_refused_token_is_not_swallowed() -> None:
    sor = SorRepo(on=("quote",))
    sor.fail = "token"
    repo = FakeRepo([msg("Can you send a quote for 3 sarees")])
    with pytest.raises(TokenRejected):
        AutoReplyRunner(repo, FakeDrafter(DRAFT), send_on_request=SendOnRequestFlow(sor)).run("tok")  # type: ignore[arg-type]
