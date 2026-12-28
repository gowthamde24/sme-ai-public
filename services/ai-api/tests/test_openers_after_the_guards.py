"""The opener filter comes after every other check of the voice, and those judge what the model wrote; and a visit on a closed day is never passed over in silence (the review of 26 Dec 2026)."""

# ruff: noqa: E501
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

import pytest

from app.conversation.chunker import ClauseBuffer
from app.telephony import hours_guard, openers
from tests.test_price_when_asked import call

DAY = {"open": "10:00", "close": "20:00"}
RAW: dict[str, Any] = {"hours": {"weekly": {d: DAY for d in ("mon", "tue", "wed", "thu", "fri", "sat")}}, "notes": "", "faqs": [{"q": "Parking?", "a": "Yes, free parking."}], "prices": []}
BEFORE = {"te": ("నాకు saree కావాలి", "సరేనండీ, చెప్పండి."), "en": ("i need a saree", "Yes, tell me."), "hi": ("मुझे साड़ी चाहिए", "ठीक है जी, बताइए।"), "kn": ("ನನಗೆ ಸೀರೆ ಬೇಕು", "ಸರಿ ರೀ, ಹೇಳಿ.")}
CLOSED = {"te": "సెలవు", "en": "closed on Sunday", "hi": "बंद", "kn": "ರಜೆ"}


_IST = timezone(timedelta(hours=5, minutes=30))


def _at(moment: datetime) -> type[datetime]:
    class Fixed(datetime):
        @classmethod
        def now(cls, tz: Any = None) -> datetime:  # type: ignore[override]
            return moment.astimezone(tz) if tz is not None else moment.replace(tzinfo=None)
    return Fixed


@pytest.fixture(autouse=True)
def _a_wednesday_morning(monkeypatch: pytest.MonkeyPatch) -> None:
    """The guards read the real clock: pinned to a Wednesday 11:00 in India, so "I will come on Monday" is not met with "we are closed now" after the shop's closing time."""
    monkeypatch.setattr(hours_guard, "datetime", _at(datetime(2026, 12, 30, 11, 0, tzinfo=_IST)))


def spoken(language: str, *turns: tuple[str, str], raw: dict[str, Any] = RAW) -> str:
    """What is heard as the answer to the last turn, the reply arriving letter by letter."""
    _, voice, heard = call(language, None, raw=raw, business="Test Shop")
    at = 0
    for caller, text in turns:
        at = len(heard.said)
        voice.note_caller(caller)
        buf = ClauseBuffer(hold=voice.holds_piece)
        for piece in [p for ch in text for p in buf.feed(ch)] + buf.flush():
            voice.stream(piece, language)
    return " ".join(heard.said[at:])


COMES = [
    ("te", "ఆదివారం వస్తాను", ["అవునండీ, మీ పేరు చెప్పండి.", "సరేనండీ, మీ పేరు చెప్పండి.", "సరేనండీ, రండి.", "సరేనండీ, note చేసుకున్నాను.", "మీ పేరు చెప్పండి.", "ఏ time కి వస్తారు?"]),
    ("en", "i will come on sunday", ["Yes, may I have your name?", "Okay, may I have your name?", "Okay, noted.", "Yes, tell me your name.", "May I have your name?", "Noted, what time?", "That is nice. What time on Sunday?"]),
    ("en", "sunday i can come", ["Yes, tell me your name.", "Tell me your name."]),
    ("hi", "मैं संडे को आऊंगा", ["जी हाँ, आपका नाम बताइए।", "ठीक है जी, आपका नाम बताइए।", "जी हाँ, आ सकते हैं।", "जी हाँ, आपका नाम?", "आपका नाम बताइए।"]),
    ("hi", "मैं रविवार को आऊंगी", ["हाँ जी, आपका नाम?", "आपका नाम?"]),
    ("kn", "ನಾನು ಭಾನುವಾರ ಬರ್ತೀನಿ", ["ಹೌದು ರೀ, ನಿಮ್ಮ ಹೆಸರು ಹೇಳಿ.", "ಸರಿ ರೀ, ನಿಮ್ಮ ಹೆಸರು ಹೇಳಿ.", "ನಿಮ್ಮ ಹೆಸರು ಹೇಳಿ."]),
]


@pytest.mark.parametrize(("language", "caller", "text"), [(lang, c, r) for lang, c, rs in COMES for r in rs])
def test_who_wants_to_come_on_a_closed_day_hears_that_it_is_closed(language: str, caller: str, text: str) -> None:
    for turns in (((caller, text),), (BEFORE[language], (caller, text))):
        said = spoken(language, *turns)
        assert said.count(CLOSED[language]) == 1, said


