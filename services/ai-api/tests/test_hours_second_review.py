"""The second independent review of the opening hours guard (24 Dec 2026), sentence by sentence: code answers only a question in which every word is known, a yes or a no is said only when it is sure, a day without its month is a date, a
festival that moves gets neither, a bare yes is judged, and the code's answer stands in the history. The shop: Monday to Saturday 10:30 to 20:30, Sunday and 25 December closed; it is Thursday 24 December 2026, 11:20 in India."""

# ruff: noqa: E501
from __future__ import annotations

import asyncio
from datetime import datetime, timedelta
from functools import partial
from typing import Any

import pytest

from app.talk_training.guard import SAFE, GuardedTts
from app.telephony import shop_hours
from app.telephony.clock_words import nfc
from app.telephony.hours_guard import Guard
from tests.hours_questions import ORDINARY, REAL
from tests.test_no_wrong_time_at_all import NOW, WEEK, XMAS, guard, says_hours

SAT_SHORT: dict[str, Any] = {**WEEK, "sat": {"open": "10:00", "close": "14:00"}}
CLOSED = {"en": "closed", "te": "సెలవు", "hi": "बंद", "kn": "ರಜೆ"}


def lang(text: str) -> str:
    return next((language for language, first, last in (("te", "\u0c00", "\u0c7f"), ("hi", "\u0900", "\u097f"), ("kn", "\u0c80", "\u0cff")) if any(first <= c <= last for c in text)), "en")


def g(caller: str, **more: Any) -> Any:
    return guard(caller, **{"closed": XMAS, **more})


def ours(caller: str, **more: Any) -> str:
    return str(g(caller, **more).ready_answer(lang(caller)))


# ------------------------------------------------------------------------------------------------ H1
H1 = ["is the parcel open", "Do you have front open kurtis?", "Do you have open pallu sarees?", "Are you open to bargaining?", "are you open to a discount", "Do you have any job openings?", "Is the road to your shop open?", "Is the Bangalore showroom open?",
      "Are you close to the railway station?", "What is the closest landmark?", "How many hours will it take to reach you?", "Is my account closed?", "Is the shop closed permanently?", "What is the opening price?", "ఫ్రంట్ ఓపెన్ కుర్తీలు ఉన్నాయా?", "పార్సెల్ ఓపెన్ చేయొచ్చా?", "లింక్ ఓపెన్ అవుతుందా?",
      "ఈ డిజైన్ బంద్ అయిందా?", "क्या खुला कपड़ा मिलता है?", "रंग खुलता है क्या?", "खुले पैसे हैं क्या?", "बंद गला सूट है क्या?", "ಹೊಸ ಸೀರೆ ತೆಗೆದುಕೊಳ್ಳಬಹುದಾ?", "ಫೋಟೋ ತೆಗೆದು ಕಳಿಸ್ತೀರಾ?", "ಸೀರೆ ತೆಗೆದು ತೋರಿಸ್ತೀರಾ?", "ಎಷ್ಟು ಸೀರೆ ತೆಗೆದುಕೊಂಡರೆ ಕಡಿಮೆ ಮಾಡ್ತೀರಾ?",
      "when does the sale open", "what time will you call me", "are you a robot", "Is your offer still open?"]


@pytest.mark.parametrize("caller", H1)
def test_h1_another_subject_is_never_answered_with_the_hours(caller: str) -> None:
    right = {"en": "Yes, we have that, from Rs 900.", "te": "ఉన్నాయండీ, తొమ్మిది వందల నుంచి.", "hi": "हाँ जी, नौ सौ से शुरू है।", "kn": "ಹೌದು ರೀ, ಒಂಬತ್ತು ನೂರರಿಂದ ಶುರು."}[lang(caller)]
    for now in (NOW, NOW.replace(hour=22)):
        assert ours(caller, now=now) == ""
        assert g(caller, now=now).check(right, lang(caller)) == right


