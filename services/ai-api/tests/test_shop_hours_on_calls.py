"""A caller never hears a wrong opening time or day (24 Dec 2026: saved 10:30 to 20:30, said "ఉదయం పది గంటల నుంచి" and "పది గంటల నలభై ఐదు నిమిషాల నుంచి"). The ready words, the reader of spoken times, the guard on the voice, the
cut of a streamed reply and the example calls, in te, hi, kn and en."""

# ruff: noqa: E501
from __future__ import annotations

from collections.abc import Iterator
from datetime import datetime
from typing import Any

import pytest

from app.conversation.chunker import ClauseBuffer
from app.talk_training import routes as tt
from app.talk_training.guard import GuardedTts
from app.talk_training.models import TalkTraining
from app.telephony import clock_words, hours_guard, persona, shop_hours
from app.telephony import fact_pack as fp

FOUR = ("en", "te", "hi", "kn")
OPEN = {"open": "10:30", "close": "20:30"}
WEEK: dict[str, Any] = {d: OPEN for d in ("mon", "tue", "wed", "thu", "fri", "sat")} | {"sun": None}
RAW: dict[str, Any] = {"hours": {"weekly": WEEK, "closed_dates": []}, "notes": "Mornings are quiet, we are there from 10:30.", "faqs": []}
NOW = datetime(2026, 12, 24, 11, 20, tzinfo=fp.IST)   # a Thursday


def saved(**more: Any) -> shop_hours.ShopHours:
    hours = shop_hours.of({**RAW, **more})
    assert hours is not None
    return hours


def guard(caller: str = "", now: datetime = NOW, **more: Any) -> hours_guard.Guard:
    g = hours_guard.Guard(saved(**more), lambda: now)
    g.heard(caller)
    return g


# ------------------------------------------------------------------------------------------------ the words
@pytest.mark.parametrize("language", FOUR)
def test_every_minute_of_the_day_is_written_and_read_back_as_itself(language: str) -> None:
    for start in range(1440):
        end = (start + 607) % 1440 or 1440
        said = clock_words.span(start, end, language)
        assert [(t.minute, t.role) for t in clock_words.read(said)] == [(start % 720, "from"), (end % 720, "to")], said


@pytest.mark.parametrize(("start", "end", "en", "te", "hi", "kn"), [
    (600, 1200, "from 10 in the morning to 8 in the evening", "ఉదయం పది గంటల నుంచి రాత్రి ఎనిమిది గంటల వరకు", "सुबह दस बजे से रात आठ बजे तक", "ಬೆಳಿಗ್ಗೆ ಹತ್ತು ಗಂಟೆಯಿಂದ ರಾತ್ರಿ ಎಂಟು ಗಂಟೆವರೆಗೆ"),
    (630, 1230, "from 10:30 in the morning to 8:30 in the evening", "ఉదయం పదిన్నర నుంచి రాత్రి ఎనిమిదిన్నర వరకు", "सुबह साढ़े दस बजे से रात साढ़े आठ बजे तक", "ಬೆಳಿಗ್ಗೆ ಹತ್ತೂವರೆ ಗಂಟೆಯಿಂದ ರಾತ್ರಿ ಎಂಟೂವರೆ ಗಂಟೆವರೆಗೆ"),
    (555, 1125, "from 9:15 in the morning to 6:45 in the evening", "ఉదయం తొమ్మిది పదిహేను నుంచి సాయంత్రం ఆరు నలభై ఐదు వరకు", "सुबह सवा नौ बजे से शाम पौने सात बजे तक", "ಬೆಳಿಗ್ಗೆ ಒಂಬತ್ತೂಕಾಲು ಗಂಟೆಯಿಂದ ಸಂಜೆ ಆರೂಮುಕ್ಕಾಲು ಗಂಟೆವರೆಗೆ"),
    (810, 870, "from 1:30 in the afternoon to 2:30 in the afternoon", "మధ్యాహ్నం ఒకటిన్నర నుంచి మధ్యాహ్నం రెండున్నర వరకు", "दोपहर डेढ़ बजे से दोपहर ढाई बजे तक", "ಮಧ್ಯಾಹ್ನ ಒಂದೂವರೆ ಗಂಟೆಯಿಂದ ಮಧ್ಯಾಹ್ನ ಎರಡೂವರೆ ಗಂಟೆವರೆಗೆ"),
    (720, 1440, "from 12 noon to midnight", "మధ్యాహ్నం పన్నెండు గంటల నుంచి రాత్రి పన్నెండు గంటల వరకు", "दोपहर बारह बजे से रात बारह बजे तक", "ಮಧ್ಯಾಹ್ನ ಹನ್ನೆರಡು ಗಂಟೆಯಿಂದ ರಾತ್ರಿ ಹನ್ನೆರಡು ಗಂಟೆವರೆಗೆ"),
    (560, 785, "from 9:20 in the morning to 1:05 in the afternoon", "ఉదయం తొమ్మిది ఇరవై నుంచి మధ్యాహ్నం ఒంటి గంట ఐదు నిమిషాల వరకు", "सुबह नौ बजकर बीस मिनट से दोपहर एक बजकर पाँच मिनट तक", "ಬೆಳಿಗ್ಗೆ ಒಂಬತ್ತು ಗಂಟೆ ಇಪ್ಪತ್ತು ನಿಮಿಷದಿಂದ ಮಧ್ಯಾಹ್ನ ಒಂದು ಗಂಟೆ ಐದು ನಿಮಿಷದವರೆಗೆ"),
])
def test_the_forms_people_say(start: int, end: int, en: str, te: str, hi: str, kn: str) -> None:
    for language, words in zip(FOUR, (en, te, hi, kn), strict=True):
        assert clock_words.span(start, end, language) == clock_words.nfc(words)