@pytest.mark.parametrize(("language", "caller", "text"), [
    ("en", "i will come at nine at night", "Yes, we are open."), ("en", "i will come at nine at night", "Yes, open."), ("en", "i will come at nine at night", "Yes, tell me your name."), ("en", "i will come at nine at night", "Tell me your name."),
    ("te", "రాత్రి తొమ్మిదికి వస్తాను", "అవునండీ, ఓపెన్ ఉంది."), ("te", "రాత్రి తొమ్మిదికి వస్తాను", "అవునండీ, మీ పేరు చెప్పండి."), ("te", "రాత్రి తొమ్మిదికి వస్తాను", "మీ పేరు చెప్పండి."),
    ("hi", "रात नौ बजे आऊंगा", "जी हाँ, खुला है।"), ("hi", "रात नौ बजे आऊंगा", "जी हाँ, आ सकते हैं।"), ("hi", "रात नौ बजे आऊंगा", "जी हाँ, आपका नाम?"), ("hi", "रात नौ बजे आऊंगा", "आपका नाम?"),
])
def test_who_wants_to_come_after_hours_hears_the_hours(language: str, caller: str, text: str) -> None:
    hours = {"en": "8 in the evening", "te": "ఎనిమిది గంటల వరకు", "hi": "आठ बजे तक"}[language]
    for turns in (((caller, text),), (BEFORE[language], (caller, text))):
        assert spoken(language, *turns).count(hours) == 1


@pytest.mark.parametrize(("language", "caller", "text"), [
    ("en", "I will come on Sunday", "We are closed on Sunday. Shall we say Monday?"), ("en", "I will come on Sunday", "Sorry, Sunday is a holiday, what time on Monday?"), ("en", "I will come on Sunday", "Would Monday at eleven suit you?"),
    ("en", "I will come on Monday", "May I have your name?"), ("en", "I can't come on Sunday", "May I have your name?"), ("en", "Not Sunday, I will come on Monday", "May I have your name?"), ("en", "My mother is coming to my house on Sunday", "What is she looking for?"),
    ("en", "I came on Sunday", "What did you buy?"), ("en", "Will my parcel come on Sunday?", "May I have your name?"), ("en", "The function is on Sunday", "May I have your name?"), ("en", "Can you come to my house on Sunday?", "May I have your name?"),
    ("en", "I am coming from Hyderabad by train on Sunday", "May I have your name?"), ("en", "I will come on Sunday", "I will ask the owner and tell you."), ("en", "Call me on Sunday", "May I have your number?"),
    ("en", "I will come to your shop on Monday or Tuesday", "May I have your name?"), ("en", "I will be back home on Sunday", "May I have your name?"), ("en", "I need it by Sunday", "May I have your name?"),
    ("te", "ఆదివారం వస్తాను", "Monday రాగలరా?"), ("te", "సోమవారం వస్తాను", "మీ పేరు చెప్పండి."), ("te", "ఆదివారం పెళ్ళి ఉంది", "మీ పేరు చెప్పండి."), ("te", "ఆదివారం రాలేను", "మీ పేరు చెప్పండి."), ("te", "ఆదివారం మా ఇంటికి వస్తారా", "మీ పేరు చెప్పండి."),
    ("te", "ఆదివారం ఊరికి వస్తాను", "మీ పేరు చెప్పండి."), ("te", "ఆదివారం కాదు సోమవారం వస్తాను", "మీ పేరు చెప్పండి."),
    ("hi", "मैं सोमवार को आऊंगा", "आपका नाम बताइए।"), ("hi", "रविवार को शादी है", "आपका नाम बताइए।"), ("hi", "मैं रविवार को नहीं आऊंगा", "आपका नाम बताइए।"), ("hi", "मैं रविवार को घर आऊंगा", "आपका नाम बताइए।"),
    ("en", "I will come after Sunday", "May I have your name?"), ("en", "I will come before Sunday", "What time will you come?"), ("en", "any day but Sunday I will come", "May I have your name?"), ("en", "I bought it Sunday, I will come and return it", "May I have your name?"),
    ("en", "my brother will come on Sunday", "May I have your name?"), ("en", "I will come to Dharmavaram on Sunday", "May I have your name?"), ("en", "I will come on Sunday", "What are you looking for?"),
    ("te", "ఆదివారం లోపు వస్తాను", "మీ పేరు చెప్పండి."), ("te", "ఆదివారం తర్వాత వస్తాను", "మీ పేరు చెప్పండి."), ("hi", "रविवार के बाद आऊंगा", "आपका नाम बताइए।"), ("kn", "ಭಾನುವಾರದ ನಂತರ ಬರ್ತೀನಿ", "ನಿಮ್ಮ ಹೆಸರು ಹೇಳಿ."),
    ("kn", "ಸೋಮವಾರ ಬರ್ತೀನಿ", "ನಿಮ್ಮ ಹೆಸರು ಹೇಳಿ."), ("kn", "ಭಾನುವಾರ ಮದುವೆ ಇದೆ", "ನಿಮ್ಮ ಹೆಸರು ಹೇಳಿ."), ("kn", "ಭಾನುವಾರ ಬರಲ್ಲ", "ನಿಮ್ಮ ಹೆಸರು ಹೇಳಿ."),
])
def test_no_false_alarm_about_a_closed_day(language: str, caller: str, text: str) -> None:
    assert spoken(language, (caller, text)) == text


