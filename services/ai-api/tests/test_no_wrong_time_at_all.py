"""Zero wrong times (24 Dec 2026, the points left open after 52dfb2bc): a visit offered or accepted when the shop is closed, an open day called closed, a wrong time in the first words of a reply, old hours in the owner's notes, and the
transcript of a call that shows the words that were spoken. The shop is open Monday to Saturday 10:30 to 20:30, closed on Sunday; it is Thursday 24 December, 11:20 in India."""

# ruff: noqa: E501
from __future__ import annotations

from datetime import date, datetime
from typing import Any

import pytest

from app.conversation.chunker import ClauseBuffer
from app.talk_training.guard import GuardedTts
from app.telephony import fact_pack as fp
from app.telephony import hours_guard as hg
from app.telephony import shop_hours as sh
from app.telephony.clock_words import nfc

OPEN = {"open": "10:30", "close": "20:30"}
WEEK: dict[str, Any] = {d: OPEN for d in ("mon", "tue", "wed", "thu", "fri", "sat")} | {"sun": None}
NOW = datetime(2026, 12, 24, 11, 20, tzinfo=fp.IST)
FOUR = ("en", "te", "hi", "kn")


def guard(caller: str = "hello", *, notes: str = "Mornings are quiet, we are there from 10:30.", closed: tuple[str, ...] = (), slots: tuple[str, ...] = (), now: datetime = NOW, week: dict[str, Any] = WEEK) -> hg.Guard:
    hours = sh.of({"hours": {"weekly": week, "closed_dates": list(closed)}, "notes": notes})
    assert hours is not None
    g = hg.Guard(hours, lambda: now, slots=slots)
    g.heard(caller)
    return g


HOURS = {"en": "10:30 in the morning to 8:30 in the evening", "te": "పదిన్నర నుంచి రాత్రి ఎనిమిదిన్నర", "hi": "साढ़े दस बजे से रात साढ़े आठ", "kn": "ಹತ್ತೂವರೆ ಗಂಟೆಯಿಂದ ರಾತ್ರಿ ಎಂಟೂವರೆ"}


def says_hours(said: str, language: str) -> bool:
    return nfc(HOURS[language]) in nfc(said)


# ------------------------------------------------------------------------------------------------ 1. visits
@pytest.mark.parametrize(("language", "caller", "said"), [
    ("hi", "क्या मैं कल सुबह आ सकता हूँ?", "आप किस समय आना चाहेंगे, दस बजे से बारह बजे के बीच कोई समय ठीक रहेगा?"), ("hi", "क्या मैं आ सकता हूँ?", "कल सुबह नौ बजे आइए जी।"),
    ("te", "రేపు రావచ్చా?", "రేపు ఉదయం తొమ్మిది గంటలకు రండి అండీ."), ("te", "రేపు రావచ్చా?", "పది గంటల నుంచి పన్నెండు గంటల మధ్య రావడం బాగుంటుంది అండీ."), ("te", "hello", "రాత్రి తొమ్మిది గంటలకు కూడా రావచ్చు అండీ."),
    ("kn", "ನಾಳೆ ಬರಬಹುದಾ?", "ನಾಳೆ ಬೆಳಿಗ್ಗೆ ಒಂಬತ್ತು ಗಂಟೆಗೆ ಬನ್ನಿ ರೀ."), ("kn", "ನಾಳೆ ಬರಬಹುದಾ?", "ಬೆಳಿಗ್ಗೆ 10 ರಿಂದ 12 ಒಳ್ಳೆ ಸಮಯ, ಬನ್ನಿ."),
    ("en", "Can I come tomorrow morning?", "Sure, come between 10 and 12."), ("en", "Can I come tomorrow?", "Would 9 AM suit you for the visit?"), ("en", "hello", "You can visit us at 9 in the evening."),
    ("en", "Can I come at 9 tomorrow morning?", "I'll note your visit for 9 tomorrow, the owner will confirm."),
])
def test_a_visit_outside_the_hours_is_never_offered_or_noted(language: str, caller: str, said: str) -> None:
    out = guard(caller).check(said, language)
    assert says_hours(out, language) and said not in out


@pytest.mark.parametrize(("language", "caller", "said"), [
    ("en", "Can I come at 9 in the morning?", "Yes, sure, you can come."), ("en", "I will come tomorrow at 9.", "Okay, we will see you then."), ("te", "రేపు ఉదయం తొమ్మిది గంటలకు రావచ్చా?", "అవునండీ, రావచ్చు."), ("te", "రేపు పొద్దున్నే ఎనిమిదికి వస్తాను.", "సరేనండీ, రండి."),
    ("hi", "क्या मैं सुबह नौ बजे आ सकता हूँ?", "जी बिल्कुल, आइए।"), ("kn", "ಬೆಳಿಗ್ಗೆ ಒಂಬತ್ತು ಗಂಟೆಗೆ ಬರಬಹುದಾ?", "ಹೌದು ರೀ, ಬನ್ನಿ."),
])
def test_a_caller_who_wants_to_come_before_opening_never_gets_a_plain_yes(language: str, caller: str, said: str) -> None:
    out = guard(caller).check(said, language)
    assert says_hours(out, language) and said not in out


