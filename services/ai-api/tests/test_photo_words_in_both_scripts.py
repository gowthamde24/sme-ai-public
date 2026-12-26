"""A recogniser that writes English words in Latin letters with Indian endings ("photoలు పంపండి"): what a call does with a wish for photos is the same in either spelling (26 Dec 2026)."""

# ruff: noqa: E501
from __future__ import annotations

import re
from typing import Any, cast

import pytest

from app import borrowed_words
from app.telephony import call_samples as cs
from app.telephony import photo_claims
from tests import test_photo_promise_kept as turns
from tests import test_photo_wish_whatsapp as wishes

SHOP = cs._Shop([{"item_id": n, "photo_id": n, "name": n, "fabric": "other", "colours": [c]} for n, c in (("Maroon saree with gold border", "maroon"), ("Green peacock saree", "green"), ("Purple checks saree", "purple"))])
OFFER = "ఉన్నాయి అండీ. WhatsApp లో photos పంపమంటారా?"
PAIRS = [
    ("photoలు పంపండి", "ఫోటోలు పంపండి"),
    ("photoలు WhatsApp లో పంపండి", "ఫోటోలు వాట్సాప్ లో పంపండి"),
    ("photoలు రేపు పంపండి", "ఫోటోలు రేపు పంపండి"),
    ("photoలు పంపొద్దు", "ఫోటోలు పంపొద్దు"),
    ("photoಗಳು ಕಳಿಸಿ", "ಫೋಟೋಗಳು ಕಳಿಸಿ"),
    ("photosను పంపండి", "ఫోటోస్‌ను పంపండి"),
    ("photoएं भेजो", "फोटोएं भेजो"),
    ("green colour saree photoలు పంపండి", "గ్రీన్ కలర్ శారీ ఫోటోలు పంపండి"),
    ("sareeల photoలు పంపండి", "శారీల ఫోటోలు పంపండి"),
    ("sareeలు WhatsAppలో పంపండి", "శారీలు వాట్సాప్‌లో పంపండి"),
    ("location పంపండి", "లొకేషన్ పంపండి"),
    ("photoలు పంపండి, location పంపండి", "ఫోటోలు పంపండి, లొకేషన్ పంపండి"),
    ("photoలు పంపండి, appointment book చేయండి", "ఫోటోలు పంపండి, అపాయింట్‌మెంట్ బుక్ చేయండి"),
    ("appointment book చేయండి", "అపాయింట్‌మెంట్ బుక్ చేయండి"),
    ("order చేయాలి", "ఆర్డర్ చేయాలి"),
    ("discount ఉందా", "డిస్కౌంట్ ఉందా"),
    ("photoలు పంపండి మరియు discount ఉందా", "ఫోటోలు పంపండి మరియు డిస్కౌంట్ ఉందా"),
    ("photo ಕಳಿಸಿ, discount ಇದೆಯಾ", "ಫೋಟೋ ಕಳಿಸಿ, ಡಿಸ್ಕೌಂಟ್ ಇದೆಯಾ"),
    ("photo भेजो और location भेजो", "फोटो भेजो और लोकेशन भेजो"),
]

# the words of borrowed_words, back in Latin letters. "ಸಾರಿ" is also "time" ("once")
_LATIN = {form.replace("\u200c", ""): english for english, forms in borrowed_words._BORROWED.items() for form in forms if form != "ಸಾರಿ"} | {"సారీస్": "sarees", "शॉप": "shop"}
_LATIN_RE = re.compile("|".join(sorted(map(re.escape, _LATIN), key=len, reverse=True)))


def latin(text: str) -> str:
    return _LATIN_RE.sub(lambda m: _LATIN[m[0]], text.replace("\u200c", ""))


def decided(text: str, names: cs.Names, ours: str) -> tuple[object, ...]:
    wish, yes = cs.wish(text, names, [ours]), cs.accepts(text, ours, names)
    rest = cs.rest_of(text, names, [ours]) if wish or yes else None
    return wish, yes, photo_claims.names_photos(text), latin(rest).strip("?") if rest else None


@pytest.mark.parametrize(("mixed", "own"), PAIRS)
def test_a_wish_is_the_same_in_both_scripts(mixed: str, own: str) -> None:
    assert decided(mixed, SHOP.names_item, OFFER) == decided(own, SHOP.names_item, OFFER)
    assert sorted(cs.choose([mixed], [], SHOP).photo_ids) == sorted(cs.choose([own], [], SHOP).photo_ids)


