"""A promised follow-up becomes a to-do (1 Dec 2026): an incoming call is marked when the caller
asked to be called back, or the assistant said somebody would find out. Only code sets the mark."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import pytest

from app.telephony import promises
from app.telephony.outcome import CallOutcome, mark_follow_up
from app.today.models import NeedsYouItem
from app.today.service import _summary

SAYS_SO = [
    "team ని అడిగి చెప్తాం అండీ.", "owner గారిని అడిగి చెప్తాం.", "అది కనుక్కుని చెప్తాను అండీ.",
    "I'll check with the owner and get back to you.", "We will let you know.",
    "Someone from our team will call you back soon.", "मैं पूछकर बताऊँगी।",
    "ನಾನು ಕೇಳಿ ಹೇಳ್ತೀನಿ.", "கேட்டு சொல்கிறேன்.",
]
SAYS_NOTHING = [
    "That saree is two thousand rupees.", "ఆ వివరం నా దగ్గర లేదండీ.", "Do you want to visit?",
    "అది నేను చెప్పలేను అండీ.", "Okay, thank you. Bye!",
]


@pytest.mark.parametrize("line", SAYS_SO)
def test_a_spoken_promise_to_find_out_or_call_is_heard(line: str) -> None:
    assert promises.follow_up_promised([line]), line


@pytest.mark.parametrize("line", SAYS_NOTHING)
def test_an_ordinary_line_is_not_a_promise(line: str) -> None:
    assert not promises.follow_up_promised([line]), line


def _result(**kw: Any) -> CallOutcome:
    base: dict[str, Any] = {"transcript": [{"who": "caller", "text": "price?"},
                                           {"who": "assistant", "text": "We will let you know."}]}
    base.update(kw)
    return CallOutcome("completed", base.pop("end_reason", "goodbye"), "unclear",
                       base.pop("category", None), **base)


def test_the_mark_says_why() -> None:
    assert mark_follow_up(_result(), "inbound").captured["follow_up"] == "question"
    asked = _result(category="call_back_later", transcript=[])
    assert mark_follow_up(asked, "inbound").captured["follow_up"] == "asked_to_be_called"
    timed = _result(callback_at=datetime(2026, 12, 2, 12, 30, tzinfo=UTC), transcript=[])
    assert mark_follow_up(timed, "inbound").captured["follow_up"] == "asked_to_be_called"


@pytest.mark.parametrize("change", [
    {"do_not_call": True}, {"category": "do_not_call"}, {"handover": True},
    {"captured": {"visit_at": "2026-12-02T10:00:00+05:30"}}, {"transcript": []},
    {"transcript": [{"who": "caller", "text": "I will let you know."}]},
])
def test_no_mark_where_there_is_nothing_owed_or_today_has_its_own_item(
    change: dict[str, Any]
) -> None:
    assert "follow_up" not in mark_follow_up(_result(**change), "inbound").captured


def test_an_outgoing_call_is_not_marked_and_the_summary_model_cannot_set_the_mark() -> None:
    assert "follow_up" not in mark_follow_up(_result(), "outbound").captured
    invented = _result(transcript=[], captured={"follow_up": "question", "area": "x"})
    assert mark_follow_up(invented, "inbound").captured == {"area": "x"}


def test_today_says_it_in_one_sentence() -> None:
    asked = _summary("follow_up_owed", "asked_to_be_called|2026-12-02T12:30:00+00:00", None)
    assert "asked to be called back" in asked and "they said" in asked and "mark it done" in asked
    assert "they said" not in _summary("follow_up_owed", "asked_to_be_called|", None)
    assert "find out" in _summary("follow_up_owed", "question|", None)
    assert "follow_up_owed" in str(NeedsYouItem.model_fields["kind"].annotation)