@pytest.mark.parametrize(("language", "caller", "said", "closed_word"), [
    ("en", "Can I come on Sunday at 11?", "Yes, sure, 11 is fine.", "closed on Sunday"), ("en", "hello", "You can come on Sunday.", "closed on Sunday"), ("te", "ఆదివారం రావచ్చా?", "అవునండీ, రావచ్చు.", "Sunday సెలవు"), ("te", "hello", "ఆదివారం రండి అండీ.", "Sunday సెలవు"),
    ("hi", "क्या मैं रविवार को आ सकता हूँ?", "जी हाँ, आ सकते हैं।", "रविवार को बंद"), ("kn", "ಭಾನುವಾರ ಬರಬಹುದಾ?", "ಹೌದು ರೀ, ಬನ್ನಿ.", "ಭಾನುವಾರ ರಜೆ"),
])
def test_a_visit_on_a_closed_day_is_never_agreed(language: str, caller: str, said: str, closed_word: str) -> None:
    out = guard(caller).check(said, language)
    assert closed_word in out and said not in out


def test_a_visit_on_a_closed_date_and_on_a_shorter_day() -> None:
    assert guard("Can I come tomorrow at 11?", closed=("2026-12-25",)).check("Yes, come at 11.", "en") == "We are closed tomorrow."
    assert guard("Can I come at 9 in the morning?").check("9 is fine. See you then.", "en") == guard()._hours.week("en")
    assert "25 December" in guard("Can I come on Friday?", closed=("2026-12-25",)).check("Yes, you can come on Friday.", "en")
    short = {**WEEK, "sat": {"open": "10:00", "close": "14:00"}}
    assert guard("Can I come on Saturday at 4?", week=short).check("Sure, 4 is fine.", "en") == "We are open on Saturday from 10 in the morning to 2 in the afternoon."
    assert guard("Can I come on Saturday at 1?", week=short).check("Sure, 1 is fine.", "en") == "Sure, 1 is fine."


@pytest.mark.parametrize(("language", "caller", "said"), [
    ("en", "Can I come at 4 tomorrow?", "Yes, sure, 4 is fine."), ("en", "Can I come at 7?", "Yes, sure."), ("en", "Can I come at 9?", "We open at 10:30, so please come after that."), ("en", "Can I come at 9?", "Sorry, not at 9, we open at 10:30."), ("en", "Can I come at 10:30?", "Yes, come at 10:30."),
    ("te", "రేపు పదకొండు గంటలకు రావచ్చా?", "అవునండీ, పదకొండు గంటలకు రండి."), ("te", "తొమ్మిదికి రావచ్చా?", "పదిన్నరకి తెరుస్తాం అండీ, ఆ తర్వాత రండి."), ("hi", "क्या मैं ग्यारह बजे आ सकता हूँ?", "जी बिल्कुल, ग्यारह बजे आइए।"), ("kn", "ಹನ್ನೊಂದು ಗಂಟೆಗೆ ಬರಬಹುದಾ?", "ಹೌದು ರೀ, ಬನ್ನಿ."),
    ("en", "Call me at 9 in the morning.", "Sure, the team will call you at 9."), ("te", "తొమ్మిది గంటలకు కాల్ చేయండి.", "సరేనండీ, తొమ్మిది గంటలకు కాల్ చేస్తారు."), ("en", "Do you have silk sarees?", "Yes, sure. We have them."), ("en", "hello", "The courier will come at 9."), ("en", "hello", "Our team will come to your house at 9."),
    ("en", "hello", "Your appointment is booked for 9 AM."), ("en", "Can I come on Sunday?", "No, we are closed on Sunday."), ("hi", "रविवार को आ सकता हूँ?", "जी नहीं, रविवार को दुकान बंद रहती है।"), ("en", "Can I come tomorrow?", "Which day and time suits you?"),
    ("en", "hello", "You can come any day from Monday to Saturday."), ("te", "hello", "ఆదివారం రావాలనుకుంటున్నారా?"),
])
def test_a_visit_inside_the_hours_and_everything_else_is_left(language: str, caller: str, said: str) -> None:
    g = guard(caller)
    assert g.check(said, language) == said and g.wrong_times == 0


