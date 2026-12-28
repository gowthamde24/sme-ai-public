"""Amounts said with a thousand (24 Dec 2026). A LISTED price must be said and a WRONG one blocked, in the ways an assistant really writes it: digits with a thousand word, number words in Telugu, Hindi and Kannada, words written
together. Before this day "15 వేలు" was read as Rs 15 and Rs 1,000 (a listed Rs 15,000 blocked), and "14 हजार रुपये" was not seen at all (a wrong price spoken)."""

# ruff: noqa: E501
from __future__ import annotations

import gc
import re
import time
from collections.abc import AsyncIterator, Callable
from typing import Any

import pytest

from app.talk_training.guard import PRICE_SAFE, GuardedTts
from app.telephony import fact_pack as fp
from app.telephony import spoken_amounts as sa

LISTED = frozenset({1500000})   # Rs 15,000


class Voice:
    def __init__(self) -> None:
        self.said: list[str] = []

    def stream(self, text: str, language: str, *args: Any, **kwargs: Any) -> AsyncIterator[bytes]:
        self.said.append(text)

        async def nothing() -> AsyncIterator[bytes]:
            if False:   # pragma: no cover
                yield b""

        return nothing()


def said(text: str, language: str, *, asked: str = "", allowed: frozenset[int] = LISTED) -> str:
    voice = Voice()
    guard = GuardedTts(voice, [], allowed_paise=allowed)
    guard.note_caller(asked)
    guard.stream(text, language)
    return voice.said[0]


def read(text: str, *, asked: bool = False) -> list[int]:
    return fp.all_amounts_paise(text, price_context=asked)


FIFTEEN = [("te", "15 వేలు"), ("te", "15 వేల రూపాయలు"), ("en", "15 thousand rupees"), ("te", "Rs 15 వేలు"), ("en", "Rs 15K"), ("en", "15k"), ("en", "₹15 thousand"), ("te", "15వేలు"), ("te", "రూ. 15 వేలు"), ("te", "పదిహేను వేలు"),
           ("te", "పదిహేనువేల రూపాయలు"), ("te", "పదిహేనువేలు"), ("te", "పదిహేనువేలరూపాయలు"), ("te", "పదిహేను వేలకు"), ("te", "15 థౌజండ్"), ("te", "15,000 రూపాయలు"), ("en", "fifteen thousand rupees"), ("en", "fifteen-thousand rupees"),
           ("hi", "15 हजार रुपये"), ("hi", "15 हज़ार रुपये"), ("hi", "15 ह\u095bार रुपए"), ("hi", "पंद्रह हजार रुपये"), ("hi", "पन्द्रह हज़ार"), ("hi", "15 हजार"), ("hi", "₹15 हजार"), ("hi", "15,000 रुपए"),
           ("kn", "15 ಸಾವಿರ ರೂಪಾಯಿ"), ("kn", "ಹದಿನೈದು ಸಾವಿರ ರೂಪಾಯಿ"), ("kn", "ಹದಿನೈದುಸಾವಿರ"), ("kn", "15 ಸಾವಿರ"), ("kn", "₹15 ಸಾವಿರ"), ("kn", "ಹದಿನೈದು ಸಾವಿರಕ್ಕೆ")]
FOURTEEN = [(lang, text.replace("15,000", "14,000").replace("15", "14").replace("పదిహేను", "పద్నాలుగు").replace("fifteen", "fourteen").replace("पंद्रह", "चौदह").replace("पन्द्रह", "चौदह").replace("ಹದಿನೈದು", "ಹದಿನಾಲ್ಕು")) for lang, text in FIFTEEN]


@pytest.mark.parametrize(("language", "text"), FIFTEEN)
def test_a_listed_price_is_said_however_the_thousand_is_written(language: str, text: str) -> None:
    for asked in (False, True):
        assert set(read(text, asked=asked)) == {1500000}, text
    assert said(f"{text}.", language) == f"{text}."


@pytest.mark.parametrize(("language", "text"), FOURTEEN)
def test_a_price_that_is_not_listed_is_blocked_however_the_thousand_is_written(language: str, text: str) -> None:
    for asked in (False, True):
        assert set(read(text, asked=asked)) == {1400000}, text
    assert said(f"{text}.", language) == PRICE_SAFE[language]
    # and it is never let through by the pieces the old readers saw (Rs 14, Rs 1,000)
    assert said(f"{text}.", language, allowed=frozenset({1400, 100000, 10000})) == PRICE_SAFE[language]


