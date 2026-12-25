"""A price or a time is never torn between two pieces of a streamed reply (24 Dec 2026): "₹15," + "000." blocked a listed price (read as Rs 15), "Rs." + "14,000" let a wrong one be spoken. The real ClauseBuffer and the real
GuardedTts, with the text arriving one letter, four letters and all at once."""

# ruff: noqa: E501
from __future__ import annotations

from typing import Any

import pytest

from app.conversation.chunker import HARD_MAX, ClauseBuffer
from app.talk_training.guard import GuardedTts

LISTED = frozenset({1500000, 125000})   # Rs 15,000 and Rs 1,250
SIZES = (1, 4, 200)


class Voice:
    def __init__(self) -> None:
        self.said: list[str] = []

    def stream(self, text: str, language: str, *args: Any, **kwargs: Any) -> Any:
        self.said.append(text)
        return iter(())


def pieces(reply: str, size: int) -> list[str]:
    buf = ClauseBuffer()
    return [p for i in range(0, len(reply), size) for p in buf.feed(reply[i:i + size])] + buf.flush()


def spoken(reply: str, language: str, size: int) -> tuple[list[str], int]:
    voice = Voice()
    tts = GuardedTts(voice, [], allowed_paise=LISTED)
    tts.note_caller("ధర ఎంత? how much? कीमत? ಬೆಲೆ ಎಷ್ಟು?")
    for piece in pieces(reply, size):
        tts.stream(piece, language)
    return voice.said, tts.amounts_blocked


@pytest.mark.parametrize("size", SIZES)
@pytest.mark.parametrize(("language", "reply"), [
    ("en", "The price is ₹15,000."), ("en", "The price is Rs. 15,000 for one."), ("en", "It is Rs 1,250, shall I note it?"), ("en", "₹15,000, that is the price."),
    ("te", "దాని ధర రూ. 15,000 అండీ."), ("te", "గద్వాల్ చీర ₹15,000 అండీ, మీకు ఏ కలర్ కావాలి?"), ("te", "ధర 1,250 రూపాయలు అండీ."),
    ("hi", "इसकी कीमत रु. 15,000 है जी।"), ("hi", "जी, यह ₹1,250 की है।"), ("kn", "ಇದರ ಬೆಲೆ ರೂ. 15,000 ರೀ."), ("kn", "ಬೆಲೆ 1,250 ರೂಪಾಯಿ ರೀ, ನೋಡ್ತೀರಾ?"),
])
def test_a_listed_price_is_spoken_whole(language: str, reply: str, size: int) -> None:
    said, blocked = spoken(reply, language, size)
    assert blocked == 0 and " ".join(said).split() == reply.split()


@pytest.mark.parametrize("size", SIZES)
@pytest.mark.parametrize(("language", "reply", "wrong"), [
    ("en", "The price is ₹14,000.", "14,000"), ("en", "The price is Rs. 14,000 for one.", "14,000"), ("en", "The Kanchi silk saree with zari is just fourteen thousand rupees for you.", "thousand"),
    ("te", "దాని ధర రూ. 14,000 అండీ.", "14,000"), ("te", "మీరు అడిగిన గద్వాల్ చీర ధర మాత్రం పద్నాలుగు వేల రూపాయలు అండీ.", "పద్నాలుగు"),
    ("hi", "इसकी कीमत रु. 14,000 है जी।", "14,000"), ("kn", "ಇದರ ಬೆಲೆ ರೂ. 14,000 ರೀ.", "14,000"),
])
def test_a_price_that_is_not_listed_is_blocked_whole(language: str, reply: str, wrong: str, size: int) -> None:
    said, blocked = spoken(reply, language, size)
    assert blocked >= 1 and wrong not in " ".join(said)