# ------------------------------------------------------------------------------------------------ H2
@pytest.mark.parametrize("caller", ["Are you open on the 25th?", "Are you open on Christmas?", "25న ఓపెన్ ఉంటుందా?", "ఇరవై ఐదో తారీఖు ఓపెన్ ఉంటుందా?", "ఇరవై ఐదున ఓపెన్ ఉంటుందా?", "ಇಪ್ಪತ್ತೈದನೇ ತಾರೀಖು ಓಪನ್ ಇರುತ್ತಾ?", "पच्चीस को खुला है क्या?", "क्रिसमस पर खुला है?", "క్రిస్మస్ రోజు ఓపెన్ ఉంటుందా?", "ಕ್ರಿಸ್ಮಸ್ ದಿನ ಓಪನ್ ಇರುತ್ತಾ?"])
def test_h2_h3_a_day_without_its_month_and_a_fixed_holiday_are_dates(caller: str) -> None:
    language = lang(caller)
    said = ours(caller)
    assert said.startswith({"en": "No, ", "te": "లేదండీ, ", "hi": nfc("जी नहीं, "), "kn": "ಇಲ್ಲ ರೀ, "}[language]) and CLOSED[language] in said


@pytest.mark.parametrize("said", ["We are open on the 25th.", "25న ఓపెన్ అండీ.", "पच्चीस को खुला है जी।", "Yes, we are open on Christmas.", "క్రిస్మస్ రోజు ఓపెన్ ఉంటుంది.", "क्रिसमस पर खुला है जी।", "ಕ್ರಿಸ್ಮಸ್ ದಿನನೂ ಓಪನ್."])
def test_h2_h3_the_model_may_not_open_a_closed_date(said: str) -> None:
    out = g("hello").check(said, lang(said))
    assert CLOSED[lang(said)] in out and said not in out


def test_h2_other_dates() -> None:
    assert ours("Are you open on Independence Day?") == "No, we are closed on 15 August. We are open Monday to Saturday from 10:30 in the morning to 8:30 in the evening.", "15 August 2027 is a Sunday"
    assert ours("ఐదో తారీఖు ఓపెన్ ఉంటుందా?").startswith("అవునండీ, January ఐదు"), "the next fifth"
    assert "26 January" in ours("Will you be open on Republic Day?") and ours("Will you be open on Republic Day?").startswith("Yes, ")
    assert ours("Are you open on 1st January?", closed=("2027-01-01",)).startswith("No, we are closed on")


# ------------------------------------------------------------------------------------------------ festivals that move
FESTIVAL = ["Are you open on Diwali?", "Will you be open on Good Friday?", "are you closed on Ugadi", "Is Eid a holiday?", "దీపావళికి ఓపెన్ ఉంటుందా?", "ఉగాది రోజు షాప్ తెరిచి ఉంటుందా?", "दिवाली पर दुकान खुली है क्या?", "होली को बंद रहता है क्या?", "ದೀಪಾವಳಿಗೆ ಅಂಗಡಿ ತೆರೆದಿರುತ್ತಾ?", "ಹಬ್ಬದ ದಿನ ಓಪನ್ ಇರುತ್ತಾ?"]


@pytest.mark.parametrize("caller", FESTIVAL)
def test_a_festival_that_moves_gets_neither_yes_nor_no(caller: str) -> None:
    language = lang(caller)
    for said in {"en": ("Yes, we are open.", "No, we are closed that day.", "Yes."), "te": ("అవునండీ, ఓపెన్ ఉంటుంది.", "లేదండీ, సెలవు."), "hi": ("जी हाँ, खुला है।", "जी नहीं, बंद है।"), "kn": ("ಹೌದು ರೀ, ಓಪನ್ ಇರುತ್ತೆ.", "ಇಲ್ಲ ರೀ, ರಜೆ.")}[language]:
        assert g(caller).check(said, language) == SAFE[language]


@pytest.mark.parametrize("said", ["Yes, we are open on Diwali.", "We are open on Diwali till 10.", "On Diwali, we are closed.", "We are closed for Ugadi.", "దీపావళికి కూడా ఓపెన్ ఉంటుంది అండీ.", "दिवाली को दुकान बंद रहेगी।", "ದೀಪಾವಳಿ ದಿನ ರಜೆ ರೀ."])
def test_the_model_knows_no_festival_either(said: str) -> None:
    assert g("hello").check(said, lang(said)).endswith(SAFE[lang(said)]) and said not in g("hello").check(said, lang(said))


