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
from app.telephony import call_back_number, hours_guard, persona, promises, shop_hours, visit_week
from app.telephony import outcome as outcome_mod
from app.telephony.inbound_routes import build_call_parts, gather_call_inputs, visit_label
from app.telephony.inbound_store import InboundStore
from app.telephony.shop_hours import IST

LANGS = ("te", "hi", "kn", "en")
FRIDAY = date(2026, 12, 25)
SHOP, CLINIC = follow_up_mod.effective(None, "textiles"), follow_up_mod.effective(None, "clinic")
TIMES = ("10:00", "12:00", "17:00", "19:00")
FULL = FRIDAY + timedelta(days=4)   # Tuesday


def rows() -> list[dict[str, Any]]:
    """What the database gives on Friday 25 Dec 2026 at 18:45: the evening's last part, no Sunday, a full Tuesday (pgTAP 164, A10 and A11)."""
    out: list[dict[str, Any]] = []
    for i in range(visit_week.DAYS):
        day = FRIDAY + timedelta(days=i)
        if day.weekday() == 6 or day == FULL:
            out.append({"date": day.isoformat(), "none": "closed" if day != FULL else "full"})
            continue
        out += [{"date": day.isoformat(), "start": t, "starts_at": f"{day}T{t}:00+05:30"} for t in (("19:30",) if i == 0 else TIMES)]
    return out


LABELS = tuple(visit_label(r) for r in rows())


def instructions(language: str = "en", business: follow_up_mod.FollowUp = CLINIC, labels: tuple[str, ...] = LABELS, purpose: str = "inbound") -> str:
    return persona.system_prompt(business="X", assistant=None, language=language, purpose=purpose, facts=[], customer_first_name=None, visit_slots=labels, follow_up=business)


@pytest.mark.parametrize("business", [SHOP, CLINIC])
@pytest.mark.parametrize("language", LANGS)
def test_every_day_of_the_week_is_known_with_its_date(language: str, business: follow_up_mod.FollowUp) -> None:
    text = instructions(language, business)
    assert ("Fri 25 Dec (today): 19:30; Sat 26 Dec (tomorrow): 10:00, 12:00, 17:00, 19:00; Sun 27 Dec: closed; Mon 28 Dec: 10:00, 12:00, 17:00, 19:00; Tue 29 Dec: no free time; "
            "Wed 30 Dec: 10:00, 12:00, 17:00, 19:00; Thu 31 Dec: 10:00, 12:00, 17:00, 19:00; Fri 1 Jan: 10:00, 12:00, 17:00, 19:00.") in text
    assert "answer about THAT day" in text and "never say that another hour of an open day is not available" in text and "Never offer or agree to any other time" in text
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
    assert not promises.follow_up_promised([said.rstrip(".।") + "?"], "Lakshmi"), "a question is no promise"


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
    assert after('{"captured": {"visit_day": "Fri 8 Jan"}, "visit_wish": "no"}')[0].captured == {"visit_day": "Fri 8 Jan"}
    assert "follow_up" not in after('{"outcome": "positive"}')[0].captured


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
    slots = hours_guard._Slots.of(("Fri 25 Dec closed", "Sat 26 Dec 10:00", "Fri 1 Jan 10:00"))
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
    assert store.asked == [(8, 32)] and inputs.slots == rows()
    inputs, store = read(RuntimeError("invalid input"))
    assert sorted(store.asked) == [(3, 6), (3, 12), (8, 32)] and len(inputs.slots) == 1
    old = tuple(visit_label(s) for s in inputs.slots)
    assert "offer ONLY these free times, one or two at a time: Sat 26 Dec 10:00. Never offer" in instructions(labels=old), "the instructions of before"
    inputs, store = read([])
    assert store.asked == [(8, 32)] and inputs.slots == [], "no visits here: nothing more is asked"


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
    assert len(instructions()) - len(old) < 1400, "about 350 tokens more in the instructions"