_LEADS = {"en": "This one with the border is ", "te": "మీరు అడిగిన చీర ధర ", "hi": "आपने जो साड़ी पूछी वह ", "kn": "ನೀವು ಕೇಳಿದ ಸೀರೆ ಬೆಲೆ "}
_NUMBERS = {"en": ("fourteen thousand five hundred rupees", "two hundred and fifty rupees", "Rs. 1,00,000", "14 thousand rupees", "twenty-one thousand rupees", "thirty-six thousand five hundred rupees", "seventy-five thousand rupees", "twenty thousand, five hundred rupees"), "te": ("ఇరవై వేలు, ఐదు వందల రూపాయలు", "పద్నాలుగు వేల ఐదు వందల రూపాయలు", "ఒక లక్ష రూపాయలు", "రూ. 1,00,000"),
            "hi": ("बीस हज़ार, पाँच सौ रुपये", "चौदह हजार पाँच सौ रुपये", "डेढ़ लाख रुपये", "रु. 1,00,000"), "kn": ("ಇಪ್ಪತ್ತು ಸಾವಿರ, ಐನೂರು ರೂಪಾಯಿ", "ಹದಿನಾಲ್ಕು ಸಾವಿರದ ಐದು ನೂರು ರೂಪಾಯಿ", "ಒಂದು ಲಕ್ಷ ರೂಪಾಯಿ", "ರೂ. 1,00,000")}


@pytest.mark.parametrize("size", SIZES)
@pytest.mark.parametrize("language", list(_LEADS))
def test_wherever_the_cut_falls_the_number_is_in_one_piece(language: str, size: int) -> None:
    for number in _NUMBERS[language]:
        for pad in range(0, 40):   # the cut after 44 letters falls on every place in and around the number
            reply = "x" * pad + " " + _LEADS[language] + number + " okay and that is all of it"
            out = pieces(reply, size)
            assert any(number in p for p in out), (reply, out)
            assert " ".join(out).split() == reply.split()


@pytest.mark.parametrize("size", SIZES)
def test_a_time_with_its_minutes_and_am_pm_is_in_one_piece(size: int) -> None:
    for reply in ("We open at 10:30, come any time.", "We are open from 10:30 a.m. to 8:30 p.m. We are closed on Sunday.", "ಬೆಳಿಗ್ಗೆ 10:30 ರಿಂದ ತೆರೆದಿರುತ್ತೆ."):
        out = pieces(reply, size)
        assert " ".join(out) == reply and any("10:30" in p for p in out) and not any(p.endswith(("10:", "a.")) for p in out)


@pytest.mark.parametrize("size", SIZES)
def test_nothing_is_held_for_ever(size: int) -> None:
    endless = "one thousand " * 60
    out = pieces(endless, size)
    assert " ".join(out).split() == endless.split() and max(map(len, out)) <= HARD_MAX and len(out) > 4
    assert pieces("It is Rs.", size) == ["It is Rs."] and pieces("It is 15,", size) == ["It is 15,"] and pieces("It is 500 Rs. Shall I note it?", size) == ["It is 500 Rs.", "Shall I note it?"]


@pytest.mark.parametrize("size", SIZES)
def test_a_list_of_prices_may_stay_together_and_nobody_waits_for_a_long_one(size: int) -> None:
    short = "They are 300, 500 and 700 rupees, which one do you like?"
    assert " ".join(pieces(short, size)) == short
    long = "They are " + ", ".join(f"Rs {n}00" for n in range(10, 60)) + " in the shop."
    out = pieces(long, size)
    assert " ".join(out) == long and len(out[0]) <= (80 if size < 200 else HARD_MAX) and out[0].endswith("00,")
    assert pieces("We have it in green, blue and red. Shall I note it?", size)[0] == "We have it in green,"
    assert pieces("I have this one, it is silk. Shall I note it?", size)[0] == "I have this one,"


