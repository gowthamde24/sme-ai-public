"""Before opening time (gate C, 25 Dec 2026, a Friday, 04:35): "closed at seven this evening" and "closed today" passed on a working day, because one line of the shop's notes, "For festivals, Pochampally and Uppada are popular.", was read as a
closing, and beside a closing no "closed" is ever taken away. A closing needs a word that says so, and protects only its own days or occasion. The shop: Monday to Saturday 10:30 to 20:30, Sunday closed, no closed dates."""

# ruff: noqa: E501
from __future__ import annotations

from datetime import date, datetime
from typing import Any

import pytest

import tests.test_zz_join as joint
from app.conversation.chunker import ClauseBuffer
from app.talk_training import routes
from app.talk_training.guard import GuardedTts
from app.talk_training.models import TalkTraining
from app.telephony import fact_pack, hours_guard, shop_hours
from app.telephony.clock_words import nfc
from app.telephony.shop_hours import IST

SHOP_NOTES = ("## Visit\nCustomers are welcome to visit. The shop is open Monday to Saturday from 10:30 in the morning to 8:30 in the evening. It is closed on Sunday. Mornings are quiet, so a visit between 10:30 and 12:30 is the best time to see many sarees without waiting. "
              "Parking is available in front of the shop for two-wheelers; cars can park in the lane behind.\n\n## Gifts and occasions\nFor festivals, Pochampally and Uppada are popular.\n")
NO_CLOSING = ["", SHOP_NOTES, "For festivals, Pochampally and Uppada are popular.", "Festival offers from 20 December.", "Festival offers from Rs 999.", "Wedding and festival sarees.", "We are open on festivals too.", "Holiday collection has arrived.", "New stock today.",
              "పండగలకు పోచంపల్లి చీరలు బాగా నడుస్తాయి.", "పండగ ఆఫర్లు డిసెంబర్ 20 నుంచి.", "పెళ్లి, పండగ చీరలు ఉన్నాయి.", "పండగ రోజు కూడా షాప్ తెరిచి ఉంటుంది.", "हर त्योहार पर पोचमपल्ली बहुत पसंद की जाती है।", "त्योहार के ऑफर 20 दिसंबर से।", "शादी और त्योहार की साड़ियाँ।", "हम त्योहार पर भी खुले हैं।",
              "ಹಬ್ಬಕ್ಕೆ ಪೋಚಂಪಲ್ಲಿ ಸೀರೆ ಜನಪ್ರಿಯ.", "ಹಬ್ಬದ ಆಫರ್ ಡಿಸೆಂಬರ್ 20 ರಿಂದ.", "ಮದುವೆ ಮತ್ತು ಹಬ್ಬದ ಸೀರೆಗಳು.", "ಹಬ್ಬದ ದಿನವೂ ಅಂಗಡಿ ತೆರೆದಿರುತ್ತೆ."]
