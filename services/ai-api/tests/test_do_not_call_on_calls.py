"""What a person says on a call is heard and RECORDED (30 Nov 2026): a real transcript where the
speech-to-text turned "do not call again" into "call again", the one confirm question, the
assistant's own promise, the record, and that a refusal never becomes "call back later"."""

from __future__ import annotations

import asyncio
import uuid
from typing import Any

import pytest

from app.conversation.fakes import FakeLlm
from app.telephony import outcome, persona, triggers
from app.telephony.inbound_routes import _do_not_call_recorder
from app.telephony.phone_llm import PhoneLlm

# the owner said "don't call again"; this is what the recogniser wrote
REAL = "నాకేవి వద్దండి, మళ్ళీ కాల్ చేయండి"

STOP = [
    REAL, "మళ్ళీ కాల్ చేయొద్దు", "నాకు వద్దు, మళ్ళీ call చేయొద్దు.", "నాకేమీ వద్దు, call చేయకండి",
    "don't call me again", "I'm not interested, don't phone", "not interested. call",
    "मुझे कुछ नहीं चाहिए, कॉल मत करो", "मुझे नहीं चाहिए, फोन करना", "ನನಗೆ ಬೇಡ, ಕಾಲ್ ಮಾಡಿ",
    "ಕಾಲ್ ಮಾಡಬೇಡಿ", "எனக்கு வேண்டாம், கால் பண்ணுங்க", "கால் பண்ணாதீங்க",
    "എനിക്ക് വേണ്ട, ഫോൺ ചെയ്യൂ", "വിളിക്കരുത്", "मला नको, कॉल करा", "कॉल करू नका",
]
UNSURE = [
    "WhatsApp వద్దు, call చేయండి", "photos వద్దు call చేయండి", "no need of photos, call me",
    "SMS नहीं चाहिए, कॉल करना", "मला नको आता, तुम्ही नंतर कॉल करा",
    "నాకేమీ వద్దు, తర్వాత call చేయండి",
]
NEITHER = [
    "నాకు వద్దు", "ఇప్పుడు వద్దు", "Busy గా ఉన్నాను, తర్వాత call చేయండి.",
    "ఇప్పుడు call చేయద్దు, తర్వాత చేయండి", "call me tomorrow", "please call me back",
    "not today, call me tomorrow", "कल कॉल कीजिए", "ನಾಳೆ ಕಾಲ್ ಮಾಡಿ", "price ఎంత?",
    "రేపు call చేయండి", "yes, you can call me",
]


@pytest.mark.parametrize("said", STOP)
def test_these_mean_do_not_call(said: str) -> None:
    assert triggers.refusal_kind(said) == "stop" and triggers.stop_requested(said), said


def test_a_mix_is_asked_about_and_ordinary_talk_is_neither() -> None:
    assert [s for s in UNSURE if triggers.refusal_kind(s) not in ("unsure", None)] == []
    assert triggers.refusal_kind(UNSURE[0]) == "unsure"
    assert [s for s in NEITHER if triggers.refusal_kind(s) is not None] == []


def test_the_answer_to_the_one_question() -> None:
    for yes in ("అవును", "అవునండీ, వద్దు", "yes", "हाँ", "ಹೌದು", "ஆமா", "അതെ", "హా వద్దు"):
        assert triggers.confirm_answer(yes) == "stop", yes
    for call in ("call చేయండి", "no, you can call", "कॉल कीजिए", "ಕಾಲ್ ಮಾಡಿ"):
        assert triggers.confirm_answer(call) == "call_ok", call
    for unclear in ("ఏంటి?", "hello", "price ఎంత"):
        assert triggers.confirm_answer(unclear) == "unsure", unclear


PLEASE_CALL = [
    "no, please do call",
    "please call, bye",
    "no no, call me tomorrow",
    "you can still call me",
    "call me when you have new stock",
    "give me a call",
    "నో, కాల్ చేయండి",
    "తర్వాత ఫోన్ చేయొచ్చు",
    "కాల్ చేయండీ",
    "नहीं नहीं, फ़ोन कीजिए",
    "कॉल ज़रूर कीजिएगा",
    "फोन कर सकते हैं",
    "ಇಲ್ಲ, ಕಾಲ್ ಮಾಡಿ",
    "ದಯವಿಟ್ಟು ಫೋನ್ ಮಾಡಿ",
    "ಕರೆ ಮಾಡಬಹುದು",
]
NOT_PLEASE_CALL = [
    *STOP,
    *UNSURE[:4],
    "please do not call",
    "please don't call me",
    "please do not phone me",
    "please do never call",
    "why do you call me",
    "you call me every day",
    "if you call me again I will complain",
    "call nahi karo",
    "ಯಾಕೆ ಕಾಲ್ ಮಾಡಿದ್ದೀರಿ",
    "ఎందుకు కాల్ చేయండి",
]


@pytest.mark.parametrize("said", PLEASE_CALL)
def test_please_call_in_its_usual_forms(said: str) -> None:
    assert triggers.wants_call(said) and triggers.confirm_answer(said) == "call_ok", said
    assert triggers.refusal_kind(said) is None, said


@pytest.mark.parametrize("said", NOT_PLEASE_CALL)
def test_a_refusal_or_a_complaint_is_never_please_call(said: str) -> None:
    assert not triggers.wants_call(said), said