@pytest.mark.parametrize("text", ["రెండు గంటలు పడుతుంది", "two hours", "25 sarees", "10 percent", "रोज़ दो घंटे", "ಎರಡು ಗಂಟೆಗಳು", "it is 2.5 km", "రెండు రోజులు", "Rs 1,250", "సోమవారం నుంచి శనివారం వరకు"])
def test_a_length_an_amount_or_a_day_is_not_a_time(text: str) -> None:
    assert clock_words.read(text) == []


@pytest.mark.parametrize("language", FOUR)
def test_the_week_ready_to_say(language: str) -> None:
    assert saved().week(language) == {
        "en": "We are open Monday to Saturday from 10:30 in the morning to 8:30 in the evening. We are closed on Sunday.",
        "te": "Monday నుంచి Saturday వరకు, ఉదయం పదిన్నర నుంచి రాత్రి ఎనిమిదిన్నర వరకు తెరిచి ఉంటాం అండీ. Sunday సెలవు.",
        "hi": clock_words.nfc("सोमवार से शनिवार, सुबह साढ़े दस बजे से रात साढ़े आठ बजे तक खुला रहता है जी। रविवार को बंद रहता है।"),
        "kn": "ಸೋಮವಾರದಿಂದ ಶನಿವಾರದವರೆಗೆ, ಬೆಳಿಗ್ಗೆ ಹತ್ತೂವರೆ ಗಂಟೆಯಿಂದ ರಾತ್ರಿ ಎಂಟೂವರೆ ಗಂಟೆವರೆಗೆ ತೆರೆದಿರುತ್ತೆ ರೀ. ಭಾನುವಾರ ರಜೆ.",
    }[language]


# ------------------------------------------------------------------------------------------------ the instructions
def told(language: str, now: datetime = NOW, raw: dict[str, Any] = RAW) -> str:
    pack = fp.build(raw, now=now)
    return persona.system_prompt(business="Example Shop", assistant="Asha", language=language, purpose="inbound", facts=shop_hours.facts(pack.facts, pack.shop_hours, language, now), customer_first_name=None)


@pytest.mark.parametrize("language", FOUR)
def test_the_instructions_hold_the_ready_words_and_no_24_hour_digits(language: str) -> None:
    text = told(language)
    assert saved().week(language) in text and "OPENING HOURS are KNOWN" in text and "20:30" not in text and "10:30 to 20:30" not in text
    assert "the business is OPEN" in text and "the saved hours in the facts are right" in text
    assert not any(shop_hours._ASKS.search(a) and shop_hours._DODGE.search(b) for a, b in zip(text.splitlines(), text.splitlines()[1:], strict=False) if a.startswith("Caller:")), "no example teaches 'the team will call you with the timings'"


