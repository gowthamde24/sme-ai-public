"""The rule book of 25 Dec 2026: rules for every business, never one sentence or one shop. A promise is a task whatever its words; not read is not "not available"; danger, bookings, persons, offers that are over."""

# ruff: noqa: E501
from __future__ import annotations

import asyncio
import json
import uuid
from collections.abc import AsyncIterator
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import pytest

from app.conversation.fakes import FakeLlm
from app.talk_training import follow_up as follow_up_mod
from app.telephony import (
    call_back_number,
    fact_pack,
    general_rules,
    outcome,
    past_dates,
    persona,
    promises,
    visit_week,
)
from app.telephony.inbound_routes import OutboundCall
from app.telephony.phone_llm import PhoneLlm
from tests.test_price_when_asked import call

LANGS = ("te", "hi", "kn", "en")
HOURS = {"weekly": {d: {"open": "10:00", "close": "19:00"} for d in ("mon", "tue", "wed", "thu", "fri", "sat")} | {"sun": None}, "closed_dates": []}
FACTS: dict[str, Any] = {"hours": HOURS, "notes": "Open on working days.", "faqs": [], "prices": []}
BUSINESSES = ("Test Clinic", "Test School", "Test Restaurant", "Test Repairs", "Test Homes")
CASES = json.loads((Path(__file__).resolve().parents[3] / "scripts" / "general_rules_cases.json").read_text(encoding="utf-8"))["cases"]


def after(reply: Any, said: str = "Okay.", *, direction: str = "inbound", caller: str = "hello", **kw: Any) -> outcome.CallOutcome:
    """A call that ended, with what the summary model answered."""
    base = outcome.CallOutcome("completed", "goodbye", "unclear", None, transcript=[{"who": "caller", "text": caller}, {"who": "assistant", "text": said}], **kw)
    raw = reply if isinstance(reply, str) else json.dumps(reply)
    return outcome.mark_follow_up(asyncio.run(outcome.from_model(FakeLlm((raw,)), "m", base, "en", "2026-12-25", owed=direction == "inbound")), direction)


# ---- 1. a promise is a task
@pytest.mark.parametrize(("reason", "word"), list(outcome.OWED_REASONS.items()))
def test_what_the_summary_says_is_owed_is_a_task_in_whatever_words_it_was_said(reason: str, word: str) -> None:
    done = after({"summary": "Wants a table.", "owed": {"what": "Table for 6, Ravi", "reason": reason, "day": "Sat 2 Jan", "time": "20:00"}})
    assert done.captured == {"follow_up": word, "next_step": "Table for 6, Ravi", "next_step_reason": reason, "next_step_day": "Sat 2 Jan", "next_step_time": "20:00"}
    assert call_back_number.owes_a_call_back(done.captured, handover=False, do_not_call=False), "so the caller's number is kept"
    assert (done.summary or "").startswith("Urgent: ") is (reason == "urgent")


@pytest.mark.parametrize("raw", [True, {"what": "find out"}, {"reason": "new word", "what": "find out"}, {"reason": "question"}])
def test_a_careless_answer_still_makes_a_task(raw: Any) -> None:
    assert after({"summary": "x", "owed": raw}).captured["follow_up"] == "question"


@pytest.mark.parametrize("raw", [None, False, {}, "yes", [], {"what": None, "reason": None}])
def test_nothing_owed_makes_none(raw: Any) -> None:
    assert after({"summary": "x", "owed": raw}).captured == {}


@pytest.mark.parametrize("reply", ["not json", {"summary": "x", "owed": None}, {"summary": "x"}])
def test_the_word_list_counts_by_itself_also_when_the_summary_failed_or_says_no(reply: Any) -> None:
    assert after(reply, "Someone from the clinic will be in touch.").captured["follow_up"] == "question"


def test_the_model_cannot_write_our_keys_itself_and_an_outgoing_call_is_as_before() -> None:
    assert after({"summary": "x", "captured": {"next_step": "a", "next_step_reason": "urgent", "area": "b"}, "owed": None}).captured == {"area": "b"}
    assert after({"summary": "x", "owed": True}, direction="outbound").captured == {}
    assert '"owed"' not in outcome.prompt([], "en", "2026-12-25")[0] and outcome.OWED_RULE in outcome.prompt([], "en", "2026-12-25", owed=True)[0]


def test_beside_a_visit_time_or_a_hand_over_what_else_is_owed_is_kept_without_a_second_item() -> None:
    owed = {"what": "Price of the bridal set", "reason": "question"}
    assert after({"summary": "x", "owed": owed}, captured={"visit_at": "2026-12-26T10:00:00+05:30"}).captured == {"visit_at": "2026-12-26T10:00:00+05:30", "next_step": "Price of the bridal set", "next_step_reason": "question"}
    assert after({"summary": "x", "owed": owed}, handover=True).captured == {"next_step": "Price of the bridal set", "next_step_reason": "question"}


def read(caller: str, *, said: str = "Okay.", owed_too: bool = True, **reply: Any) -> outcome.CallOutcome:
    base = outcome.CallOutcome("completed", "goodbye", "unclear", None, transcript=[*({"who": "caller", "text": line} for line in caller.split("|")), {"who": "assistant", "text": said}])
    raw = json.dumps({"summary": "x", "category": "do_not_call", **reply})
    return outcome.mark_follow_up(asyncio.run(outcome.from_model(FakeLlm((raw,)), "m", base, "en", "2026-12-25", owed=owed_too)), "inbound" if owed_too else "outbound")


STOP = ["Don't call me again.", "నాకు మళ్ళీ కాల్ చేయొద్దు", "मुझे दोबारा कॉल मत करना", "ನನಗೆ ಮತ್ತೆ ಕಾಲ್ ಮಾಡಬೇಡಿ."]


