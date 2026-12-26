"""26 Dec 2026, a real call: the caller asked for green sarees, the assistant named "Teal green checks saree with purple border", and a PURPLE saree was queued. Which photo goes is decided here (app/telephony/call_samples.py)."""

# ruff: noqa: E501

from __future__ import annotations

from typing import Any

import pytest

from app.conversation.fakes import FakeLlm
from app.telephony import call_samples as cs
from app.telephony.phone_llm import PhoneLlm
from tests.test_call_samples import Db, ready, reply
from tests.test_dv_browser_voice import arun


def shop(*names: str, colours: dict[str, list[str]] | None = None) -> list[dict[str, Any]]:
    return [{"item_id": n, "name": n, "fabric": "other", "colours": (colours or {}).get(n, []), "photo_id": n} for n in names]


TEAL, PURPLE = "Teal green checks saree with purple border", "Purple checks saree with black and gold elephant border"
NAMES = ("Brown Patola design saree with orange border", "Dark blue saree with large gold motif", "Gold saree with maroon triangle design", "Green elephant design saree with red and gold border", "Green peacock design saree with red border",
         "Green saree with pink border and mango design", "Light green and gold saree with brown triangle design", "Maroon and purple saree with blue border", "Olive green checks saree with floral design",
         "Purple and gold saree with dancing figures border", PURPLE, "Red saree with gold box and mango design", TEAL)
GREENS = {n for n in NAMES if "green" in n.lower()}
SAREES = shop(*NAMES)
SAVED = shop(*NAMES, colours={n: ["green"] if n in GREENS else ["purple"] for n in NAMES if n in GREENS or n.startswith("Purple")})
ASK = "నా అక్కడికి వచ్చి చెప్తాను, గ్రీన్ కలర్ చూస్తున్నాను, మీతో ఏమైనా శాంపుల్స్ ఉంటే వాట్సాప్ కి పంపగలరా?"
SAID = "అవునండీ, గ్రీన్ సారీస్ ఉన్నాయి. Teal green checks saree with purple border ఒకటి ఉంది అండీ. Photos WhatsApp లో పంపమంటారా?"
YES = "ఆ వాట్సాప్ లో పంపండి"

FLATS = shop("2 BHK flat Whitefield", "3 BHK flat Whitefield", "Villa Sarjapur with garden", "Commercial plot Hosur")
FURNITURE = shop("Brown leather sofa with white cushions", "Grey fabric sofa", "White wardrobe with brown handles", "Teak dining table")
MENU = shop("Chicken Biryani", "Paneer Tikka", "Veg Biryani", "Biryani", "Green salad")
CLINIC = shop("Dental implant with gold crown", "Teeth whitening", "Hair transplant", "Skin peel")


def got(texts: list[str], context: list[str], items: list[dict[str, Any]], ours: tuple[str, ...] = ()) -> list[str]:
    return list(cs.choose(texts, context, items, ours).photo_ids)


@pytest.mark.parametrize("items", [SAREES, SAVED])
def test_the_call_of_26_december(items: list[dict[str, Any]]) -> None:
    assert cs.wish(ASK) == "send"
    first = got([ASK], [], items)
    assert len(first) == 4 and set(first) <= GREENS
    for context in ([SAID], [SAID, "అదే గ్రీన్ సారీస్."], [SAID, ASK]):
        assert got([YES], context, items, (SAID,)) == [TEAL]
    assert got([YES], ["Photos WhatsApp లో పంపమంటారా?", "అదే గ్రీన్ సారీస్.", SAID], items, ("Photos WhatsApp లో పంపమంటారా?", SAID))[0] in GREENS


