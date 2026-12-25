"""A real call of a Friday evening (25 Dec 2026): the caller asked for MONDAY, heard that it is not possible, and was offered Saturday. The shop is open on Monday; only three days had been read. The call now knows today and the next seven
days, day by day, with the closed and the full ones named; a later date is a wish somebody gets back to them about, and that is on Today. All names are invented."""

# ruff: noqa: E501

from __future__ import annotations

import asyncio
import uuid
from datetime import date, datetime, timedelta
from types import SimpleNamespace
from typing import Any

import pytest

from app.talk_training import follow_up as follow_up_mod
from app.telephony import (
    call_back_number,
    call_days,
    hours_guard,
    persona,
    promises,
    shop_hours,
    visit_week,
)
from app.telephony import outcome as outcome_mod
from app.telephony.inbound_routes import build_call_parts, gather_call_inputs, visit_label
from app.telephony.inbound_store import InboundStore
from app.telephony.shop_hours import IST

LANGS = ("te", "hi", "kn", "en")
FRIDAY = date(2026, 12, 25)
SHOP, CLINIC = follow_up_mod.effective(None, "textiles"), follow_up_mod.effective(None, "clinic")
TIMES = tuple(f"{m // 60:02d}:{m % 60:02d}" for m in range(600, 1201, 30))   # 10:00 to 20:00, every half hour
TAKEN = FRIDAY + timedelta(days=5)    # Wednesday: 11:00 is taken
FULL = FRIDAY + timedelta(days=4)   # Tuesday


def rows() -> list[dict[str, Any]]:
    """What the database gives on Friday 25 Dec 2026 at 18:45: the evening's last part, no Sunday, a full Tuesday (pgTAP 164, A10 and A11)."""
    out: list[dict[str, Any]] = []
    for i in range(visit_week.DAYS):
        day = FRIDAY + timedelta(days=i)
        if day.weekday() == 6 or day == FULL:
            out.append({"date": day.isoformat(), "none": "closed" if day != FULL else "full"})
            continue
        out += [{"date": day.isoformat(), "start": t, "starts_at": f"{day}T{t}:00+05:30"} for t in (("19:30", "20:00") if i == 0 else TIMES) if (day, t) != (TAKEN, "11:00")]
    return out


LABELS = tuple(visit_label(r) for r in rows())


def instructions(language: str = "en", business: follow_up_mod.FollowUp = CLINIC, labels: tuple[str, ...] = LABELS, purpose: str = "inbound") -> str:
    return persona.system_prompt(business="X", assistant=None, language=language, purpose=purpose, facts=[], customer_first_name=None, visit_slots=labels, follow_up=business)


@pytest.mark.parametrize("business", [SHOP, CLINIC])
@pytest.mark.parametrize("language", LANGS)
def test_every_day_of_the_week_is_known_with_its_date(language: str, business: follow_up_mod.FollowUp) -> None:
    text = instructions(language, business)
    assert ("Fri 25 Dec (today): FREE 19:30, 20:00; Sat 26 Dec (tomorrow): FREE 10:00 to 20:00; Sun 27 Dec: CLOSED; Mon 28 Dec: FREE 10:00 to 20:00; Tue 29 Dec: FULL; "
            "Wed 30 Dec: FREE 10:00, 10:30, 11:30 to 20:00; Thu 31 Dec: FREE 10:00 to 20:00; Fri 1 Jan: FREE 10:00 to 20:00 (\"09:00 to 12:00\" means a free start every 30 minutes") in text
    assert "never say that it has none or is full" in text and "answer about THAT day" in text and "is FREE: agree to it at once" in text and "Never agree to a time that is not in the list" in text and visit_week.MORE not in text
    assert ("at most twice" in text) is business.walk_in
    assert persona.VISIT_WISH_SAID[language] not in text, "that line is for a business without a list"


@pytest.mark.parametrize("language", LANGS)
def test_a_later_date_is_a_wish_and_nothing_is_promised(language: str) -> None:
    text = instructions(language)
    assert "A date AFTER Fri 1 Jan is not in your list" in text and "promise nothing" in text and visit_week.LATER_SAID[language] in text


def test_a_call_we_make_promises_no_answer_about_a_later_date() -> None:
    text = instructions("en", purpose="sales_followup")   # its follow-up would be on nobody's list
    assert "A date AFTER Fri 1 Jan" in text and visit_week.LATER_SAID["en"] not in text and "only speak about the days up to then" in text