def test_the_notes_of_the_owner_still_come_first() -> None:
    raw = {**RAW, "notes": "This Sunday we are open for the festival sale."}
    assert spoken("en", ("I will come on Sunday", "May I have your name?"), raw=raw) == "May I have your name?"


@pytest.mark.parametrize("language", ["en", "te", "hi", "kn"])
def test_every_answer_is_the_one_without_the_filter_but_for_its_opener(language: str, monkeypatch: pytest.MonkeyPatch) -> None:
    """The other checks (hours, prices, promises, photos, stock) say the same with the filter and without it."""
    callers = {
        "en": ["sunday open", "i will come on sunday", "shop open sunday", "is sunday ok", "can i come at 9 at night", "sunday", "how much is the red saree", "send me photos", "is it in stock", "so you will call me"],
        "te": ["ఆదివారం షాప్ ఓపెన్", "ఆదివారం వస్తాను", "ఆదివారం రావచ్చా", "ఆదివారం", "ఎర్ర చీర ఎంత", "ఫోటోలు పంపండి", "స్టాక్ ఉందా", "నాకు call చేయండి"],
        "hi": ["संडे को खुला है", "मैं संडे को आऊंगा", "रविवार को दुकान खुली", "रात नौ बजे आऊंगा", "संडे", "साड़ी कितने की है", "फोटो भेजो", "मुझे call करना"],
        "kn": ["ಭಾನುವಾರ ಅಂಗಡಿ ಓಪನ್", "ಭಾನುವಾರ ಬರ್ತೀನಿ", "ಭಾನುವಾರ", "ಸೀರೆ ಎಷ್ಟು", "ಫೋಟೋ ಕಳಿಸಿ"],
    }[language]
    replies = {
        "en": ["Yes, please come.", "Yes, you can come.", "Yes, we are open.", "Yes.", "Yes, tell me your name.", "Yes, it is 900 rupees.", "Yes, I have sent the photos.", "Yes, the team will send you the photos.", "Yes, it is in stock.", "Yes, the owner will call you back.", "Okay, I will call you."],
        "te": ["అవునండీ, రండి.", "అవునండీ, ఓపెన్ ఉంది.", "అవునండీ.", "అవునండీ, మీ పేరు చెప్పండి.", "అవునండీ, తొమ్మిది వందలు.", "అవునండీ, ఫోటోలు పంపాను.", "అవునండీ, స్టాక్ ఉంది.", "సరేనండీ, owner మీకు call చేస్తారు."],
        "hi": ["जी हाँ, आइए।", "जी हाँ, खुला है।", "जी हाँ, आ सकते हैं।", "जी हाँ, आपका नाम?", "जी हाँ, नौ सौ रुपये।", "जी हाँ, फोटो भेज दिए।", "ठीक है जी, owner आपको call करेंगे।"],
        "kn": ["ಹೌದು ರೀ, ಬನ್ನಿ.", "ಹೌದು ರೀ, ಓಪನ್ ಇದೆ.", "ಹೌದು ರೀ, ಒಂಬೈನೂರು ರೂಪಾಯಿ.", "ಹೌದು ರೀ, ಫೋಟೋ ಕಳಿಸಿದ್ದೀನಿ."],
    }[language]
    real = openers.Openers.checked
    for caller in callers:
        for text in replies:
            for turns in (((caller, text),), (BEFORE[language], (caller, text))):
                now = spoken(language, *turns)
                with monkeypatch.context() as m:
                    m.setattr(openers.Openers, "checked", lambda self, said, **_: said)
                    plain = spoken(language, *turns)
                filt = openers.Openers()
                filt.heard("")
                filt.said(turns[0][1] if len(turns) == 2 else "x")
                filt.heard(caller)
                assert now in (plain, real(filt, plain), real(filt, plain.split(". ")[0] + ".") + plain[len(plain.split(". ")[0]) + 1:]), (caller, text, now, plain)


def test_a_yes_that_the_code_put_there_stays() -> None:
    said = spoken("en", BEFORE["en"], ("so you are open on Monday", "Yes, we are open from 6 in the morning."))
    assert "6" not in said and "10" in said


def test_told_once_that_it_is_closed_the_talk_goes_on() -> None:
    turns = (("I will come on Sunday", "We are closed on Sunday. Shall we say Monday?"), ("okay I will come at 11", "May I have your name?"))
    assert spoken("en", *turns) == "May I have your name?"


def test_monday_evening_after_closing_says_it_is_closed_now_first(monkeypatch: pytest.MonkeyPatch) -> None:
    """The same words on a Monday at 20:30 in India, after closing: as the assistant does today, the answer first says the shop is closed now."""
    monkeypatch.setattr(hours_guard, "datetime", _at(datetime(2026, 12, 28, 20, 30, tzinfo=_IST)))
    said = spoken("en", ("I will come on Monday", "May I have your name?"))
    assert said.startswith("We are closed now"), said