@pytest.mark.parametrize("text", [
    ASK.replace("శాంపుల్స్", "శాంపిల్స్"), ASK.replace("శాంపుల్స్", "samples"), "send photos of green sarees", "గ్రీన్ సారీస్ చూస్తున్నాను శాంపిల్స్ వాట్సాప్ కి పంపగలరా", "green sarees chustunnanu meetho emaina samples unte whatsapp ki pampandi",
    "मैं ग्रीन साड़ी देख रही हूँ, आपके पास कुछ सैंपल हों तो भेज दीजिए", "aapke paas green saree ke koi photos ho to bhej dijiye", "ಗ್ರೀನ್ ಸೀರೆ ನೋಡ್ತಿದ್ದೀನಿ, ನಿಮ್ಮ ಹತ್ರ ಏನಾದರೂ ಫೋಟೋಸ್ ಇದ್ದರೆ ಕಳಿಸಿ",
    "I am looking for a green colour saree, if you have any samples please send them on WhatsApp",
])
def test_a_kind_sends_the_matching_ones_up_to_the_limit(text: str) -> None:
    assert cs.wanted(text)
    photos = got([text], [], SAREES)
    assert len(photos) == 4 and set(photos) <= GREENS


@pytest.mark.parametrize("text,main", [("send purple saree photos", "purple"), ("పర్పుల్ చీర ఫోటోలు పంపండి", "purple"), ("पर्पल साड़ी की फोटो भेजिए", "purple"), ("ಪರ್ಪಲ್ ಸೀರೆ ಫೋಟೋ ಕಳಿಸಿ", "purple"), ("send photos of brown sarees", "brown"), ("gold saree photos pampandi", "gold"), ("send red saree photos", "red")])
def test_a_colour_of_the_border_is_not_the_colour_of_the_saree(text: str, main: str) -> None:
    photos = got([text], [], SAREES)
    assert photos and all(p.lower().startswith(main) for p in photos)


@pytest.mark.parametrize("text,photos", [
    ("send photos of green saree with purple border", [TEAL]), ("send the purple border saree photos", [TEAL]), ("send photos of maroon and purple saree", ["Maroon and purple saree with blue border"]),
    ("send orange saree photos", []), ("send pink saree photos", []), ("send black saree photos", []), ("send photos of green patola", []), ("send one photo of green saree", ["Green elephant design saree with red and gold border"]),
])
def test_part_colours_and_what_is_not_there(text: str, photos: list[str]) -> None:
    result = cs.choose([text], [], SAREES)
    assert list(result.photo_ids) == photos and result.asked


def test_the_callers_words_come_before_the_assistants() -> None:
    ours = "Yes, we have sarees with purple border and gold design. Shall I send photos on WhatsApp?"
    assert set(got(["yes, send"], [ours, "do you have red sarees?"], SAREES, (ours,))) == set(), "a yes is a yes to our own line, and that one is not clear"
    assert got(["yes, send"], [ours, "do you have orange sarees?"], SAREES, (ours,)) == [], "none in the colour they asked for: a to-do, never another one"
    offer = "Shall I send photos on WhatsApp?"
    assert got(["yes"], [offer, "the red one please", f"{TEAL} is nice."], SAREES, (offer, f"{TEAL} is nice.")) == ["Red saree with gold box and mango design"], "newer words of the caller win"
    assert got(["send photos of the red one"], [SAID], SAREES, (SAID,)) == ["Red saree with gold box and mango design"]
    assert got(["send photos of green sarees"], [SAID], SAREES, (SAID,))[0] == TEAL, "the one just named comes first"


def test_the_colour_asked_for_a_moment_ago_still_holds() -> None:
    assert set(got(["send me the photos"], ["Yes.", "I want a green saree"], SAREES, ("Yes.",))) <= GREENS
    assert got(["send me the patola photos"], ["Yes.", "I want a green saree"], SAREES, ("Yes.",)) == ["Brown Patola design saree with orange border"], "but newer words are not overruled by it"
    assert got(["send me the patola photos in other colours"], ["Yes.", "I want a green saree"], SAREES, ("Yes.",)) == [], "which other? a to-do"