def test_without_saved_hours_nothing_changes() -> None:
    raw = {**RAW, "hours": {"days": [1, 2], "from_minute": 600, "to_minute": 1140}}
    pack = fp.build(raw, now=NOW)
    assert pack.shop_hours is None and hours_guard.guard_for(pack) is None and shop_hours.facts_for(pack, "te") == list(pack.facts)
    assert fp.HOURS_UNKNOWN in told("te", raw=raw) and "OPENING HOURS are KNOWN" not in told("te", raw=raw)
    assert "Our team will call you with the shop timings" in told("en", raw=raw)
    assert shop_hours.facts_for(fp.build(RAW, now=NOW), "ta") == list(fp.build(RAW, now=NOW).facts), "a language without ready words keeps the line it had"


def test_today_and_tomorrow_are_india_days_also_around_midnight() -> None:
    raw = {**RAW, "hours": {"weekly": WEEK, "closed_dates": ["2026-12-25"]}}
    from datetime import UTC
    before = told("en", datetime(2026, 12, 24, 18, 25, tzinfo=UTC), raw)   # 23:55 in India, still the 24th
    assert "Now it is Thursday 24 December 2026, 23:55" in before and "\"We are closed tomorrow.\"" in before and "after 0:00 today is Friday" in before
    after = told("en", datetime(2026, 12, 24, 18, 35, tzinfo=UTC), raw)   # 00:05 on the 25th in India; the cached rows are the same ones
    assert "Now it is Friday 25 December 2026, 00:05" in after and "\"We are closed today.\"" in after and "about tomorrow (saturday) say: \"we are open tomorrow from 10:30" in after.lower() and "after 0:00" not in after
    assert "Special closed dates (2026-12-25)" in after and "Special closed dates" not in told("en", datetime(2026, 12, 26, 9, 0, tzinfo=fp.IST), raw)


# ------------------------------------------------------------------------------------------------ the guard: what it puts right
WRONG = [
    ("te", "ఉదయం పది గంటల నుంచి షాప్ తెరిచే ఉంటుందండీ."),
    ("te", "సోమవారం నుంచి శనివారం వరకు, ఉదయం పది గంటల నలభై ఐదు నిమిషాల నుంచి రాత్రి ఎనిమిది గంటల నలభై ఐదు నిమిషాల వరకు తెరిచి ఉంటుంది."),
    ("te", "ఉదయం పది గంటలకు తెరుస్తాం అండీ."), ("te", "రాత్రి తొమ్మిది గంటలకు మూస్తాం అండీ."), ("te", "ఆదివారం కూడా షాప్ తెరిచి ఉంటుంది అండీ."), ("te", "ప్రతి రోజూ ఓపెన్ ఉంటుంది అండీ."),
    ("hi", "दुकान सुबह दस बजे से रात साढ़े आठ बजे तक खुली रहती है।"), ("hi", "हम सुबह ग्यारह बजे खोलते हैं।"), ("hi", "दुकान रात नौ बजे बंद होती है।"), ("hi", "रविवार को भी दुकान खुली रहती है।"), ("hi", "हर दिन दुकान खुली रहती है जी।"),
    ("kn", "ಬೆಳಿಗ್ಗೆ 10 ರಿಂದ ರಾತ್ರಿ 8:30 ವರೆಗೆ ತೆರೆದಿರುತ್ತೆ."), ("kn", "ಬೆಳಿಗ್ಗೆ ಹತ್ತು ಗಂಟೆಗೆ ತೆರೆಯುತ್ತೇವೆ."), ("kn", "ರಾತ್ರಿ ಒಂಬತ್ತು ಗಂಟೆಗೆ ಮುಚ್ಚುತ್ತೇವೆ."), ("kn", "ಭಾನುವಾರ ಅಂಗಡಿ ಓಪನ್ ಇರುತ್ತೆ."),
    ("en", "We are open from 10 AM to 8:30 PM."), ("en", "We open at 10 in the morning."), ("en", "We are open Monday to Saturday, 10 to 8."), ("en", "We open at 10:30 and close at 9."), ("en", "Yes, we are open on Sunday."), ("en", "We're open from ten forty-five to eight forty-five."),
]