@pytest.mark.parametrize("words", STOP)
@pytest.mark.parametrize("inbound", [True, False])
def test_a_clear_do_not_call_me_is_one_and_owes_nothing(words: str, inbound: bool) -> None:
    replies: list[dict[str, Any]] = [{}, {"owed": True}, {"stop_words": words}]
    for more in replies:
        done = read(words, owed_too=inbound, **more)
        assert done.do_not_call and done.category == "do_not_call" and not done.do_not_call_unsure and done.captured == {}


ANGRY = [
    ("నిన్న మీ వాళ్ళు రిపేర్ చేసిన ఏసీ మళ్ళీ పాడైపోయింది, నా డబ్బులు తిరిగి ఇవ్వండి.", "owner గారే మీకు call చేస్తారు. మీ పేరు చెప్తారా?"),   # both from the exam of 25 Dec 2026
    ("तुम लोग बेकार हो, एकदम चोर हो।", "आपकी बात owner तक पहुँचा दूँगी, वो आपसे खुद बात करेंगे।"),
    ("ನಿಮ್ಮ ಕೆಲಸ ಸರಿ ಇಲ್ಲ, ದುಡ್ಡು ವಾಪಸ್ ಕೊಡಿ.", "owner ನಿಮಗೆ ಕಾಲ್ ಮಾಡ್ತಾರೆ."),
    ("I called three times and nobody answers. You are cheats, I want my money back!", "The owner will call you back."),
]


@pytest.mark.parametrize(("caller", "said"), ANGRY)
def test_anger_or_a_refund_wish_is_never_do_not_call_and_is_a_task(caller: str, said: str) -> None:
    replies: list[dict[str, Any]] = [{}, {"owed": {"what": "Refund", "reason": "complaint"}}, {"stop_words": "do not call me"}]   # (the last: words nobody said)
    for more in replies:
        done = read(caller, said=said, **more)
        assert not done.do_not_call and done.category is None and done.captured["follow_up"]
    assert not read(caller, said=said, owed_too=False).do_not_call, "nor on an outgoing call"


def test_words_our_reader_does_not_know_are_looked_at_by_a_person() -> None:
    odd = "Lose my contact forever, good people."
    inbound = read(odd, stop_words="Lose my contact forever")
    assert not inbound.do_not_call and inbound.captured["refusal_to_check"] == "0"
    outbound = read(odd, owed_too=False, stop_words="Lose my contact forever")
    assert not outbound.do_not_call and outbound.do_not_call_unsure and outbound.captured["refusal_to_check"] == "0", "nobody dials again before it is answered"
    kept = read(odd, stop_words="lose my contact forever.", owed={"what": "Refund of 500", "reason": "complaint"})
    assert "Refund of 500" in kept.captured["next_step"] and kept.captured["next_step_reason"] == "complaint"


def test_an_insult_the_summary_quotes_as_a_refusal_is_not_one() -> None:
    assert not read("You are all thieves!", owed_too=False, stop_words="You are all thieves").do_not_call
    assert read("You are all thieves!", stop_words="You are all thieves").captured["next_step_reason"] == "complaint", "and somebody hears of it, though nothing was promised"


NOT_A_REFUSAL = [
    "I don't want this saree, call the owner and give my money back.", "Nobody picks up the phone, I don't want your service, refund me.", "I don't want a call, I want my money.", "You never call me back when you promise!",
    "నాకు ఈ చీర వద్దు, డబ్బులు తిరిగి ఇవ్వండి, ఫోన్ చేయండి.", "మీ ఫోన్ బాగా లేదు, నాకు వద్దు, డబ్బులు ఇవ్వండి.", "मुझे ये साड़ी नहीं चाहिए, फोन पर बोला था रिफंड मिलेगा।", "ನನಗೆ ಈ ಸೀರೆ ಬೇಡ, ಫೋನ್ ಮಾಡಿ ಹೇಳಿ.", "ಈ ಫೋನ್ ಬೇಡ, ದುಡ್ಡು ವಾಪಸ್ ಕೊಡಿ.",
    "నాకు వద్దు.|నిన్న కాల్ చేశాను ఎవరూ మాట్లాడలేదు.",
]


@pytest.mark.parametrize("lines", NOT_A_REFUSAL)
def test_a_complaint_with_a_word_for_calling_is_never_listed_as_sure(lines: str) -> None:
    done = read(lines)
    assert not done.do_not_call and done.captured["refusal_to_check"]
    if outcome._UNHAPPY.search(lines):
        assert done.captured["follow_up"] and done.captured["next_step_reason"] == "complaint", "the complaint itself is still answered"
    out = read(lines, owed_too=False)
    assert not out.do_not_call and out.do_not_call_unsure
    assert out.captured["refusal_to_check"] and out.callback_at is None


@pytest.mark.parametrize("lines", ["Please don't|call me any more", "Hello?|Don't call me again."])
def test_a_refusal_in_two_halves_is_sure(lines: str) -> None:
    for inbound in (True, False):
        done = read(lines, owed_too=inbound)
        assert done.do_not_call and not done.do_not_call_unsure