def test_free_times_from_the_calendar_stay_valid() -> None:
    slots = ("Sun 27 Dec 09:00", "Mon 28 Dec 21:00")
    for said in ("You can come on Sunday at 9.", "Monday at 9 in the evening is free, shall I note your visit?"):
        assert guard("Can I come on Sunday at 9?", slots=slots).check(said, "en") == said
    assert guard("Can I come?", slots=slots).check("Come at 8 in the morning.", "en") != "Come at 8 in the morning."


# ------------------------------------------------------------------------------------------------ 2. an open day called closed
@pytest.mark.parametrize(("language", "said"), [("en", "We are closed on Saturday."), ("en", "Sorry, we are closed tomorrow."), ("te", "శనివారం షాప్ మూసి ఉంటుంది అండీ."), ("te", "రేపు సెలవు అండీ."), ("hi", "शनिवार को दुकान बंद रहती है।"), ("hi", "आज दुकान बंद है जी।"), ("kn", "ಶನಿವಾರ ಅಂಗಡಿ ಬಂದ್ ಇರುತ್ತೆ."), ("kn", "ನಾಳೆ ರಜೆ ರೀ.")])
def test_an_open_day_is_never_called_closed(language: str, said: str) -> None:
    out = guard().check(said, language)
    assert says_hours(out, language) and said not in out


@pytest.mark.parametrize(("language", "said", "more"), [
    ("en", "We are closed on Sunday.", {}), ("en", "We are closed tomorrow.", {"closed": ("2026-12-25",)}), ("en", "We are closed on Friday.", {"closed": ("2026-12-25",)}), ("en", "Monday to Saturday, 10:30 to 8:30, Sunday closed.", {}), ("te", "సోమవారం నుంచి శనివారం వరకు, ఆదివారం సెలవు అండీ.", {}),
    ("en", "We are closed now.", {"now": datetime(2026, 12, 24, 21, 0, tzinfo=fp.IST)}), ("en", "We are closed today.", {"now": datetime(2026, 12, 24, 21, 0, tzinfo=fp.IST)}), ("en", "You said we are closed on Saturday.", {}), ("en", "We are not closed on Saturday.", {}), ("en", "The bank is closed on Saturday.", {}), ("en", "We are closed on Saturday.", {"notes": "First Saturday of the month is a holiday."}),
    ("en", "Saturday we close at 8:30.", {}), ("te", "ఆదివారం మూసి ఉంటుంది, శనివారం తెరిచి ఉంటుంది.", {}), ("en", "We are open Monday to Saturday and closed on Sunday.", {}),
])
def test_a_day_that_is_really_closed_and_a_day_nobody_can_judge_is_left(language: str, said: str, more: dict[str, Any]) -> None:
    assert guard(**more).check(said, language) == said


# ------------------------------------------------------------------------------------------------ 3. the first words
class Voice:
    def __init__(self) -> None:
        self.said: list[str] = []

    def stream(self, text: str, language: str, *args: Any, **kwargs: Any) -> Any:
        self.said.append(text)
        return iter(())


def spoken(reply: str, language: str, caller: str, size: int) -> list[str]:
    voice = Voice()
    tts = GuardedTts(voice, [])
    tts.hours_guard = guard()
    tts.note_caller(caller)
    buf = ClauseBuffer(hold=tts.holds_piece)
    for i in range(0, len(reply), size):
        for piece in buf.feed(reply[i:i + size]):
            tts.stream(piece, language)
    for piece in buf.flush():
        tts.stream(piece, language)
    return voice.said


@pytest.mark.parametrize("size", [1, 4, 200])
@pytest.mark.parametrize(("language", "caller", "reply", "never"), [
    ("te", "రేపు ఉదయం రావచ్చా?", "ఉదయం పది గంటల నలభై ఐదు నిమిషాల నుంచి రాత్రి ఎనిమిది గంటల నలభై ఐదు నిమిషాల వరకు షాప్ తెరిచి ఉంటుంది అండీ.", "నలభై"),
    ("te", "శనివారం ఓపెన్ ఉంటుందా, పార్కింగ్ ఉందా?", "ఉదయం తొమ్మిది గంటల నుంచి, రాత్రి ఎనిమిదిన్నర వరకు తెరిచి ఉంటుంది అండీ.", "తొమ్మిది"),
    ("hi", "क्या मैं कल आ सकता हूँ?", "सुबह नौ बजे से लेकर, रात साढ़े आठ बजे तक दुकान खुली रहती है।", "नौ"),
    ("kn", "ನಾಳೆ ಬರಬಹುದಾ?", "ಬೆಳಿಗ್ಗೆ ಒಂಬತ್ತು ಗಂಟೆಯಿಂದ, ರಾತ್ರಿ ಎಂಟೂವರೆ ಗಂಟೆವರೆಗೆ ಅಂಗಡಿ ತೆರೆದಿರುತ್ತೆ.", "ಒಂಬತ್ತು"),
    ("en", "Can I come tomorrow?", "From 9 in the morning, until 8:30 in the evening, we are open.", "9 in"),
])
def test_a_wrong_time_in_the_first_words_waits_for_its_sentence(language: str, caller: str, reply: str, never: str, size: int) -> None:
    said = " ".join(spoken(reply, language, caller, size))
    assert never not in said and says_hours(said, language)