@pytest.mark.parametrize(("language", "said"), WRONG)
def test_a_wrong_time_or_day_is_replaced_by_the_saved_hours(language: str, said: str) -> None:
    g = guard()
    assert g.check(said, language).endswith(saved().week(language)) and g.wrong_times == 1


RIGHT = [
    ("te", "లేదండీ, ఆదివారం షాప్ మూసి ఉంటుంది. సోమవారం నుంచి శనివారం వరకు, ఉదయం పది గంటల ముప్పై నిమిషాల నుంచి రాత్రి ఎనిమిది గంటల ముప్పై నిమిషాల వరకు ఓపెన్ ఉంటుంది. మీరు ఏ రోజు రావాలనుకుంటున్నారు?"),
    ("te", "షాప్ సోమవారం నుంచి శనివారం వరకు ఉదయం పది గంటల ముప్పై నిమిషాలకు తెరుస్తాం అండీ, రాత్రి ఎనిమిది గంటల ముప్పై నిమిషాల వరకు ఉంటుంది. ఆదివారం మూసి ఉంటుంది అండీ."),
    ("hi", "जी, हम सोमवार से शनिवार सुबह साढ़े दस बजे से रात साढ़े आठ बजे तक खुले रहते हैं। रविवार को दुकान बंद रहती है।"),
    ("kn", "ಸೋಮವಾರದಿಂದ ಶನಿವಾರ, ಬೆಳಿಗ್ಗೆ 10:30 ರಿಂದ ರಾತ್ರಿ 8:30 ವರೆಗೆ ತೆರೆದಿರುತ್ತೆ, ಭಾನುವಾರ ಬಂದ್ ಇರುತ್ತೆ. ಬೆಳಿಗ್ಗೆ 10:30 ರಿಂದ 12:30 ಒಳ್ಳೆ ಸಮಯ, ಯಾವ ದಿನ ಬರಬೇಕು ಅಂತ ಇದ್ದೀರಾ?"),
    ("en", "We are open Monday to Saturday, 10:30 AM to 8:30 PM, and closed on Sunday."), ("en", "We open at half past ten."), ("en", "We are open till 8:30 tonight."),
]
UNTOUCHED = [
    # a visit, a call-back, a booking, a quiet time
    ("te", "ఉదయం పది ముప్పై నుంచి పన్నెండు ముప్పై వరకు రద్దీ తక్కువగా ఉంటుంది అండీ."), ("te", "రేపు పదకొండు గంటలకు రండి అండీ."), ("te", "సాయంత్రం ఐదు గంటలకు మా టీమ్ కాల్ చేస్తారు."), ("te", "మీ అపాయింట్మెంట్ నాలుగు గంటలకు ఉంది అండీ."),
    ("hi", "कल सुबह ग्यारह बजे आइए जी।"), ("hi", "शाम पाँच बजे हमारी टीम कॉल करेगी।"), ("hi", "आपकी बुकिंग चार बजे की है।"), ("kn", "ನಾಳೆ ಹನ್ನೊಂದು ಗಂಟೆಗೆ ಬನ್ನಿ ರೀ."), ("kn", "ಸಂಜೆ ಐದು ಗಂಟೆಗೆ ನಮ್ಮ ಟೀಮ್ ಕಾಲ್ ಮಾಡ್ತಾರೆ."), ("kn", "ಬೆಳಿಗ್ಗೆ 11 ರಿಂದ 12 ತುಂಬಾ ಶಾಂತವಾಗಿರುತ್ತೆ."),
    ("en", "Sure, mornings are quiet, so 10:30 to 12:30 is a good time."), ("en", "Your visit is booked for 4 PM tomorrow."), ("en", "Come between 11 and 12, we are open then."), ("en", "The team will call you at 5."),
    # deliveries, another shop, a bank, a festival, lunch
    ("te", "డెలివరీ ఉదయం తొమ్మిది నుంచి ఆరు వరకు ఓపెన్ ఉంటుంది."), ("te", "బ్యాంక్ పది గంటలకు తెరుస్తారు అండీ."), ("te", "పక్క షాప్ తొమ్మిది గంటలకు తెరుస్తారు."), ("hi", "बैंक दस बजे खुलता है।"), ("hi", "डिलीवरी सुबह नौ बजे से छह बजे तक खुली रहती है।"),
    ("kn", "ಬ್ಯಾಂಕ್ ಹತ್ತು ಗಂಟೆಗೆ ತೆರೆಯುತ್ತೆ."), ("en", "The bank opens at 10."), ("en", "The other shop is open on Sunday."), ("en", "Delivery is open from 9 to 6."), ("en", "We are open but take a lunch break from 1 to 2."),
    # a question, a "not", a time inside the hours, no time at all
    ("en", "We are not open at 10."), ("en", "Did you want to know if we are open at 10?"), ("te", "ఆదివారం తెరిచి ఉండదు అండీ."), ("te", "సాయంత్రం నాలుగు గంటలకు షాప్ తెరిచే ఉంటుంది అండీ."), ("hi", "रविवार को दुकान खुली नहीं रहती।"), ("en", "We are open at 4, yes."), ("kn", "ಭಾನುವಾರ ಅಂಗಡಿ ತೆರೆದಿರಲ್ಲ ಇಲ್ಲ ರೀ."),
    ("en", "You can pick it up from 5, we are open."), ("en", "Our sale opens at 9 on Friday."), ("en", "Admissions are open from 10 to 5."), ("en", "The doctor is available from 6 to 8, the clinic is open."), ("en", "The new branch opens on 5 January."),
    ("en", "Yes, we are open every day from Monday to Saturday."), ("en", "We are closed on Sunday but open every other day."), ("te", "Sunday కాకుండా ప్రతి రోజూ ఓపెన్ అండీ."), ("te", "ఆదివారం తప్ప ప్రతి రోజూ తెరిచి ఉంటుంది."), ("hi", "रविवार छोड़कर हर दिन दुकान खुली रहती है।"), ("kn", "ಭಾನುವಾರ ಬಿಟ್ಟು ಪ್ರತಿದಿನ ತೆರೆದಿರುತ್ತೆ."),
    ("hi", "आप सोमवार से शनिवार कभी भी आ सकते हैं, दुकान खुली रहती है।"), ("te", "డాక్టర్ గారు ఆరు నుంచి ఎనిమిది వరకు ఉంటారు అండీ."), ("te", "మీరు నాలుగు గంటలకు వస్తాను అన్నారు కదా, షాప్ తెరిచే ఉంటుంది."),
    ("en", "The saree opens up to 6 metres, 2 hours of work."), ("te", "బట్ట తెరిచి చూపిస్తాను అండీ, రెండు గంటలు పడుతుంది."),
]