@pytest.mark.parametrize(("text", "rupees"), [
    ("15 వేల 500", 15500), ("15 వేల 500 రూపాయలు", 15500), ("పదిహేను వేల ఐదు వందలు", 15500), ("పదిహేనువేల ఐదువందల రూపాయలు", 15500), ("15 వేల ఐదొందలు", 15500), ("15 thousand 500 rupees", 15500), ("15 thousand five hundred", 15500),
    ("15 हजार 500 रुपये", 15500), ("पंद्रह हजार पाँच सौ रुपये", 15500), ("ಹದಿನೈದು ಸಾವಿರದ ಐನೂರು ರೂಪಾಯಿ", 15500), ("15 ಸಾವಿರದ 500", 15500), ("1.5 thousand rupees", 1500), ("Rs 2.5K", 2500), ("fifteen hundred rupees", 1500),
    ("పదిహేనొందల రూపాయలు", 1500), ("5 వందల రూపాయలు", 500), ("5 सौ रुपये", 500), ("पाँच सौ रुपये", 500), ("ಐದು ನೂರು ರೂಪಾಯಿ", 500), ("ಐನೂರು ರೂಪಾಯಿ", 500), ("नूर एक हजार रुपये", 1000), ("छब्बीस हजार रुपये", 26000), ("सैंतालीस हजार", 47000),
    ("ಇಪ್ಪತ್ತೈದು ಸಾವಿರ", 25000), ("ಮೂವತ್ತಮೂರು ಸಾವಿರ", 33000), ("ಸಾವಿರದ ಇನ್ನೂರ ಐವತ್ತು ರೂಪಾಯಿ", 1250), ("ಸಾವಿರ ರೂಪಾಯಿ", 1000), ("हजार रुपये", 1000), ("వెయ్యి రూపాయలు", 1000), ("ఇరవై ఐదు వేలు", 25000), ("ఇరవైఐదు వేలు", 25000), ("నూట యాభై రూపాయలు", 150),
    ("पचास रुपये", 50), ("ಐವತ್ತು ರೂಪಾಯಿ", 50), ("twenty-five thousand", 25000), ("१५ हजार रुपये", 15000), ("15 hazaar", 15000), ("15 thousands rupees", 15000), ("Rs. 15 thousand", 15000), ("fifteen thousand a piece", 15000), ("15, thousand", 15000)])
def test_the_amount_is_read_whole(text: str, rupees: int) -> None:
    assert set(read(text)) == {rupees * 100}, text


@pytest.mark.parametrize("text", [
    "పది పదిహేను వేలు", "ten fifteen thousand", "पंद्रह बीस हजार", "fiften thousand rupees", "पंधरा हजार रुपये", "ಹದಿನೈದ ಸಾವಿರ", "పదిహేన్వేల రూపాయలు", "दो ढाई हजार", "डेढ़ दो हजार", "1.5 thousand 500", "रुपये डेढ़ हजार पांच सौ",
    "15 (thousand) rupees", "**15** thousand", "15/thousand", "15,000 thousand", "15 thousand 5000", "వేల రూపాయలు", "1 lakh 15 हजार", "एक लाख पंद्रह हजार रुपये", "ಒಂದು ಲಕ್ಷ ಹದಿನೈದು ಸಾವಿರ"])
def test_what_cannot_be_read_whole_is_unknown_never_a_part_of_itself(text: str) -> None:
    """With every part of it on the price list, the sentence is still blocked."""
    parts = frozenset(r * 100 for r in (1, 2, 5, 10, 15, 20, 25, 50, 100, 500, 1000, 5000, 10000, 15000, 20000, 25000, 100000))
    got = read(text)
    assert got and any(a not in parts for a in got), (text, got)


@pytest.mark.parametrize(("text", "low", "high"), [
    ("15-20 thousand", 15000, 20000), ("15k-20k", 15000, 20000), ("15 to 20 thousand rupees", 15000, 20000), ("Rs 15 to 20 thousand", 15000, 20000), ("15 నుంచి 20 వేలు", 15000, 20000), ("పదిహేను నుంచి ఇరవై వేలు", 15000, 20000), ("15 से 20 हजार", 15000, 20000),
    ("ಹದಿನೈದು ರಿಂದ ಇಪ್ಪತ್ತು ಸಾವಿರ", 15000, 20000), ("Rs 500 to 1 thousand", 500, 1000), ("500 నుంచి 15 వేల వరకు", 500, 15000), ("fifteen to twenty thousand", 15000, 20000), ("15 or 20 thousand", 15000, 20000)])