def test_a_right_time_and_another_subject_do_not_wait() -> None:
    right = "ఉదయం పదిన్నర నుంచి, రాత్రి ఎనిమిదిన్నర వరకు షాప్ తెరిచి ఉంటుంది అండీ."
    assert spoken(right, "te", "రేపు రావచ్చా?", 1)[0] == "ఉదయం పదిన్నర నుంచి,"
    assert " ".join(spoken("From 9 in the morning, the courier takes parcels.", "en", "How do you send it?", 1)) == "From 9 in the morning, the courier takes parcels."


# ------------------------------------------------------------------------------------------------ 4. old hours in the notes
def test_old_hours_in_the_notes_do_not_excuse_a_wrong_sentence() -> None:
    old = "We are open 9 am to 9 pm, all days. Sunday also open."
    for said in ("We are open from 9 to 9.", "We open at 9.", "We are open on Sunday."):
        assert guard(notes=old).check(said, "en") == guard().check(said, "en") != said
    assert guard(notes="షాప్ ఉదయం తొమ్మిది గంటల నుంచి తెరిచి ఉంటుంది.").check("ఉదయం తొమ్మిది గంటలకు తెరుస్తాం అండీ.", "te") != "ఉదయం తొమ్మిది గంటలకు తెరుస్తాం అండీ."


@pytest.mark.parametrize(("notes", "said"), [("In the wedding season we are open till 10.", "In the wedding season we are open till 10."), ("Lunch 1 to 2, then open from 2.", "After lunch we are open from 2."), ("దీపావళి ముందు రాత్రి పది గంటల వరకు తెరిచి ఉంటుంది.", "దీపావళి ముందు రాత్రి పది గంటల వరకు తెరిచి ఉంటుంది."), ("Sunday open by appointment.", "We are open on Sunday."), ("On the first Monday we close at 6.", "On the first Monday we close at 6.")])
def test_a_special_day_in_the_notes_is_respected(notes: str, said: str) -> None:
    assert guard(notes=notes).check(said, "te" if not said.isascii() else "en") == said


def test_a_time_of_the_notes_without_its_label_and_a_festival_the_notes_do_not_know_are_put_right() -> None:
    assert guard(notes="In the wedding season we are open till 10.").check("We are open till 10.", "en") == guard().check("We are open till 10.", "en") != "We are open till 10."
    assert guard().check("For Diwali we are open till 10.", "en") == "I don't have that here. The team can get back to you about it.", "neither yes nor no about a festival whose date moves"


def test_the_right_hour_at_the_wrong_part_of_the_day_is_wrong() -> None:
    for said in ("We are open from 10:30 at night to 8:30 in the morning.", "We open at 10:30 PM."):
        assert says_hours(guard().check(said, "en"), "en")


# ------------------------------------------------------------------------------------------------ 5. the transcript
def test_an_incoming_calls_transcript_has_the_words_that_were_spoken() -> None:
    voice = Voice()
    tts = GuardedTts(voice, [])
    tts.hours_guard = guard()
    tts.note_caller("What time do you open?")
    tts.stream("We open at 9.", "en")
    tts.stream("Which day suits you?", "en")
    assert tts.last_said == voice.said[-1] == "Which day suits you?" and "9." not in voice.said[0]


def test_one_day_by_name() -> None:
    hours = guard()._hours
    assert [hours.one_day(date(2026, 12, 26), sh.on_day(5, language), language) for language in FOUR] == [
        "We are open on Saturday from 10:30 in the morning to 8:30 in the evening.", "Saturday ఉదయం పదిన్నర నుంచి రాత్రి ఎనిమిదిన్నర వరకు తెరిచి ఉంటాం అండీ.", nfc("शनिवार को सुबह साढ़े दस बजे से रात साढ़े आठ बजे तक खुला है जी।"), "ಶನಿವಾರ ಬೆಳಿಗ್ಗೆ ಹತ್ತೂವರೆ ಗಂಟೆಯಿಂದ ರಾತ್ರಿ ಎಂಟೂವರೆ ಗಂಟೆವರೆಗೆ ತೆರೆದಿರುತ್ತೆ ರೀ."]


# ================================================================================================ the independent review of 52dfb2bc, sentence by sentence
XMAS = ("2026-12-25",)   # a Friday


def check(language: str, caller: str, said: str, **more: Any) -> str:
    return guard(caller, **{"closed": XMAS, **more}).check(said, language)


