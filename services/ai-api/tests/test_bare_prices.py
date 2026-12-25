"""A bare number said as a price: "The saree is 14,000" (24 Dec 2026). It is checked like "Rs 14,000" when a price was asked or an item or a price word is in the sentence; every other number of a call stays what it is."""

# ruff: noqa: E501
from __future__ import annotations

import time
from typing import Any

import pytest

from app.talk_training.guard import PRICE_SAFE, GuardedTts
from app.telephony import fact_pack as fp
from app.telephony import spoken_amounts as sa
from tests.test_thousand_amounts import ORDINARY, Voice

RAW: dict[str, Any] = {
    "notes": "Free delivery above 2500. Our shop number is 4321.", "address": {"text": "Door 1204, Main Road, 515671"},
    "faqs": [{"q": "How many sarees do you have?", "a": "About 12,000 in the store."}],
    "catalogue": [{"name": "Green Kanchi pattu saree", "stock": "in_stock"}, {"name": "Design 1450 saree", "stock": "in_stock"}],
    "prices": [{"name": "Green Kanchi pattu saree", "unit": "piece", "paise": 1500000, "moq": 1}]}
PACK = fp.build(RAW)


def said(text: str, language: str = "en", *, asked: str = "") -> str:
    voice = Voice()
    guard = GuardedTts(voice, [], allowed_paise=PACK.allowed_paise)
    guard.knows(PACK)
    guard.note_caller(asked)
    guard.stream(text, language)
    return voice.said[0]


ASK = {"en": "How much is it?", "te": "ధర ఎంత?", "hi": "कीमत क्या है?", "kn": "ಬೆಲೆ ಎಷ್ಟು?"}
AFTER_A_QUESTION = [("en", "The saree is {}."), ("en", "It's {}."), ("en", "{} only, sir."), ("en", "That one comes to {} for you."), ("en", "No, it is {}."), ("te", "{} అండి."), ("te", "ఆ చీర {} పడుతుంది."), ("te", "{}కి వస్తుంది."), ("hi", "यह साड़ी {} की है।"), ("hi", "{} है जी।"), ("kn", "ಈ ಸೀರೆ {} ಆಗುತ್ತದೆ."), ("kn", "{} ಮಾತ್ರ.")]
NO_QUESTION = [("en", "The Green Kanchi pattu saree is {}."), ("en", "The price is {}."), ("te", "Green Kanchi pattu saree {} అండి."), ("te", "ధర {} అండి."), ("hi", "इसकी कीमत {} है।"), ("kn", "ಇದರ ಬೆಲೆ {} ಇದೆ.")]


@pytest.mark.parametrize(("language", "line"), AFTER_A_QUESTION)
def test_after_a_price_question_a_bare_number_must_be_a_listed_price(language: str, line: str) -> None:
    for wrong, right in (("14,000", "15,000"), ("14000", "15000")):
        assert said(line.format(wrong), language, asked=ASK[language]) == PRICE_SAFE[language], (line, wrong)
        assert said(line.format(right), language, asked=ASK[language]) == line.format(right), (line, right)


@pytest.mark.parametrize(("language", "line"), NO_QUESTION)
def test_beside_an_item_or_a_price_word_too_without_a_question(language: str, line: str) -> None:
    for wrong, right in (("14,000", "15,000"), ("14000", "15000")):
        assert said(line.format(wrong), language) == PRICE_SAFE[language], (line, wrong)
        assert said(line.format(right), language) == line.format(right), (line, right)


def test_a_number_with_a_comma_where_a_price_stands_needs_no_cue() -> None:
    assert said("It is 14,000.") == PRICE_SAFE["en"] and said("14,000 అండి.", "te") == PRICE_SAFE["te"] and said("It is 15,000.") == "It is 15,000."


MORE = [
    "We have 12,000 sarees in the store.", "We opened in 1998 and moved in 2015.", "Our pin code is 515671.", "Dharmavaram 515671.", "Call 98480 00000 or 98480-00000.", "Call us on 9848000000.", "Design 1450 saree is in stock.", "Design number 1204 is in blue.", "It weighs 650 grams.", "It weighs 650 gm.",
    "We are open 10:30 to 20:30.", "It is a 120 count thread.", "Free delivery above 2500.", "Our door number is 1204.", "Size 200 by 120 cm.", "The plot is 2,400 sq ft.", "The flat is 1,250 sqft.", "It has 1,200 threads.", "We have 1,500 designs.", "The bus stand is 500 metres away.",
    "We have sarees under 10,000.", "Your order number is 10452.", "The hall has 300 seats.", "We shipped it on 24/12/2026.", "The date is 2026-12-24.", "Room 204 is on the second floor.", "Since 1998 we weave here.", "We have 25,000 happy customers.", "The phone has 5000 mAh.", "Model KS1204 is new.", "It is 100% silk.",
    "మా దగ్గర 12,000 చీరలు ఉన్నాయి.", "1998లో మొదలుపెట్టాము.", "పిన్ కోడ్ 515671.", "బరువు 650 గ్రాములు.", "బస్టాండ్ నుంచి 500 మీటర్లు.", "డిజైన్ 1450 ఉంది.", "10,000 లోపు చీరలు ఉన్నాయి.", "ఫోన్ నంబర్ 9848000000.", "ఆర్డర్ నంబర్ 10452.", "1,500 డిజైన్లు ఉన్నాయి.", "2015 నుంచి ఇక్కడే ఉన్నాము.",
    "हमारे पास 12,000 साड़ियाँ हैं।", "1998 में शुरू हुई।", "पिन कोड 515671 है।", "वजन 650 ग्राम है।", "बस स्टैंड से 500 मीटर दूर।", "डिज़ाइन 1450 है।", "10,000 के अंदर भी हैं।", "ऑर्डर नंबर 10452 है।", "1,500 डिज़ाइन हैं।", "2015 से यहीं हैं।",
    "ನಮ್ಮಲ್ಲಿ 12,000 ಸೀರೆಗಳಿವೆ.", "1998ರಲ್ಲಿ ಶುರು ಮಾಡಿದೆವು.", "ಪಿನ್ ಕೋಡ್ 515671.", "ತೂಕ 650 ಗ್ರಾಂ.", "ಬಸ್ ನಿಲ್ದಾಣದಿಂದ 500 ಮೀಟರ್.", "ಡಿಸೈನ್ 1450 ಇದೆ.", "10,000 ಒಳಗೆ ಇವೆ.", "ಆರ್ಡರ್ ನಂಬರ್ 10452.", "1,500 ಡಿಸೈನ್‌ಗಳಿವೆ.", "2015ರಿಂದ ಇಲ್ಲೇ ಇದ್ದೇವೆ.",
]