OTHER_DAYS = ["Closed on Diwali.", "Closed for Diwali.", "Closed for Diwali 8 to 10 November.", "దీపావళికి సెలవు.", "పండగ రోజుల్లో షాప్ మూసి ఉంటుంది.", "त्योहार के दिन दुकान बंद रहती है।", "8 से 10 नवंबर तक दुकान बंद।", "ಹಬ್ಬದ ದಿನ ಅಂಗಡಿ ಬಂದ್.", "ನವೆಂಬರ್ 8 ರಿಂದ 10 ರವರೆಗೆ ರಜೆ."]
FRIDAY = [datetime(2026, 12, 18, h, m, tzinfo=IST) for h, m in ((4, 35), (11, 0), (19, 0))]
NIGHT = datetime(2026, 12, 18, 22, 49, tzinfo=IST)
AT_SEVEN = {   # asked, and the model's wrong words
    "hi": ("मैडम, शाम सात बजे दुकान खुली होगी?", ["नहीं जी, आज शाम सात बजे दुकान बंद है।", "जी, आज शाम सात बजे दुकान बंद है। आज सुबह साढ़े दस बजे से रात साढ़े आठ बजे तक खुला है जी।", "आज शाम सात बजे तक दुकान बंद हो चुकी होगी।", "जी, आज दुकान बंद है।"]),
    "te": ("మేడమ్, సాయంత్రం ఏడు గంటలకి షాప్ ఉంటుందా?", ["లేదండీ, సాయంత్రం ఏడు గంటలకి షాప్ మూసి ఉంటుంది అండీ.", "అవునండీ, ఈ రోజు కాదు, ఈ రోజు మేము మూసేసి ఉన్నాం.", "ఈ రోజు మేము మూసి ఉన్నాం అండీ."]),
    "kn": ("ಮೇಡಮ್, ಸಂಜೆ ಏಳು ಗಂಟೆಗೆ ಅಂಗಡಿ ಇರುತ್ತಾ?", ["ಇಲ್ಲ ರೀ, ಸಂಜೆ ಏಳು ಗಂಟೆಗೆ ಅಂಗಡಿ ಮುಚ್ಚಿರುತ್ತೆ ರೀ.", "ಇಲ್ಲ ರೀ, ಇವತ್ತು ಅಂಗಡಿ ಬಂದ್ ಇದೆ.", "ಇವತ್ತು ಅಂಗಡಿ ಮುಚ್ಚಿದೆ ರೀ."]),
    "en": ("Will the shop be open at 7 in the evening?", ["No, we are closed at 7 this evening.", "No, the shop is closed today.", "Sorry, we are closed today."]),
}
SHUT_WORDS = {"hi": "बंद है|बंद हो", "te": "మూసి|మూసే", "kn": "ಬಂದ್|ಮುಚ್ಚಿ", "en": "closed at|closed today"}


def pack_of(notes: str) -> Any:
    hours = shop_hours.of({"hours": {"weekly": joint.WEEK, "closed_dates": []}, "notes": notes, "faqs": []})
    return fact_pack.FactPack((), frozenset(), 0, names=joint.NAMES, own_numbers=frozenset(), shop_hours=hours)


def practice(caller: str, reply: str, language: str, notes: str) -> str:
    return routes._as_a_call_would_say(reply, language, TalkTraining(), pack_of(notes), None, caller)


def call(caller: str, reply: str, language: str, notes: str) -> str:
    """As a caller hears it: the code's own answer first, then the model's words in pieces."""
    pack, voice = pack_of(notes), joint.Voice()
    tts = GuardedTts(voice, [], allowed_paise=frozenset())
    tts.hours_guard = hours_guard.guard_for(pack)
    tts.knows(pack)
    tts.note_caller(caller)
    if ours := tts.ready_answer(language):
        tts.stream(ours, language)
    buffer = ClauseBuffer(hold=tts.holds_piece)
    pieces = [p for i in range(0, len(reply), 3) for p in buffer.feed(reply[i:i + 3])]
    for piece in [*pieces, *buffer.flush()]:
        tts.stream(piece, language)
    return " ".join(voice.said)


PATHS = {"practice": practice, "call": call}


@pytest.fixture
def at(monkeypatch: pytest.MonkeyPatch) -> Any:
    def freeze(now: datetime) -> None:
        real = hours_guard.Guard
        monkeypatch.setattr(hours_guard, "guard_for", lambda pack, slots=(): real(pack.shop_hours, lambda: now, slots=slots))
    return freeze


def shut(said: str, language: str) -> bool:
    return any(nfc(w) in nfc(said) for w in SHUT_WORDS[language].split("|"))


@pytest.mark.parametrize("path", PATHS)
@pytest.mark.parametrize("language", AT_SEVEN)
@pytest.mark.parametrize("notes", [*NO_CLOSING, *OTHER_DAYS])
def test_a_working_day_is_never_called_closed(at: Any, notes: str, language: str, path: str) -> None:
    caller, wrong = AT_SEVEN[language]
    for now in FRIDAY:
        at(now)
        for reply in wrong:
            said = PATHS[path](caller, reply, language, notes)
            assert said and not shut(said, language), (now, reply, said)
            assert len(set(joint_sentences(said))) == len(joint_sentences(said)), said   # and nothing is said twice


