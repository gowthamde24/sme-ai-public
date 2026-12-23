"""The Calls page words (13 Nov 2026): a closed `status` and one `outcome_sentence` made only from closed words; nothing a customer said or a model wrote."""

# ruff: noqa: E501

from __future__ import annotations

import pytest

from app.telephony import call_words
from app.telephony.service import shape

NOW = __import__("datetime").datetime(2026, 11, 13, 12, 0, tzinfo=__import__("datetime").UTC)


def row(**over: object) -> dict[str, object]:
    return {"id": "11111111-1111-4111-8111-111111111111", "direction": "inbound", "state": "completed", "created_at": "2026-11-13T09:00:00+00:00", "ended_at": "2026-11-13T09:02:00+00:00", "duration_s": 120, **over}


@pytest.mark.parametrize(
    ("over", "status", "sentence"),
    [
        ({"category": "visit_booked", "outcome": "positive", "visit_linked": True}, "completed", "Visit booked"),
        ({"category": "visit_booked", "outcome": "positive"}, "completed", "Visit asked for"),
        ({"category": "visit_booked", "outcome": "positive", "visit_linked": False}, "completed", "Visit asked for"),
        ({"category": "interested"}, "completed", "Interested; wants to know more"),
        ({"category": "do_not_call"}, "completed", "Asked us not to call again"),
        ({"outcome": "positive"}, "completed", "The call went well"),
        ({"outcome": "unclear"}, "completed", "No clear result"),
        ({}, "completed", "Call finished"),
        ({"end_reason": "handover", "category": "interested"}, "asked_person", "Asked for a person: call them back"),
        ({"end_reason": "handover", "handled_at": "2026-11-13T10:00:00+00:00"}, "asked_person", "Asked for a person: called back"),
        ({"handled_at": "2026-11-13T10:00:00+00:00"}, "completed", "Call finished"),
        ({"category": "interested", "handled_at": "2026-11-13T10:00:00+00:00"}, "completed", "Interested; wants to know more"),
        ({"state": "no_answer"}, "no_answer", "No answer"),
        ({"state": "busy"}, "no_answer", "The line was busy"),
        ({"state": "voicemail"}, "no_answer", "Went to voicemail"),
        ({"state": "failed", "outcome": "failed"}, "no_answer", "The call did not connect"),
        ({"state": "refused", "refuse_reason": "blocked_caller"}, "spam", "Blocked caller"),
        ({"state": "refused", "refuse_reason": "outside_hours"}, "rejected", "Not called: outside calling hours"),
        ({"state": "refused", "refuse_reason": "something_new"}, "rejected", "The call was not placed"),
        ({"state": "cancelled"}, "rejected", "Cancelled before it was placed"),
    ],
)
def test_status_and_sentence(over: dict[str, object], status: str, sentence: str) -> None:
    r = row(**over)
    assert call_words.status_of(r, False) == status and call_words.sentence_of(r, False) == sentence


def test_a_live_call_is_live_and_talking_now_whatever_else_the_row_says() -> None:
    r = row(state="in_progress", category="visit_booked")
    assert call_words.status_of(r, True) == "live" and call_words.sentence_of(r, True) == "Talking now"


def test_the_sentence_never_carries_what_was_said_or_a_name_or_a_number() -> None:
    r = row(summary="Ravi Kumar +91 98765 43210 wants 12 sarees for Rs 48,000", captured={"name": "Ravi"}, category="interested")
    assert call_words.sentence_of(r, False) == "Interested; wants to know more"
    for words in (*call_words.CATEGORY_SENTENCE.values(), *call_words.OUTCOME_SENTENCE.values(), *call_words.STATE_SENTENCE.values(), *call_words.REFUSED_SENTENCE.values()):
        assert not any(ch.isdigit() for ch in words), words


def test_the_list_row_carries_both_new_fields() -> None:
    shaped = shape(row(category="visit_booked", visit_linked=True), NOW)
    assert shaped["status"] == "completed" and shaped["outcome_sentence"] == "Visit booked"


