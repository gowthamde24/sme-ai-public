"""No call promises stock (gate C, 24 Dec 2026: "... for weddings, and it is in stock." twice of four): only that clause is cut, in four languages."""

# ruff: noqa: E501
from __future__ import annotations

from typing import Any

import pytest

from app.talk_training.guard import GuardedTts
from app.telephony.clock_words import nfc
from app.telephony.stock_words import cut_inside, without_stock

CUT = [
    ("en", "Rs. 1,500 one is in stock.", "We have Rs. 1,500 one."), ("en", "No. 5 is in stock.", "We have No. 5."), ("en", "That saree is in stock.", "We have that saree."), ("en", "Dr. Rao's cream is in stock.", "We have Dr. Rao's cream."),
    ("te", "ఈరోజు స్టాక్‌లో ఉంది అండీ, గద్వాల్ చీర.", "ఉంది అండీ, గద్వాల్ చీర."),
    ("en", "Yes, we have the Temple border Gadwal in green, for weddings, and it is in stock.", "Yes, we have the Temple border Gadwal in green, for weddings."),
    ("en", "Yes, we have the Temple border Gadwal in green, for weddings, and it's in stock. Is that the colour you want?", "Yes, we have the Temple border Gadwal in green, for weddings. Is that the colour you want?"),
    ("en", "Yes, we have it in green and it is currently in stock.", "Yes, we have it in green."),
    ("en", "Yes, we have it in stock.", "Yes, we have it."),
    ("en", "Yes, it's in stock.", "Yes, we have it."),
    ("en", "It is in stock.", "We have it."),
    ("en", "The Temple border Gadwal is in stock, in green.", "We have the Temple border Gadwal, in green."),
    ("en", "We have ready stock of Gadwal sarees.", "We have Gadwal sarees."),
    ("en", "Yes, we have ready stock.", "Yes, we have it."),
    ("en", "We have the green one, it's in stock, and the owner will call you with the price.", "We have the green one, and the owner will call you with the price."),
    ("en", "We have silk sarees in stock, from Rs 1,500.", "We have silk sarees, from Rs 1,500."),
    ("en", "Yes, we have it, which is in stock right now.", "Yes, we have it."),
    ("en", "Yes it is in stock.", "Yes, we have it."), ("en", "It should be in stock.", "We have it."), ("en", "Yes, both colours are in stock.", "Yes, we have both colours."), ("en", "In stock we have red and green.", "We have red and green."),
    ("en", "We have it in stock and the price is Rs 15,000.", "We have it and the price is Rs 15,000."), ("en", "We do have it in stock, in green and red.", "We have it, in green and red."), ("en", "There are three in stock.", "There are three."),
    ("te", "Temple border Gadwal ఉంది అండీ, green రంగులో, స్టాక్‌లో ఉంది.", "Temple border Gadwal ఉంది అండీ, green రంగులో."),
    ("te", "Temple border Gadwal స్టాక్ ఉంది అండీ, green రంగులో.", "Temple border Gadwal ఉంది అండీ, green రంగులో."),
    ("te", "అవునండీ, గద్వాల్ చీర ఇప్పుడు stock లో ఉందండీ.", "అవునండీ, గద్వాల్ చీర ఉందండీ."),
    ("te", "అవునండీ, స్టాక్ ఉంది.", "అవునండీ, ఉంది అండీ."),
    ("te", "గద్వాల్ చీరలు రెడీ స్టాక్ ఉన్నాయండీ.", "గద్వాల్ చీరలు ఉన్నాయండీ."),
    ("te", "ఆ చీర in stock ఉంది అండీ.", "ఆ చీర ఉంది అండీ."),
    ("hi", "जी हाँ, टेम्पल बॉर्डर गढ़वाल है, हरे रंग में, शादी के लिए, और अभी stock में है जी। Price के लिए owner जी आपको call करेंगे।", "जी हाँ, टेम्पल बॉर्डर गढ़वाल है, हरे रंग में, शादी के लिए। Price के लिए owner जी आपको call करेंगे।"),
    ("hi", "जी हाँ, वह साड़ी स्टॉक में है।", "जी हाँ, वह साड़ी है।"),
    ("hi", "जी हाँ, स्टॉक में है।", "जी हाँ, हमारे पास है।"),
    ("hi", "गढ़वाल साड़ियाँ रेडी स्टॉक में हैं जी।", "गढ़वाल साड़ियाँ हैं जी।"),
    ("kn", "ಹೌದು ರೀ, ಗದ್ವಾಲ್ ಸೀರೆ ಇದೆ, ಹಸಿರು ಬಣ್ಣದಲ್ಲಿ, ಸ್ಟಾಕ್ ಇದೆ ರೀ.", "ಹೌದು ರೀ, ಗದ್ವಾಲ್ ಸೀರೆ ಇದೆ, ಹಸಿರು ಬಣ್ಣದಲ್ಲಿ."),
    ("kn", "ಗದ್ವಾಲ್ ಸೀರೆ ಸ್ಟಾಕ್‌ನಲ್ಲಿ ಇದೆ ರೀ.", "ಗದ್ವಾಲ್ ಸೀರೆ ಇದೆ ರೀ."),
    ("kn", "ಆ ಸೀರೆ ಈಗ stock ಅಲ್ಲಿ ಇದೆ.", "ಆ ಸೀರೆ ಇದೆ."),
    ("te", "అవునండీ, అది stock లో ఉంది, green రంగులో.", "అవునండీ, ఉంది అండీ, green రంగులో."), ("hi", "हाँ जी, स्टॉक उपलब्ध है।", "हाँ जी, हमारे पास है।"), ("kn", "ಸ್ಟಾಕಲ್ಲಿ ಇದೆ ರೀ, ಬನ್ನಿ.", "ಇದೆ ರೀ, ಬನ್ನಿ."),
    ("kn", "ಹೌದು, ಸ್ಟಾಕ್ ಇದೆ.", "ಹೌದು, ಇದೆ ರೀ."),
    ("kn", "ಸೀರೆಗಳು ರೆಡಿ ಸ್ಟಾಕ್ ಇವೆ.", "ಸೀರೆಗಳು ಇವೆ."),
]
STAYS = [   # (first: "available now" without the word stock is about people, days and times as well: never touched; review, 24 Dec 2026)
    ("en", "Yes, it is available now."), ("en", "Yes, Dr. Rao is available today."), ("en", "He is available today till six."), ("en", "She is available now, please hold."), ("en", "Priya is available today."),
    ("en", "We have stock for weddings."), ("en", "There is plenty of stock for weddings."),
    ("en", "That time is available today at five."), ("en", "Yes, the Temple border Gadwal is available right now in green."), ("te", "ఆ చీర ఇప్పుడు అందుబాటులో ఉంది అండీ."), ("te", "క్లాస్ ఈరోజు ఉంది అండీ."), ("te", "ఈరోజు ఉంది అండీ, రేపు లేదు."),
    ("hi", "आज है जी।"), ("hi", "हरी साड़ी अभी उपलब्ध है।"), ("kn", "ಆ ಸೀರೆ ಈಗ ಲಭ್ಯವಿದೆ."), ("kn", "ಇವತ್ತು ಇದೆ ರೀ."),
    ("en", "Yes, we have it."), ("en", "Sorry, that one is out of stock."), ("en", "It is not in stock."), ("en", "The owner will check if it is in stock."), ("en", "I can't say whether it is in stock."),
    ("en", "Shall I ask if it is in stock?"), ("en", "The owner will tell you what is in stock."), ("en", "The owner is available now."), ("en", "We are available now, please come."), ("en", "The saree is available in green."),
    ("en", "We take stock every month."), ("en", "It has rich zari and stocks well."), ("en", "Stack19 is an app for shops."), ("en", "Yes, the price is Rs 1,500, right?"),
    ("te", "ఆ చీర స్టాక్ లేదండీ."), ("te", "స్టాక్ ఉందో లేదో owner గారిని అడిగి చెప్తాం అండీ."), ("te", "స్టాక్ ఉందా అని కనుక్కుంటాను."), ("te", "కొత్త స్టాక్ వచ్చింది అండీ."), ("te", "షాప్ ఇప్పుడు ఉంది అండీ."), ("te", "Temple border Gadwal ఉంది అండీ, green రంగులో."), ("te", "స్టాక్19 ఒక app అండీ."),
    ("hi", "वह साड़ी स्टॉक में नहीं है।"), ("hi", "स्टॉक में है या नहीं, मालिक जी बताएँगे।"), ("hi", "अभी दुकान खुली है।"), ("hi", "हमारे पास हरी साड़ी है जी।"), ("hi", "नया स्टॉक आया है।"),
    ("kn", "ಆ ಸೀರೆ ಸ್ಟಾಕ್ ಇಲ್ಲ ರೀ."), ("kn", "ಸ್ಟಾಕ್ ಇದೆಯಾ ಅಂತ ಕೇಳಿ ಹೇಳ್ತೀವಿ."), ("kn", "ಅಂಗಡಿ ಈಗ ತೆರೆದಿದೆ."), ("kn", "ಗದ್ವಾಲ್ ಸೀರೆ ಇದೆ ರೀ."),
]