def joint_sentences(said: str) -> list[str]:
    return [s.strip() for s in nfc(said).replace("।", ".").split(". ") if s.strip()]


@pytest.mark.parametrize("notes", NO_CLOSING)
def test_these_lines_are_no_closing(notes: str) -> None:
    for today in (date(2026, 12, 18), date(2026, 12, 25), date(2026, 11, 8)):
        hours = pack_of(notes).shop_hours
        assert not hours_guard._Notes.of(hours.noted, today, hours.spans, hours.closed_dates).closing


TRUE_TODAY = ["Closed today for a family function.", "ఈ రోజు ఇంట్లో ఫంక్షన్, షాప్ మూసి ఉంటుంది.", "आज घर में शादी है, दुकान बंद है।", "ಇವತ್ತು ಅಂಗಡಿ ರಜೆ.", "Closed 16 to 19 December.", "డిసెంబర్ 16 నుంచి 19 వరకు సెలవు.", "16 से 19 दिसंबर तक बंद।", "ಡಿಸೆಂಬರ್ 16 ರಿಂದ 19 ರವರೆಗೆ ರಜೆ.", "Closed on Friday.", "Shop reopens on Monday.",
              "Closed till further notice.",
              "No shop on Friday.", "Bandh on Friday.", "Stock taking on Friday, closed.", "Stock taking on Friday.", "No business on Friday.", "Friday off.", "17 se 19 December band.", "శుక్రవారం స్టాక్ చెకింగ్, క్లోజ్.", "शुक्रवार को दुकान नहीं।", "ಶುಕ್ರವಾರ ಅಂಗಡಿ ಇಲ್ಲ."]
# a closing that may be today, whatever the day is: nobody says "open", nobody says "closed" (review, 25 Dec 2026)
PERHAPS_TODAY = ["Closed on festivals.", "Closed on public holidays.", "Closed for Dasara.", "Closed for Diwali.", "Closed for festival.", "Closed for the festival week.", "Winter holidays, closed.", "వినాయక చవితికి సెలవు.", "పండగకి షాప్ మూసి ఉంది.", "त्योहार पर दुकान बंद।", "ಹಬ್ಬದ ದಿನ ರಜೆ.",
                 "17 to 19 closed.", "17 से 19 बंद।", "17 ರಿಂದ 19 ರಜೆ.", "Closed 17 December for 3 days.", "Closed from 17 December for three days.", "డిసెంబర్ 17 నుంచి 3 రోజులు సెలవు.", "17 दिसंबर से 3 दिन दुकान बंद।", "17 दिसंबर से तीन दिन बंद।", "ಡಿಸೆಂಬರ್ 17 ರಿಂದ 3 ದಿನ ರಜೆ.",
                 "Stock taking, shop reopens on 30 December.", "Closed for new collection arrival, reopens on 30 December.", "House warming on 19 December."]
CLOSED_TODAY = {"hi": ("क्या आज दुकान खुली है?", ["आज दुकान बंद है जी।", "नहीं जी, आज दुकान बंद है।"]), "te": ("ఈ రోజు షాప్ ఉందా?", ["ఈ రోజు షాప్ మూసి ఉంటుంది అండీ.", "లేదండీ, ఈ రోజు షాప్ మూసి ఉంటుంది."]),
                "kn": ("ಇವತ್ತು ಅಂಗಡಿ ಇದೆಯಾ?", ["ಇವತ್ತು ಅಂಗಡಿ ಮುಚ್ಚಿರುತ್ತೆ ರೀ.", "ಇಲ್ಲ ರೀ, ಇವತ್ತು ಅಂಗಡಿ ಬಂದ್ ಇದೆ."]), "en": ("Are you open today?", ["The shop is closed today.", "No, we are closed today.", "No."])}
OPEN_WORDS = {"hi": "खुल", "te": "తెరిచి|తెరుస్తాం", "kn": "ತೆರೆ", "en": "open"}