@pytest.mark.parametrize("fu", [None, CLINIC, SHOP, follow_up_mod.FollowUp("name", "Lakshmi")])
@pytest.mark.parametrize("language", LANGS)
def test_what_is_said_about_a_later_date_becomes_a_to_do_with_the_callers_number(language: str, fu: follow_up_mod.FollowUp | None) -> None:
    said = visit_week.LATER_SAID[language] if fu is None else follow_up_mod.in_rules(visit_week.LATER_SAID[language], fu, language)
    name = fu.name if fu else None
    assert promises.follow_up_promised([said], name), said
    result = outcome_mod.mark_follow_up(outcome_mod.CallOutcome("completed", "goodbye", "positive", "interested", captured={"visit_day": "Fri 8 Jan", "visit_time": "17:00"}, transcript=[{"who": "assistant", "text": said}]), "inbound", name)
    assert result.captured == {"visit_day": "Fri 8 Jan", "visit_time": "17:00", "follow_up": "question"}
    assert call_back_number.owes_a_call_back(result.captured, handover=False, do_not_call=False)


@pytest.mark.parametrize("said", ["మా owner గారు మీకు WhatsApp లో చెప్తారు.", "हमारी टीम आपको WhatsApp पर बता देगी।", "ನಮ್ಮ ಟೀಮ್ ನಿಮಗೆ ವಾಟ್ಸಾಪ್ ಅಥವಾ ಕಾಲ್ ಮಾಡಿ ಹೇಳ್ತಾರೆ.", "Lakshmi మీకు WhatsApp లో లేదా కాల్ చేసి చెప్తారు."])
def test_the_same_promise_in_other_words(said: str) -> None:
    assert promises.follow_up_promised([said], "Lakshmi")


class Model:
    def __init__(self, answer: str) -> None:
        self.answer, self.system = answer, ""

    async def stream(self, system: str, messages: list[dict[str, str]], model: str) -> Any:
        self.system = system
        yield self.answer


def after(answer: str, said: str = "Fine.") -> tuple[outcome_mod.CallOutcome, str]:
    model = Model(answer)
    base = outcome_mod.CallOutcome("completed", "goodbye", "unclear", None, transcript=[{"who": "caller", "text": "x"}, {"who": "assistant", "text": said}])
    offered = tuple(str(r["starts_at"]) for r in rows() if "starts_at" in r)
    got = asyncio.run(outcome_mod.from_model(model, "m", base, "te", FRIDAY.isoformat(), offered_slots=offered))
    return outcome_mod.mark_follow_up(got, "inbound"), model.system


def test_a_time_on_monday_is_kept_and_a_later_wish_is_a_to_do_whatever_was_said() -> None:
    monday, system = after('{"outcome": "positive", "visit_at": "2026-12-28T17:00:00+05:30"}')
    assert monday.captured == {"visit_at": "2026-12-28T17:00:00+05:30"} and "today is a Friday" in system
    for answer in ('{"captured": {"visit_day": "Fri 8 Jan", "visit_time": "17:00"}, "visit_wish": true}', '{"captured": {"visit_day": "Fri 8 Jan", "visit_time": "17:00", "visit_wish": true}}'):
        later, _ = after(answer)
        assert later.captured == {"visit_day": "Fri 8 Jan", "visit_time": "17:00", "follow_up": "question"}
    assert after('{"captured": {"visit_day": "Friday"}, "visit_wish": "no"}')[0].captured == {"visit_day": "Friday", "follow_up": "question"}   # (a day is never lost: 25 Dec 2026)
    assert after('{"captured": {"visit_day": "Fri 8 Jan"}, "visit_wish": "no"}')[0].captured == {"visit_day": "Fri 8 Jan", "follow_up": "question"}
    assert "follow_up" not in after('{"outcome": "positive"}')[0].captured


