"""A promised follow-up becomes a to-do (1 Dec 2026): an incoming call is marked when the caller
asked to be called back, or the assistant said somebody would find out. Only code sets the mark."""

from __future__ import annotations

import asyncio
import uuid
from datetime import UTC, datetime
from typing import Any, cast

import pytest

from app.talk_training.guard import GuardedTts
from app.telephony import persona, promises
from app.telephony.inbound_store import CallRow, InboundStore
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


class _Voice:
    sample_rate = 24000

    def __init__(self) -> None:
        self.said: list[str] = []

    def stream(self, text: str, language: str) -> Any:
        self.said.append(text)

        async def audio() -> Any:
            yield b"\x00\x00"

        return audio()


def _speak(gate: Any, line: str, **kw: Any) -> tuple[list[str], list[str]]:
    voice, order = _Voice(), []
    tts = GuardedTts(voice, [], **kw)
    if gate is not None:
        async def noted() -> bool:
            order.append("gate" if not voice.said else "gate-after-speaking")
            return bool(await gate())

        tts.follow_up_gate = noted

    async def go() -> None:
        async for _ in tts.stream(line, "en"):
            pass

    asyncio.run(go())
    return voice.said, order


async def _yes() -> bool:
    return True


async def _no() -> bool:
    return False


async def _broken() -> bool:
    raise TimeoutError


PROMISE = "I'll check with the owner and get back to you."


def test_a_promise_is_spoken_only_after_it_is_written_down() -> None:
    said, order = _speak(_yes, PROMISE)
    assert said == [PROMISE] and order == ["gate"], "written first, spoken second"


@pytest.mark.parametrize("gate", [_no, _broken])
def test_when_it_cannot_be_written_no_promise_is_spoken(gate: Any) -> None:
    said, _ = _speak(gate, PROMISE)
    assert said == ["I can't arrange that on this call."]
    assert not promises.follow_up_promised(said)


def test_every_languages_hand_over_line_waits_for_the_writing_too() -> None:
    for language, line in persona.HANDOVER_ACK.items():
        assert promises.follow_up_promised([line]), language


def test_an_ordinary_line_does_not_wait() -> None:
    said, order = _speak(_no, "That saree is two thousand rupees.")
    assert said == ["That saree is two thousand rupees."] and order == []


class _Rows:
    def __init__(self, answer: Any) -> None:
        self.answer = answer
        self.asked: list[tuple[str, dict[str, Any]]] = []

    def _call(self, name: str, args: dict[str, Any]) -> Any:
        self.asked.append((name, args))
        return self.answer


@pytest.mark.parametrize(("answer", "written"), [
    ({"recorded": True}, True), ({"recorded": False}, False), ({}, False), (None, False),
])
def test_only_the_databases_yes_counts_as_written(answer: Any, written: bool) -> None:
    rows = _Rows(answer)
    row = CallRow(cast(Any, rows), uuid.UUID(int=1))
    rows.record_follow_up = lambda t, c, w: InboundStore.record_follow_up(  # type: ignore[attr-defined]
        cast(Any, rows), t, c, w)
    assert row.record_follow_up(uuid.UUID(int=2), "question") is written
    assert rows.asked[0][0] == "phone_follow_up_record"


@pytest.mark.parametrize("line", [
    "The team will let you know the price.", "I'll ask the owner and tell you.",
    "owner గారిని అడిగి చెప్తాం అండీ.", "మా టీమ్ మీకు తిరిగి చేస్తుంది.", "हमारी टीम आपको बताएगी।",
    "ನಮ್ಮ ಟೀಮ್ ನಿಮಗೆ ತಿಳಿಸುತ್ತಾರೆ.", "எங்க டீம்ல இருந்து சொல்லுவாங்க.",
    "ഞങ്ങളുടെ ടീം അറിയിക്കും.", "आमची टीम तुम्हाला कळवेल.",
    "I don't have that here, but the team will call you back.",
])
def test_what_is_said_about_somebody_finding_out_or_calling_is_a_follow_up(line: str) -> None:
    assert promises.follow_up_promised([line])


@pytest.mark.parametrize("line", [
    "Please call again during working hours.", "We will not call you again.",
    "We won't call you again.", "I can't ask them and tell you.",
    "The team will never call this number.", "हमारी टीम कॉल नहीं करेगी।",
    "மறுபடி கால் பண்ணுங்க.", "വീണ്ടും വിളിക്കൂ.", "पुन्हा कॉल करा.",
    "We are open from ten to eight.",
])
def test_an_opt_out_a_request_or_a_plain_fact_is_not_a_follow_up(line: str) -> None:
    assert not promises.follow_up_promised([line])


@pytest.mark.parametrize("language", sorted(persona.STOP_ACK))
def test_the_goodbye_after_do_not_call_never_makes_a_to_do(language: str) -> None:
    assert not promises.follow_up_promised([persona.STOP_ACK[language]])


@pytest.mark.parametrize("language", sorted(persona.HANDOVER_ACK))
def test_when_a_hand_over_cannot_be_written_the_true_line_is_in_the_calls_language(
    language: str,
) -> None:
    line = promises.safe_line(language, "friendly")
    assert not promises.follow_up_promised([line])
    assert (line == promises.SAFE_EN) is (language == "en")