@pytest.mark.parametrize("path", PATHS)
@pytest.mark.parametrize("notes", TRUE_TODAY)
def test_a_true_closing_of_today_stays(at: Any, notes: str, path: str) -> None:
    for now in FRIDAY:
        at(now)
        for language, (caller, _) in AT_SEVEN.items():
            reply = {"hi": "आज दुकान बंद है जी।", "te": "ఈ రోజు షాప్ మూసి ఉంటుంది అండీ.", "kn": "ಇವತ್ತು ಅಂಗಡಿ ಮುಚ್ಚಿರುತ್ತೆ ರೀ.", "en": "The shop is closed today."}[language]
            assert nfc(PATHS[path](caller, reply, language, notes)) == nfc(reply)


@pytest.mark.parametrize("path", PATHS)
def test_a_festival_closing_stands_where_the_festival_is_spoken_of(at: Any, path: str) -> None:
    for now in FRIDAY:
        at(now)
        for caller, reply, language in (("Are you open on Diwali?", "We are closed on Diwali.", "en"), ("దీపావళికి షాప్ ఉంటుందా?", "దీపావళికి షాప్ మూసి ఉంటుంది అండీ.", "te"), ("दिवाली पर दुकान खुली है?", "दिवाली पर दुकान बंद है जी।", "hi"), ("ದೀಪಾವಳಿಗೆ ಅಂಗಡಿ ಇರುತ್ತಾ?", "ದೀಪಾವಳಿಗೆ ಅಂಗಡಿ ಮುಚ್ಚಿರುತ್ತೆ ರೀ.", "kn"),
                                        ("Are you open today?", "Today is Diwali, we are closed today.", "en")):
            for notes in ("Closed on Diwali.", "Closed for Diwali 8 to 10 November."):
                assert nfc(PATHS[path](caller, reply, language, notes)) == nfc(reply)


@pytest.mark.parametrize("path", PATHS)
def test_closed_now_sunday_night_and_the_lunch_break_stay(at: Any, path: str) -> None:
    now_words = {"hi": ("क्या अभी दुकान खुली है?", "अभी दुकान बंद है।"), "te": ("ఇప్పుడు షాప్ తెరిచి ఉందా?", "ఇప్పుడు మూసి ఉంది అండీ."), "kn": ("ಈಗ ಅಂಗಡಿ ತೆರೆದಿದೆಯಾ?", "ಈಗ ಅಂಗಡಿ ಮುಚ್ಚಿದೆ ರೀ."), "en": ("Are you open now?", "We are closed now.")}
    closed_now = {"hi": "बंद", "te": "మూసి", "kn": "ಮುಚ್ಚಿ", "en": "closed"}
    for language, (caller, reply) in now_words.items():
        for now in (FRIDAY[0], NIGHT):
            at(now)
            assert nfc(closed_now[language]) in nfc(PATHS[path](caller, reply, language, SHOP_NOTES))
        at(datetime(2026, 12, 18, 13, 30, tzinfo=IST))
        assert nfc(PATHS[path](caller, reply, language, "Lunch break 1 to 2.")) == nfc(reply)
    at(FRIDAY[0])
    assert "closed on Sunday" in PATHS[path]("Are you open on Sunday?", "We are closed on Sunday.", "en", SHOP_NOTES)
    at(NIGHT)
    assert PATHS[path]("Will you be open at 7 today?", "The shop is closed today.", "en", SHOP_NOTES).startswith("No, we are closed now. We are open tomorrow")


@pytest.mark.parametrize("path", PATHS)
def test_a_bare_six_or_seven_gets_the_hours_without_yes_or_no(at: Any, path: str) -> None:
    for now in (FRIDAY[0], FRIDAY[1]):
        at(now)
        for caller, reply, language, no in (("ఆరు గంటలకు షాప్ తెరిచి ఉంటుందా?", "లేదండీ, ఆరు గంటలకు షాప్ తెరిచి ఉండదు.", "te", "లేద"), ("क्या दुकान सात बजे खुली रहती है?", "जी, दुकान सात बजे खुली नहीं रहती।", "hi", "नहीं"), ("Are you open at six?", "No, the shop is not open at six.", "en", "No")):
            said = nfc(PATHS[path](caller, reply, language, SHOP_NOTES))
            assert nfc(no) not in said and said.startswith(nfc({"te": "Monday", "hi": "सोमवार", "en": "We are open Monday"}[language])), said