def test_a_free_time_is_accepted_and_one_that_is_not_free_never() -> None:
    got, system = after('{"visit_at": "2026-12-30T10:30:00+05:30", "visit_wish": true}')
    assert got.captured == {"visit_at": "2026-12-30T10:30:00+05:30"}, "free: a visit, whatever else the record says"
    assert "2026-12-30 (Wed): FREE 10:00, 10:30, 11:30 to 20:00" in system and "T10:30" not in system
    for at, day, time in (("2026-12-30T11:00:00+05:30", "Wed 30 Dec", "11:00"), ("2026-12-29T10:00:00+05:30", "Tue 29 Dec", "10:00"), ("2027-01-09T04:30:00+00:00", "Sat 9 Jan", "10:00"), ("2026-12-28T10:10:00+05:30", "Mon 28 Dec", "10:10")):
        assert after(f'{{"visit_at": "{at}"}}')[0].captured == {"visit_day": day, "visit_time": time, "follow_up": "question"}, "taken, full, later, between two times"
    for nothing in ("2026-12-20T10:00:00+05:30", "2026-12-30T11:00:00", "tomorrow"):
        assert after(f'{{"visit_at": "{nothing}"}}')[0].captured == {}


def exam(day: date, opens: int, closes: int) -> list[dict[str, Any]]:
    """The free half hours of a business open Monday to Saturday, read on `day` in the evening."""
    out: list[dict[str, Any]] = [{"date": day.isoformat(), "none": "over"}]
    for i in range(1, visit_week.DAYS):
        d = day + timedelta(days=i)
        out += [{"date": d.isoformat(), "none": "closed"}] if d.weekday() == 6 else [
            {"date": d.isoformat(), "start": f"{m // 60:02d}:{m % 60:02d}", "starts_at": f"{d}T{m // 60:02d}:{m % 60:02d}:00+05:30"} for m in range(opens, closes, 30)]
    return out


@pytest.mark.parametrize(("language", "said"), [("te", "పది గంటలకి వస్తాను, నా పేరు టెస్ట్ రాజు."), ("hi", "दस बजे ठीक है, मेरा नाम टेस्ट कुमार है।")])
def test_tomorrow_at_ten_is_booked_as_before(language: str, said: str) -> None:   # book-clinic-te and book-repair-hi of the exam, Friday 8 January 2027, 18:30
    slots = exam(date(2027, 1, 8), 540, 1080)
    text = instructions(language, CLINIC, tuple(visit_label(s) for s in slots))
    assert "Fri 8 Jan (today): OVER for today; Sat 9 Jan (tomorrow): FREE 09:00 to 17:30; Sun 10 Jan: CLOSED; Mon 11 Jan: FREE 09:00 to 17:30;" in text and "agree to it at once" in text
    base = outcome_mod.CallOutcome("completed", "goodbye", "unclear", None, transcript=[{"who": "caller", "text": said}])
    offered = tuple(str(s["starts_at"]) for s in slots if "starts_at" in s)
    got = asyncio.run(outcome_mod.from_model(Model('{"summary": "Wants a visit on Fri 9 Jan at 10.", "visit_at": "2027-01-09T10:00:00+05:30"}'), "m", base, language, "2027-01-08", offered_slots=offered))
    assert got.captured == {"visit_at": "2027-01-09T10:00:00+05:30"} and got.summary == "Wants a visit on Sat 9 Jan at 10." and not got.visit_wish


def named(*turns: str, today: str = "2027-01-08") -> call_days.Named:
    """The turns by turns, the caller first."""
    got = call_days.named([{"who": "assistant" if i % 2 else "caller", "text": t} for i, t in enumerate(turns)], today)
    assert got is not None
    return got


def record(turns: list[str], answer: str) -> outcome_mod.CallOutcome:
    slots = exam(date(2027, 1, 8), 540, 1080)
    base = outcome_mod.CallOutcome("completed", "goodbye", "unclear", None, transcript=[{"who": "assistant" if i % 2 else "caller", "text": t} for i, t in enumerate(turns)])
    got = asyncio.run(outcome_mod.from_model(Model(answer), "m", base, "en", "2027-01-08", offered_slots=tuple(str(s["starts_at"]) for s in slots if "starts_at" in s)))
    return outcome_mod.mark_follow_up(got, "inbound")


