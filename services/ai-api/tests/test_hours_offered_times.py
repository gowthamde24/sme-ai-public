"""The model offers visit times and one of them is before the shop opens (gate D, 25 Dec 2026: "ten, or twelve?", open from 10:30). Only an offer that is read whole, right behind our own question which time they will come, is
changed; whatever cannot be read stays as the model said it. The te, hi and kn sentences are drafts for tests, not reviewed by a native speaker."""
# ruff: noqa: E501

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime
from typing import Any

import pytest

from app.conversation.chunker import ClauseBuffer
from app.telephony import hours_guard
from app.telephony.clock_words import nfc
from app.telephony.shop_hours import IST
from tests.test_hours_before_opening import PATHS, SHOP_NOTES, at, pack_of  # noqa: F401

FRIDAY = [datetime(2026, 12, 17, h, m, tzinfo=IST) for h, m in ((4, 35), (11, 0), (19, 0), (22, 49))]   # (a Thursday: tomorrow is an ordinary day)
OKAY = {"te": "సరే", "hi": "ठीक है", "kn": "ಸರಿ", "en": "Okay"}
HALF_PAST = {"te": "పదిన్నర", "hi": "साढ़े दस", "kn": "ಹತ್ತೂವರೆ", "en": "10:30"}
TEN = {"te": ("పదింటికి", "పది గంటలకా"), "hi": ("दस बजे",), "kn": ("ಹತ್ತು ಗಂಟೆಗೆ",), "en": (" ten",)}
OFFERS = [("te", "సరే అండి. రేపు ఏ సమయానికి వస్తారు? ఉదయం పదింటికి, పన్నెండు గంటలకా, లేక సాయంత్రం ఐదు గంటలకా?"), ("te", "రేపు ఎప్పుడు వస్తారు? ఉదయం పది గంటలకా, లేదా పన్నెండు గంటలకా?"),
          ("hi", "ठीक है जी। कल सुबह कौन सा time ठीक रहेगा, दस बजे, या बारह बजे? आपकी visit note कर लेते हैं।"), ("hi", "कल आप किस समय आएंगे? सुबह दस बजे, या शाम पाँच बजे?"),
          ("kn", "ಸರಿ ರೀ. ನಾಳೆ ಯಾವ ಸಮಯಕ್ಕೆ ಬರ್ತೀರಾ? ಬೆಳಿಗ್ಗೆ ಹತ್ತು ಗಂಟೆಗೆ, ಅಥವಾ ಹನ್ನೆರಡು ಗಂಟೆಗೆ?"), ("en", "Sure. What time will you come tomorrow? At ten in the morning, or at twelve?"), ("en", "When would you like to visit tomorrow? At twelve, or at ten in the morning?")]
STAY = [   # (language, the caller, the reply)
    ("te", "సరే", "రేపు ఏ సమయానికి వస్తారు? ఉదయం పదకొండు గంటలకా, లేక సాయంత్రం ఐదు గంటలకా?"), ("hi", "ठीक है", "कल आप किस समय आएंगे? सुबह ग्यारह बजे, या शाम पाँच बजे?"), ("kn", "ಸರಿ", "ನಾಳೆ ಯಾವ ಸಮಯಕ್ಕೆ ಬರ್ತೀರಾ? ಹನ್ನೊಂದು ಗಂಟೆಗೆ, ಅಥವಾ ಸಂಜೆ ಐದು ಗಂಟೆಗೆ?"),
    ("en", "Okay", "What time will you come tomorrow? At eleven in the morning, or at five in the evening?"),   # inside the hours
    ("en", "Okay", "What time will you come tomorrow? At ten thirty, or at twelve?"),
    ("te", "సరే", "డెలివరీ ఏ సమయానికి కావాలి? ఉదయం పదింటికి, లేక పన్నెండు గంటలకా?"), ("hi", "ठीक है", "डिलीवरी कौन सा time ठीक रहेगा? दस बजे, या बारह बजे?"),
    ("kn", "ಸರಿ", "ಡೆಲಿವರಿ ಯಾವ ಸಮಯಕ್ಕೆ ಬೇಕು? ಹತ್ತು ಗಂಟೆಗೆ, ಅಥವಾ ಹನ್ನೆರಡು ಗಂಟೆಗೆ?"), ("te", "సరే", "టైలర్ ఎప్పుడు వస్తారు? ఉదయం పదింటికి, లేక పన్నెండు గంటలకా?"),
    ("en", "Okay", "When will you come tomorrow? At ten the courier leaves, at twelve we eat."), ("en", "Okay", "When will you come tomorrow? Madam Lakshmi is here at ten in the morning."),   # not only times
    ("en", "Okay", "When will you come tomorrow? We have ten colours in the morning light."),
    ("en", "Is the tailor there tomorrow?", "What time suits you to come? At ten in the morning, or at twelve?"),
]