@pytest.mark.parametrize(("language", "said", "right"), CUT)
def test_only_the_stock_clause_goes(language: str, said: str, right: str) -> None:
    out = nfc(without_stock(said, language))
    assert out == nfc(right)
    assert without_stock(out, language) == out


@pytest.mark.parametrize(("language", "said"), STAYS)
def test_what_is_no_promise_stays_as_it_is(language: str, said: str) -> None:
    assert without_stock(said, language) == said


class _Voice:
    def __init__(self) -> None:
        self.said: list[str] = []

    def stream(self, text: str, *_: Any, **__: Any) -> Any:
        self.said.append(text)
        return iter(())


def _call(**more: Any) -> tuple[GuardedTts, _Voice]:
    voice = _Voice()
    return GuardedTts(voice, [], **more), voice


def test_on_a_call_in_the_pieces_the_voice_gets() -> None:
    tts, voice = _call()
    tts.note_caller("Do you have the Temple border Gadwal?")
    for piece in ("Yes, we have the Temple border Gadwal in green,", "for weddings, and it is in stock.", "It's in stock.", "Is that the colour you want?"):
        tts.stream(piece, "en")
    assert voice.said == ["Yes, we have the Temple border Gadwal in green,", "for weddings.", "Is that the colour you want?"]
    tts.note_caller("Is it in stock?")
    tts.stream("It's in stock.", "en")
    assert voice.said[-1] == tts.last_said == "We have it."


def test_the_opening_line_and_a_goal_call_are_not_touched() -> None:
    tts, voice = _call()
    tts.stream("Welcome, all our sarees are in stock.", "en")
    assert voice.said == ["Welcome, all our sarees are in stock."]
    goal, voice = _call(goal_tone="friendly")
    goal.note_caller("Yes?")
    goal.stream("We have silk sarees in stock.", "en")
    assert voice.said == ["We have silk sarees in stock."]


def test_first_words_that_stop_inside_the_claim_wait() -> None:
    for piece in ("Yes, the Temple border Gadwal is in", "Yes, the green one is", "అవునండీ, గద్వాల్ చీర స్టాక్‌లో", "जी हाँ, वह साड़ी स्टॉक में"):
        assert cut_inside(piece)
        assert _call()[0].holds_piece(piece)
    assert not cut_inside("Yes, we have the green one,")