@pytest.mark.parametrize(("mixed", "own"), [p for p in PAIRS if ("మరియు" in p[1] or "," in p[1] or " और " in p[1])])
def test_the_second_request_is_lost_in_neither(mixed: str, own: str) -> None:
    assert cs.wish(mixed, SHOP.names_item) == "send" and cs.rest_of(mixed, SHOP.names_item) and cs.rest_of(own, SHOP.names_item)


def test_every_reviewed_sentence_is_decided_the_same_in_latin_letters() -> None:
    rows = [(wishes.REVIEW_SHOPS[kind].names_item, ours, text) for _, _, kind, ours, text in wishes.REVIEW["cases"]]
    rows += [(wishes.SHOPS[kind].names_item, ours, text) for kind, ours, text in [*wishes.SEND, *wishes.NOT_SEND]]
    rows += [(wishes.SHOPS["saree"].names_item, "", text) for text in [*wishes.LATER, *wishes.NOW, *(s[0] for s in wishes.SECOND), *wishes.ONLY_PHOTOS]]
    rows += [(cs._Shop(cast("list[dict[str, Any]]", items)).names_item, "", text) for items, text, *_ in [*turns.NO_COMMA, *turns.PURE]]
    pairs = [(names, ours, text, latin(text)) for names, ours, text in rows if latin(text) != text]
    assert len(pairs) > 250
    assert [(text, mixed) for names, ours, text, mixed in pairs if decided(text, names, ours) != decided(mixed, names, ours)] == []


def test_one_saree_in_kannada_is_not_once() -> None:
    names = SHOP.names_item
    assert not cs.accepts("ಒಂದು saree ಕಳಿಸಿ", "ಇದೆ. ವಾಟ್ಸಾಪ್ ನಲ್ಲಿ ಫೋಟೋಸ್ ಕಳಿಸಲಾ?", names) and cs.accepts("ಒಂದು ಸಾರಿ ಕಳಿಸಿ", "ಇದೆ. ವಾಟ್ಸಾಪ್ ನಲ್ಲಿ ಫೋಟೋಸ್ ಕಳಿಸಲಾ?", names)


@pytest.mark.parametrize("line", ["Photoలు మీ WhatsApp కి వెళతాయి అండీ.", "photoలు ఈ number కి వస్తాయి అండీ.", "Photos आपके WhatsApp पर चले जाएंगे।"])
def test_a_promise_in_mixed_letters_is_still_one(line: str) -> None:
    assert photo_claims.says_they_go(line) or photo_claims.claims(line) == "ours"


