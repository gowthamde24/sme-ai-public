"""Independent review of the thousand reader (24 Dec 2026): what it got wrong, each as a test. A name with the letter K, a counted word after a price, glued endings, two prices in one sentence, the low end of a range;
and the same prices through the piece cutter, as a call hears them."""

# ruff: noqa: E501
from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from types import SimpleNamespace
from typing import Any

import pytest

from app.browser_voice.session import VoiceSession
from app.conversation.chunker import ClauseBuffer
from app.talk_training.guard import PRICE_SAFE, GuardedTts
from tests.test_thousand_amounts import FIFTEEN, FOURTEEN, LISTED, Voice, read, said

NAMES_WITH_K = ["We are at 4-5, K.R. Road.", "Near K R Market.", "Please ask for K Lakshmi.", "Welcome to S.K. Silks!", "మా షాప్ K.P. రోడ్ లో ఉంది.", "हमारी दुकान K.R. रोड पर है।", "The address is 12 K, Gandhi Road.", "Flat 12 K Block.", "K. Ramesh will call.", "Vitamin K is in it.", "12, Velu Nagar.", "5 Velu Street."]


@pytest.mark.parametrize("text", NAMES_WITH_K)
def test_a_letter_k_in_a_name_or_an_address_is_not_a_thousand(text: str) -> None:
    assert read(text) == [] and read(text, asked=True) == [], text


def test_a_k_right_after_its_number_still_is() -> None:
    for text in ("14K", "14 K", "14 k only", "Rs 14 K.", "fourteen K", "It is 14K, sir.", "14k rupees"):
        assert set(read(text)) == {1400000}, text


@pytest.mark.parametrize("text", [
    "fourteen thousand, ten percent off", "పద్నాలుగు వేలు, పది శాతం తగ్గింపు", "పద్నాలుగు వేలు కస్టమర్ రేటు", "14 thousand, 2 years warranty", "14 thousand, 5 km from the bus stand", "14 thousand year-end price", "14 हजार, 10 प्रतिशत छूट", "14 ಸಾವಿರ, 2 ವರ್ಷ ವಾರಂಟಿ",
    "14 ಸಾವಿರ ಜನವರಿ ಆಫರ್", "14 हजार बारीक जरी", "14 हजार बार्डर वाली", "14 हजार सालगिरह ऑफर", "14 thousand personally", "14 thousand customer price", "gold zari saree is 14K", "14 thousand, two in stock", "14 हजार, दो बचे हैं"])
def test_a_counted_word_never_hides_the_price_before_it(text: str) -> None:
    for asked in (False, True):
        assert 1400000 in read(text, asked=asked), (text, asked, read(text, asked=asked))
    assert all(a in (1400000, -1) for a in read(text)), (text, read(text))


@pytest.mark.parametrize("text", ["15 हजार, दो बचे हैं", "15 thousand, two in stock", "15 thousand, 2 years warranty", "పదిహేను వేలు, రెండు ఉన్నాయి", "fifteen thousand, ten percent off", "15 ಸಾವಿರ, ಎರಡು ಉಳಿದಿವೆ"])
def test_the_listed_price_is_said_with_a_count_after_it(text: str) -> None:
    assert set(read(text)) == {1500000}, (text, read(text))


@pytest.mark.parametrize("text", ["14 thousand customers", "14 thousand people came"])
def test_a_count_of_people_is_money_only_after_a_price_question_or_beside_a_price_word(text: str) -> None:
    assert read(text) == [] and read(text, asked=True) == [1400000] and read(f"price {text}") == [1400000]


ENDINGS = ["14 వేలండీ", "14 వేలేనండీ", "14 వేలుంటుంది", "14 వేలవుతుంది", "14 వేలుందండి", "పద్నాలుగు వేలుంటుంది", "పద్నాలుగువేలుంటుంది", "14 ಸಾವಿರವಾಗುತ್ತದೆ", "14 ಸಾವಿರವಿದೆ", "14 ಸಾವಿರಗಳು", "ಹದಿನಾಲ್ಕು ಸಾವಿರವಾಗುತ್ತದೆ", "14 వేలకొద్దీ", "14 ಸಾವಿರದಷ್ಟೇ"]


@pytest.mark.parametrize("text", ENDINGS)
def test_a_glued_ending_does_not_hide_the_thousand(text: str) -> None:
    got = read(text)
    assert got and all(a in (1400000, -1) for a in got), (text, got)
    assert said(text, "te") == PRICE_SAFE["te"]