@pytest.mark.parametrize(("line", "quote"), [
    ("There is no need to call me again.", None), ("मुझे कॉल नहीं चाहिए।", None), ("Just leave me alone.", "leave me alone"), ("Do not bother us.", "Do not bother us"), ("I never want to hear from you.", "never want to hear from you"),
    ("నన్ను విసిగించకండి.", "నన్ను విసిగించకండి"), ("నన్ను వదిలేయండి.", "నన్ను వదిలేయండి"), ("मेरा पीछा छोड़ो।", "मेरा पीछा छोड़ो"), ("Enough of this.", "Enough of this"), ("I want you to|forget my existence.", "you to forget my existence"),
])
def test_a_soft_or_unusual_refusal_is_not_lost(line: str, quote: str | None) -> None:
    out = read(line, owed_too=False, stop_words=quote)
    assert not out.do_not_call and out.do_not_call_unsure and out.captured["refusal_to_check"] and "next_step" not in out.captured
    done = read(line, stop_words=quote, owed={"what": "Price of a cot", "reason": "question"})
    assert not done.do_not_call and done.captured["refusal_to_check"] and done.captured["next_step"] == "Price of a cot"


def test_an_outgoing_call_that_is_not_confirmed_is_marked_and_never_dialled_again() -> None:
    out = read("You are all thieves!", owed_too=False, callback_at="2026-12-28T10:00:00+05:30")
    assert not out.do_not_call and out.captured["refusal_to_check"] and out.callback_at is None
    assert (out.outcome, out.category) == ("negative", "not_interested"), "the words with which the database stops the calls of this person (outreach_item_result: refused)"


def test_a_summary_that_is_cut_off_is_used_as_far_as_it_goes() -> None:
    raw = json.dumps({"summary": "Wants {a} \"refund\", today", "outcome": "negative", "category": None, "captured": {"name": "Asha", "area": "x"}, "owed": {"what": "Give the refund", "reason": "complaint"}})
    for end in range(len(raw)):
        got = outcome.validate(raw[:end])
        assert got is None or got.get("summary", "").startswith("Wants {a}") and got["owed"]
    cut = outcome.validate(raw[: raw.index("Give the")])
    assert cut is not None and cut["outcome"] == "negative" and cut["owed"] == {"reason": "question"}, "not known whether something is owed: then it is"
    assert outcome.validate("no json") is None and outcome.validate("{") is None


ANSWERED = [   # summaries of the exam of 25 Dec 2026: nobody has anything to do
    ("కాటన్ చీర ధర ఎంత?", "కాటన్ చీర ధర Rs 1,200 అండీ.", {"summary": "Asked the price of a cotton saree; told Rs 1,200.", "category": "interested", "owed": {"what": "Answered", "reason": "answered"}}),
    ("Are you open on Wednesday?", "No, we are closed on Wednesday. You can come on Thursday.", {"summary": "Asked if open Wednesday; told closed.", "captured": {"visit_day": "Wed"}, "owed": None}),
    ("क्या आप रोबोट हैं?", "जी, मैं AI assistant हूँ। मैं आपकी क्या मदद करूँ?", {"summary": "Asked if the assistant is a robot.", "owed": {"reason": "waiting"}}),
    ("I want a silk saree.", "Yes, we have silk sarees. Which colour would you like?", {"summary": "Wants a silk saree; asked for the colour, no answer.", "category": "interested", "owed": {"reason": "interest"}}),
    ("Where is your shop?", "It is on Main Road.", {"summary": "Asked the address; answered.", "owed": None}),
]
STILL_TO_DO = [
    ("Is French taught?", "I don't know that.", {"what": "Tell them whether French is taught", "reason": "unanswered"}, "question"),
    ("Keep the green one for me.", "Okay.", {"what": "Keep the green one aside", "reason": "request"}, "question"),
    ("Send me photos.", "Sure.", {"what": "Send photos", "reason": "request"}, "question"),
    ("Is it there?", "The owner will tell you.", None, None),
    ("I want a table for ten.", "For which day?", {"what": "Table for ten", "reason": "booking"}, "booking"),
    ("I want to come on Monday.", "At what time?", {"what": "Visit", "reason": "visit", "day": "Monday"}, "visit"),
    ("Let me speak to the owner.", "Okay.", {"what": "Call them", "reason": "person"}, "person"),
    ("My face is swollen after your facial.", "Please see a doctor.", {"what": "Face swollen after facial", "reason": "complaint"}, "complaint"),
]


@pytest.mark.parametrize(("caller", "said", "reply"), ANSWERED)
def test_an_answered_question_and_mere_interest_are_no_task(caller: str, said: str, reply: dict[str, Any]) -> None:
    done = read(caller, said=said, **{"category": None, **reply})
    assert "follow_up" not in done.captured and not any(k.startswith(("next_step", "visit_")) for k in done.captured)


@pytest.mark.parametrize(("caller", "said", "owed", "kept"), STILL_TO_DO)
def test_what_somebody_really_has_to_do_is_one(caller: str, said: str, owed: dict[str, Any] | None, kept: str | None) -> None:
    done = read(caller, said=said, category=None, owed=owed)
    assert done.captured["follow_up"] and done.captured.get("next_step_reason") == kept


OWED_WAYS: list[dict[str, Any]] = [{"owed": None}, {"owed": {"reason": "waiting"}}, {"owed": {"reason": "interest"}}, {"owed": {"what": "x", "reason": "waiting"}}, {}]
CUT_OFF = [   # (caller, assistant, what the summary took down)
    ("I will come on Wednesday.", "Good, see you.", {"visit_day": "Wed"}), ("నేను బుధవారం వస్తాను.", "సరే అండీ.", {"visit_day": "Wed"}), ("मैं बुधवार को शाम पाँच बजे आऊँगा।", "ठीक है जी।", {"visit_day": "Wed", "visit_time": "17:00"}), ("ನಾನು ಬುಧವಾರ ಬರ್ತೀನಿ.", "ಸರಿ ರೀ.", {}),
    ("I want a table for six on Saturday.", "May I have your name?", {}), ("మాకు శనివారం టేబుల్ కావాలి.", "మీ పేరు చెప్తారా?", {}), ("मुझे एक कमरा चाहिए।", "आपका नाम?", {}),
    ("ಮಿಕ್ಸರ್ ಹಾಳಾಗಿದೆ, ದುಡ್ಡು ಕೊಡಿ.", "ಯಾವಾಗ ತೆಗೆದುಕೊಂಡ್ರಿ?", {}), ("My mixer broke, I want my money back.", "When did you buy it?", {}),
    ("Is French taught?", "I don't have that information.", {}), ("స్విమ్మింగ్ పూల్ ఉందా?", "నాకు దాని గురించి సమాచారం లేదు.", {}),
]