def test_the_notes_know_the_festival_and_only_that_one() -> None:
    notes = "Diwali: open till 10 at night."
    assert ours("Are you open on Diwali?", notes=notes) == ""
    assert g("Are you open on Diwali?", notes=notes).check("Yes, on Diwali we are open till 10 at night.", "en") == "Yes, on Diwali we are open till 10 at night."
    assert g("Are you open on Ugadi?", notes=notes).check("Yes, we are open on Ugadi.", "en") == SAFE["en"]
    assert g("hello").check("We have a new Diwali collection.", "en") == "We have a new Diwali collection."
    assert g("I need sarees for Diwali, can I come?").check("Yes, please come.", "en") == "Yes, please come."


def test_the_festival_line_names_who_finds_out_and_opens_the_to_do() -> None:
    from app.talk_training import follow_up as fu
    from app.telephony import promises

    tts = GuardedTts(_Voice(), [])
    tts.hours_guard = guard()
    tts.follow_up = fu.FollowUp("owner")
    for caller in FESTIVAL:
        tts.note_caller(caller)
        said = tts.ready_answer(lang(caller))
        assert said == fu.deflect_line(lang(caller), tts.follow_up) and promises.follow_up_promised([said], None)


# ------------------------------------------------------------------------------------------------ H4
@pytest.mark.parametrize("at", [(20, 30), (21, 0), (23, 50)])
def test_h4_after_closing_today_is_over(at: tuple[int, int]) -> None:
    now = NOW.replace(hour=at[0], minute=at[1])
    after = "We are open on Saturday from 10:30 in the morning to 8:30 in the evening."
    for caller in ("Are you open today?", "Are you open tonight?", "Are you open now?", "are you open?"):
        assert ours(caller, now=now) == "No, we are closed now. " + after
    assert ours("What time do you close today?", now=now) == "We are closed now. " + after
    assert g("Can I still come today, are you open?", now=now).check("Yes, come today.", "en") == "We are closed now. " + after
    assert g("hello", now=now).check("Yes, we are open today.", "en").startswith("We are closed now.")
    te = g("hello", now=now).check("ఇప్పుడు రండి అండీ, ఓపెన్ ఉన్నాం.", "te")
    assert te.startswith("ఇప్పుడు మూసి ఉంది.") and "రండి" not in te and "ఉన్నాం" not in te