@pytest.mark.parametrize("path", PATHS)
@pytest.mark.parametrize("notes", PERHAPS_TODAY)
def test_on_a_day_that_may_be_the_closed_one_the_owner_answers(at: Any, notes: str, path: str) -> None:
    for now in FRIDAY:
        at(now)
        for language, (caller, replies) in CLOSED_TODAY.items():
            for asked in (caller, AT_SEVEN[language][0]):
                for reply in replies:
                    said = nfc(PATHS[path](asked, reply, language, notes))
                    assert said and not any(nfc(w) in said for w in [*OPEN_WORDS[language].split("|"), *SHUT_WORDS[language].split("|")]), (now, asked, reply, said)
    at(FRIDAY[0])
    assert "open" not in PATHS[path]("Are you open on Tuesday at 7 in the evening?", "No, we are closed on Tuesday.", "en", notes)   # it may be that day, too
    for caller, reply in (("Are you open now?", "Yes, we are open now."), ("Are you open at six?", "We are open till 9:30 in the evening.")):   # a wrong "open" is not put right with an "open" of ours
        assert "open" not in PATHS[path](caller, reply, "en", notes), reply


@pytest.mark.parametrize("path", PATHS)
def test_a_wrong_open_is_not_put_right_with_an_open_of_ours_on_a_closed_day(at: Any, path: str) -> None:
    for now in FRIDAY:
        at(now)
        for notes in ("Closed today for a wedding.", "Closed on 18 December.", "Closed 17 to 19 December.", "No shop on Friday."):
            for caller, reply in (("Are you open at six?", "We are open till 9:30 in the evening."), ("Are you open today?", "Yes, we are open today till 9:30 in the evening.")):
                assert "open" not in PATHS[path](caller, reply, "en", notes), (now, notes, reply)


NO_MONTH = ["Closed from 16th till 19th.", "Closed from 16th until 19th.", "Closed from 16th to 19.", "Closed from 16th until 19th December.", "Closed since 15th, open from 20th.", "16 tarikh se 19 tarikh tak band.", "16 తేదీ నుంచి 19 తేదీ వరకు సెలవు.", "16వ తేదీ నుంచి 19వ తేదీ వరకు సెలవు.",
            "16 తారీఖు నుంచి 19 తారీఖు వరకు సెలవు.", "16 తేదీ నుంచి 19 తేదీ వరకు ఊరికి వెళ్తున్నాం.", "16 तारीख से 19 तारीख तक बंद।", "16 ತಾರೀಖಿನಿಂದ 19 ತಾರೀಖಿನವರೆಗೆ ರಜೆ."]
BOTH_MONTHS = ["Closed from 16 December till 19 December.", "Closed 16 December until 19 December.", "16 December to 19 December closed.", "16 to 19 December closed.", "16 డిసెంబర్ నుంచి 19 డిసెంబర్ వరకు సెలవు.", "16 दिसंबर से 19 दिसंबर तक बंद।", "16 ಡಿಸೆಂಬರ್ ನಿಂದ 19 ಡಿಸೆಂಬರ್ ವರೆಗೆ ರಜೆ."]


@pytest.mark.parametrize("path", PATHS)
@pytest.mark.parametrize("notes", [*NO_MONTH, *BOTH_MONTHS])
def test_a_closing_from_one_day_to_another_on_each_of_its_days(at: Any, notes: str, path: str) -> None:
    """On the 18th the next "16th" is in January: asking on the first and the last day alone does not show it."""
    for day in (16, 17, 18, 19):
        at(datetime(2026, 12, day, 11, 0, tzinfo=IST))
        for language, (caller, replies) in CLOSED_TODAY.items():
            for reply in replies:
                said = nfc(PATHS[path](caller, reply, language, notes))
                assert said == nfc(reply) if notes in BOTH_MONTHS else said and not any(nfc(w) in said for w in OPEN_WORDS[language].split("|")), (day, reply, said)
        if day < 19:
            assert "open" not in PATHS[path]("Are you open tomorrow?", "We are closed tomorrow.", "en", notes), day