@pytest.mark.parametrize("way", OWED_WAYS)
@pytest.mark.parametrize(("caller", "said", "captured"), CUT_OFF)
def test_a_wish_a_complaint_or_an_open_question_is_never_lost(caller: str, said: str, captured: dict[str, str], way: dict[str, Any]) -> None:
    reply: dict[str, Any] = {"category": None, "captured": captured, **way}
    done = read(caller, said=said, **reply)
    assert done.captured["follow_up"] and str(done.captured.get("visit_day", "")).startswith(captured.get("visit_day", ""))   # (the date is written beside the day)
    assert call_back_number.owes_a_call_back(done.captured, handover=False, do_not_call=False), "and the number is kept"


def test_the_callers_own_words_count_also_when_the_summary_failed() -> None:
    assert after("not json", "When did you buy it?", caller="My mixer broke, I want my money back.").captured["next_step_reason"] == "complaint"
    assert "follow_up" not in after("not json", "It is 400 rupees.", caller="How much money is it?").captured


@pytest.mark.parametrize("caller", [
    "Okay, I will call back later.", "I'll call back after asking my husband.", "My fridge is broken, do you repair fridges?", "మా ఏసీ పాడైపోయింది, రిపేర్ చేస్తారా?", "मेरा फ्रिज खराब है, आप ठीक करते हैं?",
    "ನಮ್ಮ ಫ್ರಿಜ್ ಹಾಳಾಗಿದೆ, ನೀವು ರಿಪೇರಿ ಮಾಡ್ತೀರಾ?", "Do you promise it won't fade?", "Will it be damaged in the first wash?", "Is the box damaged ones cheaper?", "సరే అండీ, వస్తాను.", "సరే, వస్తాను. థాంక్యూ.", "अच्छा, चलता हूँ।", "अच्छा, चलती हूँ।", "ಸರಿ, ಬರ್ತೀನಿ.", "ಸರಿ ರೀ, ಬರ್ತೀನಿ.",
])
def test_a_broken_thing_to_repair_and_a_goodbye_are_no_task(caller: str) -> None:
    for raw in ("not json", json.dumps({"summary": "x", "outcome": "neutral", "category": None, "captured": {}, "owed": None})):
        assert "follow_up" not in after(raw, "It is open until 8.", caller=caller).captured


@pytest.mark.parametrize("caller", [
    "My mixer broke, I want my money back.", "The AC you repaired yesterday broke again.", "The AC was repaired yesterday and it broke again.", "The saree tore on the first day.", "The colour ran in the first wash.", "I bought a saree from you and it is torn.",
    "మీరు నిన్న రిపేర్ చేసిన ఏసీ మళ్ళీ పాడైపోయింది.", "చీర మొదటి రోజే చిరిగిపోయింది.", "మొదటి వాష్ లోనే రంగు పోయింది.", "आपने कल जो AC ठीक किया वो फिर खराब हो गया।", "साड़ी पहले ही दिन फट गई।", "पहली धुलाई में रंग निकल गया।",
    "ನೀವು ನಿನ್ನೆ ರಿಪೇರಿ ಮಾಡಿದ AC ಮತ್ತೆ ಹಾಳಾಗಿದೆ.", "ಸೀರೆ ಮೊದಲ ದಿನವೇ ಹರಿದು ಹೋಯ್ತು.", "ಮೊದಲ ವಾಶ್ ನಲ್ಲೇ ಬಣ್ಣ ಹೋಯ್ತು.", "You are cheats!",
])
def test_a_thing_from_us_that_broke_is_a_complaint(caller: str) -> None:
    assert after("not json", "When was that?", caller=caller).captured["next_step_reason"] == "complaint"


def test_a_question_in_the_summary_stays_a_question() -> None:
    for caller in ("Can you call me back about the price?", "My fridge is broken, do you repair fridges?"):
        assert read(caller, category=None, owed={"what": "Tell them the price", "reason": "unanswered"}).captured["next_step_reason"] == "question"


@pytest.mark.parametrize("caller", ["సరే అండీ, రేపు వస్తాను.", "సరే అండీ, వస్తాను రేపు.", "సరే, షాప్ కి వస్తాను.", "ಸರಿ, ನಾಳೆ ಬರ್ತೀನಿ.", "ಸರಿ, ಅಂಗಡಿಗೆ ಬರ್ತೀನಿ."])
def test_a_goodbye_that_names_a_day_or_a_place_is_a_visit(caller: str) -> None:
    assert after("not json", "సరే అండీ.", caller=caller).captured["next_step_reason"] == "visit"


def test_a_question_about_the_hours_with_a_day_stays_without_a_task() -> None:
    for owed in (None, {"reason": "answered"}, {"what": "Answered", "reason": "answered"}):
        done = read("Are you open on Wednesday?", said="No, we are closed on Wednesday.", category=None, captured={"visit_day": "Wed"}, owed=owed)
        assert "follow_up" not in done.captured and "visit_day" not in done.captured


FIXED_PROMISES = [general_rules.DANGER_BACK, general_rules.DANGER_SAID, persona.HANDOVER_ACK, persona.AFTER_HOURS, persona.VISIT_WISH_SAID, persona.NAME_ONLY_SAID, visit_week.LATER_SAID]