@pytest.mark.parametrize(("wrote", "right"), [("Fri 9 Jan", "Sat 9 Jan"), ("2027-01-09", "Sat 9 Jan"), ("Friday, 9 January", "Saturday, 9 January"), ("Friday the 9th of January", "Saturday the 9th of January"), ("Friday, January 9", "Saturday, January 9"),
                                              ("Thu 29 Jan", "Fri 29 Jan"), ("Fri 30 Jan", "Sat 30 Jan"), ("Thu 31 Dec", "Thu 31 Dec"), ("Friday", "Friday"), ("Sat 30 Feb", "Sat 30 Feb"), ("next Friday evening", "next Friday evening"), ("Tue 14 Dec", "Mon 14 Dec")])
def test_the_weekday_comes_from_the_date(wrote: str, right: str) -> None:
    assert named("x").text(wrote) == right
    assert call_days.named([], "") is None


@pytest.mark.parametrize("said", ["సోమవారం అపాయింట్మెంట్ కావాలి", "Monday appointment కావాలి", "सोमवार को आ सकती हूँ?", "ಸೋಮವಾರ ಬರಬಹುದಾ?", "Can I come on Monday?"])
def test_who_only_says_monday_gets_mondays_date(said: str) -> None:   # the exam: "Mon 9 Jan" (a Saturday)
    assert named(said).text("Mon 9 Jan") == "Mon 11 Jan"
    assert record([said], '{"captured": {"visit_day": "Mon 9 Jan"}, "visit_wish": true}').captured["visit_day"] == "Mon 11 Jan"
    wrong = record([said, "Any time?", "ok"], '{"visit_at": "2027-01-09T10:00:00+05:30"}').captured
    assert wrong == {"visit_day": "Mon 11 Jan", "visit_time": "10:00", "follow_up": "question"}, "Saturday was free, but nobody spoke of Saturday"
    assert record([said, "10?", "ok"], '{"visit_at": "2027-01-11T10:00:00+05:30"}').captured == {"visit_at": "2027-01-11T10:00:00+05:30"}


TODAY_FOR_TOMORROW = ('{"captured": {"visit_day": "Fri 8 Jan", "visit_time": "10:00"}, "visit_wish": true}', '{"captured": {"visit_day": "Fri 8 Jan", "visit_time": "10:00 AM"}}', '{"visit_at": "2027-01-08T10:00:00+05:30"}', '{"captured": {"visit_day": "tomorrow", "visit_time": "10:00"}}')
TOMORROW = {   # the caller, we, the caller, we: book-repair-hi, the first run, and the same call in the other languages
    "hi": ["कल सुबह AC सर्विस के लिए घर पर आ सकते हैं?", "जी, कौन सा समय ठीक रहेगा, सुबह नौ, दस या ग्यारह बजे?", "दस बजे ठीक है, मेरा नाम टेस्ट कुमार है।", "जी टेस्ट कुमार जी, कल सुबह दस बजे का time नोट कर लिया है। Owner ही इसे confirm करेंगे, WhatsApp पर या call करके बताएँगे।"],
    "te": ["రేపు ఉదయం డాక్టర్ అపాయింట్మెంట్ కావాలి.", "తొమ్మిది గంటలకా, పదకొండు గంటలకా?", "పది గంటలకి వస్తాను, నా పేరు టెస్ట్ రాజు.", "సరే అండీ, రేపు ఉదయం పది గంటలకి నోట్ చేశాను. మా టీమ్ కన్ఫర్మ్ చేస్తారు."],
    "kn": ["ನಾಳೆ ಬೆಳಿಗ್ಗೆ ಬರಬಹುದಾ?", "ಯಾವ ಸಮಯ ಸರಿ?", "ಹತ್ತು ಗಂಟೆಗೆ ಬರ್ತೀನಿ", "ಸರಿ ರೀ, ನಾಳೆ ಬೆಳಿಗ್ಗೆ 10 ಗಂಟೆಗೆ ನೋಟ್ ಮಾಡಿಕೊಂಡೆ."],
    "en": ["Can I come tomorrow morning?", "Sure, which time suits you?", "I will come at 10.", "Tomorrow at 10 in the morning, noted. The team will confirm the visit."],
}


@pytest.mark.parametrize("language", LANGS)
def test_tomorrow_is_the_day_after_the_call_and_a_free_time_agreed_to_is_booked(language: str) -> None:
    for answer in TODAY_FOR_TOMORROW:
        got = record(TOMORROW[language], answer).captured
        assert got == {"visit_day": "Sat 9 Jan", "visit_time": got["visit_time"], "visit_at": "2027-01-09T10:00:00+05:30"}, answer