@pytest.mark.parametrize(("language", "caller", "said"), [("en", "are you open on friday?", "I will ask the owner."), ("te", "శుక్రవారం షాప్ ఓపెన్ ఉంటుందా?", "owner గారిని అడిగి చెప్తాం అండీ."), ("en", "hello", "Yes, we are open this Friday."), ("te", "hello", "అవునండీ, శుక్రవారం ఓపెన్ ఉంటుంది."),
                                                        ("en", "hello", "On Friday, 25 December, we are open from 10:30 to 8:30."), ("en", "hello", "We are open on 25 December.")])
def test_review_1_a_closed_date_is_closed_whatever_the_week_says(language: str, caller: str, said: str) -> None:
    out = check(language, caller, said)
    assert ("25 December" in out and "closed" in out) if language == "en" else ("December ఇరవై ఐదు సెలవు" in out)
    assert "10:30" not in out and "పదిన్నర" not in out


@pytest.mark.parametrize(("language", "caller", "said"), [("en", "What time do you open?", "10 AM."), ("en", "What time do you open?", "At 10 in the morning."), ("te", "షాప్ ఎప్పుడు తెరుస్తారు?", "ఉదయం పది గంటలకి అండీ."), ("hi", "दुकान कितने बजे खुलती है?", "सुबह दस बजे जी।"), ("kn", "ಅಂಗಡಿ ಯಾವಾಗ ತೆಗೆಯುತ್ತೀರಾ?", "ಬೆಳಿಗ್ಗೆ ಹತ್ತು ಗಂಟೆಗೆ ರೀ.")])
def test_review_2_the_shortest_wrong_answer(language: str, caller: str, said: str) -> None:
    assert check(language, caller, said, closed=()) == guard()._hours.week(language)
    assert says_hours(check(language, "hello", said), language), "also when nobody asked for the hours"


EVERYDAY = [("te", t) for t in ("పదింటికి తెరుస్తాం అండీ.", "ఉదయం పదింటి నుంచి రాత్రి తొమ్మిదింటి వరకు ఓపెన్ అండీ.", "తొమ్మిదింటికి మూసేస్తాం అండీ.", "ఉదయం పది గంటలకి ఓపెన్ అండీ.", "సండే కూడా ఓపెనే.", "రాత్రి పది వరకు ఉంటాం.", "మేము పదింటికే తీస్తాం.")]
EVERYDAY += [("kn", t) for t in ("ಬೆಳಿಗ್ಗೆ ಹತ್ತಕ್ಕೆ ಓಪನ್ ಆಗುತ್ತೆ.", "ರಾತ್ರಿ ಒಂಬತ್ತಕ್ಕೆ ಕ್ಲೋಸ್ ಆಗುತ್ತೆ.", "ವಾರದ ಏಳು ದಿನ ಓಪನ್.", "ರಾತ್ರಿ ಹತ್ತರವರೆಗೆ ಇರ್ತೀವಿ.")]
EVERYDAY += [("hi", t) for t in ("सुबह दस बजे खुल जाती है।", "दुकान सुबह १० बजे खुलती है।", "सातों दिन खुला।", "हम रात दस बजे तक रहते हैं।")]
EVERYDAY += [("en", t) for t in ("It opens at ten.", "Opening time is 10 AM.", "We shut at 9.", "We will be closed by 9.", "Shop starts at 10 in the morning.", "Timings are 10 AM - 8 PM.", "We're here from 9.", "We are usually open by 10.")]


@pytest.mark.parametrize(("language", "said"), EVERYDAY)
def test_review_3_everyday_forms_are_read(language: str, said: str) -> None:
    out = check(language, "hello", said)
    assert says_hours(out, language) and said not in out


@pytest.mark.parametrize(("caller", "said", "now", "expected"), [
    ("Are you open at 9 PM?", "Yes, we are open at 9 PM.", NOW, "No, we close at 8:30 in the evening."), ("Are you open now?", "Yes, we are open now.", NOW.replace(hour=22), "No, we are closed now. We are open on Saturday from 10:30 in the morning to 8:30 in the evening."),
    ("hello", "Yes, we are open now.", NOW.replace(hour=22), "10:30"), ("I will come at 9 for a saree, ok?", "Yes, we open at 9.", NOW, "10:30"),
])
def test_review_4_a_yes_to_a_closed_hour(caller: str, said: str, now: datetime, expected: str) -> None:
    out = check("en", caller, said, now=now)
    assert expected in out and "Yes" not in out