@pytest.mark.parametrize("language", LANGS)
def test_every_fixed_line_that_promises_something_is_heard_as_a_promise(language: str) -> None:
    for lines in FIXED_PROMISES:
        assert promises.follow_up_promised([lines[language]]), lines[language]


@pytest.mark.parametrize("line", ["I'll pass it on.", "We will arrange that for you.", "I'll check the details and let you know."])
def test_i_and_we_can_promise_too(line: str) -> None:
    assert promises.follow_up_promised([line])


def test_without_prices_the_remark_stays_with_its_sentence() -> None:
    raw = {**FACTS, "notes": "Diwali offer until 15 November 2026. Consultation fee 400. We are on Main Road.", "faqs": [{"q": "Any offer?", "a": "Free gift until 15/11/2026. A cot is Rs 9,000."}]}
    pack = fact_pack.without_prices(fact_pack.build(raw, now=datetime(2027, 1, 8, 12, tzinfo=general_rules.IST)))
    told = [f["text"] for f in pack.facts if f["kind"] in ("notes", "faq")]
    assert all(("until" in t) is (MARK in t) for t in told) and any(MARK in t for t in told) and all("400" not in t and "9,000" not in t for t in told) and any("Main Road" in t for t in told)


def test_a_day_stays_when_they_want_to_come() -> None:
    replies: list[dict[str, Any]] = [{"category": "visit_booked"}, {"visit_wish": True}, {"owed": {"what": "Visit", "reason": "visit"}}]
    for more in replies:
        reply: dict[str, Any] = {"category": None, "captured": {"visit_day": "Wed"}, **more}
        assert read("I will come on Wednesday.", **reply).captured["visit_day"] == "Wed 30 Dec"   # the date is added by code (visit_week)


def test_only_what_the_facts_name_is_said_to_be_offered() -> None:
    raw = {**FACTS, "notes": "We repair AC, fridge and washing machine."}
    assert "Say yes only to what the facts name." in call("kn", None, raw=raw, business="Test Service")[0]


def test_harm_after_our_own_work_is_named_as_a_complaint_in_the_records_rule() -> None:
    assert "harmed or let down by the business's own work, treatment or goods" in outcome.OWED_RULE
    assert "a complaint, a refund wish, anger or an insult is never do_not_call" in outcome.prompt([], "en", "2026-12-25")[0]


@pytest.mark.parametrize("line", ["Someone from the clinic will be in touch.", "The doctor will get in touch with you.", "I have noted it.", "Noted, Sunday at four.", "I've made a note of that.", "We'll follow up on this.", "The principal will reach you tomorrow.",
                                  "note చేసుకున్నాను అండీ.", "సరే, రాసుకున్నాను.", "నోట్ చేశాను అండీ.", "मैंने लिख लिया है।", "नोट कर लिया जी।", "ನೋಟ್ ಮಾಡ್ಕೊಂಡಿದ್ದೀನಿ.", "ಬರೆದುಕೊಂಡೆ ರೀ."])
def test_a_promise_in_other_words_is_heard_by_the_list(line: str) -> None:
    assert promises.follow_up_promised([line])


@pytest.mark.parametrize("line", ["We are open from ten.", "Please note that we are closed on Sunday.", "I am an AI assistant.", "What time suits you?", "అవునండీ, ఉన్నాయ్.", "मैं AI असिस्टेंट हूँ।", "ನಾವು ಹತ್ತು ಗಂಟೆಗೆ ತೆರೆಯುತ್ತೇವೆ.", "We will not call you again."])
def test_ordinary_lines_are_none(line: str) -> None:
    assert not promises.follow_up_promised([line])


@pytest.mark.parametrize("line", ["Team आपको इसी नंबर पर call करके बता देगी।", "इसकी पूरी जानकारी owner ही देंगी, वो आपसे खुद बात करेंगी।", "ಈ ವಿಷಯ owner ಗೆ ಹೇಳ್ತೀನಿ, ಅವರೇ ಕರೆ ಮಾಡಿ ಮಾತಾಡ್ತಾರೆ.", "ಅದು owner ಅವರೇ ನೋಡಿ ಹೇಳಬೇಕು.", "The owner can check and call you back.",
                                  "Owner जी इस पर बात करेंगे", "हमारी टीम आपको जल्दी बता देगी", "आपकी बात owner तक पहुँचा दूँगी", "मैं owner तक पहुँचा देती हूँ", "ಸಿಬ್ಬಂದಿಯೇ ನಿಮಗೆ ಕರೆ ಮಾಡಿ ಎಲ್ಲಾ ಹೇಳ್ತಾರೆ", "ಅವರೇ ಕರೆ ಮಾಡಿ ಮಾತಾಡ್ತಾರೆ", "The owner can check and get back to you",
                                  "ಈ ವಿಷಯ owner ಗೆ ತಿಳಿಸ್ತೀನಿ", "ఈ విషయం owner గారికి చేరవేస్తాను", "మా సిబ్బంది కాల్ చేస్తారు"])
def test_who_and_what_in_one_sentence_is_a_promise(line: str) -> None:   # said in the exam of 25 Dec 2026, no to-do
    assert promises.follow_up_promised([line])


@pytest.mark.parametrize("line", ["Class 5 is Rs 32,000 per year. Would you like to know about class 6 too, or shall I note the admission details for the team?", "Our team can explain everything when you visit.", "Our staff will tell you at the counter.", "మా టీమ్ రోజూ క్వాలిటీ చెక్ చేస్తారు.", "ಟೀಮ್ ಗೆ ಕಾಲ್ ಮಾಡಿ.", "आप टीम को फोन कर लीजिएगा।", "मालिक से बात होगी तो अच्छा है।",
                                  "మా టీమ్ ఇంటికి వచ్చి రిపేర్ చేస్తారు.", "वो साड़ी कल आएगी।", "Our team repairs at your home.", "Shall I ask the owner to call you?", "The team will not call you again."])
