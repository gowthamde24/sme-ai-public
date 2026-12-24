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
OTHER_DAYS = ["Closed on Diwali.", "Closed for Diwali 8 to 10 November.", "దీపావళికి సెలవు.", "పండగ రోజుల్లో షాప్ మూసి ఉంటుంది.", "त्योहार के दिन दुकान बंद रहती है।", "8 से 10 नवंबर तक दुकान बंद।", "ಹಬ್ಬದ ದಿನ ಅಂಗಡಿ ಬಂದ್.", "ನವೆಂಬರ್ 8 ರಿಂದ 10 ರವರೆಗೆ ರಜೆ."]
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
              "Closed till further notice."]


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
    assert PATHS[path]("Will you be open at 7 today?", "The shop is closed today.", "en", SHOP_NOTES).startswith("The shop is closed today")


@pytest.mark.parametrize("path", PATHS)
def test_a_bare_six_or_seven_gets_the_hours_without_yes_or_no(at: Any, path: str) -> None:
    for now in (FRIDAY[0], FRIDAY[1]):
        at(now)
        for caller, reply, language, no in (("ఆరు గంటలకు షాప్ తెరిచి ఉంటుందా?", "లేదండీ, ఆరు గంటలకు షాప్ తెరిచి ఉండదు.", "te", "లేద"), ("क्या दुकान सात बजे खुली रहती है?", "जी, दुकान सात बजे खुली नहीं रहती।", "hi", "नहीं"), ("Are you open at six?", "No, the shop is not open at six.", "en", "No")):
            said = nfc(PATHS[path](caller, reply, language, SHOP_NOTES))
            assert nfc(no) not in said and said.startswith(nfc({"te": "Monday", "hi": "सोमवार", "en": "We are open Monday"}[language])), said