@pytest.mark.parametrize("size", (1, 4))
@pytest.mark.parametrize("items", [("ten thousand", "twelve thousand"), ("five hundred", "six hundred"), ("పది వేలు", "పదిహేను వేలు"), ("ఐదు వందలు", "ఆరు వందలు"), ("दस हज़ार", "बारह हज़ार"), ("ಹತ್ತು ಸಾವಿರ", "ಹನ್ನೆರಡು ಸಾವಿರ")])
def test_a_long_list_in_words_is_cut_between_two_whole_amounts(items: tuple[str, str], size: int) -> None:
    long = ", ".join(items * 12) + " okay."
    out = pieces(long, size)
    assert " ".join(out) == long and len(out[0]) <= 80 and all(p.endswith((",", ".")) for p in out) and all(part.strip(" ,.").removesuffix(" okay") in items for p in out for part in p.rstrip(",").split(","))


@pytest.mark.parametrize("size", SIZES)
@pytest.mark.parametrize(("language", "number"), [
    ("kn", "ಹದಿನೆಂಟೂವರೆ ಸಾವಿರ"), ("kn", "ಹದಿಮೂರೂವರೆ ಸಾವಿರಕ್ಕೆ"), ("kn", "ಒಂದೂವರೆ ಲಕ್ಷ"), ("kn", "ಇಪ್ಪತ್ತೆರಡೂವರೆ ಸಾವಿರ ರೂಪಾಯಿ"), ("kn", "ಅರವತ್ತೈದು ಸಾವಿರ"), ("te", "పదిహేడున్నర వేలు"), ("te", "పదమూడున్నర వేలకి"), ("te", "ఇరవై రెండున్నర వేల రూపాయలు"),
    ("te", "అర లక్ష రూపాయలు"), ("hi", "साढ़े अठारह हज़ार"), ("hi", "साढे सत्रह हजार रुपये"), ("en", "eighteen and a half thousand rupees"), ("te", "ఒకటి నాలుగు సున్నా సున్నా సున్నా రూపాయలు"), ("te", "ఒకటి నాలుగు జీరో జీరో జీరో రూపాయలు"), ("hi", "एक चार शून्य शून्य शून्य रुपये"),
    ("hi", "एक चार ज़ीरो ज़ीरो ज़ीरो रुपये"), ("kn", "ಒಂದು ನಾಲ್ಕು ಸೊನ್ನೆ ಸೊನ್ನೆ ಸೊನ್ನೆ ರೂಪಾಯಿ"), ("kn", "ಒಂದು ನಾಲ್ಕು ಜೀರೋ ಜೀರೋ ಜೀರೋ ರೂಪಾಯಿ"), ("en", "one four zero zero zero rupees"),
])
def test_halves_and_spelled_digits_stay_with_their_scale_and_the_rupees(language: str, number: str, size: int) -> None:
    for pad in range(0, 40):
        reply = "x" * pad + " " + _LEADS[language] + number + " okay and that is all of it"
        out = pieces(reply, size)
        assert any(number in p for p in out) and " ".join(out).split() == reply.split(), (reply, out)


ORDINARY = ("Sure, I can help you with that. Which colour do you like?", "అవునండీ, ఉన్నాయ్. మీకు ఏ కలర్ కావాలి అండీ?", "जी बिल्कुल, हमारे पास सिल्क की साड़ियाँ हैं। आप कब आना चाहेंगे?", "ಹೌದು ರೀ, ನಮ್ಮ ಹತ್ರ ರೇಷ್ಮೆ ಸೀರೆ ಇದೆ. ಯಾವಾಗ ಬರ್ತೀರಾ?",
            "మీరు చెప్పిన చీరలు మా దగ్గర చాలా రంగుల్లో ఉన్నాయి అండీ వచ్చి చూడండి.", "We have a very good collection of silk sarees for weddings here.")
ORDINARY_AT = [31, 36, 36, 35, 44, 44]   # measured on the chunker before this change; 183 real and example replies: 181 the same or the same letter, 2 later by 5 and 7 letters (they used to be cut inside "1,200" and "8:30")


def test_the_first_piece_of_an_ordinary_reply_comes_at_the_same_letter_as_before() -> None:
    assert [next(i for i in range(1, len(r) + 1) if ClauseBuffer().feed(r[:i])) for r in ORDINARY] == ORDINARY_AT