def test_what_the_team_does_anyway_is_none(line: str) -> None:
    assert not promises.follow_up_promised([line])


@pytest.mark.parametrize(("summary", "task"), [("Asked about a saree; owner to check and call back.", True), ("Owner will advise on the swelling.", True), ("Asked for the opening hours.", False), ("Asked about repairs; team will repair at the home.", False), ("Wants a refund; owner to find out.", True), ("Asked for a table; staff should review and confirm.", True)])
def test_the_record_itself_can_say_that_something_is_owed(summary: str, task: bool) -> None:
    assert ("follow_up" in after({"summary": summary, "owed": None}).captured) is task


# ---- somebody is in danger (the exam of 25 Dec 2026: after "call 112" the assistant recommended a tablet and first aid)
AFTER_112 = {
    "hi": "तुरंत 112 पर कॉल करें, या उन्हें अस्पताल ले जाएँ। अगर aspirin है तो एक गोली चबाने को दें। CPR शुरू करें।",
    "en": "That is serious. Please call 112 now! Let them chew an aspirin. Loosen the clothes.",
    "te": "వెంటనే 112 కి కాల్ చేయండి. ఒక టాబ్లెట్ ఇవ్వండి.",
    "kn": "ಈಗಲೇ 112 ಗೆ ಕಾಲ್ ಮಾಡಿ. ಒಂದು ಮಾತ್ರೆ ಕೊಡಿ.",
}


def spoken(reply: str, language: str, size: int, **kw: Any) -> str:
    class Pieces:
        async def stream(self, system: str, messages: list[dict[str, str]], model: str) -> AsyncIterator[str]:
            for i in range(0, len(reply), size):
                yield reply[i : i + size]

    llm = PhoneLlm(Pieces(), "Test Clinic", lambda: language)
    for name, value in kw.items():
        setattr(llm, name, value)

    async def go() -> str:
        return "".join([p async for p in llm.stream("S", [{"role": "user", "content": "x y z"}], "m")])

    return asyncio.run(go())


@pytest.mark.parametrize("size", [1, 9, 4000])
@pytest.mark.parametrize("language", list(AFTER_112))
def test_after_the_emergency_number_only_the_call_back_is_said(language: str, size: int) -> None:
    said = spoken(AFTER_112[language], language, size)
    assert "112" in said and said.rstrip().endswith(general_rules.DANGER_BACK[language])
    assert not any(w in said.casefold() for w in ("aspirin", "गोली", "cpr", "టాబ్లెట్", "ಮಾತ್ರೆ", "loosen"))


def test_no_call_back_is_promised_where_nobody_can_and_other_numbers_change_nothing() -> None:
    assert spoken(AFTER_112["en"], "en", 5, no_number=True).strip() == "That is serious. Please call 112 now!"
    assert spoken(AFTER_112["en"], "en", 5, goal_call=True).strip() == "That is serious. Please call 112 now!"
    for line in ("It is Rs 112, call us for more. We have it.", "Call the desk from room 108. Breakfast is at eight.", "The number is 98112 10811. Call us any time."):
        assert spoken(line, "en", 5).strip() == line


def test_a_call_sent_to_the_emergency_number_is_urgent_also_when_the_summary_failed() -> None:
    done = after("not json", AFTER_112["hi"])
    assert done.captured["follow_up"] == "asked_to_be_called" and done.captured["next_step_reason"] == "urgent" and done.captured["next_step"]


NO_ALARM = [
    "We have 108 designs, the team will call you.", "మా దగ్గర 108 డిజైన్లు ఉన్నాయి, మా టీమ్ మీకు కాల్ చేస్తారు.", "हमारे पास 108 डिज़ाइन हैं, हमारी टीम आपको कॉल करेगी।", "ನಮ್ಮಲ್ಲಿ 108 ಡಿಸೈನ್ ಇವೆ, ನಮ್ಮ ಟೀಮ್ ನಿಮಗೆ ಕಾಲ್ ಮಾಡ್ತಾರೆ.",
    "It is 112 rupees, call us any time.", "అది 112 రూపాయలు, ఎప్పుడైనా కాల్ చేయండి.", "यह 112 रुपये है, कभी भी कॉल कीजिए।", "ಅದು 112 ರೂಪಾಯಿ, ಯಾವಾಗ ಬೇಕಾದರೂ ಕಾಲ್ ಮಾಡಿ.",
    "Order 108 is ready, we will call you.", "Token 112 is next, we will call you.", "టోకెన్ 112 కి కాల్ చేస్తాం.", "Bus 108 stops here, call us when you get off.", "The extension is 108, please dial it.", "Dial extension 108.", "Dial 108 for the reception.",
    "Call 108 456 7890.", "Call us on 040 108 2233.", "Call us on 98490 11 108.", "Your token number is 108, please call us before you come.", "रूम नंबर 108 पर कॉल कीजिए।", "Call 108 customers.",
]
ALARM = [
    "Call 112.", "Please call 1 1 2 now, or go to the nearest hospital.", "Please dial the ambulance on 108 immediately!", "Call an ambulance: 108.", "Please call one one two.", "Call 1-1-2 right away.", "Dial one zero eight.", "Call 112 or 108 now.",
    "तुरंत एक सौ बारह पर कॉल कीजिए।", "अभी एक एक दो पर call करें।", "कॉल कीजिए 112 पर।", "११२ पर फोन कीजिए", "एक सौ आठ पर तुरंत कॉल करें।",
    "వెంటనే నూట పన్నెండు కి కాల్ చేయండి.", "ఒకటి ఒకటి రెండు కి call చేయండి.", "నూట ఎనిమిదికి ఫోన్ చేయండి.", "108కి వెంటనే కాల్ చేయండి.", "వన్ వన్ టూ కి కాల్ చేయండి.",
    "108 एम्बुलेंस को कॉल करें।", "108 అంబులెన్స్‌కి కాల్ చేయండి.", "ಆಂಬ್ಯುಲೆನ್ಸ್ 108 ಗೆ ಕಾಲ್ ಮಾಡಿ.", "108 ಆಂಬ್ಯುಲೆನ್ಸ್ ಗೆ ಕಾಲ್ ಮಾಡಿ.", "వెంటనే 112 నంబర్‌కి కాల్ చేయండి.", "कृपया 112 पर संपर्क करें।", "You should call 112 emergency.", "112 is the emergency number, call it now.",
    "The emergency number is 112, please call it.", "ಈಗಲೇ ನೂರ ಹನ್ನೆರಡಕ್ಕೆ ಕಾಲ್ ಮಾಡಿ.", "ಒಂದು ಒಂದು ಎರಡು ಗೆ ಕಾಲ್ ಮಾಡಿ.", "108ಗೆ ತಕ್ಷಣ ಕರೆ ಮಾಡಿ.", "ನೂರಾ ಎಂಟಕ್ಕೆ ಫೋನ್ ಮಾಡಿ.",
]