def test_review_5_a_harmless_word_does_not_switch_the_check_off() -> None:
    out = check("en", "hello", "We are open from 9 to 9, and closed on Sunday, parking is free.")
    assert says_hours(out, "en") and out.endswith("Parking is free.") and "9 to" not in out
    assert says_hours(check("te", "hello", "ఆదివారం తప్ప ప్రతి రోజూ ఉదయం తొమ్మిది నుంచి రాత్రి తొమ్మిది వరకు ఓపెన్ అండీ."), "te")
    assert says_hours(check("en", "hello", "You can come any time from 9 in the morning, we are open."), "en")


@pytest.mark.parametrize(("language", "said"), [("en", t) for t in ("We are open from 10:30 to 8:30, trial room till 8.", "We close at 8:30, billing stops at 8.", "The shop is open and our tailor sits from 11 to 6.", "We are open in the afternoon from 2 to 5 as well.", "We close the order at 6.", "We open the box at 5.", "Our Hyderabad shop is open from 9 to 9.")]
                         + [("te", "కొత్త కలెక్షన్ రేపు పదకొండు గంటలకు ఓపెన్ చేస్తాం అండీ."), ("hi", "नया स्टॉक कल ग्यारह बजे खुलेगा।")])
def test_review_6_right_and_other_sentences_stay(language: str, said: str) -> None:
    assert check(language, "hello", said) == said
    assert check("en", "ok close", "Sure, the team will call you.") == "Sure, the team will call you."


def test_review_7_only_the_wrong_clause_goes() -> None:
    assert check("en", "hello", "Yes, we are open on Sunday, and Banarasi sarees start at Rs 900.", closed=()) == guard()._hours.week("en") + " Banarasi sarees start at Rs 900."
    assert check("te", "hello", "అవునండీ, రేపు షాప్ ఓపెన్ ఉంటుంది, గద్వాల్ చీరలు కూడా ఉన్నాయి అండీ.") == "రేపు సెలవు అండీ. గద్వాల్ చీరలు కూడా ఉన్నాయి అండీ."
    g = guard("hello")
    assert g.check("Sure sir, on Sunday the shop will", "en") == "Sure sir, on Sunday the shop will"
    assert g.check("be open from 9.", "en") == "sorry, let me say that again. " + g._hours.week("en"), "a half-spoken sentence is given up aloud, never glued to another one"
    assert g.check("How much would you like to spend?", "en") == "How much would you like to spend?"
    assert check("hi", "hello", "आप कब आना चाहेंगे, नौ बजे आइए?").startswith("आप कब आना चाहेंगे,") and "नौ" not in check("hi", "hello", "आप कब आना चाहेंगे, नौ बजे आइए?")


@pytest.mark.parametrize(("language", "said"), [("en", t) for t in ("We are open 24 hours.", "We are open round the clock.", "We open at 10:30 PM.", "We are open from 10:30 at night to 8:30 in the morning.", "We work on Sundays too.")] + [("te", t) for t in ("ఆదివారం కూడా ఉంటాం అండీ.", "మార్నింగ్ టెన్ నుంచి ఈవెనింగ్ నైన్ వరకు ఓపెన్ అండీ.")])
def test_review_8_the_rest(language: str, said: str) -> None:
    out = check(language, "hello", said)
    assert says_hours(out, language) and said not in out
    assert check("te", "hello", "రేపు షాప్ ఉంటుంది అండీ.") == "రేపు సెలవు అండీ."


@pytest.mark.parametrize("said", ["రాత్రి పదిన్నర అండీ.", "शाम को डेढ़ बजे दे देंगे।", "half past two in the evening"])
def test_half_a_number_with_a_part_of_the_day_is_a_time_and_no_amount(said: str) -> None:
    voice = Voice()
    tts = GuardedTts(voice, [], allowed_paise=frozenset({125000}))
    tts.note_caller("hello")
    tts.stream(said, "te")
    assert voice.said == [said] and tts.amounts_blocked == 0


def test_half_a_number_something_is_given_for_is_a_price_as_the_live_code_has_it() -> None:
    voice = Voice()
    tts = GuardedTts(voice, [], allowed_paise=frozenset({125000}))
    tts.note_caller("hello")
    tts.stream("शाम को डेढ़ में दे देंगे।", "te")   # "for one and a half (thousand)"; until 24 Dec 2026 this was taken for a time
    assert voice.said != ["शाम को डेढ़ में दे देंगे।"] and tts.amounts_blocked == 1