@pytest.mark.parametrize(("said", "day"), [("Can I come the day after tomorrow at 10?", "Sun 10 Jan"), ("ఎల్లుండి పది గంటలకి రావచ్చా?", "Sun 10 Jan"), ("परसों दस बजे आ सकती हूँ?", "Sun 10 Jan"), ("ನಾಡಿದ್ದು ಹತ್ತು ಗಂಟೆಗೆ ಬರಬಹುದಾ?", "Sun 10 Jan"), ("Can I come tomorrow at 10?", "Sat 9 Jan")])
def test_without_a_clear_yes_it_is_a_wish_with_the_right_day(said: str, day: str) -> None:
    for answer in TODAY_FOR_TOMORROW[:1] + TODAY_FOR_TOMORROW[2:]:
        assert record([said], answer).captured == {"visit_day": day, "visit_time": "10:00", "follow_up": "question"}, answer


@pytest.mark.parametrize("turns", [
    ["Can I come tomorrow at 10?", "Yes, 10 is free. Shall I note it?", "I will think about it, not now."],
    ["Can I come tomorrow?", "At 10 or at 11?", "ok"],
    ["Can I come tomorrow?", "At 10?", "No."],
    ["I will come tomorrow at 10.", "Sorry, 10 is taken.", "Oh."],
    ["I will come tomorrow at 10.", "Fine.", "Or at 12."],
])
def test_no_clear_yes(turns: list[str]) -> None:
    assert "visit_at" not in record(turns, TODAY_FOR_TOMORROW[0]).captured


def test_a_clear_yes_to_the_time_we_named() -> None:
    for turns in (["Can I come tomorrow?", "At 10?", "Yes."], ["Can I come tomorrow at 10?", "Yes, tomorrow at 10 is fine.", "Okay, thank you."], ["Can I come tomorrow?", "At 10?", "Okay.", "Noted, tomorrow at 10."]):
        assert record(turns, TODAY_FOR_TOMORROW[0]).captured.get("visit_at") == "2027-01-09T10:00:00+05:30", turns


def test_another_day_named_after_tomorrow_is_not_overruled() -> None:
    monday = record(["Can I come tomorrow?", "We are full tomorrow. Monday at 10?", "Yes."], '{"visit_at": "2027-01-11T10:00:00+05:30"}').captured
    assert monday == {"visit_at": "2027-01-11T10:00:00+05:30"}
    later = record(["I am busy tomorrow. In three weeks at 10?"], '{"captured": {"visit_day": "Sat 30 Jan", "visit_time": "10:00"}, "visit_wish": true}').captured
    assert later == {"visit_day": "Sat 30 Jan", "visit_time": "10:00", "follow_up": "question"}
    taken = record(["I will come tomorrow at 10:10."], '{"captured": {"visit_day": "Fri 8 Jan", "visit_time": "10:10"}}').captured
    assert taken["visit_day"] == "Sat 9 Jan" and "visit_at" not in taken, "not a free time"


CLASH = "Friday, 9 Jan? (9 Jan is a Saturday: ask them)"


@pytest.mark.parametrize("said", ["I will come on Friday, 9 January at 10.", "శుక్రవారం జనవరి తొమ్మిది పది గంటలకి వస్తాను", "शुक्रवार 9 जनवरी को दस बजे आऊँगा", "ಶುಕ್ರವಾರ ಜನವರಿ 9 ಹತ್ತು ಗಂಟೆಗೆ ಬರ್ತೀನಿ"])
def test_a_weekday_and_a_date_that_do_not_fit_are_a_question_and_never_a_visit(said: str) -> None:
    for answer in ('{"visit_at": "2027-01-09T10:00:00+05:30"}', '{"captured": {"visit_day": "Fri 9 Jan", "visit_time": "10:00"}, "visit_wish": true}', '{"captured": {"visit_day": "Sat 9 Jan", "visit_time": "10:00"}}'):
        assert record([said], answer).captured == {"visit_day": CLASH, "visit_time": "10:00", "follow_up": "question"}
    assert len(CLASH) <= outcome_mod.MAX_CAPTURED_VALUE


