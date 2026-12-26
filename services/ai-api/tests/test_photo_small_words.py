"""The owner's call of 26 Dec 2026: green sarees asked for, one named and its photo offered, "yes": nothing was sent, because "really?" was said in between. "I told you ..." in front of a wish stays a to-do: two independent checks found refused and already owned things in it."""

# ruff: noqa: E501
from __future__ import annotations

import pytest

from app.telephony import call_samples as cs

NAMES = {
    "Green peacock design saree with red border": ["green"],
    "Green saree with pink border and mango design": ["green"],
    "Maroon saree with extra wide gold border": ["maroon"],
    "Purple checks saree with black and gold elephant border": ["purple"],
    "Teal green checks saree with purple border": ["green"],
}
SHOP = cs._Shop([{"item_id": n, "photo_id": n, "name": n, "fabric": "other", "colours": c} for n, c in NAMES.items()])
TEAL = "Teal green checks saree with purple border"
GREENS = {n for n, c in NAMES.items() if c == ["green"]}
ASKED = "మీతో గ్రీన్ కలర్ సారీస్ ఉన్నాయండి."
NAMED = f"అవునండీ, గ్రీన్ కలర్ సారీస్ ఉన్నాయ్. {TEAL} మా దగ్గర ఉంది, మీకు ఏ design కావాలి?"
TODO = cs.LINES["te"]["todo"]


def sent(says: str, *before: tuple[str, bool]) -> set[str]:
    """`before`: the call so far in its order, (line, was it ours?)."""
    newest_first = [line for line, _ in reversed(before)]
    return set(cs.choose([says], newest_first, SHOP, [line for line, ours in before if ours]).photo_ids)


@pytest.mark.parametrize("offer", [f"అవునండీ, ఆ green saree మా దగ్గర ఉంది. {TEAL} photo WhatsApp లో పంపమంటారా?", "అవునండీ, ఆ green saree మా దగ్గర ఉంది. ఆ saree photo WhatsApp లో పంపమంటారా?"])
@pytest.mark.parametrize("between", ["అవునా", "ఓకే", "అవునా, ఓకే ఓకే అండి.", "really", "super", "నిజంగానా", "ಹೌದಾ", "अच्छा"])
def test_yes_to_the_offer_sends_the_saree_we_named(offer: str, between: str) -> None:
    assert sent("అవును అవును", (ASKED, False), (NAMED, True), (between, False), (offer, True)) == {TEAL}


@pytest.mark.parametrize("says", ["గ్రీన్ కలర్ సారీస్ ఫోటోస్ పెట్టండి", "గ్రీన్ కలర్ సారీ ఫోటోలు WhatsApp లో పంపండి", "green sarees photos pampandi"])
def test_the_wish_said_again_sends_green_ones_only(says: str) -> None:
    got = sent(says, (ASKED, False), (NAMED, True), ("అవునా", False), (TODO, True), ("అవునా, ఓకే ఓకే అండి.", False), ("సరే, ఇంకేమైనా ఉంటే చెప్పండి.", True))
    assert got and got <= GREENS


@pytest.mark.parametrize("says", ["I already have green, send photos", "ఆల్రెడీ నా దగ్గర గ్రీన్ ఉంది, ఫోటోస్ పెట్టండి"])
def test_a_colour_they_already_have_is_not_what_they_want(says: str) -> None:
    assert not sent(says) & GREENS


def test_what_the_shop_does_not_have_stays_a_to_do() -> None:
    assert sent("చెప్పాను కదా బీన్స్ ఫోటోస్ పెట్టండి అని.") == set()
    assert sent("అవును", ("మీ దగ్గర sofa ఉందా", False), ("అవునా", False), ("ఆ green saree ఉంది. Photo పంపమంటారా?", True)) == set()


REFUSED_OR_THEIRS = [
    "I already told you I am having green, send photos", "చెప్పాను కదా గ్రీన్ కొన్నాను, photos పంపండి", "చెప్పాను కదా నాకు గ్రీన్ ఉంది, photos పంపండి", "maine bola tha mere pass green hai, photos bhejiye",
    "చెప్పాను కదా గ్రీన్ పెట్టకండి, photos పంపండి", "ಹೇಳಿದೆ ಅಲ್ವಾ ನನಗೆ green ಇದೆ, photos ಕಳಿಸಿ",
    "వద్దు అని చెప్పాను కదా గ్రీన్ కలర్, ఫోటోస్ పెట్టండి", "vaddu ani cheppanu green, photos pampandi", "नहीं चाहिए बोला था green, photos भेजिए", "ಬೇಡ ಅಂತ ಹೇಳಿದೆ green, photos ಕಳಿಸಿ", "కాదు కదా గ్రీన్, photos పంపండి",
    "I already told you not green, send photos", "I already told you I have green, send photos", "I already said I have a green saree, send photos", "I already told you I had green, send photos", "you already told green is finished, send photos",
    "ఆల్రెడీ చెప్పాను కదా నా దగ్గర గ్రీన్ ఉంది అని, ఫోటోస్ పెట్టండి", "మీకు చెప్పాను కదా నా దగ్గర గ్రీన్ ఉంది ఫోటోస్ పెట్టండి అని", "मैंने आपको green दिया था, photos भेजिए", "पहले बोला था मेरे पास green है, photos भेजिए", "ನನ್ನ ಹತ್ರ green ಇದೆ ಅಂತ ಹೇಳಿದೆ, photos ಕಳಿಸಿ",
    "पहले बताया वो photo भेजिए", "the one you already told me, send photo", "గోల్డ్ కదా ఫోటోస్ పంపండి",
]


@pytest.mark.parametrize("says", REFUSED_OR_THEIRS)
def test_refused_or_already_theirs_sends_nothing(says: str) -> None:
    """Found by the independent check of the first, wider version."""
    assert sent(says) == set()


def test_a_side_is_no_okay() -> None:
    sofas = cs._Shop([{"item_id": n, "photo_id": n, "name": n, "fabric": "other", "colours": ["other"]} for n in ("L shape sofa left side", "L shape sofa right side")])
    assert cs.choose(["L shape sofa right side photo send"], [], sofas, []).photo_ids == ("L shape sofa right side",)
    assert cs.choose(["send right side sofa photo"], ["We have the L shape sofa left side."], sofas, ["We have the L shape sofa left side."]).photo_ids == ("L shape sofa right side",)
