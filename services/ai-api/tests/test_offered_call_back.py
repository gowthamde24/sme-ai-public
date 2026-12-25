"""A call back that is only offered is a to-do when the caller says yes to it (the exam of 25 Dec 2026)."""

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
def test_an_offer_is_a_to_do_only_after_a_yes(offer: str, yes: str, no: str) -> None:
    assert not promises.follow_up_promised([offer])
    assert _follow_up(offer, yes) == "question" and _follow_up(offer, no) is None and _follow_up(offer, "") is None


@pytest.mark.parametrize("line", [
    "The owner will call you back, okay?", "The owner will call you back, is this the right number?", "Shall I note it? The owner will call you back.", "The owner will call you back. Can you tell me your name?",
])
def test_a_promise_beside_a_question_is_still_one(line: str) -> None:
    assert promises.follow_up_promised([line])


def test_a_yes_to_another_question_is_none() -> None:
    assert _follow_up("Shall I tell you the price?", "Yes.") is None and _follow_up("Would you like to call us tomorrow?", "Yes.") is None