def test_every_row_carries_a_closed_code_next_to_its_english_sentence() -> None:
    cases = [
        (row(state="in_progress"), True, "live", "Talking now"),
        (row(state="refused", refuse_reason="billing_blocked", ended_at=NOW), False, "refused_billing_blocked", call_words.REFUSED_SENTENCE["billing_blocked"]),
        (row(state="no_answer", ended_at=NOW), False, "state_no_answer", "No answer"),
        (row(state="completed", end_reason="handover", ended_at=NOW), False, "asked_person", "Asked for a person: call them back"),
        (row(state="completed", end_reason="handover", handled_at=NOW, ended_at=NOW), False, "asked_person_done", "Asked for a person: called back"),
        (row(duration_s=7, answered_at=NOW, caller_spoke=False, outcome="unclear"), False, "cut_short", "Ended early"),
        (row(duration_s=2, answered_at=NOW, category="visit_booked"), False, "quick_hangup", "Hung up at once"),
        (row(duration_s=2, answered_at=NOW, category="do_not_call"), False, "category_do_not_call", call_words.CATEGORY_SENTENCE["do_not_call"]),
        (row(duration_s=2, answered_at=NOW, category="wrong_number"), False, "category_wrong_number", call_words.CATEGORY_SENTENCE["wrong_number"]),
        (row(duration_s=3, answered_at=NOW, category="call_back_later"), False, "category_call_back_later", call_words.CATEGORY_SENTENCE["call_back_later"]),
        (row(category="visit_booked", visit_linked=True), False, "category_visit_booked", "Visit booked"),
        (row(category="visit_booked"), False, "visit_asked", "Visit asked for"),
        (row(category=None, outcome="positive"), False, "outcome_positive", "The call went well"),
        (row(category=None, outcome=None), False, "finished", "Call finished"),
    ]
    for r, live, code, sentence in cases:
        assert call_words.code_of(r, live) == code and call_words.sentence_of(r, live) == sentence, code
    shaped = shape(row(category="visit_booked", visit_linked=True), NOW)
    assert shaped["outcome_code"] == "category_visit_booked" and shaped["outcome_sentence"] == "Visit booked"
    assert shaped["outcome_code"] in call_words.all_codes()
    asked = shape(row(category="visit_booked"), NOW)
    assert asked["outcome_code"] == "visit_asked" and asked["outcome_sentence"] == "Visit asked for" and asked["outcome_code"] in call_words.all_codes()


def test_the_list_of_codes_and_the_sentences_agree() -> None:
    codes = set(call_words.all_codes())
    for table, prefix in ((call_words.CATEGORY_SENTENCE, "category_"), (call_words.OUTCOME_SENTENCE, "outcome_"), (call_words.STATE_SENTENCE, "state_"), (call_words.REFUSED_SENTENCE, "refused_")):
        assert {prefix + k for k in table} <= codes
    assert {"live", "refused", "quick_hangup", "cut_short", "asked_person", "asked_person_done", "finished", "visit_asked"} <= codes and "handover" not in codes
    assert len(codes) == len(call_words.all_codes())


def test_ended_early_needs_every_sign_of_it() -> None:
    """1 Dec 2026: calls cut a second after the answer read as Completed with "No clear result"."""
    cut = row(duration_s=7, answered_at=NOW, caller_spoke=False, outcome="unclear")
    assert call_words.status_of(cut, False) == "cut_short"
    for change in ({"caller_spoke": True}, {"caller_spoke": None}, {"duration_s": 10}, {"duration_s": None}, {"answered_at": None}, {"category": "do_not_call"}, {"state": "in_progress"}):
        assert call_words.status_of({**cut, **change}, False) != "cut_short", change
    without = {k: v for k, v in cut.items() if k != "caller_spoke"}
    assert call_words.status_of(without, False) == "completed", "a database without the new field never calls a call cut short"
    assert call_words.status_of({**cut, "end_reason": "handover"}, False) == "asked_person", "asking for a person comes first"
    assert "hung" not in call_words.sentence_of(cut, False).lower()


def test_a_quick_hang_up_is_labelled_but_its_status_and_counts_are_unchanged() -> None:
    """Audit 22 Dec, item 18: a 2-second answered call read "Spoke" / "Visit booked". Now "Hung up at once"; `status` still mirrors app.phone_call_status."""
    quick = row(duration_s=2, answered_at=NOW, category="visit_booked", outcome="positive")
    assert call_words.quick_hangup(quick) and call_words.code_of(quick, False) == "quick_hangup" and call_words.sentence_of(quick, False) == "Hung up at once"
    assert call_words.status_of(quick, False) == "completed"
    for change in ({"duration_s": 5}, {"duration_s": None}, {"answered_at": None}, {"state": "no_answer"}, {"end_reason": "handover"}, {"duration_s": True}):
        assert not call_words.quick_hangup({**quick, **change}), change
    shaped = shape(quick, NOW)
    assert shaped["quick_hangup"] is True and shaped["test_call"] is False and shaped["outcome_code"] == "quick_hangup"
    assert shape(row(sandbox=True), NOW)["test_call"] is True and shape(row(sandbox=True), NOW)["quick_hangup"] is False
    assert shape(row(simulated=True), NOW)["test_call"] is True, "a simulated (demo) call is a test call too"