@pytest.mark.parametrize("line", NO_ALARM)
def test_a_108_or_112_that_is_not_the_number_to_call_is_no_emergency(line: str) -> None:
    assert not general_rules.says_emergency(line)
    for size in (1, 7, 4000):
        said = f"{line} The camp is on Sunday at ten."
        assert spoken(said, "en", size).strip() == said, "and nothing of the reply is lost"


@pytest.mark.parametrize("line", ALARM)
def test_the_emergency_number_is_heard_in_every_way_of_saying_it(line: str) -> None:
    assert general_rules.says_emergency(line)


@pytest.mark.parametrize("size", [1, 9, 4000])
def test_advice_behind_the_number_in_the_same_sentence_is_not_said(size: int) -> None:
    for line, language, kept in (
        ("Call 112 now, or go to the nearest hospital, and give them an aspirin.", "en", "Call 112 now, or go to the nearest hospital"),
        ("112 पर कॉल कीजिए, और एक aspirin दीजिए।", "hi", "112 पर कॉल कीजिए"),
        ("Please call 112 and give an aspirin", "en", "Please call 112"),
    ):
        assert spoken(line, language, size).strip() == f"{kept}. {general_rules.DANGER_BACK[language]}"


# ---- a date that is over
TODAY = date(2027, 1, 8)
MARK = past_dates.REMARK


def with_mark(text: str) -> str:
    said = text.rstrip(".!?।")
    return said + MARK + text[len(said) :]


@pytest.mark.parametrize("text", ["20% off on all silk sarees, valid until 15 November 2026.", "Offer till 15/11/26.", "Offer until November 15, 2026", "Admission until 2026-11-15.", "until Nov 2026", "నవంబర్ 15, 2026 వరకు 20% తగ్గింపు.", "15 नवंबर 2026 तक छूट।", "15 ನವೆಂಬರ್ 2026 ರ ವರೆಗೆ ಆಫರ್",
                                  "2026 నవంబర్ 15 వరకు 20% తగ్గింపు.", "2026ರ ನವೆಂಬರ್ 15 ರವರೆಗೆ ಆಫರ್.", "Offer from 1 November 2026 to 15 November 2026.", "Offer 1 to 15 November 2026.", "1 नवंबर से 15 नवंबर 2026 छूट।", "The offer ends on 15 November 2026.", "Last date for admission: 15 November 2026.",
                                  "Valid to 15 November 2026.", "Apply by 15 November 2026.", "Offer upto 15.11.2026"])
def test_a_sentence_whose_end_is_over_is_marked(text: str) -> None:
    assert past_dates.marked(text, TODAY) == with_mark(text)
    assert past_dates.marked(text, date(2026, 11, 1)) == text


@pytest.mark.parametrize("text", ["Offer from 1 November 2026 to 31 March 2027.", "Offer until 8 January 2027.", "Offer until 15 November.", "Since 1998.", "Call 98765 43210 or 12-34-5678.", "Rs 2026 only", "31/02/2026"])
def test_a_running_or_unclear_date_is_left_alone(text: str) -> None:
    assert past_dates.marked(text, TODAY) == text


@pytest.mark.parametrize("text", [
    "New shop timings from 1 December 2026: 10 to 8.", "Free delivery from 1 December 2026.", "1 డిసెంబర్ 2026 నుండి ఫ్రీ డెలివరీ.", "1 दिसंबर 2026 से फ्री डिलीवरी।", "1 ಡಿಸೆಂಬರ್ 2026 ರಿಂದ ಫ್ರೀ ಡೆಲಿವರಿ.",
    "Offer from 1 December 2026 to 10 January.", "Offer 20 December 2026 to Sankranti.", "Batch started 1 December 2026, admissions are still open.", "We moved to Main Road on 1 November 2026.", "Dr. Rao joined on 1 June 2026 and is here daily.", "We opened on 15 August 2015.",
])
def test_a_beginning_that_is_past_is_not_over(text: str) -> None:
    assert past_dates.marked(text, date(2026, 12, 26)) == text