def test_cleared_up_on_the_call_it_is_no_question() -> None:
    said, answer = "I will come on Friday, 9 January at 10.", '{"visit_at": "2027-01-09T10:00:00+05:30"}'
    booked = {"visit_at": "2027-01-09T10:00:00+05:30"}
    assert record([said, "9 January is a Saturday. Do you mean Saturday?", "Yes, at 10."], answer).captured == booked
    assert record([said, "Which day do you mean?", "Saturday."], answer).captured == booked
    assert "visit_at" not in record([said, "Friday, 9 January at 10, noted.", "Thanks."], answer).captured, "said back as wrong as it came"
    assert "visit_at" not in record([said, "9 January is a Saturday. Do you mean Saturday?"], answer).captured, "they hung up"
    other = record(["My sister's wedding is on Friday, 20 January.", "Congratulations!", "Can I come tomorrow at 10?"], answer).captured
    assert other == booked, "the day they contradicted themselves on is not the visit"


def test_only_the_text_is_cut_never_what_is_free() -> None:
    clock = [f"{m // 60:02d}:{m % 60:02d}" for m in range(0, 1440, 15)]
    whole = [{"date": (FRIDAY + timedelta(days=i)).isoformat(), "start": t, "starts_at": f"{FRIDAY + timedelta(days=i)}T{t}:00+05:30"} for i in range(8) for t in clock]
    text = visit_week.rule([visit_label(s) for s in whole], walk_in=True) or ""
    assert "Fri 25 Dec (today): FREE 00:00 to 23:45;" in text and "every 15 minutes" in text and "before 06:00 only when they ask" in text and len(text) < 2400
    holes = [s for s in whole if int(s["start"][:2]) % 2 or s["start"].endswith("00")]   # twelve pieces and more a day
    text = visit_week.rule([visit_label(s) for s in holes], walk_in=False) or ""
    assert text.count(visit_week.MORE) == 9 and "there never say that a time is not free" in text and len(text) < 3200
    offered = tuple(s["starts_at"] for s in holes)
    base = outcome_mod.CallOutcome("completed", "goodbye", "unclear", None, transcript=[{"who": "caller", "text": "x"}])
    got = asyncio.run(outcome_mod.from_model(Model('{"visit_at": "2026-12-28T23:45:00+05:30"}'), "m", base, "en", FRIDAY.isoformat(), offered_slots=offered))
    assert got.captured == {"visit_at": "2026-12-28T23:45:00+05:30"}, "not written, but free"


def test_every_time_said_is_free_and_every_free_time_is_said() -> None:
    import random

    rng = random.Random(7)   # noqa: S311 - a test's own dice
    for _ in range(300):
        step = rng.choice((15, 20, 30, 45, 60))
        free = [m for m in range(540, 1200, step) if rng.random() < 0.9]
        times = [f"{m // 60:02d}:{m % 60:02d}" for m in free]
        real = visit_week.step_of([times])
        pieces = visit_week.ranges(times, real)
        read: list[int] = []
        for p in pieces:
            if p == visit_week.MORE:
                continue
            ends = [int(x[:2]) * 60 + int(x[3:]) for x in p.split(" to ")]
            read += range(ends[0], ends[-1] + 1, real or 1)
        assert set(read) <= set(free) and (visit_week.MORE in pieces or read == free)


def guard(at: datetime, closed: list[str] | None = None) -> hours_guard.Guard:
    week = {day: {"open": "10:00", "close": "20:30"} for day in shop_hours.KEYS} | {"sun": None}
    hours = shop_hours.of({"hours": {"weekly": week, "closed_dates": closed or []}})
    assert hours is not None
    return hours_guard.Guard(hours, lambda: at, slots=LABELS)