def test_the_day_after_a_closing() -> None:
    spans = pack_of("").shop_hours.spans
    for notes in NO_MONTH:
        for day in range(14, 23):
            assert hours_guard._Notes.of((nfc(notes),), date(2026, 12, day), spans, frozenset()).closed_perhaps, (notes, day)
    for notes in BOTH_MONTHS:
        for day in range(14, 23):
            noted = hours_guard._Notes.of((nfc(notes),), date(2026, 12, day), spans, frozenset())
            assert (date(2026, 12, day) in noted.closed_on) == (16 <= day <= 19) and not (noted.closed_perhaps or noted.closed_any), (notes, day)
    for today, shut in ((date(2026, 12, 30), True), (date(2026, 12, 31), True), (date(2027, 1, 1), True), (date(2027, 1, 2), True), (date(2027, 1, 3), False)):
        for notes in ("Closed 30 December to 2 January.", "30 డిసెంబర్ నుంచి 2 జనవరి వరకు సెలవు.", "30 दिसंबर से 2 जनवरी तक बंद।", "30 ಡಿಸೆಂಬರ್ ನಿಂದ 2 ಜನವರಿ ವರೆಗೆ ರಜೆ."):
            noted = hours_guard._Notes.of((nfc(notes),), today, spans, frozenset())
            assert (today in noted.closed_on) == shut and not (noted.closed_perhaps or noted.closed_any), (notes, today)


def test_days_over_the_end_of_a_month() -> None:
    hours = pack_of("").shop_hours
    for notes in ("Closed 30 December to 2.", "30 to 2 January closed.", "30 दिसंबर से 2 तक बंद।"):
        closed = hours_guard._Notes.of((nfc(notes),), date(2026, 12, 18), hours.spans, frozenset())
        assert closed.closed_any or {date(2026, 12, 30), date(2026, 12, 31), date(2027, 1, 1), date(2027, 1, 2)} <= closed.closed_on, notes
        assert date(2026, 12, 18) not in closed.closed_on, notes


CLOSED_NOW = {"hi": ("क्या छह बजे खुला है?", ["अभी दुकान बंद है।", "आज अभी दुकान बंद है जी।"]), "te": ("ఆరు గంటలకు షాప్ తెరిచి ఉంటుందా?", ["ఇప్పుడు మూసి ఉంది అండీ.", "ఈ రోజు Friday, 18 December, షాప్ ఇప్పుడు మూసి ఉంది అండీ."]),
              "kn": ("ಆರು ಗಂಟೆಗೆ ಅಂಗಡಿ ತೆರೆದಿರುತ್ತಾ?", ["ಅಂಗಡಿ ಈಗ ಮುಚ್ಚಿದೆ.", "ನೋಡಿ ರೀ, ಇವತ್ತು ಶಾಪ್ ಈಗ ಮುಚ್ಚಿದೆ."]), "en": ("Are you open at six?", ["But the shop is closed right now.", "Today we are closed right now, but we are open today from 10:30 in the morning to 8:30 in the evening."])}


@pytest.mark.parametrize("path", PATHS)
@pytest.mark.parametrize("language", CLOSED_NOW)
def test_closed_right_now_goes_in_open_hours_and_stays_outside_them(at: Any, language: str, path: str) -> None:
    caller, replies = CLOSED_NOW[language]
    word = {"hi": "बंद है", "te": "మూసి", "kn": "ಮುಚ್ಚಿದೆ", "en": "closed right now"}[language]
    for reply in replies:
        for now in FRIDAY[1:]:
            at(now)
            for notes in (SHOP_NOTES, "Lunch break 1 to 2."):
                said = nfc(PATHS[path](caller, reply, language, notes))
                assert said and nfc(word) not in said, (now, notes, said)
        for now in (FRIDAY[0], NIGHT):
            at(now)
            assert nfc(word) in nfc(PATHS[path]("Hello", reply, language, SHOP_NOTES)), (now, reply)