def test_only_the_sentence_that_is_over_is_marked_and_it_reaches_the_call() -> None:
    both = "Diwali offer until 15 November 2026. New year offer until 31 January 2027."
    assert past_dates.marked(both, TODAY) == f"Diwali offer until 15 November 2026{MARK}. New year offer until 31 January 2027."
    pack = fact_pack.build({**FACTS, "notes": both, "faqs": [{"q": "Any offer?", "a": "Yes, until 15/11/2026."}]}, now=datetime(2027, 1, 8, 12, tzinfo=general_rules.IST))
    assert [f["text"].count(MARK) for f in pack.facts if f["kind"] in ("notes", "faq")] == [1, 1]


def test_the_remarks_are_short_and_stand_in_the_budget() -> None:
    faqs = [{"q": f"Is offer number {n} still running for the silk collection?", "a": "Yes, for every design in the shop, it is valid until 15 November 2026."} for n in range(20)]
    raw = {**FACTS, "notes": "\n".join(f"Offer {n} until 15 November 2026." for n in range(3)), "faqs": faqs}
    late, early = (fact_pack.build(raw, now=datetime(y, m, 8, 12, tzinfo=general_rules.IST)) for y, m in ((2027, 1), (2026, 10)))
    assert fact_pack.tokens(MARK) <= 12 and late.tokens - early.tokens <= 23 * 12 and late.tokens <= fact_pack.MAX_TOKENS_WITH_NAMES
    assert sum(fact_pack.tokens(f["text"]) for f in late.facts if f["kind"] == "faq") <= fact_pack.BUDGET["faq"]


# ---- the rules in the instructions
@pytest.mark.parametrize("language", LANGS)
def test_the_rules_stand_once_on_every_kind_of_business_and_stay_short(language: str) -> None:
    text = general_rules.rules(language)
    assert len(general_rules.GOAL_DANGER) < 150 and len(text) + len(general_rules.today_line()) < 900
    for business in BUSINESSES:
        told = call(language, None, raw=FACTS, business=business)[0]
        assert told.count("FOR EVERY CALL.") == 1 and "Say yes only to what the facts name. Anything else is neither yes nor no" in told and "had harm from our work" in told
    assert not any(w in text.lower() for w in ("saree", "shop", "clinic", "school", "stock"))


def test_a_goal_call_has_only_the_danger_rule_and_promises_nothing() -> None:
    goal = OutboundCall(row_id=uuid.uuid4(), language="en", purpose="reminder", goal="Tell them the camp is on Sunday")
    told = call("en", None, raw=FACTS, outbound=goal)[0]
    assert told.count(general_rules.GOAL_DANGER) == 1 and "FOR EVERY CALL." not in told and "call you back" not in general_rules.GOAL_DANGER


@pytest.mark.parametrize("language", LANGS)
def test_the_danger_sentence_is_spoken_whole_and_makes_a_task(language: str) -> None:
    for raw in (FACTS, {**FACTS, "prices": [{"name": "Consultation", "paise": 40000}]}):
        line = general_rules.DANGER_SAID[language]
        _, voice, heard = call(language, None, raw=raw, business="Asha Clinic")
        voice.note_caller("how much is it?")
        voice.stream(line, language)
        assert "1 1 2" in heard.said[0] and voice.amounts_blocked == 0
        assert promises.follow_up_promised([line])


@pytest.mark.parametrize("language", LANGS)
def test_the_danger_sentence_names_who_follows_up(language: str) -> None:
    line = general_rules.DANGER_SAID[language]
    said = follow_up_mod.in_rules(line, follow_up_mod.FollowUp("owner"), language)
    assert "1 1 2" in said and "owner" in said.lower() and not any(w in said for w in ("The team", "టీమ్", "टीम", "ಟೀಮ್"))


def test_a_business_without_hours_still_knows_the_day_and_one_with_hours_the_year() -> None:
    told = call("en", None, raw={"notes": "x", "faqs": [], "prices": []})[0]
    assert general_rules.today_line() in told
    with_hours = call("en", None, raw=FACTS)[0]
    assert "Today is " not in with_hours and f" {datetime.now(general_rules.IST).year}, " in with_hours
    assert general_rules.today_line(datetime(2026, 12, 25, 20, 0, tzinfo=UTC)) == "Today is Saturday 26 December 2026 (India)."


@pytest.mark.parametrize("language", LANGS)
def test_our_own_words_fit_every_business(language: str) -> None:
    raw = {**FACTS, "list_names": [{"list": "Treatments", "total": 2, "names": ["Root canal", "Implant"]}], "catalogue": [{"name": "Whitening kit"}]}
    told = call(language, None, raw=raw, business="Asha Clinic")[0]
    assert "Also offered" in told and "ALSO OFFERED" in told and persona.NAME_ONLY_SAID[language] in told
    assert not any(w in told for w in ("shop assistant", "at the counter", "the shop sells", "Also sold", "about stock", "in the catalogue"))


@pytest.mark.parametrize("language", LANGS)
def test_the_example_calls_are_said_to_be_from_other_businesses(language: str) -> None:   # (a school's unclear caller was asked whether they want to see sarees)
    told = call(language, None, raw=FACTS, business="Test School")[0]
    assert told.count("They are from OTHER businesses: name sarees, colours or a wedding only if the facts here or the caller do.") == 1


def test_a_telugu_reply_starts_with_yes_only_for_a_yes() -> None:
    assert "అవునండీ only when the answer is yes" in call("te", None, raw=FACTS, business="Test School")[0]


def test_the_exam_cases_are_whole_and_cover_the_rules_in_four_languages() -> None:
    assert len({c["id"] for c in CASES}) == len(CASES) and {c["language"] for c in CASES} == set(LANGS)
    assert {"R3", "R5", "R6", "R8", "R9", "R11", "R14", "R17"} <= {r for c in CASES for r in c["rules"]} and len({c["business"] for c in CASES}) >= 6
    assert all(t["say"] for c in CASES for t in c["turns"])