def test_both_ends_of_a_range_are_checked(text: str, low: int, high: int) -> None:
    assert set(read(text)) == {low * 100, high * 100}, text


# ordinary sentences of a call, with numbers that are not money: none may be read as an amount, whether or not a price was asked just before
ORDINARY = [
    "We have three kinds of silk sarees.", "The shop opened in 1998.", "We are here since 2015.", "Call us on 98480 00000.", "The number is 9 8 4 8 0.", "We open at 10:30 and close at 9.", "Delivery takes 2 to 3 days.", "It is 5.5 metres long.", "Two pieces are left.",
    "We have 15 colours.", "15 thousand customers trust us.", "This ring is 22K gold.", "A 24K gold coin.", "We sell 4K TV sets.", "The zari is 100 percent pure.", "Thousands of families came to us.", "Lakshmi will call you back.", "One moment please.", "The pin code is 515671.", "It is 5 km from the bus stand.",
    "మా దగ్గర మూడు రకాల పట్టు చీరలు ఉన్నాయి.", "షాపు 1998 లో మొదలైంది.", "ఉదయం 10 గంటలకు తెరుస్తాము.", "పది గంటల నుంచి తొమ్మిది గంటల వరకు.", "రెండు మూడు రోజుల్లో వస్తుంది.", "ఒక చీర మిగిలింది.", "98480 00000 కి కాల్ చేయండి.", "15 వేల మంది కస్టమర్లు ఉన్నారు.", "వేలాది కుటుంబాలు వస్తాయి.", "నూరు శాతం పట్టు.",
    "కోటా చీరలు ఉన్నాయి.", "లక్ష్మి గారు ఫోన్ చేస్తారు.", "వేలం లేదు.", "రెండు నిమిషాలు ఆగండి.", "అంగడి నంబర్ 15.",
    "हमारे पास तीन तरह की साड़ियाँ हैं।", "दुकान 1998 में खुली।", "सुबह दस बजे खुलता है।", "दस से नौ बजे तक।", "दो तीन दिन में मिल जाएगा।", "एक साड़ी बची है।", "98480 00000 पर फोन कीजिए।", "15 हजार ग्राहक हैं।", "हजारों लोग आते हैं।", "सौ प्रतिशत शुद्ध रेशम।", "एक मिनट रुकिए।", "छह मीटर लंबी है।", "सौरभ जी बात करेंगे।", "नौकरी के लिए नहीं।",
    "ನಮ್ಮ ಹತ್ತಿರ ಮೂರು ಬಗೆಯ ಸೀರೆಗಳಿವೆ.", "ಅಂಗಡಿ 1998 ರಲ್ಲಿ ಶುರುವಾಯಿತು.", "ಬೆಳಿಗ್ಗೆ ಹತ್ತು ಗಂಟೆಗೆ ತೆರೆಯುತ್ತೇವೆ.", "ಹತ್ತು ಗಂಟೆಯಿಂದ ಒಂಬತ್ತು ಗಂಟೆವರೆಗೆ.", "ಎರಡು ಮೂರು ದಿನದಲ್ಲಿ ಬರುತ್ತದೆ.", "ಒಂದು ಸೀರೆ ಉಳಿದಿದೆ.", "98480 00000 ಗೆ ಕರೆ ಮಾಡಿ.", "15 ಸಾವಿರ ಜನ ಬಂದಿದ್ದಾರೆ.", "ಸಾವಿರಾರು ಗ್ರಾಹಕರು ಬರುತ್ತಾರೆ.",
    "ಶೇಕಡಾ ನೂರು ರೇಷ್ಮೆ.", "ಲಕ್ಷ್ಮಿ ಅವರು ಕರೆ ಮಾಡುತ್ತಾರೆ.", "ಒಂದು ನಿಮಿಷ ಇರಿ.", "ಆರು ಮೀಟರ್ ಇದೆ.",
]