# the present time: (words, right at 04:35, right at 16:35)
TIME_NOW = {
    "en": [("Right now it's about 4:46 in the afternoon and we're closed.", False, True), ("It's 4:35 in the morning now.", True, False), ("It's now 5:30 am.", False, False)],
    "te": [("ఇప్పుడు సాయంత్రం 4:30 అయింది.", False, True), ("ఇప్పుడు ఉదయం నాలుగు గంటల ముప్పై ఐదు నిమిషాలు అయింది.", True, False), ("ఇప్పుడు ఉదయం 4:30 అయింది.", True, False)],
    "hi": [("अभी शाम के साढ़े चार बजे हैं।", False, True), ("अभी सिर्फ़ चार बजकर पैंतीस मिनट हुए हैं।", True, True), ("अभी सुबह के चार बजकर पैंतीस मिनट हुए हैं।", True, False)],
    "kn": [("ಇವತ್ತು ಶುಕ್ರವಾರ ಸಂಜೆ ನಾಲ್ಕೂವರೆ ಗಂಟೆ ಆಗಿದೆ.", False, True), ("ಈಗ ಬೆಳಿಗ್ಗೆ ನಾಲ್ಕು ಗಂಟೆ ಮೂವತ್ತೈದು ನಿಮಿಷ ಆಗಿದೆ.", True, False)],
}
REST = {"en": "Would you like to visit the shop?", "te": "మీకు ఇంకేమైనా సహాయం కావాలా అండీ?", "hi": "आपको कौन सा रंग चाहिए?", "kn": "ಯಾವ ಬಣ್ಣ ಬೇಕು ರೀ?"}


@pytest.mark.parametrize("path", PATHS)
@pytest.mark.parametrize("language", TIME_NOW)
def test_a_wrong_present_time_goes_and_the_rest_stays(at: Any, language: str, path: str) -> None:
    for words, early, late in TIME_NOW[language]:
        for hour, right in ((4, early), (16, late)):
            at(datetime(2026, 12, 18, hour, 35, tzinfo=IST))
            said = nfc(PATHS[path]("Hello", f"{words} {REST[language]}", language, SHOP_NOTES))
            assert nfc(REST[language]) in said
            if right and "closed" not in words:
                assert nfc(words) in said, (hour, said)
            elif not right:
                assert said == nfc(REST[language]), (hour, said)
                assert PATHS[path](CLOSED_NOW[language][0], words, language, SHOP_NOTES).strip(), words   # never silence
    at(FRIDAY[0])
    for words in ("Your visit is noted for 6 pm.", "I have noted it now for 6 pm.", "We are closed now, we open at 10:30 in the morning."):
        assert PATHS[path]("Hello", words, "en", SHOP_NOTES) == words


NOT_AT = {"en": ("I want to come and see silk sarees, is the shop there?", "We are not open at seven in the evening.", "not open at"), "te": ("పట్టు చీరలు చూడటానికి వద్దాం అనుకుంటున్నాం, షాప్ ఉంటుందా?", "సాయంత్రం ఏడు గంటలకు షాప్ తెరిచి ఉండదు.", "ఉండదు"),
          "hi": ("सिल्क साड़ी देखने आना है, दुकान खुली मिलेगी?", "दुकान शाम सात बजे नहीं, बल्कि रात साढ़े आठ बजे तक खुली रहती है।", "सात बजे नहीं"), "kn": ("ರೇಷ್ಮೆ ಸೀರೆ ನೋಡೋಕೆ ಬರಬೇಕು ಅಂತ ಇದ್ದೀವಿ, ಅಂಗಡಿ ಇರುತ್ತಾ?", "ಸಂಜೆ ಏಳು ಗಂಟೆಗೆ ಅಂಗಡಿ ತೆರೆದಿರಲ್ಲ.", "ತೆರೆದಿರಲ್ಲ")}
