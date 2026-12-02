"""Gathering the facts (send-on-request step 2) with fakes: a failing or odd read can only make the gate send LESS."""

# ruff: noqa: E501

from __future__ import annotations

import uuid
from typing import Any

import pytest

from app.send_on_request.facts import ConversationState, Found, WorkspaceSettings, facts_for
from app.send_on_request.gate import KINDS, Decision, decide

T, L = uuid.uuid4(), uuid.uuid4()
ALL_ON = {k: True for k in KINDS}


class Fake:
    def __init__(self, **over: Any) -> None:
        self.s = over.get("settings", WorkspaceSettings(switches=ALL_ON, daily_limit=5, sending_connected=True))  # type: ignore[arg-type]
        self.c = over.get("conversation", ConversationState(stopped=False, has_permission=True, window_open=True))
        self.n = over.get("sent", 0)
        self.f = over.get("found", Found(count=6, is_theirs=True, wholly_from_saved_prices=True))
        self.broken: set[str] = set(over.get("broken", ()))

    def _go(self, name: str, value: Any) -> Any:
        if name in self.broken:
            raise RuntimeError("down")
        return value

    def settings(self, tenant: uuid.UUID) -> Any:
        return self._go("settings", self.s)

    def conversation(self, tenant: uuid.UUID, lead: uuid.UUID) -> Any:
        return self._go("conversation", self.c)

    def sent_today(self, tenant: uuid.UUID, lead: uuid.UUID) -> Any:
        return self._go("sent_today", self.n)

    def found(self, tenant: uuid.UUID, lead: uuid.UUID, kind: str, text: str) -> Any:
        return self._go("found", self.f)


def run(fake: Fake, kind: str = "photos", text: str = "send photos please", **kw: Any) -> Decision:
    return decide(facts_for(fake, T, L, kind, text, **kw))   # type: ignore[arg-type]


def test_everything_in_order_sends() -> None:
    assert run(Fake()) == Decision("sent", None, 4)
    for kind in ("catalogue", "booking_details", "quote"):
        assert run(Fake(), kind).outcome == "sent", kind


@pytest.mark.parametrize("broken", ["settings", "conversation", "sent_today", "found"])
def test_a_failing_read_never_becomes_a_send(broken: str) -> None:
    for kind in KINDS:
        got = run(Fake(broken={broken}), kind)
        assert got.outcome in ("not_sent", "asked_you"), (broken, kind)   # a quote that could not be read goes to the Owner; nothing is ever sent
        assert got.outcome != "sent" and got.outcome != "queued"  # type: ignore[comparison-overlap]


@pytest.mark.parametrize("bad", [None, "yes", 3.5, {}])
def test_an_unusable_answer_never_becomes_a_send(bad: Any) -> None:
    for slot in ("settings", "conversation", "sent", "found"):
        assert run(Fake(**{slot: bad})).outcome == "not_sent", (slot, bad)


def test_each_fact_reaches_the_gate() -> None:
    assert run(Fake(settings=WorkspaceSettings(switches={"photos": False}, sending_connected=True))).reason == "type_off"
    assert run(Fake(settings=WorkspaceSettings(switches={}, sending_connected=True))).reason == "type_off", "a switch that is not saved is OFF"
    assert run(Fake(settings=WorkspaceSettings(switches=ALL_ON, sending_connected=False))).reason == "not_connected"  # type: ignore[arg-type]
    assert run(Fake(conversation=ConversationState(stopped=True, has_permission=True, window_open=True))).reason == "stopped"
    assert run(Fake(conversation=ConversationState(stopped=False, has_permission=False, window_open=True))).reason == "no_permission"
    assert run(Fake(conversation=ConversationState(stopped=False, has_permission=True, window_open=False, template_approved=True))).outcome == "queued"
    assert run(Fake(conversation=ConversationState(stopped=False, has_permission=True, window_open=False))).reason == "window_closed"
    assert run(Fake(sent=5)).reason == "daily_limit"
    assert run(Fake(settings=WorkspaceSettings(switches=ALL_ON, daily_limit=1, sending_connected=True), sent=1)).reason == "daily_limit"  # type: ignore[arg-type]
    assert run(Fake(found=Found(count=0))).reason == "nothing_to_send"
    assert run(Fake(found=Found(count=1, is_theirs=False)), "booking_details", "my booking details").reason == "not_their_booking"
    assert run(Fake(found=Found(count=3, wholly_from_saved_prices=False)), "quote", "send quote").reason == "quote_needs_you"


def test_a_quote_is_trusted_only_for_a_quote_and_a_booking_only_for_a_booking() -> None:
    f = facts_for(Fake(found=Found(count=3, is_theirs=False, wholly_from_saved_prices=True)), T, L, "photos", "photos please")
    assert f.quote_wholly_from_saved_prices is False and f.booking_is_theirs is True
    g = facts_for(Fake(found=Found(count=3, is_theirs=True, wholly_from_saved_prices=True)), T, L, "booking_details", "my booking details")
    assert g.quote_wholly_from_saved_prices is False and g.booking_is_theirs is True


def test_the_employee_switch_and_money_still_stop_it() -> None:
    assert run(Fake(), employee_may_send_media=False).reason == "type_off"
    assert run(Fake(), "catalogue", "send catalogue", employee_may_send_media=False).reason == "type_off"
    assert run(Fake(), "quote", "send quote", employee_may_send_media=False).outcome == "sent"
    assert run(Fake(), text="send photos and the last price").reason == "money"


def test_no_negative_count_or_limit_gets_through() -> None:
    f = facts_for(Fake(found=Found(count=-3), sent=-5), T, L, "photos", "photos please")
    assert f.items_found == 0 and f.sent_today_to_them == 0