@pytest.mark.parametrize(("text", "rupees"), [
    ("15 ಸಾವಿರದಿಂದ 20 ಸಾವಿರ", (15000, 20000)), ("15 వేలనుంచి 20 వేల వరకు", (15000, 20000)), ("15 thousand and 20 thousand", (15000, 20000)), ("15 thousand, 20 thousand", (15000, 20000)), ("15 వేలు, 20 వేలు, 25 వేలు", (15000, 20000, 25000)),
    ("15 thousand 500, 20 thousand", (15500, 20000)), ("पंद्रह हजार और बीस हजार", (15000, 20000)), ("fifteen thousand twenty thousand", (15000, 20000)),
    ("from 14 up to 15 thousand", (14000, 15000)), ("14 లేక 15 వేలు", (14000, 15000)), ("14 / 15 thousand", (14000, 15000)), ("14 से लेकर 15 हजार", (14000, 15000)), ("పద్నాలుగునుంచి పదిహేను వేలు", (14000, 15000)), ("ಹದಿನಾಲ್ಕರಿಂದ ಹದಿನೈದು ಸಾವಿರ", (14000, 15000)),
    ("between 14 and 15 thousand", (14000, 15000)), ("14 till 15 thousand", (14000, 15000)), ("14, 15 thousand", (14000, 15000)), ("14–15 వేలు", (14000, 15000))])   # noqa: RUF001 - the long dash is the case
def test_every_amount_of_a_sentence_is_read(text: str, rupees: tuple[int, ...]) -> None:
    assert set(read(text)) == {r * 100 for r in rupees}, (text, read(text))


def test_a_small_number_is_not_dropped_and_a_discount_is_not_added() -> None:
    assert 1500000 not in read("fifteen thousand fifty sarees")
    for text in ("14 thousand, 500 less", "14 వేలు, 500 తగ్గింపు", "14 हजार, 500 कम", "14 thousand 500 off"):
        got = read(text)
        assert 1450000 not in got and 1400000 in got, (text, got)


@pytest.mark.parametrize("text", ["दो हजार डिजाइन हैं", "ಸಾವಿರ ಡಿಸೈನ್ ಇವೆ", "వెయ్యి డిజైన్లు ఉన్నాయి", "2 thousand designs"])
def test_a_thousand_designs_are_not_a_price(text: str) -> None:
    assert read(text) == [], text


@pytest.mark.parametrize("text", ["ఐదున్నర మీటర్లు ఉంటుంది.", "It is five and a half metres long.", "डेढ़ मीटर कपड़ा", "ಅರ್ಧ ಮೀಟರ್ ಇದೆ"])
def test_a_half_metre_is_not_an_unclear_price(text: str) -> None:
    assert read(text) == [] and read(text, asked=True) == [], text


HALVES = [
    ("डेढ़ हजार रुपये", 1500), ("डेढ़ हज़ार", 1500), ("डेढ हजार रुपये", 1500), ("डे\u095d ह\u095bार रुपए", 1500), ("₹डेढ़ हजार", 1500), ("डेढ़ सौ रुपये", 150), ("डेढ़ लाख रुपये", 150000), ("डेढ लाख", 150000), ("ढाई हजार रुपये", 2500), ("ढाई सौ रुपये", 250), ("ढाई लाख", 250000),
    ("साढ़े पंद्रह हजार", 15500), ("साढे पाँच हज़ार रुपये", 5500), ("साढ़े पाँच सौ रुपये", 550), ("साढ़े 5 हजार", 5500), ("साढ़े तीन लाख रुपये", 350000), ("सवा हजार रुपये", 1250), ("सवा दो हजार", 2250), ("सवा सौ रुपये", 125), ("सवा लाख रुपये", 125000), ("पौने दो हजार", 1750), ("पौने तीन सौ रुपये", 275), ("पौने दो लाख", 175000),
    ("ఒకటిన్నర వేలు", 1500), ("రెండున్నర వేల రూపాయలు", 2500), ("రెండున్నరవేలు", 2500), ("పదిహేనున్నర వేలు", 15500), ("వెయ్యిన్నర రూపాయలు", 1500), ("లక్షన్నర", 150000), ("లక్షన్నర రూపాయలు", 150000), ("ఒకటిన్నర లక్ష రూపాయలు", 150000), ("రెండున్నర లక్షలు", 250000), ("అర లక్ష రూపాయలు", 50000), ("వందన్నర రూపాయలు", 150),
    ("ಒಂದೂವರೆ ಸಾವಿರ", 1500), ("ಒಂದುವರೆ ಸಾವಿರ ರೂಪಾಯಿ", 1500), ("ಎರಡೂವರೆ ಸಾವಿರ ರೂಪಾಯಿ", 2500), ("ಒಂದೂವರೆ ಲಕ್ಷ ರೂಪಾಯಿ", 150000), ("ಎರಡೂವರೆ ಲಕ್ಷ", 250000), ("ಹದಿನೈದೂವರೆ ಸಾವಿರ", 15500), ("ಅರ್ಧ ಲಕ್ಷ ರೂಪಾಯಿ", 50000),
    ("one and a half thousand", 1500), ("one and half thousand rupees", 1500), ("two and a half thousand", 2500), ("fifteen and a half thousand", 15500), ("1 and a half thousand", 1500), ("1½ thousand", 1500), ("one and a half lakh rupees", 150000), ("half a lakh rupees", 50000)]