@pytest.fixture(name="clock")
def _clock(request: pytest.FixtureRequest) -> Any:
    return request.getfixturevalue("at")


def turns(callers: Sequence[str], reply: str, language: str, notes: str, now: datetime, *, whole: bool) -> str:
    """Several turns of one call: the guard itself, the reply in pieces or whole."""
    guard = hours_guard.Guard(pack_of(notes).shop_hours, lambda: now)
    for text in callers:
        guard.heard(text)
    if whole:
        return guard.check(reply, language)
    buffer = ClauseBuffer(hold=guard.holds)
    pieces = [p for i in range(0, len(reply), 3) for p in buffer.feed(reply[i:i + 3])]
    return " ".join(said for p in [*pieces, *buffer.flush()] if (said := guard.check(p, language)))


@pytest.mark.parametrize("path", PATHS)
@pytest.mark.parametrize(("language", "reply"), OFFERS)
def test_an_offer_before_the_opening_becomes_the_hours(clock: Any, language: str, reply: str, path: str) -> None:
    for now in FRIDAY:
        clock(now)
        for notes in ("", SHOP_NOTES):
            if path == "call" and "time ठीक" in reply:   # (in pieces the visit is not known yet: the next test has the turn before)
                continue
            said = nfc(PATHS[path](OKAY[language], reply, language, notes))
            assert nfc(HALF_PAST[language]) in said and not any(nfc(w) in said.replace(nfc(HALF_PAST[language]) + " बजे", "") for w in TEN[language]), said
            assert "?" in said or language == "hi", said   # our question stays


@pytest.mark.parametrize("whole", [True, False])
def test_the_visit_was_asked_a_turn_ago(whole: bool) -> None:
    reply = "ठीक है जी। कल सुबह कौन सा time ठीक रहेगा, दस बजे, या बारह बजे? Owner जी आपकी visit confirm कर देंगे।"
    for now in FRIDAY:
        said = turns(["क्या मैं कल सुबह दुकान आ सकती हूँ?", "ओके."], reply, "hi", SHOP_NOTES, now, whole=whole)
        assert "साढ़े दस" in said and " दस बजे, " not in said.replace("साढ़े दस", "") and said.endswith("कर देंगे।"), said
    reply = "कौन सा time ठीक रहेगा? सुबह दस बजे, या बारह बजे?"
    assert "साढ़े दस" in turns(["क्या मैं कल सुबह दुकान आ सकती हूँ?", "ओके."], reply, "hi", SHOP_NOTES, FRIDAY[1], whole=whole)
    for callers in (["ओके."], ["क्या मैं कल सुबह दुकान आ सकती हूँ?", "क्या आप डिलीवरी करते हैं?", "ओके."]):   # nobody spoke of a visit, or of something else since
        assert nfc(turns(callers, reply, "hi", SHOP_NOTES, FRIDAY[1], whole=whole)) == nfc(reply)