COUNTED_THOUSANDS = [t for t in ORDINARY if t.startswith(("15 thousand", "15 వేల", "15 हजार", "15 ಸಾವಿರ"))]


@pytest.mark.parametrize("text", ORDINARY)
def test_an_ordinary_sentence_with_numbers_is_not_an_amount(text: str) -> None:
    assert read(text) == [], text
    if text not in COUNTED_THOUSANDS:   # right after a price question a thousand is money whatever follows (review, 24 Dec 2026)
        assert read(text, asked=True) == [], text


def test_a_year_said_in_hindi_words_is_not_a_price_unless_a_price_was_asked() -> None:
    assert read("दुकान दो हजार दस में खुली।") == []
    assert read("यह दो हजार दस में मिलेगी।", asked=True) == [201000]


def test_what_is_counted_after_a_listed_price_does_not_change_it() -> None:
    for text in ("It is fifteen thousand rupees, 2 pieces are left.", "Fifteen thousand, two pieces left.", "15 వేలు, 2 చీరలు ఉన్నాయి.", "15 हजार, 2 साड़ियाँ बची हैं।", "15 ಸಾವಿರ, 2 ಸೀರೆ ಇದೆ.", "It is 15 thousand. 2 pieces are left."):
        assert set(read(text, asked=True)) == {1500000}, text


def test_a_count_with_a_rupee_word_beside_it_is_money_all_the_same() -> None:
    for text in ("Rs 14 thousand customers pay", "₹14K gold", "14 हजार रुपये ग्राहक"):
        assert 1400000 in read(text), text


HOSTILE = {"thousands": "వేల " * 3000, "digits": "15 " * 4000, "digits and thousand": "15 వేల " * 2000, "dashes": "15-" * 4000 + "వేలు", "commas": "15, " * 4000, "one long word": "పదిహేనువేల" * 1500, "and": "and " * 4000 + "thousand", "ranges": "15 to " * 3000 + "20 thousand",
           "long number": "9" * 12000 + " వేలు", "rupees": "రూపాయ" * 3000, "dots": "15." * 4000, "marks": "15 " + "(" * 6000 + " thousand", "hindi": "पंद्रह हजार " * 1500, "endings": "వేల" + "కు" * 5000, "gold": "22K gold " * 2000}


def cost(reader: Callable[[str], object], text: str) -> tuple[bool, float, float]:
    """(does it grow with the length, not with its square; the time of the whole text; of a quarter of it). Four times the text is about 4 times the time, and 16 times when it is quadratic: the line is at 9.
    A loaded machine only ever ADDS time (27 and 28 Dec 2026: a reader that takes twice the time for twice the text was measured at 3.6 and 4.0), so the best run counts and a bad moment is given up to eight rounds to pass;
    a really quadratic reader is over the line in its best run too, and stays there."""
    def once(t: str) -> float:
        start = time.process_time()
        reader(t)
        return time.process_time() - start

    whole = quarter = 9.0
    gc.collect()
    gc.disable()  # Python's memory cleaning walks the whole test run's objects: it made 29 ms out of 12 (25 Dec 2026)
    try:
        for _ in range(8):
            for _ in range(5):   # in turn, not first one and then the other: a slow moment then slows both
                whole, quarter = min(whole, once(text)), min(quarter, once(text[: len(text) // 4]))
            if whole < 0.6 and (whole < 0.02 or whole < quarter * 9):
                return True, whole, quarter
            time.sleep(0.05)
    finally:
        gc.enable()
    return False, whole, quarter


@pytest.mark.parametrize("name", HOSTILE)
def test_a_hostile_sentence_costs_what_a_long_sentence_costs(name: str) -> None:
    """The new reader on 12,000 characters and more (a spoken sentence is about 150): well under a second, and four times the text is about four times the time, not sixteen."""
    fine, whole, quarter = cost(lambda t: sa.read(t, price_context=True), HOSTILE[name])
    assert fine, (name, quarter, whole)


def test_a_reader_that_grows_with_the_square_is_still_caught() -> None:
    """The measure itself: a pattern that starts again at every digit is over the line; the same length read once is not."""
    digits = "9" * 4500
    slow = re.compile(r"\d+x")
    fine, whole, quarter = cost(slow.search, digits)
    assert not fine and whole > 0.02, (quarter, whole)
    assert cost(lambda t: [sa.read(t, price_context=True) for _ in range(40)], digits)[0]