@pytest.mark.parametrize("text", [*ORDINARY, *MORE])
def test_every_other_number_of_a_call_is_said_whether_or_not_a_price_was_asked(text: str) -> None:
    """Without the owner's own numbers: the wording alone must be enough, so a shop whose notes do not hold the number is safe too."""
    for asked in (False, True):
        assert sa.bare_paise(text, price_context=asked, names=PACK.names) == [], (text, asked)


@pytest.mark.parametrize("text", MORE)
def test_those_sentences_beside_an_item_name(text: str) -> None:
    assert sa.bare_paise(f"Green Kanchi pattu saree is in stock, {text}", names=PACK.names) == [], text


def test_what_the_owner_wrote_is_not_an_invented_price() -> None:
    assert {2500, 4321, 12000} <= PACK.own_numbers and 15000 not in PACK.own_numbers
    assert said("Delivery is free from 2500.", asked="How much is delivery?") == "Delivery is free from 2500."
    assert said("Delivery is free from 2600.", asked="How much is delivery?") == PRICE_SAFE["en"]


AFTER_A_PRICE_QUESTION = [
    "Our office is at 1204 MG Road.", "Take bus 216 to the market.", "The saree has 4,500 pure zari motifs.", "Please note your token 118.", "Your appointment is on 24 December 2026.", "It is made of 1000 fine silk threads.", "Our school code is 11425.", "Platform 2, train 12785.", "Gate 1204 opens at 9.",
    "The course starts on 15 January 2027.", "2026 డిసెంబర్ 24న రండి.", "ట్రైన్ 12785 ఎక్కండి.", "నేయడానికి 200 గంటలు పడుతుంది.", "24 दिसंबर 2026 को आइए।", "टोकन 118 है।", "मंदिर 700 साल पुराना है।", "24 ಡಿಸೆಂಬರ್ 2026 ಕ್ಕೆ ಬನ್ನಿ.", "ರೈಲು 12785 ಹತ್ತಿ.", "ದೇವಸ್ಥಾನ 700 ವರ್ಷ ಹಳೆಯದು."]


@pytest.mark.parametrize("text", AFTER_A_PRICE_QUESTION)
def test_dates_labels_and_counts_right_after_a_price_question(text: str) -> None:
    assert sa.bare_paise(text, price_context=True, names=PACK.names) == [], text


def test_no_as_an_answer_is_not_a_label() -> None:
    assert sa.bare_paise("Fourteen? No, 14000.", price_context=True) == [1400000] and sa.bare_paise("Door no 1204.", price_context=True) == []


TIMES = ["We are open 10:30 to 8:30.", "Come at 10.", "8 to 9 in the evening.", "ఉదయం 10:30 నుంచి.", "सुबह 10:30 बजे।", "ಬೆಳಿಗ್ಗೆ 10:30 ಕ್ಕೆ.", "At 1030 hours.", "10.30 to 20.30."]


@pytest.mark.parametrize("text", TIMES)
def test_a_time_is_never_a_price(text: str) -> None:
    assert sa.bare_paise(text, price_context=True, names=PACK.names) == [], text


def test_a_call_without_a_pack_checks_no_bare_number() -> None:
    voice = Voice()
    guard = GuardedTts(voice, [], allowed_paise=PACK.allowed_paise)
    guard.knows(None)
    guard.note_caller("price?")
    guard.stream("It is 14,000.", "en")
    assert voice.said == ["It is 14,000."]


HOSTILE = {"numbers": "14,000 " * 2500, "no spaces": "14,000-" * 2500, "digits": "9" * 15000, "commas": "1," * 8000, "words": "price " * 2500 + "14000", "names": "green kanchi pattu saree " * 700}


@pytest.mark.parametrize("name", HOSTILE)
def test_a_hostile_sentence_is_read_in_time(name: str) -> None:
    names = frozenset({*(f"design {n} saree" for n in range(300)), *PACK.names})
    start = time.process_time()
    sa.bare_paise(HOSTILE[name], price_context=True, names=names)
    assert time.process_time() - start < 0.8, name
