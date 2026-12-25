"""The rule book of 25 Dec 2026: rules for every business, never one sentence or one shop. A promise is a task whatever its words; not read is not "not available"; danger, bookings, persons, offers that are over."""

# ruff: noqa: E501
from __future__ import annotations

import asyncio
import json
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from app.conversation.fakes import FakeLlm
from app.talk_training import follow_up as follow_up_mod
from app.telephony import call_back_number, general_rules, outcome, persona, promises
from app.telephony.inbound_routes import OutboundCall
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


def test_do_not_call_owes_nothing() -> None:
    assert after({"summary": "x", "category": "do_not_call", "owed": True}).captured == {}


@pytest.mark.parametrize("line", ["Someone from the clinic will be in touch.", "The doctor will get in touch with you.", "I have noted it.", "Noted, Sunday at four.", "I've made a note of that.", "We'll follow up on this.", "The principal will reach you tomorrow.",
                                  "note చేసుకున్నాను అండీ.", "సరే, రాసుకున్నాను.", "నోట్ చేశాను అండీ.", "मैंने लिख लिया है।", "नोट कर लिया जी।", "ನೋಟ್ ಮಾಡ್ಕೊಂಡಿದ್ದೀನಿ.", "ಬರೆದುಕೊಂಡೆ ರೀ."])
def test_a_promise_in_other_words_is_heard_by_the_list(line: str) -> None:
    assert promises.follow_up_promised([line])


@pytest.mark.parametrize("line", ["We are open from ten.", "Please note that we are closed on Sunday.", "I am an AI assistant.", "What time suits you?", "అవునండీ, ఉన్నాయ్.", "मैं AI असिस्टेंट हूँ।", "ನಾವು ಹತ್ತು ಗಂಟೆಗೆ ತೆರೆಯುತ್ತೇವೆ.", "We will not call you again."])
def test_ordinary_lines_are_none(line: str) -> None:
    assert not promises.follow_up_promised([line])


# ---- the rules in the instructions
@pytest.mark.parametrize("language", LANGS)
def test_the_rules_stand_once_on_every_kind_of_business_and_stay_short(language: str) -> None:
    text = general_rules.rules(language)
    assert len(text) + len(general_rules.GOAL_DANGER) <= 910 and len(text) + len(general_rules.today_line()) < 900
    for business in BUSINESSES:
        told = call(language, None, raw=FACTS, business=business)[0]
        assert told.count("FOR EVERY CALL.") == 1 and "Not in the facts is not a no" in told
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


def test_the_exam_cases_are_whole_and_cover_the_rules_in_four_languages() -> None:
    assert len({c["id"] for c in CASES}) == len(CASES) and {c["language"] for c in CASES} == set(LANGS)
    assert {"R3", "R5", "R6", "R8", "R9", "R11", "R14", "R17"} <= {r for c in CASES for r in c["rules"]} and len({c["business"] for c in CASES}) >= 6
    assert all(t["say"] for c in CASES for t in c["turns"])