@pytest.mark.parametrize(("language", "said"), [*RIGHT, *UNTOUCHED])
def test_a_sentence_that_is_right_or_about_something_else_is_never_touched(language: str, said: str) -> None:
    g = guard("రేపు రావచ్చా?")
    assert g.check(said, language) == said and (g.wrong_times, g.dodges) == (0, 0)


@pytest.mark.parametrize("language", FOUR)
def test_the_ready_words_pass_their_own_guard(language: str) -> None:
    for week in (WEEK, {**WEEK, "sat": {"open": "09:15", "close": "13:45"}}, {d: OPEN for d in WEEK}, {**{d: None for d in WEEK}, "wed": {"open": "18:00", "close": "24:00"}},
                 {**WEEK, "mon": None, "tue": {"open": "08:00", "close": "12:20"}, "sun": {"open": "09:05", "close": "13:00"}}):
        hours = {"weekly": week, "closed_dates": ["2026-12-25"]}
        now = datetime(2026, 12, 24, 11, 0, tzinfo=fp.IST)
        g = guard(now=now, hours=hours)
        mine = saved(hours=hours)
        for said in (mine.week(language), mine.one_day(now.date(), shop_hours._TODAY[language], language), mine.one_day(datetime(2026, 12, 25).date(), shop_hours._TOMORROW[language], language), mine.closed_on(mine.coming_closed(now), language)):
            assert g.check(said, language) == said