# spoken by two computer voices, heard by the new recogniser (26 Dec 2026): in the plain mode and in the mixed one
V4_SHOP = cs._Shop([{"item_id": n, "photo_id": n, "name": n, "fabric": "silk", "colours": [n.split()[0].casefold()]} for n in ("Maroon saree with gold border", "Green peacock saree")])
V4_OFFERS = {
    "te": "అవునండీ, ఉన్నాయి. WhatsApp లో photos పంపమంటారా?", "hi": "जी, है। Photos WhatsApp पर भेज दूँ?", "kn": "ಹೌದು, ಇದೆ. ವಾಟ್ಸಾಪ್ ನಲ್ಲಿ ಫೋಟೋಸ್ ಕಳಿಸಲಾ?", "en": "Yes, we have it. Shall I send photos on WhatsApp?",
}
M, G = "Maroon saree with gold border", "Green peacock saree"
# language, heard, asks for photos at once, a yes to our offer, the photos, another request in the turn
HEARD: list[tuple[str, str, bool, bool, list[str], bool]] = [
    *[(lang, text, True, False, [M], False) for lang, text in (
        ("en", "Please send maroon sari photos on WhatsApp."), ("en", "Please send maroon Siri photos on WhatsApp."),
        ("hi", "मरून साड़ी की फ़ोटो व्हाट्सएप पर भेज दीजिए"), ("hi", "मरून साड़ी की फ़ोटो वॉट्सऐप पर भेज दीजिए"), ("hi", "Maroon साड़ी की photo WhatsApp पर भेज दीजिए।"),
        ("kn", "ಮರೂನ್ ಸೀರೆ ಫೋಟೋಗಳು ವಾಟ್ಸಾಪ್ನಲ್ಲಿ ಕಳಿಸಿ."), ("kn", "Maroon ಸೀರೆ photo-ಗಳು WhatsApp-ನಲ್ಲಿ ಕಳಿಸಿ."),
        ("te", "మెరూన్ సారీ ఫోటోను వాట్సాప్లో పంపండి."), ("te", "మెరూన్ శారీ ఫోటోలు వాట్సాప్ లో పంపండి."), ("te", "Maroon saree photo-ను WhatsApp-లో పంపండి."), ("te", "Maroon saree photos WhatsApp-లో పంపండి."),
        ("te", "Maroon saree-ల photos పంపండి"), ("te", "Maroon saree-లు photo-లు WhatsApp-కి పంపండి"), ("kn", "Maroon saree-ಗಳ photos ಕಳಿಸಿ"),
    )],
    *[(lang, text, True, False, [G], False) for lang, text in (
        ("hi", "ग्रीन कलर की साड़ी की फ़ोटो भेजिए"), ("hi", "Green color की साड़ी की photo भेजिए।"), ("kn", "ಗ್ರೀನ್ ಕಲರ್ ಸೀರೆ ಫೋಟೋ ಕಳಿಸಿ."), ("kn", "Green color ಸೀರೆ photo ಕಳಿಸಿ."),
        ("te", "గ్రీన్ కలర్ శారీస్ ఫోటోలు పంపండి."), ("te", "Green color sarees photos పంపండి."),
    )],
    *[(lang, text, False, True, [G, M], False) for lang, text in (("en", "Yes, please send them."), ("hi", "हाँ भेज दीजिए"), ("kn", "ಹೌದು, ಕಳಿಸಿ."), ("te", "అవునండి, పంపండి."))],
    *[(lang, text, True, False, [G, M], True) for lang, text in (
        ("en", "Send the photos and the location."), ("hi", "फ़ोटो भेजिए और लोकेशन भी भेजिए।"), ("hi", "Photo भेजिए और location भी भेजिए।"), ("kn", "ಫೋಟೋ ಕಳಿಸಿ, ಲೊಕೇಶನ್ ಕೂಡ ಕಳಿಸಿ."), ("kn", "photo ಕಳಿಸಿ, location ಕೂಡ ಕಳಿಸಿ."),
        ("te", "ఫోటోలు పంపండి, లొకేషన్ కూడా పంపండి."), ("te", "ఫోటోలు పంపండి, location కూడా పంపండి."), ("te", "Photos పంపండి, location కూడా పంపండి."),
    )],
    *[(lang, text, False, False, [], False) for lang, text in (
        ("en", "No photos, please."), ("hi", "फ़ोटो नहीं चाहिए"), ("hi", "photo नहीं चाहिए।"), ("kn", "ಫೋಟೋ ಬೇಡ."), ("kn", "Photo ಬೇಡ."), ("te", "ఫోటోలు వద్దండి."),
        ("hi", "Owner से बात करनी है।"), ("kn", "Owner ಜೊತೆ ಮಾತಾಡಬೇಕು."), ("te", "Owner-తో మాట్లాడాలి."), ("te", "ఓనర్తో మాట్లాడాలి."), ("hi", "मुझे call मत कीजिए।"), ("kn", "ನನಗೆ call ಮಾಡಬೇಡಿ."), ("te", "నాకు call చేయకండి."),
    )],
]


@pytest.mark.parametrize(("lang", "text", "asks", "yes", "photos", "more"), HEARD)
def test_what_the_new_recogniser_heard(lang: str, text: str, asks: bool, yes: bool, photos: list[str], more: bool) -> None:
    ours, names = V4_OFFERS[lang], V4_SHOP.names_item
    for said in {text, borrowed_words.without_hyphens(text)}:   # as it comes from the recogniser, and as the call hands it on
        assert cs.wish(said, names) == ("send" if asks else None)
        assert (cs.accepts(said, ours, names) and not asks) == yes
        if photos:
            assert sorted(cs.choose([cs._photos_only(said, names, [])], [], V4_SHOP).photo_ids) == sorted(photos)
            assert bool(cs.rest_of(said, names, [ours])) == more


@pytest.mark.parametrize("text", ["Siri photos", "send this to Siri", "Siri is my name", "maroon Siri", "is Siri there"])
def test_siri_is_a_name_unless_a_colour_and_photos_stand_beside_it(text: str) -> None:
    assert "saree" not in cs._plain(text)