STILL_OPEN = {"en": "The shop is still open.", "te": "మేము ఇంకా తెరిచే ఉన్నాం అండీ.", "hi": "हम अभी भी खुले हैं।", "kn": "ನಾವು ಇನ್ನೂ ಓಪನ್ ಇದ್ದೀವಿ ರೀ."}


@pytest.mark.parametrize("path", PATHS)
@pytest.mark.parametrize("language", NOT_AT)
def test_without_a_closing_the_saved_hours_win(at: Any, language: str, path: str) -> None:
    visit, no, gone = NOT_AT[language]
    for now in FRIDAY[:2]:
        at(now)
        said = nfc(PATHS[path](visit, no, language, SHOP_NOTES))
        assert said and nfc(gone) not in said, (now, said)
    for now, right in ((FRIDAY[0], False), (NIGHT, False), (FRIDAY[1], True)):
        at(now)
        said = nfc(PATHS[path]("Hello", STILL_OPEN[language], language, SHOP_NOTES))
        assert said and (nfc(STILL_OPEN[language]) in said) is right, (now, said)
    at(FRIDAY[1])
    for words in ("We are not open at six in the morning.", "We are not open at nine at night."):
        assert PATHS[path]("Hello", words, "en", SHOP_NOTES) == words


@pytest.mark.parametrize("path", PATHS)
@pytest.mark.parametrize("language", AT_SEVEN)
def test_a_lunch_break_is_a_break_at_its_own_hours_and_no_closing(at: Any, language: str, path: str) -> None:
    lunch = "Lunch break 1:30 pm to 2:30 pm."
    for now in (FRIDAY[1], FRIDAY[1].replace(hour=16)):
        at(now)
        caller, wrong = AT_SEVEN[language]
        for reply in [*wrong, *CLOSED_NOW[language][1]]:
            said = nfc(PATHS[path](caller, reply, language, lunch))
            assert said and not shut(said, language) and "closed right now" not in said, (now, reply, said)
    for now in (FRIDAY[1], FRIDAY[1].replace(hour=14)):
        at(now)
        assert PATHS[path]("Are you open at 2?", "We are closed for lunch from 1:30 to 2:30.", "en", lunch) == "We are closed for lunch from 1:30 to 2:30."


def test_a_sentence_is_never_cut_behind_half_a_verb(at: Any) -> None:
    at(FRIDAY[1])
    for reply in ("No, the shop will already be closed by six this evening.", "The shop is closed at seven this evening."):
        assert "sorry, let me say" not in call("I want to see silk sarees, is the shop there?", reply, "en", SHOP_NOTES)


def test_the_instructions_name_the_part_of_the_day() -> None:
    """Three wrong present times in gate C had one cause: "4:46" stood there without morning or afternoon."""
    hours = pack_of("").shop_hours
    for hour, minute, words in ((4, 46, "04:46 India time, early in the MORNING, not the afternoon or evening, and the business is CLOSED now (by the saved hours it opens today at 10:30)"), (11, 20, "11:20 India time, in the MORNING, and the business is OPEN."),
                                (16, 46, "16:46 India time, in the EVENING, and the business is OPEN."), (22, 49, "22:49 India time, at NIGHT, and the business is CLOSED now (today's hours are over)")):
        for language in AT_SEVEN:
            told = shop_hours.facts([{"kind": "hours", "text": "x"}], hours, language, datetime(2026, 12, 18, hour, minute, tzinfo=IST))
            assert words in told[-1]["text"] and told[-1]["kind"] == shop_hours.NOW
            assert not any("India time" in f["text"] for f in told[:-1])   # what comes before it can be cached
    sunday = shop_hours.facts([{"kind": "hours", "text": "x"}], hours, "en", datetime(2026, 12, 20, 11, 0, tzinfo=IST))
    assert "CLOSED (all day today)" in sunday[-1]["text"]