# ================================================================================================ A: the code answers
@pytest.mark.parametrize(("language", "caller", "expected"), [
    ("en", "Are you open on Sunday?", "No, we are closed on Sunday. We are open Monday to Saturday from 10:30 in the morning to 8:30 in the evening."), ("en", "Are you open tomorrow?", "No, we are closed tomorrow."), ("en", "will you be open on 25 December", "No, we are closed on Friday, 25 December."),
    ("en", "Are you open on Saturday?", "Yes, we are open on Saturday from 10:30 in the morning to 8:30 in the evening."), ("en", "Are you open at 9 AM?", "No, we open at 10:30 in the morning."), ("en", "Are you open at 4 PM on Saturday?", "Yes, we are open on Saturday from 10:30 in the morning to 8:30 in the evening."),
    ("en", "are you open day after tomorrow", "Yes, we are open on Saturday from 10:30 in the morning to 8:30 in the evening."), ("en", "Are you open now?", "Yes, we are open today from 10:30 in the morning to 8:30 in the evening."), ("en", "Is Sunday a holiday?", "We are closed on Sunday. We are open Monday to Saturday from 10:30 in the morning to 8:30 in the evening."),
    ("te", "రాత్రి తొమ్మిదింటికి షాప్ ఓపెన్ ఉంటుందా?", "లేదండీ, రాత్రి ఎనిమిదిన్నరకి మూసేస్తాం."), ("te", "ఉదయం తొమ్మిది గంటలకి ఓపెన్ అవుతుందా?", "లేదండీ, ఉదయం పదిన్నరకి తెరుస్తాం."), ("te", "రేపు ఉంటుందా షాప్?", "లేదండీ, రేపు సెలవు."),
    ("te", "ఆదివారం ఓపెన్ ఉంటుందా?", "లేదండీ, Sunday సెలవు. Monday నుంచి Saturday వరకు, ఉదయం పదిన్నర నుంచి రాత్రి ఎనిమిదిన్నర వరకు తెరిచి ఉంటాం అండీ."), ("te", "శుక్రవారం ఓపెన్ ఉంటుందా?", "లేదండీ, Friday, December ఇరవై ఐదు సెలవు."), ("te", "డిసెంబర్ ఇరవై ఐదు ఓపెన్ ఉంటుందా?", "లేదండీ, Friday, December ఇరవై ఐదు సెలవు."), ("te", "ఈ రోజు ఓపెన్ ఉంటుందా?", "అవునండీ, ఈ రోజు ఉదయం పదిన్నర నుంచి రాత్రి ఎనిమిదిన్నర వరకు తెరిచి ఉంటాం అండీ."),
    ("hi", "रात नौ बजे खुले रहते हैं क्या?", "जी नहीं, रात साढ़े आठ बजे बंद होता है।"), ("hi", "शनिवार को खुला है?", "जी हाँ, शनिवार को सुबह साढ़े दस बजे से रात साढ़े आठ बजे तक खुला है जी।"),
    ("kn", "ರಾತ್ರಿ ಒಂಬತ್ತು ಗಂಟೆಗೆ ಓಪನ್ ಇರುತ್ತಾ?", "ಇಲ್ಲ ರೀ, ರಾತ್ರಿ ಎಂಟೂವರೆ ಗಂಟೆಗೆ ಮುಚ್ಚುತ್ತೇವೆ."), ("kn", "ನಾಳೆ ತೆರೆದಿರುತ್ತಾ?", "ಇಲ್ಲ ರೀ, ನಾಳೆ ರಜೆ ರೀ."),
])
def test_a_clear_question_is_answered_by_code(language: str, caller: str, expected: str) -> None:
    g = guard(caller, closed=XMAS)
    assert g.ready_answer(language) == nfc(expected)
    assert g.check("Yes, we are open from 9 to 9.", language) == nfc(expected), "whatever the model wrote"


def test_one_other_subject_and_the_model_answers_with_its_wrong_clause_put_right() -> None:
    g = guard("How much is a silk saree and are you open on Sunday?")
    assert g.ready_answer("en") == ""
    assert g.check("Silk sarees start at Rs 900. Yes, we are open on Sunday from 9. Would you like to visit on Saturday at 11?", "en") == "Silk sarees start at Rs 900. We are closed on Sunday. Would you like to visit on Saturday at 11?"
    assert guard("Are you open at 8?").ready_answer("en") == guard()._hours.week("en"), "eight in the morning or in the evening: no yes and no no"


@pytest.mark.parametrize("caller", ["ok close", "can you open the box?", "why are you closed?", "were you closed yesterday?", "is your Hyderabad branch open?", "when does the new stock open?", "please open the saree and show", "బాక్స్ ఓపెన్ చేయండి", "How much is it?", "I opened the link"])
def test_no_clear_question_no_answer_of_the_code(caller: str) -> None:
    assert guard(caller).ready_answer("en") == ""


def test_what_the_notes_say_about_that_day_or_time_is_not_overruled_by_the_code() -> None:
    assert guard("Are you open on Sunday?", notes="Sunday open by appointment.").ready_answer("en") == ""
    assert guard("Are you open at 1:30 PM?", notes="Lunch 1 to 2, the shop is closed.").ready_answer("en") == ""
    assert guard("Are you open now?", notes="Lunch 1 to 2, the shop is closed.", now=NOW.replace(hour=13)).ready_answer("en") == ""