@pytest.mark.parametrize(("text", "rupees"), HALVES)
def test_a_half_before_a_hundred_a_thousand_or_a_lakh_is_read(text: str, rupees: int) -> None:
    """The owner's lowest price is Rs 1,500, and "डेढ़ हज़ार" is how Hindi says it."""
    for asked in (False, True):
        assert set(read(text, asked=asked)) == {rupees * 100}, (text, asked, read(text, asked=asked))


@pytest.mark.parametrize(("text", "rupees"), HALVES)
def test_a_half_amount_is_said_when_listed_and_blocked_when_not(text: str, rupees: int) -> None:
    listed: list[str] = []
    for allowed in (frozenset({rupees * 100}), frozenset(v * 100 for v in (1, 2, 5, 15, 50, 100, 200, 500, 1000, 2000, 5000, 15000, 100000, 200000, 300000) if v != rupees)):
        voice = Voice()
        GuardedTts(voice, [], allowed_paise=allowed).stream(text, "hi")
        listed += voice.said
    assert listed == [text, PRICE_SAFE["hi"]]


def test_a_range_that_starts_with_a_half() -> None:
    assert set(read("डेढ़ से दो हजार")) == {150000, 200000} and set(read("डेढ़ हजार से ढाई हजार तक")) == {150000, 250000} and set(read("ఒకటిన్నర నుంచి రెండున్నర వేలు")) == {150000, 250000}


@pytest.mark.parametrize("text", ["डेढ़ बजे", "साढ़े दस बजे खुलता है", "half past ten", "పదిన్నరకి తెరుస్తాము", "సాయంత్రం ఆరున్నర", "ಹತ್ತೂವರೆ ಗಂಟೆಗೆ", "half an hour", "सवा दस बजे"])
def test_a_half_hour_is_never_an_amount_of_rupees(text: str) -> None:
    """Whether a clock time is said is settled before the money check (planner/right-times); here it is never read as a sum."""
    assert all(a == -1 for a in read(text, asked=True)), (text, read(text, asked=True))


# ---- through the piece cutter: the model's words arrive a few letters at a time, are cut into pieces, and each piece passes the guard
CUT = "cut inside the amount by app/conversation/chunker.py: mended on planner/right-times, to be run when both are joined"


def spoken(text: str, language: str, *, asked: str = "") -> list[str]:
    voice, buffer = Voice(), ClauseBuffer()
    guard = GuardedTts(voice, [], allowed_paise=LISTED)
    guard.note_caller(asked)
    pieces: list[str] = []
    for i in range(0, len(text), 3):
        pieces += buffer.feed(text[i:i + 3])
    for piece in [*pieces, *buffer.flush()]:
        guard.stream(piece, language)
    return voice.said


LEADS = {"te": "ఆ చీర ధర ", "en": "That saree costs ", "hi": "उस साड़ी की कीमत ", "kn": "ಆ ಸೀರೆಯ ಬೆಲೆ "}


@pytest.mark.parametrize(("language", "text"), FIFTEEN)
def test_a_listed_price_goes_through_the_pieces(language: str, text: str) -> None:
    if text in ("15,000 రూపాయలు", "15,000 रुपए"):
        pytest.xfail(CUT)
    line = f"{LEADS[language]}{text}."
    assert " ".join(spoken(line, language)) == line


@pytest.mark.parametrize(("language", "text"), FOURTEEN)
def test_a_wrong_price_is_blocked_in_the_pieces(language: str, text: str) -> None:
    assert PRICE_SAFE[language] in spoken(f"{LEADS[language]}{text}.", language)


# ---- the opening line: a greeting that was replaced must never be kept as the recording of the greeting (it would be played to every later caller)
async def _greet(text: str) -> tuple[list[str], list[str]]:
    kept: list[str] = []
    lines: list[str] = []

    async def one(t: str, language: str) -> AsyncIterator[bytes]:
        lines.append(t)
        yield b"\x00\x00"

    guard = GuardedTts(SimpleNamespace(stream=one, sample_rate=24000), ["guaranteed"], allowed_paise=LISTED)

    async def nothing(*args: Any, **kwargs: Any) -> None:
        return None

    session: Any = SimpleNamespace(parts=SimpleNamespace(greeting_for=lambda language: text, greeting_audio=None, greeting_keep=lambda language, t, pcm, **kw: kept.append(t)), limits=SimpleNamespace(greeting=True), language="en", tts=guard,
                                   playout=SimpleNamespace(write=nothing), _set_state=nothing, _refresh_voices=nothing, _announce_voice=nothing, _send=nothing, _audio_end=nothing)
    assert await VoiceSession._greet(session)
    return lines, kept


@pytest.mark.parametrize("text", ["Welcome to S.K. Silks!", "Hello, this is Priya from Test Silks."])
def test_a_greeting_said_as_written_is_kept(text: str) -> None:
    assert asyncio.run(_greet(text)) == ([text], [text])


@pytest.mark.parametrize("text", ["Welcome! Sarees from 14 thousand rupees.", "Guaranteed best sarees."])
def test_a_replaced_greeting_is_not_kept_as_its_recording(text: str) -> None:
    lines, kept = asyncio.run(_greet(text))
    assert lines and lines != [text] and kept == [], (text, lines, kept)