@pytest.mark.parametrize("path", PATHS)
def test_what_is_not_surely_a_wrong_offer_stays(clock: Any, path: str) -> None:
    for now in FRIDAY:
        clock(now)
        for language, caller, reply in STAY:
            assert nfc(PATHS[path](caller, reply, language, SHOP_NOTES)) == nfc(reply), (now, caller, reply)
        for notes in ("Open from 9 in the morning on festival days.", "On request we open at 10.", "Closed 24 to 27 December.", "Lunch break 1 to 2.", "Early visits by appointment from 9 am.", "On request we open earlier.", "You can visit before opening if you call first.",
                      "ముందుగా చెప్తే ఉదయం తొమ్మిదింటికి కూడా తెరుస్తాం.", "अपॉइंटमेंट से सुबह नौ बजे भी आ सकते हैं।", "त्योहार में जल्दी खोलते हैं।", "ಮೊದಲೇ ಹೇಳಿದರೆ ಬೆಳಿಗ್ಗೆ ಒಂಬತ್ತು ಗಂಟೆಗೆ ತೆರೆಯುತ್ತೇವೆ."):   # the notes speak of other hours
            language, reply = OFFERS[0]
            assert nfc(PATHS[path](OKAY[language], reply, language, notes)) == nfc(reply), notes


THEIR_VISIT = [   # the question asks the caller to come, whatever for
    ("en", "What time will you come to pick up the blouse? At nine at night?"), ("en", "What time will you come to collect the parcel? At nine at night?"), ("en", "What time will you come for the blouse stitching? At nine in the evening, or at five?"),
    ("en", "When will you come for the delivery? At nine at night, or at ten?"), ("en", "When can you visit the tailor? At nine at night?"),
    ("te", "బ్లౌజ్ కోసం ఎప్పుడు వస్తారు? ఉదయం పదింటికి, లేక పన్నెండు గంటలకా?"), ("hi", "ब्लाउज के लिए आप कब आएंगे? सुबह दस बजे, या बारह बजे?"), ("kn", "ಬ್ಲೌಸ್ ತಗೊಳ್ಳೋಕೆ ಯಾವಾಗ ಬರ್ತೀರಾ? ಬೆಳಿಗ್ಗೆ ಹತ್ತು ಗಂಟೆಗೆ, ಅಥವಾ ಹನ್ನೆರಡು ಗಂಟೆಗೆ?"),
]
VISIT = {"te": "రేపు షాప్‌కి రావచ్చా?", "hi": "क्या मैं कल दुकान आ सकती हूँ?", "kn": "ನಾಳೆ ಅಂಗಡಿಗೆ ಬರಬಹುದಾ?", "en": "Can I come tomorrow?"}


@pytest.mark.parametrize("whole", [True, False])
@pytest.mark.parametrize(("language", "reply"), THEIR_VISIT)
def test_their_own_visit_for_a_blouse_or_a_parcel(language: str, reply: str, whole: bool) -> None:
    for callers in ([VISIT[language]], [VISIT[language], OKAY[language]]):
        said = nfc(turns(callers, reply, language, SHOP_NOTES, FRIDAY[1], whole=whole))
        assert nfc(HALF_PAST[language]) in said and "nine" not in said, said


@pytest.mark.parametrize("whole", [True, False])
@pytest.mark.parametrize(("language", "reply"), [
    ("te", "చీర ఎప్పుడు కావాలి? ఉదయం తొమ్మిదింటికి, లేక పదింటికి?"), ("hi", "साड़ी कब चाहिए? सुबह नौ बजे, या दस बजे?"), ("kn", "ಸೀರೆ ಯಾವಾಗ ಬೇಕು? ಬೆಳಿಗ್ಗೆ ಒಂಬತ್ತು ಗಂಟೆಗೆ, ಅಥವಾ ಹತ್ತು ಗಂಟೆಗೆ?"),
    ("te", "ఎప్పుడు ఫ్రీగా ఉంటారు? ఉదయం తొమ్మిదింటికి, లేక పదింటికి?"), ("hi", "कब फ्री रहेंगे? सुबह नौ बजे, या दस बजे?"), ("kn", "ಯಾವಾಗ ಫ್ರೀ ಇರ್ತೀರಾ? ಬೆಳಿಗ್ಗೆ ಒಂಬತ್ತು ಗಂಟೆಗೆ, ಅಥವಾ ಹತ್ತು ಗಂಟೆಗೆ?"),
])
def test_when_do_you_need_it_and_when_are_you_free_are_no_visit(language: str, reply: str, whole: bool) -> None:
    assert nfc(turns([VISIT[language], OKAY[language]], reply, language, SHOP_NOTES, FRIDAY[1], whole=whole)) == nfc(reply)