def test_what_the_owner_wrote_and_what_the_caller_named_are_left_alone() -> None:
    assert guard(notes="On Saturdays before the wedding season we are open till 10.").check("Before the wedding season we are open till 10.", "en") == "Before the wedding season we are open till 10."
    assert guard(notes="Sunday open by request.").check("We are open on Sunday.", "en") == "We are open on Sunday."
    assert guard("I am free from 2 to 4, is that fine for a blouse fitting?").check("Yes, we are open from 2 to 4.", "en") == "Yes, we are open from 2 to 4."
    assert guard("Do you open at 10?").check("Yes, we open at 10.", "en") == "No, we" + saved().week("en")[2:], "but not when the hours are all they asked about"


def test_different_days_and_closed_dates() -> None:
    week = {**WEEK, "sat": {"open": "10:00", "close": "14:00"}}
    hours = {"weekly": week, "closed_dates": ["2026-12-25"]}
    assert guard(hours=hours).check("Saturday we are open from 10 to 2.", "en") == "Saturday we are open from 10 to 2."
    assert "10 in the morning to 2" in guard(hours=hours).check("On Saturday we are open from 10:30 to 8:30.", "en"), "right on another day, wrong on this one"
    assert guard(hours=hours).check("రేపు షాప్ తెరిచి ఉంటుంది అండీ.", "te") == "రేపు సెలవు అండీ."
    late = guard(now=datetime(2026, 12, 25, 0, 1, tzinfo=fp.IST), hours=hours)
    assert late.check("We are open today.", "en") == "We are closed today.", "the day is read when the sentence is said, not when the call began"


# ------------------------------------------------------------------------------------------------ "I will ask the owner"
@pytest.mark.parametrize(("language", "caller", "said"), [
    ("te", "ఆదివారం షాప్ తెరిచి ఉంటుందా?", "దాని గురించి owner గారిని అడిగి మీకు చెప్తాం అండీ."), ("te", "షాప్ ఎన్ని గంటలకు తెరుస్తారు?", "టైమింగ్స్ నా దగ్గర లేవు అండీ. మా టీమ్ మీకు కాల్ చేసి చెప్తారు, సరేనా?"),
    ("hi", "दुकान कितने बजे खुलती है?", "मैं owner से पूछकर बताती हूँ जी।"), ("kn", "ಅಂಗಡಿ ಎಷ್ಟು ಗಂಟೆಗೆ ತೆಗೆಯುತ್ತೀರಾ?", "owner ಹತ್ರ ಕೇಳಿ ಹೇಳ್ತೀವಿ ರೀ."), ("en", "Sir, what time do you open?", "I'll ask the owner and the team will call you back."),
])
def test_saved_hours_are_said_instead_of_i_will_ask(language: str, caller: str, said: str) -> None:
    g = guard(caller)
    out = g.check(said, language)
    assert out == g.ready_answer(language) and saved().week(language, only_open=True) in out and g.dodges


@pytest.mark.parametrize("caller", ["What time do you open and how much is a Kanchi saree?", "Is the owner there on Sunday?", "ఆదివారం ఓపెన్ ఉంటుందా, పార్కింగ్ ఉందా?", "दुकान कब खुलती है और साड़ी कितने की है?", "Do you have Gadwal?", "ಅಂಗಡಿ ಯಾವಾಗ ತೆಗೆಯುತ್ತೀರಾ, ಬೆಲೆ ಎಷ್ಟು?"])
def test_a_question_about_something_else_too_keeps_its_answer(caller: str) -> None:
    said = "I'll ask the owner and get back to you."
    g = guard(caller)
    assert g.check(said, "en") == f"{g.ready_answer('en')} {said}".strip()


def test_i_will_ask_beside_the_hours_goes_too() -> None:
    assert guard("What time do you open?").check("We are open from 10:30 to 8:30. The team will call you.", "en") == saved().week("en")


# ------------------------------------------------------------------------------------------------ the voice, in pieces
class Voice:
    def __init__(self) -> None:
        self.said: list[str] = []

    def stream(self, text: str, language: str, *args: Any, **kwargs: Any) -> Any:
        self.said.append(text)
        return iter(())