@pytest.mark.parametrize("said", ["Two sarees from 9 designs.", "We have 9 colours.", "Shop number 10 on Main Road.", "We are open to exchanges.", "ధర తొమ్మిది వందల నుంచి మొదలవుతుంది.", "नौ सौ से शुरू है।", "ಒಂಬತ್ತು ನೂರರಿಂದ ಶುರು.", "We are closed after 8:30.", "We are closed till 10:30.", "The shop is on the 9th cross."])
def test_a_number_that_is_no_time_is_left(said: str) -> None:
    language = "en" if said.isascii() else "te" if "\u0c00" <= said[0] <= "\u0c7f" else "hi" if "\u0900" <= said[0] <= "\u097f" else "kn"
    assert guard("hello").check(said, language) == said


# ================================================================================================ the pipeline
def test_the_answer_is_said_first_and_the_history_keeps_what_was_spoken() -> None:
    import asyncio

    from app.conversation.fakes import FakeAudioSource, FakeLlm, FakePlayout, FakeStt, FakeTts
    from app.conversation.parts import Session
    from app.conversation.pipeline import Conversation

    async def turn(caller: str, *deltas: str) -> tuple[list[str], Any]:
        voice = FakeTts()
        tts = GuardedTts(voice, [])
        tts.hours_guard = guard()
        tts.note_caller(caller)
        conv = Conversation(stt=FakeStt(text=caller), llm=FakeLlm(deltas), tts=tts, playout=FakePlayout(), session=Session(system="s", language="en"), models={"fast": "f", "strong": "s"})
        tm = await conv.run_turn(FakeAudioSource())
        return [m["content"] for m in conv.session.history if m["role"] == "assistant"], tm

    ready = "No, we close at 8:30 in the evening."
    kept, tm = asyncio.run(turn("Are you open at 9 PM?", "Yes, ", "we are open at ", "9 PM. ", "What would you like to see?"))
    assert kept == [ready + " What would you like to see?"] and tm.spoken_text == kept[0]
    kept, _ = asyncio.run(turn("Do you have silk?", "Yes, we have ", "silk sarees. ", "Anything else?"))
    assert kept == ["Yes, we have silk sarees. Anything else?"], "nothing changed: the model's words as they were"


def test_the_clock_is_the_last_block_of_the_instructions() -> None:
    from app.telephony import persona

    raw = {"hours": {"weekly": WEEK, "closed_dates": []}, "notes": "", "faqs": []}
    pack = fp.build(raw, now=NOW)

    def told(now: datetime) -> list[str]:
        return persona.system_prompt(business="Example Shop", assistant="Asha", language="en", purpose="inbound", facts=sh.facts(pack.facts, pack.shop_hours, "en", now), customer_first_name=None).split("\n\n")

    first, later = told(NOW), told(NOW.replace(minute=45))
    assert first[-1].startswith("Now it is Thursday 24 December 2026, 11:20") and later[-1].startswith("Now it is Thursday 24 December 2026, 11:45")
    assert sum(a != b for a, b in zip(first[:-1], later[:-1], strict=True)) <= 1 and not any("Now it is" in b for b in first[:-1]), "only the call's own random delimiter differs before it"


# ================================================================================================ found while trying to break it
@pytest.mark.parametrize("said", ["పది నుంచి పదిహేను వేల వరకు ఉంటాయి.", "नौ से दस हजार तक।", "children aged 5 to 10.", "Row 9 to 12 is for silk.", "Sizes from 2 to 6 years.", "ఐదు గజాల నుంచి ఆరు గజాల వరకు ఉంటాయి.", "ಐದರಿಂದ ಆರು ಮೀಟರ್."])
def test_a_range_of_prices_sizes_or_rows_is_never_replaced_by_the_hours(said: str) -> None:
    language = "en" if said.isascii() else "te" if "\u0c00" <= said[0] <= "\u0c7f" else "hi" if "\u0900" <= said[0] <= "\u097f" else "kn"
    assert guard("hello").check(said, language) == said


@pytest.mark.parametrize("said", ["We never close.", "We're always open.", "Sunday is a working day.", "Sunday no holiday.", "We are there from morning 9.", "You can walk in at nine."])
def test_more_ways_to_say_it_wrong(said: str) -> None:
    assert says_hours(guard("hello").check(said, "en"), "en")


@pytest.mark.parametrize(("caller", "said"), [("When will the courier come?", "At 9 in the morning."), ("Can I call you at 9?", "Yes, 9 is fine."), ("When can I pick up the saree?", "Tomorrow at 9.")])
def test_a_time_that_answers_a_question_about_something_else_is_left(caller: str, said: str) -> None:
    assert guard(caller).check(said, "en") == said
