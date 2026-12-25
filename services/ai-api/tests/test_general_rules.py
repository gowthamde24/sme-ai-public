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
)
from app.telephony.inbound_routes import OutboundCall
from app.telephony.phone_llm import PhoneLlm
from tests.test_price_when_asked import call

LANGS = ("te", "hi", "kn", "en")
HOURS = {"weekly": {d: {"open": "10:00", "close": "19:00"} for d in ("mon", "tue", "wed", "thu", "fri", "sat")} | {"sun": None}, "closed_dates": []}
FACTS: dict[str, Any] = {"hours": HOURS, "notes": "Open on working days.", "faqs": [], "prices": []}
BUSINESSES = ("Test Clinic", "Test School", "Test Restaurant", "Test Repairs", "Test Homes")
CASES = json.loads((Path(__file__).resolve().parents[3] / "scripts" / "general_rules_cases.json").read_text(encoding="utf-8"))["cases"]


def after(reply: Any, said: str = "Okay.", *, direction: str = "inbound", **kw: Any) -> outcome.CallOutcome:
    """A call that ended, with what the summary model answered."""
    base = outcome.CallOutcome("completed", "goodbye", "unclear", None, transcript=[{"who": "caller", "text": "hello"}, {"who": "assistant", "text": said}], **kw)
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
    assert after(reply, "Someone from the clinic will be in touch.").captured == {"follow_up": "question"}


def test_the_model_cannot_write_our_keys_itself_and_an_outgoing_call_is_as_before() -> None:
    assert after({"summary": "x", "captured": {"next_step": "a", "next_step_reason": "urgent", "area": "b"}}).captured == {"area": "b"}
    assert after({"summary": "x", "owed": True}, direction="outbound").captured == {}
    assert '"owed"' not in outcome.prompt([], "en", "2026-12-25")[0] and outcome.OWED_RULE in outcome.prompt([], "en", "2026-12-25", owed=True)[0]


def test_beside_a_visit_time_or_a_hand_over_what_else_is_owed_is_kept_without_a_second_item() -> None:
    owed = {"what": "Price of the bridal set", "reason": "question"}
    assert after({"summary": "x", "owed": owed}, captured={"visit_at": "2026-12-26T10:00:00+05:30"}).captured == {"visit_at": "2026-12-26T10:00:00+05:30", "next_step": "Price of the bridal set", "next_step_reason": "question"}
    assert after({"summary": "x", "owed": owed}, handover=True).captured == {"next_step": "Price of the bridal set", "next_step_reason": "question"}


def read(caller: str, *, said: str = "Okay.", owed_too: bool = True, **reply: Any) -> outcome.CallOutcome:
    base = outcome.CallOutcome("completed", "goodbye", "unclear", None, transcript=[{"who": "caller", "text": caller}, {"who": "assistant", "text": said}])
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
    assert not inbound.do_not_call and inbound.captured["follow_up"] and "May have asked not to be called" in inbound.captured["next_step"]
    outbound = read(odd, owed_too=False, stop_words="Lose my contact forever")
    assert outbound.do_not_call and outbound.do_not_call_unsure, "nobody dials again before the owner has looked"
    kept = read(odd, stop_words="lose my contact forever.", owed={"what": "Refund of 500", "reason": "complaint"})
    assert "Refund of 500" in kept.captured["next_step"] and kept.captured["next_step_reason"] == "complaint"


def test_an_insult_the_summary_quotes_as_a_refusal_is_not_one() -> None:
    assert not read("You are all thieves!", owed_too=False, stop_words="You are all thieves").do_not_call
    assert read("You are all thieves!", stop_words="You are all thieves").captured["next_step_reason"] == "complaint", "and somebody hears of it, though nothing was promised"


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


@pytest.mark.parametrize("line", ["మా టీమ్ ఇంటికి వచ్చి రిపేర్ చేస్తారు.", "वो साड़ी कल आएगी।", "Our team repairs at your home.", "Shall I ask the owner to call you?", "The team will not call you again."])
def test_what_the_team_does_anyway_is_none(line: str) -> None:
    assert not promises.follow_up_promised([line])


@pytest.mark.parametrize(("summary", "task"), [("Asked about a saree; owner to check and call back.", True), ("Owner will advise on the swelling.", True), ("Asked for the opening hours.", False)])
def test_the_record_itself_can_say_that_something_is_owed(summary: str, task: bool) -> None:
    assert ("follow_up" in after({"summary": summary}).captured) is task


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


# ---- a date that is over
TODAY = date(2027, 1, 8)


@pytest.mark.parametrize("text", ["20% off on all silk sarees, valid until 15 November 2026.", "Offer till 15/11/26.", "Offer until November 15, 2026", "Admission until 2026-11-15.", "until Nov 2026", "నవంబర్ 15, 2026 వరకు 20% తగ్గింపు.", "15 नवंबर 2026 तक छूट।", "15 ನವೆಂಬರ್ 2026 ರ ವರೆಗೆ ಆಫರ್"])
def test_a_sentence_whose_dates_are_over_is_marked(text: str) -> None:
    assert "(CHECKED: " in past_dates.marked(text, TODAY) and past_dates.marked(text, TODAY).startswith(text)
    assert past_dates.marked(text, date(2026, 11, 1)) == text


@pytest.mark.parametrize("text", ["Offer from 1 November 2026 to 31 March 2027.", "Offer until 8 January 2027.", "Offer until 15 November.", "Since 1998.", "Call 98765 43210 or 12-34-5678.", "Rs 2026 only", "31/02/2026"])
def test_a_running_or_unclear_date_is_left_alone(text: str) -> None:
    assert past_dates.marked(text, TODAY) == text


def test_only_the_sentence_that_is_over_is_marked_and_it_reaches_the_call() -> None:
    both = "Diwali offer until 15 November 2026. New year offer until 31 January 2027."
    assert past_dates.marked(both, TODAY).split(") ")[1] == "New year offer until 31 January 2027."
    pack = fact_pack.build({**FACTS, "notes": both, "faqs": [{"q": "Any offer?", "a": "Yes, until 15/11/2026."}]}, now=datetime(2027, 1, 8, 12, tzinfo=general_rules.IST))
    assert [f["text"].count("(CHECKED: 15 November 2026 is over.") for f in pack.facts if f["kind"] in ("notes", "faq")] == [1, 1]


# ---- the rules in the instructions
@pytest.mark.parametrize("language", LANGS)
def test_the_rules_stand_once_on_every_kind_of_business_and_stay_short(language: str) -> None:
    text = general_rules.rules(language)
    assert len(general_rules.GOAL_DANGER) < 150 and len(text) + len(general_rules.today_line()) < 900
    for business in BUSINESSES:
        told = call(language, None, raw=FACTS, business=business)[0]
        assert told.count("FOR EVERY CALL.") == 1 and "Not in the facts is not a no" in told and "had harm from our work" in told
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