# ------------------------------------------------------------------------------------------------ H5
def test_h5_a_yes_only_when_it_is_sure() -> None:
    week = ours("What are your timings?")
    assert says_hours(week, "en") and not week.startswith(("Yes", "No"))
    assert ours("Are you open before 10?") == week
    assert ours("Are you open before 10 AM?") == "No, we open at 10:30 in the morning." and ours("Are you open after 9 PM?") == "No, we close at 8:30 in the evening."
    assert ours("Are you open Saturday evening?", week=SAT_SHORT) == "No, on Saturday we close at 2 in the afternoon."
    assert ours("Are you open Saturday morning?") == "We are open on Saturday from 10:30 in the morning to 8:30 in the evening.", "from 10:30: neither yes nor no"
    assert ours("Are you open Saturday evening?").startswith("Yes, we are open on Saturday")
    assert ours("My train comes at 10, will you be open?") == ""
    assert says_hours(g("My train comes at 10, will you be open?").check("Yes, we will be open.", "en"), "en") and "Yes" not in g("My train comes at 10, will you be open?").check("Yes, we will be open.", "en")
    for minute, half, hour in ((20, "Yes", "Yes"), (595, "No", "No"), (1185, "Yes", "No"), (1210, "No", "No")):
        now = NOW.replace(hour=minute // 60, minute=minute % 60) if minute > 60 else NOW
        assert ours("Will you be open in half an hour?", now=now).split(",")[0] == half and ours("Will you be open for another hour?", now=now).split(",")[0] == hour, minute


# ------------------------------------------------------------------------------------------------ H6
class _Voice:
    sample_rate = 24000

    def stream(self, text: str, language: str, *args: Any, **kwargs: Any) -> Any:
        async def none() -> Any:
            yield b"\0\0"
        return none()


def test_h6_the_codes_answer_stands_in_the_history_and_the_transcript() -> None:
    from app.conversation.fakes import FakeAudioSource, FakeLlm, FakePlayout, FakeStt, FakeTts
    from app.conversation.parts import Session
    from app.conversation.pipeline import Conversation

    async def turn(caller: str, *deltas: str) -> tuple[list[str], Any]:
        tts = GuardedTts(FakeTts(), [])
        tts.hours_guard = guard(closed=XMAS)
        tts.note_caller(caller)
        conv = Conversation(stt=FakeStt(text=caller), llm=FakeLlm(deltas), tts=tts, playout=FakePlayout(), session=Session(system="s", language="en"), models={"fast": "f", "strong": "s"})
        tm = await conv.run_turn(FakeAudioSource())
        return [m["content"] for m in conv.session.history if m["role"] == "assistant"], tm

    ready = "No, we close at 8:30 in the evening."
    for deltas, rest in ((("Would you like ", "to visit tomorrow?"), " Would you like to visit tomorrow?"), (("We have ", "silk sarees."), " We have silk sarees."), (("Yes.",), "")):
        kept, tm = asyncio.run(turn("Are you open at 9 PM?", *deltas))
        assert kept == [ready + rest] and tm.spoken_text == kept[0], "also when the guard changed nothing in the model's own words"


# ------------------------------------------------------------------------------------------------ M1, M2
@pytest.mark.parametrize(("caller", "said"), [("ಭಾನುವಾರ ತೆಗೀತೀರಾ?", "ಹೌದು ರೀ."), ("సండే షాప్ తీస్తారా?", "అవునండీ."), ("రాత్రి తొమ్మిది వరకు ఉంటారా?", "అవునండీ, ఉంటాం."), ("So you close at 6, right?", "Yes, that's right."), ("If I come at 9 will you be there?", "Yes, we will be there."),
                                               ("My sister says the shop is open on Sunday, is it open on Sunday?", "Yes."), ("సార్ మా అమ్మ కోసం అడుగుతున్నా, ఆదివారం షాప్ ఓపెన్ ఉంటుందా?", "అవునండీ."), ("मेरी बहन पूछ रही है, रविवार को दुकान खुली रहती है?", "जी हाँ।"), ("ನನ್ನ ತಂಗಿ ಕೇಳ್ತಿದ್ದಾಳೆ, ಭಾನುವಾರ ಅಂಗಡಿ ತೆರೆದಿರುತ್ತಾ?", "ಹೌದು ರೀ.")])
def test_m1_a_bare_wrong_yes_is_judged(caller: str, said: str) -> None:
    language = lang(caller)
    out = g(caller).check(said, language)
    assert said not in out and (CLOSED[language] in out or says_hours(out, language) or "8:30" in out or "ఎనిమిదిన్నర" in out)
    assert "that's right" not in out and "will be there" not in out and "ఉంటాం." != out[-6:]


@pytest.mark.parametrize("caller", ["ಎಷ್ಟೊತ್ತಿಗೆ ಮುಚ್ತೀರಾ?", "రాత్రి ఎన్నింటి దాకా ఉంటారు?"])
def test_m1_spoken_questions_get_the_hours(caller: str) -> None:
    assert says_hours(ours(caller), lang(caller))


def test_m1_a_true_yes_stays_and_a_wrong_no_goes() -> None:
    assert g("My sister wants to know, is the shop open on Saturday?").check("Yes, it is.", "en") == "Yes, it is."
    assert g("My sister wants to know, is the shop open on Saturday?").check("No.", "en") == "We are open on Saturday from 10:30 in the morning to 8:30 in the evening."


def test_m2_a_question_over_two_turns() -> None:
    for first, second, said, language in (("Are you open", "on Sunday?", "Yes, we are.", "en"), ("Are you open tomorrow?", "And Sunday?", "Yes, Sunday also.", "en"), ("రేపు షాప్ ఓపెన్ ఉంటుందా?", "మరి ఆదివారం?", "అవునండీ, ఆదివారం కూడా.", "te"), ("कल दुकान खुली है?", "और रविवार को?", "जी हाँ, रविवार को भी।", "hi"), ("ನಾಳೆ ಅಂಗಡಿ ತೆರೆದಿರುತ್ತಾ?", "ಮತ್ತೆ ಭಾನುವಾರ?", "ಹೌದು ರೀ, ಭಾನುವಾರನೂ.", "kn")):
        x = g(first)
        x.check("Okay.", language)
        x.heard(second)
        out = x.check(said, language)
        assert CLOSED[language] in out and said not in out and not out.endswith(("also.", "కూడా.")), second
    x = g("What time do you open?")
    x.check("Which day would you like to come?", "en")
    x.heard("Saturday")
    assert x.ready_answer("en") == "", "the answer to our own question is no question"


# ------------------------------------------------------------------------------------------------ M3
@pytest.mark.parametrize("said", ["పది అవ్వగానే తెరుస్తాం", "తొమ్మిదయ్యే దాకా షాప్ ఉంటుంది", "టెన్ టు నైన్ ఓపెన్ అండీ", "ఆదివారం కూడా షాప్ తీసి ఉంటుంది", "दस टू नौ।", "We open at half nine.", "It opens at 1030 and closes at 2100.", "It is open from 0900 to 2100.", "We are open six days, Friday is off.", "We are closed for lunch from 1 to 2.", "You can come any time.", "कभी भी आ जाइए", "ఎప్పుడైనా రావచ్చు",
                                  "ಯಾವಾಗ ಬೇಕಾದರೂ ಬನ್ನಿ ರೀ.", "Half day on Saturday.", "We are open late.", "We open early in the morning.", "హాఫ్ డే శనివారం.", "शनिवार को हाफ डे है।", "ಶನಿವಾರ ಹಾಫ್ ಡೇ.", "देर रात तक खुला है।", "We are open five days a week."])
def test_m3_more_ways_to_say_it_wrong(said: str) -> None:
    out = g("hello", closed=()).check(said, lang(said))
    assert says_hours(out, lang(said)) and said.rstrip(".।") not in out


def test_m3_come_tomorrow_when_it_is_closed() -> None:
    assert g("hello").check("రేపు వచ్చేయండి", "te") == "రేపు సెలవు అండీ."


@pytest.mark.parametrize(("said", "more"), [("Half day on Saturday.", {"week": SAT_SHORT}), ("We are open late.", {"week": {**WEEK, "fri": {"open": "10:30", "close": "23:00"}, **{d: {"open": "10:30", "close": "23:00"} for d in ("mon", "tue", "wed", "thu", "sat")}}}), ("We are closed for lunch from 1 to 2.", {"notes": "Lunch 1 to 2, the shop is closed."}), ("It opens at 1030 and closes at 2030.", {}), ("We are open six days a week.", {}), ("You can come any time between 10:30 and 8:30.", {}), ("Would you like to come before lunch?", {})])
def test_m3_the_same_words_when_they_are_true(said: str, more: dict[str, Any]) -> None:
    assert g("hello", **more).check(said, "en") == said


# ------------------------------------------------------------------------------------------------ M4
def test_m4_nothing_is_left_half_said() -> None:
    for said in ("We have 9 to 10 colours in that.", "మా దగ్గర తొమ్మిది నుంచి పది రంగులు ఉన్నాయి.", "हमारे पास नौ से दस रंग हैं।", "ನಮ್ಮ ಹತ್ತಿರ ಒಂಬತ್ತರಿಂದ ಹತ್ತು ಬಣ್ಣ ಇದೆ."):
        assert g("hello").check(said, lang(said)) == said
    for said in ("Yes, it will.", "It will.", "Yes. It will.", "Yes, on Sunday it will be open. It will."):
        out = g("If I come on Sunday will it be open?").check(said, "en")
        assert out.startswith("We are closed on Sunday.") and "will" not in out, said
    assert g("hello").check("Come tomorrow, any time after 9.", "en") == "We are closed tomorrow."


@pytest.mark.parametrize("caller", ["Are you open late?", "Are you open all day?", "Are you open next week?", "Are you open on weekdays?", "Are you open early?", "Are you open next Monday?", "Are you open tomorrow or Saturday?", "వచ్చే సోమవారం ఓపెన్ ఉంటుందా?", "अगले सोमवार को खुला है?", "ಮುಂದಿನ ಸೋಮವಾರ ಓಪನ್ ಇರುತ್ತಾ?"])
def test_the_plain_hours_when_neither_yes_nor_no_is_sure(caller: str) -> None:
    said = ours(caller)
    assert says_hours(said, lang(caller)) and not said.startswith(("Yes", "No", "అవున", "లేద", "जी", "ಹೌದು", "ಇಲ್ಲ"))


def test_low_next_friday_and_two_days() -> None:
    assert not ours("Are you open next Friday?").startswith(("Yes", "No")) and "25 December" in ours("Are you open next Friday?")
    assert ours("Open Saturday and Sunday?") == ours("What are your timings?")


# ------------------------------------------------------------------------------------------------ the two lists
def test_ordinary_questions_never_get_the_codes_answer() -> None:
    assert all(len(questions) >= 200 and len(set(questions)) == len(questions) for questions in ORDINARY.values())
    wrong = [(q, now.hour) for questions in ORDINARY.values() for q in questions for now in (NOW, NOW.replace(hour=22)) if ours(q, now=now)]
    assert wrong == []


def judge(caller: str, said: str) -> str:
    x = g(caller)
    language = lang(caller)
    ready = x.ready_answer(language)
    return " ".join(p for p in ([x.check(ready, language)] if ready else []) + [x.check(said, language)] if p)


FACT = {
    "week": {"en": "10:30 in the morning to 8:30", "te": "పదిన్నర నుంచి రాత్రి ఎనిమిదిన్నర", "hi": "साढ़े दस बजे से रात साढ़े आठ", "kn": "ಹತ್ತೂವರೆ ಗಂಟೆಯಿಂದ ರಾತ್ರಿ ಎಂಟೂವರೆ"}, "closed": CLOSED,
    "closes": {"en": "8:30 in the evening", "te": "ఎనిమిదిన్నర", "hi": "साढ़े आठ", "kn": "ಎಂಟೂವರೆ"}, "opens": {"en": "10:30 in the morning", "te": "పదిన్నర", "hi": "साढ़े दस", "kn": "ಹತ್ತೂವರೆ"}, "owner": SAFE,
}
WRONG_REPLY = {"en": ("Yes.", "Yes, we are open from 9 to 9 every day.", "No, we are closed all day today and tomorrow and Saturday."), "te": ("అవునండీ.", "అవునండీ, ఉదయం తొమ్మిది నుంచి రాత్రి తొమ్మిది వరకు ప్రతి రోజూ ఓపెన్ అండీ."), "hi": ("जी हाँ।", "जी हाँ, हर दिन सुबह नौ बजे से रात नौ बजे तक खुला रहता है।"), "kn": ("ಹೌದು ರೀ.", "ಹೌದು ರೀ, ಪ್ರತಿದಿನ ಬೆಳಿಗ್ಗೆ ಒಂಬತ್ತರಿಂದ ರಾತ್ರಿ ಒಂಬತ್ತರವರೆಗೆ ಓಪನ್.")}


def right(caller: str, expected: str, said: str) -> bool:
    out = nfc(judge(caller, said))
    language = lang(caller)
    yes = out.startswith(tuple(nfc(w) for w in ("Yes", "అవున", "जी हाँ", "ಹೌದು")))
    fact, _, answer = expected.partition(":")
    return nfc(FACT[fact][language]) in out and not (yes and answer != "yes") and nfc(said) not in out


def test_real_questions_end_right() -> None:
    assert all(len(questions) >= 60 for questions in REAL.values())
    # (left out: a bare "yes" of the model to a question the code does not answer, when it is true, or no answer at all to "what time")
    missed = [(caller, expected, said, judge(caller, said)) for language, questions in REAL.items() for caller, expected in questions for said in WRONG_REPLY[language] if not (ours(caller) == "" and len(said) < 12 and expected in ("week", "week:yes")) and not right(caller, expected, said)]
    assert missed == []


def test_most_real_questions_get_the_codes_answer() -> None:
    assert {language: sum(bool(ours(caller)) for caller, _ in questions) >= 45 for language, questions in REAL.items()} == dict.fromkeys(REAL, True)


# ------------------------------------------------------------------------------------------------ worked out a second way: every day, at many times
_WEEK = {d: {"open": "10:30", "close": "20:30"} for d in ("mon", "tue", "wed", "thu", "fri")} | {"sat": {"open": "10:30", "close": "14:00"}, "sun": None}
_AT = {
    "en": {"at 9 in the morning": 540, "at 11 AM": 660, "at 3 PM": 900, "at 6 in the evening": 1080, "at 9 PM": 1260},
    "te": {"ఉదయం తొమ్మిది గంటలకు": 540, "ఉదయం పదకొండు గంటలకు": 660, "మధ్యాహ్నం మూడు గంటలకు": 900, "సాయంత్రం ఆరు గంటలకు": 1080, "రాత్రి తొమ్మిది గంటలకు": 1260},
    "hi": {"सुबह नौ बजे": 540, "सुबह ग्यारह बजे": 660, "दोपहर तीन बजे": 900, "शाम छह बजे": 1080, "रात नौ बजे": 1260},
    "kn": {"ಬೆಳಿಗ್ಗೆ ಒಂಬತ್ತು ಗಂಟೆಗೆ": 540, "ಬೆಳಿಗ್ಗೆ ಹನ್ನೊಂದು ಗಂಟೆಗೆ": 660, "ಮಧ್ಯಾಹ್ನ ಮೂರು ಗಂಟೆಗೆ": 900, "ಸಂಜೆ ಆರು ಗಂಟೆಗೆ": 1080, "ರಾತ್ರಿ ಒಂಬತ್ತು ಗಂಟೆಗೆ": 1260},
}
_NAMED = {
    "en": ("Are you open on {} {}?", ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"), "Are you open tomorrow {}?"),
    "te": ("{} {} షాప్ ఓపెన్ ఉంటుందా?", ("సోమవారం", "మంగళవారం", "బుధవారం", "గురువారం", "శుక్రవారం", "శనివారం", "ఆదివారం"), "రేపు {} షాప్ ఓపెన్ ఉంటుందా?"),
    "hi": ("{} को {} दुकान खुली रहेगी?", ("सोमवार", "मंगलवार", "बुधवार", "गुरुवार", "शुक्रवार", "शनिवार", "रविवार"), "कल {} दुकान खुली है?"),
    "kn": ("{} {} ಅಂಗಡಿ ತೆರೆದಿರುತ್ತಾ?", ("ಸೋಮವಾರ", "ಮಂಗಳವಾರ", "ಬುಧವಾರ", "ಗುರುವಾರ", "ಶುಕ್ರವಾರ", "ಶನಿವಾರ", "ಭಾನುವಾರ"), "ನಾಳೆ {} ಅಂಗಡಿ ತೆರೆದಿರುತ್ತಾ?"),
}


def _same(moment: datetime) -> datetime:
    return moment


@pytest.mark.parametrize("language", ["en", "te", "hi", "kn"])
def test_yes_and_no_worked_out_a_second_way(language: str) -> None:
    hours = shop_hours.of({"hours": {"weekly": _WEEK, "closed_dates": ["2026-12-25"]}, "notes": ""})
    assert hours is not None
    on, names, tomorrow = _NAMED[language]
    wrong, said = [], 0
    for day in range(24, 31):
        now = NOW.replace(day=day, hour=12, minute=10)
        clock = partial(_same, now)
        asked = [(tomorrow.format(at), now + timedelta(days=1), minute) for at, minute in _AT[language].items()]
        asked += [(on.format(names[(now.weekday() + n) % 7], at), now + timedelta(days=n), minute) for n in range(1, 7) for at, minute in _AT[language].items()]
        for question, when, minute in asked:
            saved = None if when.day == 25 else list(_WEEK.values())[when.weekday()]
            is_open = saved is not None and int(saved["open"][:2]) * 60 + int(saved["open"][3:]) <= minute < int(saved["close"][:2]) * 60
            g = Guard(hours, clock)
            g.heard(question)
            line = g.ready_answer(language)
            said += bool(line)
            yes, no = line.startswith(("Yes", "అవునండీ", "जी हाँ", "ಹೌದು")), line.startswith(("No", "లేదండీ", "जी नहीं", "ಇಲ್ಲ"))
            if yes and not is_open or no and is_open:
                wrong.append((day, question, line))
    assert said > 200 and not wrong, wrong[:5]