ANSWERS = {   # (the caller, true answers): none may be stopped or changed
    "en": [("Can I come on Monday?", ["Yes, on Monday, 28 December, you can come at 10 in the morning or at 5 in the evening."]), ("Can I come on Sunday?", ["We are closed on Sunday.", "You can come on Monday at 10 in the morning."]),
           ("Can I come next Friday?", ["On Friday, 1 January, you can come at 12 or at 5 in the evening."]), ("Can I come on Tuesday?", ["Tuesday is full.", "You can come on Wednesday at 10 in the morning."])],
    "te": [("Monday appointment కావాలి", ["Monday ఉదయం పది గంటలకి గానీ సాయంత్రం ఐదు గంటలకి గానీ రావచ్చు అండీ."]), ("Sunday రావచ్చా?", ["Sunday సెలవు అండీ.", "Monday ఉదయం పది గంటలకి రావచ్చు అండీ."])],
    "hi": [("क्या मैं सोमवार को आ सकती हूँ?", ["सोमवार को सुबह दस बजे या शाम पाँच बजे आ सकती हैं जी।"]), ("रविवार को आ सकती हूँ?", ["रविवार को बंद है जी।"])],
    "kn": [("ಸೋಮವಾರ ಬರಬಹುದಾ?", ["ಸೋಮವಾರ ಬೆಳಿಗ್ಗೆ ಹತ್ತು ಗಂಟೆಗೆ ಅಥವಾ ಸಂಜೆ ಐದು ಗಂಟೆಗೆ ಬರಬಹುದು ರೀ."]), ("ಭಾನುವಾರ ಬರಬಹುದಾ?", ["ಭಾನುವಾರ ರಜೆ ರೀ."])],
}


@pytest.mark.parametrize("language", LANGS)
def test_the_check_of_the_hours_lets_the_true_answers_through(language: str) -> None:
    for caller, replies in [*ANSWERS[language], (ANSWERS[language][0][0], [visit_week.LATER_SAID[language]])]:
        g = guard(datetime(2026, 12, 25, 18, 45, tzinfo=IST))
        g.heard(caller)
        for reply in replies:
            assert g.check(reply, language) == reply, caller


def test_next_fridays_times_do_not_open_a_closed_today() -> None:
    slots = hours_guard._Slots.of(("Fri 25 Dec CLOSED", "Sat 26 Dec 10:00", "Fri 1 Jan 10:00"))
    assert slots.days == {5}
    assert hours_guard._Slots.of(("Tue 3 Nov 10:00", "Tue 3 Nov 12:00")).taken == ((1, 600), (1, 720))


class Store(InboundStore):
    def __init__(self, week: Any) -> None:
        self.week, self.asked = week, []   # type: ignore[var-annotated]

    def _call(self, function: str, args: dict[str, Any]) -> Any:
        if function != "visit_slots_for_call":
            return None
        self.asked.append((args.get("p_days", 3), args.get("p_limit", 6)))
        if "p_days" in args:
            if isinstance(self.week, Exception):
                raise self.week
            return self.week
        return [{"date": "2026-12-26", "start": "10:00", "starts_at": "2026-12-26T10:00:00+05:30"}]


def read(week: Any) -> tuple[Any, Store]:
    store = Store(week)
    service: Any = SimpleNamespace(store=store, language="te", employees_on=False, monitor_allowed=False)
    return asyncio.run(gather_call_inputs(service, uuid.uuid4())), store


def test_a_call_asks_once_for_the_whole_week_and_an_older_database_gives_the_short_list() -> None:
    inputs, store = read(rows())
    assert store.asked == [(8, 800)] and inputs.slots == rows()
    inputs, store = read(RuntimeError("invalid input"))
    assert sorted(store.asked) == [(3, 6), (3, 12), (8, 800)] and len(inputs.slots) == 1
    old = tuple(visit_label(s) for s in inputs.slots)
    assert "offer ONLY these free times, one or two at a time: Sat 26 Dec 10:00. Never offer" in instructions(labels=old), "the instructions of before"
    inputs, store = read([])
    assert store.asked == [(8, 800)] and inputs.slots == [], "no visits here: nothing more is asked"


def test_the_call_and_the_practice_call_get_the_same_list(monkeypatch: pytest.MonkeyPatch) -> None:
    import app.telephony.inbound_routes as inbound

    seen: dict[str, Any] = {}
    monkeypatch.setattr(inbound, "phone_parts", lambda bv, business, language, choice, training, labels, **kw: seen.update(labels=labels) or (None, "m"))
    inputs, store = read(rows())
    service: Any = SimpleNamespace(store=store, llm_choice="haiku", first_token_s=1.0, recording_notice=False)
    build_call_parts(service, None, "X", "te", inputs)   # app/browser_voice/routes.py practice_parts uses the same two functions
    assert seen["labels"] == LABELS


def test_the_longer_list_stays_small() -> None:
    old = instructions(labels=LABELS[:6])
    assert len(instructions()) - len(old) < 1700, "about 400 tokens more in the instructions"
