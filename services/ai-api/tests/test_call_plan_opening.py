"""The call-plan card's "The call starts" line is the opening the call really says (22 Dec 2026, staging call: the card showed a fixed "this is the AI assistant of ..." while the call, rightly, followed the workspace's
"Say 'AI assistant' when greeting", which was off). app/tasks/opening.py makes it with the live call's own function; the card shows nothing rather than a line the call does not say."""

# ruff: noqa: E501

from __future__ import annotations

import uuid
from types import SimpleNamespace
from typing import Any

import pytest

from app.opening import greeting
from app.tasks.opening import task_opening

TENANT = uuid.UUID(int=7)
# today's staging call 1 (22 Dec 2026, Telugu, business "Stack19", the AI mention off): its first sentence, from the call row's transcript
CALL_1_FIRST = "నమస్కారం అండీ, Stack19 నుంచి మాట్లాడుతున్నాం, ఒక్క నిమిషం మాట్లాడొచ్చా?"


class _Training:
    def __init__(self, doc: dict[str, Any] | None) -> None:
        self.doc = doc

    def get(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        return {"doc": self.doc}


def _runtime(doc: dict[str, Any] | None) -> Any:
    return SimpleNamespace(talk_training=_Training(doc), assistant_settings=None, packs=None, pack_registry=None)


def _off() -> dict[str, Any]:
    return {"say_ai_when_greeting": False, greeting.UNDERTAKING_KEY: {"at": "2026-12-08T10:00:00Z", "by": str(uuid.UUID(int=1)), "version": greeting.UNDERTAKING_VERSION}}


def _live_call_opening(doc: dict[str, Any] | None, language: str, business: str, template: str | None) -> str:
    """The opening as the live list call makes it, written out here on its own: plivo_tasks places kind "goal" with the template's job and the friendly/respectful task tone; voicelink_routes builds the OutboundCall;
    inbound_routes.phone_parts resolves the greeting setting for the call's job and speaks call_opening."""
    from app.telephony import tone as tone_mod
    from app.telephony.call_opening import call_opening
    from app.telephony.inbound_routes import OutboundCall
    from app.telephony.plivo_outbound import opening_for

    job = greeting.JOB_OF_TASK_TEMPLATE.get(template or "")
    tone = tone_mod.for_task_call(tone_mod.effective_tone(doc, tone_mod.DEFAULT_TONE)[0])
    outbound = OutboundCall(row_id=uuid.uuid4(), language=language, purpose="sales_followup", goal="Call the person.", opening_line=opening_for("goal", language, tone, source_tag=None), kind="goal", tone=tone, job=job)
    return call_opening(language, business=business, assistant=None, training=doc, say_ai=greeting.resolved_for_job(doc, outbound.job), outbound=outbound)


def test_the_mention_off_gives_exactly_the_first_sentence_of_todays_call() -> None:
    assert task_opening(_runtime(_off()), "t", TENANT, "Stack19", "te", None) == CALL_1_FIRST


def test_the_mention_on_says_ai_assistant_and_never_claims_a_person() -> None:
    for doc in (None, {"say_ai_when_greeting": True}, {"say_ai_when_greeting": False}):   # an "off" without the stored undertaking is read as ON
        for language in ("en", "te", "hi", "kn"):
            line = task_opening(_runtime(doc), "t", TENANT, "Stack19", language, None)
            assert line is not None and "AI" in line and "Stack19" in line, (doc, language, line)
    assert "AI" not in CALL_1_FIRST


def test_the_card_and_the_call_say_the_same_words() -> None:
    for doc in (None, _off(), {"say_ai_when_greeting": True}):
        for language in ("en", "te", "hi", "kn"):
            for template in (None, "custom", "call_new_leads", "reengage_old_leads", "confirm_appointments"):
                assert task_opening(_runtime(doc), "t", TENANT, "Padma Silks", language, template) == _live_call_opening(doc, language, "Padma Silks", template), (doc, language, template)


def test_a_jobs_own_word_decides_for_a_list_of_that_job() -> None:
    doc = {**_off(), "say_ai_when_greeting": True, "say_ai_by_job": {"speed_to_lead": "off"}}
    assert "AI" not in (task_opening(_runtime(doc), "t", TENANT, "Stack19", "en", "call_new_leads") or "AI")
    assert "AI" in (task_opening(_runtime(doc), "t", TENANT, "Stack19", "en", "custom") or "")


def test_an_unreadable_setting_gives_no_line_never_the_old_fixed_text(monkeypatch: pytest.MonkeyPatch) -> None:
    class Broken:
        def get(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
            raise RuntimeError("down")

    rt: Any = SimpleNamespace(talk_training=Broken(), assistant_settings=None, packs=None, pack_registry=None)
    line = task_opening(rt, "t", TENANT, "Stack19", "te", None)   # an unreadable setting is the default (ON), as on the live call
    assert line == task_opening(_runtime(None), "t", TENANT, "Stack19", "te", None)

    def boom(*a: Any, **k: Any) -> str:
        raise RuntimeError("no opening")

    monkeypatch.setattr("app.telephony.call_opening.call_opening", boom)
    assert task_opening(_runtime(None), "t", TENANT, "Stack19", "te", None) is None


def test_the_card_carries_the_given_opening_or_null() -> None:
    from app.turns.service import call_plan

    plan = SimpleNamespace(channel="call", goal="Call Ravi", questions=[], script_notes="Start: I am the AI assistant of Stack19.", follow_up=SimpleNamespace(kind="none"), contacts_total=1, contacts_sample=[], person_notes=None)
    task: Any = SimpleNamespace(id=uuid.uuid4(), status="planned", instruction="Call Ravi", language="te", template=None, plan=plan)
    card = call_plan(task, "te", "Stack19", [], CALL_1_FIRST)
    assert card is not None and card["opening_line"] == CALL_1_FIRST
    card = call_plan(task, "te", "Stack19", [])
    assert card is not None and card["opening_line"] is None, "no fixed text and never the model's notes"


def test_a_call_we_place_never_opens_with_the_talk_training_greeting_but_an_incoming_call_does() -> None:
    """Audit 4 (22 Dec 2026, planner): the trained greeting is for incoming calls ("welcome, how can I help"); a call we place says who we are and why we call. The card follows the call."""
    from app.telephony.call_opening import call_opening

    trained = "Welcome to {business}, how can I help you today?"
    doc = {"greeting": {"en": trained, "te": "స్వాగతం, {business} కి కాల్ చేసినందుకు థాంక్స్."}}
    for language in ("en", "te"):
        card = task_opening(_runtime(doc), "t", TENANT, "Padma Silks", language, None)
        plain = task_opening(_runtime(None), "t", TENANT, "Padma Silks", language, None)
        assert card is not None and card == plain, (language, card, plain)   # the greeting changes nothing on a call we place
        assert "how can I help" not in card and "స్వాగతం" not in card
        assert card == _live_call_opening(doc, language, "Padma Silks", None)
    incoming = call_opening("en", business="Padma Silks", assistant=None, training=doc, say_ai=True)
    assert "Welcome to Padma Silks, how can I help you today?" in incoming   # inbound unchanged: the trained greeting is spoken


def test_the_owners_own_test_call_still_opens_with_the_owners_line() -> None:
    from app.telephony.call_opening import call_opening

    doc = {"greeting": {"en": "Welcome to {business}, how can I help you today?"}}
    test_call = SimpleNamespace(goal="Check the new opening.", opening_line="Hello, this is the AI assistant of Padma Silks.", owner_test=True, kind="goal", tone="friendly")
    said = call_opening("en", business="Padma Silks", assistant=None, training=doc, say_ai=True, outbound=test_call)
    assert "how can I help" not in said and "Padma Silks" in said