def spoken(reply: str, language: str, caller: str) -> str:
    voice = Voice()
    tts = GuardedTts(voice, [])
    tts.hours_guard = guard()
    tts.note_caller(caller)
    buf = ClauseBuffer()

    def pieces() -> Iterator[str]:
        for ch in reply:
            yield from buf.feed(ch)
        yield from buf.flush()

    for piece in pieces():
        tts.stream(piece, language)
    return " ".join(voice.said)


@pytest.mark.parametrize(("language", "caller", "reply", "never"), [
    ("te", "ఆదివారం షాప్ తెరిచి ఉంటుందా?", "లేదండీ, ఆదివారం షాప్ మూసి ఉంటుంది. సోమవారం నుంచి శనివారం వరకు, ఉదయం పది గంటల నలభై ఐదు నిమిషాల నుంచి రాత్రి ఎనిమిది గంటల నలభై ఐదు నిమిషాల వరకు తెరిచి ఉంటుంది.", "నలభై"),
    ("te", "షాప్ ఎన్ని గంటలకు తెరుస్తారు?", "షాప్ సోమవారం నుంచి శనివారం వరకు ఉదయం పది గంటల నలభై ఐదు నిమిషాల నుంచి రాత్రి ఎనిమిది గంటల వరకు తెరిచి ఉంటుంది అండీ.", "నలభై"),
    ("te", "రేపు ఉదయం రావచ్చా?", "ఉదయం పది గంటల నుంచి షాప్ తెరిచే ఉంటుందండీ. మీరు ఏ టైమ్ కి రావాలనుకుంటున్నారు?", "పది గంటల నుంచి"),
    ("te", "షాప్ ఎన్ని గంటలకు తెరుస్తారు?", "దాని గురించి owner గారిని అడిగి మీకు చెప్తాం అండీ.", "అడిగి"),
    ("en", "What time do you open?", "We are open Monday to Saturday from 10:45 in the morning to 8:45 in the evening.", "45"),
    ("hi", "दुकान कितने बजे खुलती है?", "जी, दुकान सोमवार से शनिवार सुबह दस बजे से रात नौ बजे तक खुली रहती है।", "नौ"),
    ("kn", "ಅಂಗಡಿ ಎಷ್ಟು ಗಂಟೆಗೆ ತೆಗೆಯುತ್ತೀರಾ?", "ಅಂಗಡಿ ಸೋಮವಾರದಿಂದ ಶನಿವಾರದವರೆಗೆ ಬೆಳಿಗ್ಗೆ 10 ಗಂಟೆಯಿಂದ ರಾತ್ರಿ 9 ಗಂಟೆವರೆಗೆ ತೆರೆದಿರುತ್ತೆ.", "9"),
])
def test_a_streamed_reply_never_lets_the_wrong_time_out(language: str, caller: str, reply: str, never: str) -> None:
    said = spoken(reply, language, caller)
    ready = saved().one_day(datetime(2026, 12, 25).date(), "రేపు", "te") if "రేపు" in caller else saved().week(language, only_open=True)
    assert never not in said and ready in said


def test_a_right_streamed_reply_loses_and_gains_nothing() -> None:
    for language, reply in RIGHT:
        assert spoken(reply, language, "గద్వాల్ చీరలు ఉన్నాయా?").split() == reply.split()


def test_the_opening_line_and_a_goal_call_are_not_looked_at() -> None:
    voice = Voice()
    tts = GuardedTts(voice, [])
    tts.hours_guard = hours_guard.Guard(saved(), lambda: NOW)
    tts.stream("Hello, we are open from 9 to 6.", "en")
    assert voice.said == ["Hello, we are open from 9 to 6."], "the owner's own greeting, before anybody spoke"


def test_the_first_piece_is_not_later_than_before() -> None:
    text = "షాప్ సోమవారం నుంచి శనివారం వరకు ఉదయం పది గంటల నలభై ఐదు నిమిషాల నుంచి"
    buf = ClauseBuffer()
    first = next(i for i, ch in enumerate(text) if buf.feed(ch))
    assert first + 1 == 44 and clock_words.cut_before_a_time(text, 44) == text.index("ఉదయం")