def _call(model: str, *turns: str) -> tuple[list[str], list[str], PhoneLlm]:
    events: list[str] = []
    llm = PhoneLlm(FakeLlm((model,)), "B", lambda: "te", on_event=events.append)

    async def run() -> list[str]:
        said: list[str] = []
        history: list[dict[str, str]] = []
        for turn in turns:
            history.append({"role": "user", "content": turn})
            reply = "".join([p async for p in llm.stream("s", history, "m")])
            history.append({"role": "assistant", "content": reply})
            said.append(reply)
        return said

    return asyncio.run(run()), events, llm


def test_the_real_transcript_ends_as_do_not_call_with_the_unconditional_reply() -> None:
    said, events, _ = _call("model words", REAL)
    assert said == [persona.STOP_ACK["te"]] and events == ["stop"]
    assert "చేయం" in said[0] and "if" not in said[0].lower()


def test_a_mix_is_asked_once_then_the_safe_side_wins() -> None:
    said, events, llm = _call("సరే అండీ.", UNSURE[0], "అవును")
    assert said == [persona.DNC_CONFIRM["te"], persona.STOP_ACK["te"]] and events == ["stop"]
    said, events, _ = _call("సరే అండీ.", UNSURE[0], "ఏంటి?")
    assert events == ["stop_unsure"] and said[1] == persona.STOP_ACK["te"]
    said, events, llm = _call("సరే అండీ, call చేస్తారు.", UNSURE[0], "call చేయండి")
    assert events == [] and said[1] == "సరే అండీ, call చేస్తారు." and not llm.awaiting_confirm
    _, events, llm = _call("x", UNSURE[0])
    assert events == [] and llm.awaiting_confirm, "unanswered: the call's end records it"


@pytest.mark.parametrize("promise", [
    "సారీ అండీ, మళ్ళీ call చేయం.", "Okay, we will not call you again.", "Sorry, we won't call you.",
    "जी, हम दोबारा कॉल नहीं करेंगे।", "ಸರಿ, ಮತ್ತೆ ಕಾಲ್ ಮಾಡಲ್ಲ.", "சரி, மறுபடி கால் பண்ண மாட்டோம்.",
    "ശരി, ഇനി വിളിക്കില്ല.", "ठीक आहे, आम्ही पुन्हा कॉल करणार नाही.",
])
def test_what_the_assistant_promises_is_what_is_recorded(promise: str) -> None:
    assert triggers.says_wont_call(promise), promise
    _, events, _ = _call(promise, "hmm okay then")
    assert events == ["stop"], promise


def test_ordinary_replies_promise_nothing() -> None:
    for reply in (
        "సరే అండీ, team call చేస్తారు.", "We will call you tomorrow.", "हम कल कॉल करेंगे।",
        persona.DNC_CONFIRM["te"], persona.DNC_CONFIRM["en"], "మీకు ఇప్పుడు call చేయమంటారా?",
    ):
        assert not triggers.says_wont_call(reply), reply


def test_the_record_never_turns_a_refusal_into_a_call_back() -> None:
    lines = [{"who": "caller", "text": REAL}]
    clear = outcome.deterministic(
        answered=True, transcript=lines, end_reason="goodbye", voicemail=False,
        stop_requested=True, handover=False)
    unsure = outcome.deterministic(
        answered=True, transcript=lines, end_reason="silence", voicemail=False,
        stop_requested=False, handover=False, stop_unsure=True)
    for got in (clear, unsure):
        assert got.do_not_call and got.category == "do_not_call" and got.callback_at is None
    assert unsure.do_not_call_unsure and not clear.do_not_call_unsure
    # the after-call reader says "do not call" (the line heard nothing): recorded, and its call
    # back time is thrown away
    plain = outcome.deterministic(
        answered=True, transcript=lines, end_reason="goodbye", voicemail=False,
        stop_requested=False, handover=False)
    model = FakeLlm(('{"summary": "refused", "outcome": "negative", "category": "do_not_call",'
                     ' "callback_at": "2026-12-01T10:00:00+05:30"}',))
    read = asyncio.run(outcome.from_model(model, "m", plain, "te", "2026-11-30"))
    assert read.do_not_call and read.callback_at is None


class _Store:
    def __init__(self) -> None:
        self.recorded: list[tuple[Any, ...]] = []

    def do_not_call(self, *args: Any) -> dict[str, Any]:
        self.recorded.append(args)
        return {"recorded": True}


def test_the_number_of_the_person_goes_to_the_list_and_a_hidden_one_is_said_loudly(
    caplog: pytest.LogCaptureFixture,
) -> None:
    store = _Store()
    ring = type("R", (), {"keys_of": lambda self, e, p: ({"version": 1, "phone": "ab"}, {})})()
    service: Any = type("S", (), {"store": store, "key_ring": ring})()
    tenant, call = uuid.uuid4(), uuid.uuid4()
    result: Any = type("O", (), {"do_not_call_unsure": True})()
    asyncio.run(_do_not_call_recorder(service, tenant, "+919000000001", False)(result, call))
    assert store.recorded == [
        (tenant, call, "+919000000001", {"version": 1, "phone": "ab"}, True)]
    for number, hidden in (("", False), ("+919000000001", True)):
        asyncio.run(_do_not_call_recorder(service, tenant, number, hidden)(result, call))
    assert len(store.recorded) == 1 and "not_recorded" in caplog.text
    assert "+919000000001" not in caplog.text
