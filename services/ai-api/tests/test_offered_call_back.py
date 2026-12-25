"""A call back that is only offered is a to-do unless the caller refuses it (the exam and the review of 25 Dec 2026): one to-do too many is fine, one too few is not."""

# ruff: noqa: E501
from __future__ import annotations

import pytest

from app.telephony import outcome, promises


def _follow_up(offer: str, answer: str) -> str | None:
    said = [{"who": "caller", "text": "hello"}, {"who": "assistant", "text": offer}, {"who": "caller", "text": answer}]
    return outcome.mark_follow_up(outcome.CallOutcome("completed", "goodbye", "unclear", None, transcript=said), "inbound").captured.get("follow_up")


@pytest.mark.parametrize(("offer", "yes", "no"), [
    ("I still can't tell which one you mean. Shall the owner call you back about it?", "Yes please.", "No, it's fine."),
    ("Would you like the owner to call you back?", "Okay.", "No thanks."),
    ("Owner గారు మీకు కాల్ చేయమంటారా?", "సరే అండీ.", "వద్దు అండీ."),
    ("क्या owner जी आपको इस बारे में call करें?", "जी हाँ।", "जी नहीं।"),
    ("ಓನರ್ ನಿಮಗೆ ಕಾಲ್ ಮಾಡಬೇಕಾ?", "ಹೌದು, ಮಾಡಿ.", "ಬೇಡ."),
])
def test_an_offer_is_a_to_do_unless_it_is_refused(offer: str, yes: str, no: str) -> None:
    assert not promises.follow_up_promised([offer])
    assert _follow_up(offer, yes) == "question" and _follow_up(offer, no) is None and _follow_up(offer, "") == "question"


@pytest.mark.parametrize("line", [
    "The owner will call you back, okay?", "The owner will call you back, is this the right number?", "Shall I note it? The owner will call you back.", "The owner will call you back. Can you tell me your name?",
])
def test_a_promise_beside_a_question_is_still_one(line: str) -> None:
    assert promises.follow_up_promised([line])


def test_a_yes_to_another_question_is_none() -> None:
    assert _follow_up("Shall I tell you the price?", "Yes.") is None and _follow_up("Would you like to call us tomorrow?", "Yes.") is None


@pytest.mark.parametrize("answer", ["Sure.", "Go ahead.", "Of course.", "Call me.", "Tomorrow morning please.", "Yes, no problem.", "కాల్ చేయండి.", "హా చేయండి.", "बिल्कुल।", "हाँ कर दीजिए।", "ಆಯ್ತು.", "ಸರಿ ಮಾಡಿ.", "What time do you close?"])
def test_any_answer_that_is_no_refusal_keeps_the_call_back(answer: str) -> None:
    assert _follow_up("Shall the owner call you back about it?", answer) == "question"


def test_an_offer_followed_by_another_question_or_a_late_yes_still_counts() -> None:
    assert _follow_up("Shall the owner call you back? What is your name?", "Test Ravi.") == "question"
    said = [{"who": "assistant", "text": "Shall the owner call you back?"}, {"who": "caller", "text": "One minute."}, {"who": "assistant", "text": "Sure."}, {"who": "caller", "text": "Yes, call me."}]
    assert promises.offer_accepted(said)


@pytest.mark.parametrize("line", ["Nobody called me back, you promised yesterday!", "The parcel arrived damaged.", "साड़ी खराब निकली।", "आपकी service बहुत खराब है।"])
def test_these_complaints_are_not_lost(line: str) -> None:
    out = outcome.mark_follow_up(outcome.CallOutcome("completed", "goodbye", "unclear", None, transcript=[{"who": "caller", "text": line}, {"who": "assistant", "text": "I'm sorry."}]), "inbound")
    assert out.captured.get("follow_up"), line


@pytest.mark.parametrize("line", ["Okay, I will call back later.", "My fridge is broken, do you repair fridges?", "మా ఏసీ పాడైపోయింది, రిపేర్ చేస్తారా?", "मेरा फ्रिज खराब है, आप ठीक करते हैं?"])
def test_these_are_still_no_complaints(line: str) -> None:
    assert not outcome._complains(line)