def test_typed_practice_puts_the_hours_right_too() -> None:
    pack = fp.build({**RAW, "hours": {"weekly": {d: OPEN for d in WEEK}}})
    ready = shop_hours.of({"hours": {"weekly": {d: OPEN for d in WEEK}}}).one_day(datetime(2026, 12, 25).date(), "రేపు", "te")   # type: ignore[union-attr]
    said = tt._as_a_call_would_say("ఉదయం పది గంటల నుంచి షాప్ తెరిచే ఉంటుందండీ. మీరు ఏ టైమ్ కి వస్తారు?", "te", TalkTraining(), pack, None, "రేపు ఉదయం రావచ్చా?")
    assert said == ready + " మీరు ఏ టైమ్ కి వస్తారు?"


@pytest.mark.parametrize("language", FOUR)
@pytest.mark.parametrize("caller", ["", "ಅಂಗಡಿ ಎಷ್ಟು ಗಂಟೆಗೆ ತೆಗೆಯುತ್ತೀರಾ?", "How much is it, and what time do you open?"])
def test_the_money_check_never_takes_an_opening_time_for_an_amount(language: str, caller: str) -> None:
    """"పదిన్నర" read as "half a lakh", so our own code answered "I will ask the owner" in place of the right hours (the two dodges of 24 Dec 2026)."""
    for clock in (("10:30", "20:30"), ("13:30", "14:30"), ("09:15", "18:45"), ("09:20", "21:05")):
        said = saved(hours={"weekly": {d: {"open": clock[0], "close": clock[1]} for d in WEEK}}).week(language)
        voice = Voice()
        tts = GuardedTts(voice, [], allowed_paise=frozenset({125000}))
        tts.note_caller(caller)
        tts.stream(said, language)
        assert voice.said == [said] and tts.amounts_blocked == 0


@pytest.mark.parametrize("said", ["పదిన్నర లక్షలు అండీ.", "పదిన్నర నుంచి పదిహేను వేల రూపాయల వరకు అండీ.", "It is one and a half lakh.", "डेढ़ लाख रुपये जी।", "It costs Rs 900 from 10:30 in the morning.", "రెండు వేల ఐదు వందలు అండీ.", "పదిన్నర అండీ.", "పదిన్నర నుంచి పన్నెండున్నర వరకు అండీ.", "ధర ఉదయం పదిన్నర.", "डेढ़ जी।", "ढाई हजार जी।", "ಒಂದೂವರೆ ಲಕ್ಷ ರೀ.", "half past a lakh."])
def test_an_amount_is_still_blocked(said: str) -> None:
    voice = Voice()
    tts = GuardedTts(voice, [], allowed_paise=frozenset({125000}))
    tts.note_caller("ధర ఎంత?")
    tts.stream(said, "te")
    assert voice.said != [said] and tts.amounts_blocked == 1


@pytest.mark.parametrize("reply", ["ಬೆಳಿಗ್ಗೆ 10:30 ರಿಂದ ತೆರೆದಿರುತ್ತೆ.", "It is Rs 1,250 for one.", "We open at 10:30, come any time."])
def test_the_first_piece_never_ends_inside_a_number(reply: str) -> None:
    buf = ClauseBuffer()
    pieces = [p for ch in reply for p in buf.feed(ch)] + buf.flush()
    assert " ".join(pieces) == reply and not any(p[-1] in ":," and p[-2].isdigit() for p in pieces[:1] if p != "We open at 10:30,")


def test_half_past_ten_after_how_much_stays_blocked_also_in_a_later_piece() -> None:
    voice = Voice()
    tts = GuardedTts(voice, [], allowed_paise=frozenset({125000}))
    tts.hours_guard = guard()
    tts.note_caller("గద్వాల్ చీర ఎంత?")
    tts.stream("మంచి చీర అండీ,", "te")
    tts.stream("పదిన్నర అండీ.", "te")
    assert voice.said[0] == "మంచి చీర అండీ," and "పదిన్నర" not in voice.said[1] and tts.amounts_blocked == 1
    tts.note_caller("సరే")   # nobody asks for a price now: still not said as a time, so it stays blocked
    tts.stream("పదిన్నర అండీ.", "te")
    assert tts.amounts_blocked == 2