@pytest.mark.parametrize("items,texts,context,ours,photos", [
    (FLATS, ["yes send"], ["The 3 BHK flat Whitefield is ready. Shall I send photos on WhatsApp?", "2 bhk or 3 bhk"], True, ["3 BHK flat Whitefield"]),
    (FLATS, ["విల్లా ఫోటోలు పంపండి"], [], False, ["Villa Sarjapur with garden"]), (FLATS, ["ಫ್ಲಾಟ್ ಫೋಟೋಸ್ ಕಳಿಸಿ"], [], False, ["2 BHK flat Whitefield", "3 BHK flat Whitefield"]), (FLATS, ["4 bhk ki photo bhejo"], [], False, []),
    (FURNITURE, ["send photos of brown sofas"], [], False, ["Brown leather sofa with white cushions"]), (FURNITURE, ["white sofa photos bhejo"], [], False, []), (FURNITURE, ["send white wardrobe photos"], [], False, ["White wardrobe with brown handles"]),
    (FURNITURE, ["హా పంపండి"], ["Brown leather sofa with white cushions ఉంది అండీ. Photos పంపమంటారా?", "sofa ఉందా"], True, ["Brown leather sofa with white cushions"]),
    (FURNITURE, ["yes"], ["Shall I send photos on WhatsApp?", "సోఫా చూస్తున్నాను"], True, ["Brown leather sofa with white cushions", "Grey fabric sofa"]), (FLATS, ["ప్లాట్ ఫోటోలు పంపండి"], [], False, ["Commercial plot Hosur"]),
    (MENU, ["हाँ भेज दीजिए"], ["हमारे पास Chicken Biryani है। Photos WhatsApp पर भेज दूँ?"], True, ["Chicken Biryani"]), (MENU, ["బిర్యానీ ఫోటోలు పంపండి"], [], False, ["Biryani"]),
    (CLINIC, ["ಹೌದು ಕಳಿಸಿ"], ["Teeth whitening ಇದೆ. ಫೋಟೋಸ್ ವಾಟ್ಸಾಪ್ ನಲ್ಲಿ ಕಳಿಸಲಾ?", "Hair transplant ಬಗ್ಗೆ ಹೇಳಿ"], True, ["Teeth whitening"]), (CLINIC, ["send photos of hair transplant"], [], False, ["Hair transplant"]),
])
def test_every_kind_of_business(items: list[dict[str, Any]], texts: list[str], context: list[str], ours: bool, photos: list[str]) -> None:
    assert got(texts, context, items, tuple(context[:1]) if ours else ()) == photos


@arun
async def test_the_whole_way_through_the_phone() -> None:
    db = Db(items=SAREES)
    s, notes = await ready(db)
    llm = PhoneLlm(FakeLlm(("x",)), "Sri Textiles", lambda: "te")
    llm.samples = s
    await reply(llm, YES, [{"role": "user", "content": "అదే గ్రీన్ సారీస్."}, {"role": "assistant", "content": SAID}])
    assert [m["photos"] for m in db.sent] == [[TEAL]] and notes == []
    asks = "Purple checks saree and red saree are here. Shall I send photos on WhatsApp?"
    await reply(llm, "yes, send", [{"role": "user", "content": "do you have orange sarees"}, {"role": "assistant", "content": asks}])
    assert len(db.sent) == 1 and notes == ["todo"], "not in the colour they asked for: a to-do"


@arun
async def test_a_choice_that_breaks_ends_in_the_to_do_never_in_silence() -> None:
    """The choice runs before the first spoken line: an exception there would leave the caller without a word and the business without the request."""

    def broken(*_args: Any, **_kwargs: Any) -> cs.Choice:
        raise ValueError("x")

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(cs, "choose", broken)
        for language in ("te", "hi", "kn", "en"):
            db = Db(items=SAREES)
            s, notes = await ready(db)
            lines = [line async for line in s.lines(["send photos of green sarees"], [], language)]
            assert lines == [cs.LINES[language]["first"], cs.LINES[language]["todo"]], language
            assert notes == ["todo"] and db.sent == [], language
