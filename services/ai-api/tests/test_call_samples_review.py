"""The two reviews of 26 Dec 2026: every sentence the reviewer tried, with the photos that go now and the photos that may go (judged by reading, in te/hi/kn/en). A to-do where a photo was possible is allowed; a wrong photo never."""

# ruff: noqa: E501

from __future__ import annotations

import asyncio
import json
import time
from pathlib import Path
from typing import Any

import pytest

from app.conversation.fakes import FakeLlm
from app.telephony import call_samples as cs
from app.telephony.phone_llm import PhoneLlm
from tests.test_call_samples import Db, ready, reply
from tests.test_call_samples_right_photo import TEAL, shop

REVIEW: dict[str, Any] = json.loads((Path(__file__).parent / "fixtures/call_samples_review.json").read_text(encoding="utf-8"))
ELEPHANT = "Green elephant design saree with red and gold border"
SAREES = shop("Dark blue saree with large gold motif", ELEPHANT, "Purple checks saree with black and gold elephant border", "Red saree with gold box and mango design", TEAL)
PHONES = shop("Samsung Galaxy S24", "Samsung Galaxy S23", "iPhone 15", "iPhone 15 Pro")
SILKS = shop("Banarasi silk saree red", "Banarasi silk saree green", "Uppada saree blue", "Ikat dupatta")
ROOMS = shop("Deluxe room", "Super deluxe room", "Family suite")
FURNITURE = shop("Brown leather sofa with white cushions", "Grey fabric sofa", "Teak dining table", "Queen size bed")
BLUE, RED = SAREES[0]["name"], SAREES[3]["name"]
OFFER = "Shall I send photos on WhatsApp?"


@pytest.mark.parametrize("case", REVIEW["cases"], ids=[c["label"] for c in REVIEW["cases"]])
def test_every_input_of_the_review(case: dict[str, Any]) -> None:
    said = case["before"]
    sent = list(cs.choose(case["turn"], [line for _, line in said], REVIEW["shops"][case["shop"]], tuple(line for who, line in said if who == "a")).photo_ids)
    assert set(sent) <= set(case["right"]), "a wrong photo"
    assert sent == case["photos"]


@pytest.mark.parametrize("items,turn,said,photos", [
    # a refusal alone, or one that is not clear, picks nothing
    (SAREES, "వద్దు", [f"{TEAL}. {OFFER}"], []), (SAREES, "ಬೇಡ, ಬೇರೆ ಫೋಟೋ ಕಳಿಸಿ", [f"{TEAL}. {OFFER}"], []), (SAREES, "नहीं, दूसरी फोटो भेजिए", [f"{TEAL}. {OFFER}"], []), (SAREES, "no don't send green, send photos", [f"{TEAL}. {OFFER}"], []),
    (SAREES, "yes", [OFFER, "red vaddu"], []), (FURNITURE, "సోఫా వద్దు, బెడ్ ఫోటో పంపండి", [], ["Queen size bed"]), (FURNITURE, "सोफा नहीं चाहिए, टेबल की फोटो भेजो", [], ["Teak dining table"]), (FURNITURE, "ಸೋಫಾ ಬೇಡ, ಟೇಬಲ್ ಫೋಟೋ ಕಳಿಸಿ", [], ["Teak dining table"]),
    # our own line says what is there and what is not
    (SAREES, "హా పంపండి", [f"గ్రీన్ లేవు అండీ, రెడ్ ఉన్నాయి. {OFFER}", "గ్రీన్ ఉన్నాయా"], [RED]), (SILKS, "yes", [f"Banarasi is out of stock, Uppada blue is there. {OFFER}", "banarasi"], ["Uppada saree blue"]), (SILKS, "yes", [f"We don't have Ikat now, sorry. {OFFER}", "ikat"], []),
    (SILKS, "yes", [f"We have lehengas also. {OFFER}", "wedding wear"], []), (ROOMS, "yes", [f"Super deluxe room is there. {OFFER}", "rooms?"], ["Super deluxe room"]), (ROOMS, "yes", [f"Deluxe room and family suite are there. {OFFER}", "rooms?"], ["Deluxe room", "Family suite"]),
    # what nobody has, in four languages
    (SILKS, "send lehenga photos", [], []), (SILKS, "లెహంగా ఫోటోలు పంపండి", [], []), (SILKS, "लहंगा की फोटो भेजिए", [], []), (SILKS, "ಲೆಹೆಂಗಾ ಫೋಟೋ ಕಳಿಸಿ", [], []), (ROOMS, "send ac room photos", [], []), (PHONES, "send iphone 14 photo", [], []),
    (SILKS, "बनारसी साड़ी की फोटो भेजिए", [], ["Banarasi silk saree red", "Banarasi silk saree green"]), (SILKS, "ಬನಾರಸಿ ಸೀರೆ ಫೋಟೋ ಕಳಿಸಿ", [], ["Banarasi silk saree red", "Banarasi silk saree green"]),
])
def test_other_shops_and_refusals(items: list[dict[str, Any]], turn: str, said: list[str], photos: list[str]) -> None:
    assert list(cs.choose([turn], said, items, tuple(said[:1])).photo_ids) == photos


@pytest.mark.parametrize("items,turn,history,photos", [
    (SAREES, "yes, send", ["u:green saree", f"a:We have {TEAL}.", "u:no, blue one", f"a:Yes, we have a dark blue saree with gold motif. {OFFER}"], [BLUE]),
    (SAREES, "हाँ भेज दो", [f"a:{TEAL} है।", "u:nahi blue wali", "a:नीली साड़ी है। Photos WhatsApp पर भेज दूँ?"], [BLUE]), (SAREES, "హా పంపండి", [f"a:{TEAL} ఉంది.", "u:వద్దు, బ్లూ చీర ఉందా", "a:బ్లూ చీర ఉంది అండీ. Photos WhatsApp లో పంపమంటారా?"], [BLUE]),
    (SAREES, "yes, send", ["u:do you have green sarees", f"a:Yes, we have a teal green checks saree. {OFFER}"], [TEAL]), (PHONES, "yes, send", ["u:samsung phones?", f"a:We have the S23. {OFFER}"], ["Samsung Galaxy S23"]),
    (SAREES, "ok send me the elephant saree photo", ["u:do you have purple saree", f"a:We have {ELEPHANT}. {OFFER}"], [ELEPHANT]), (SAREES, "no, blue one, send photos", ["u:green", f"a:We have {TEAL}. {OFFER}"], [BLUE]), (PHONES, "send iphone 14 photo", [], None),
])
def test_the_calls_of_the_review_through_the_phone(items: list[dict[str, Any]], turn: str, history: list[str], photos: list[str] | None) -> None:
    async def call() -> tuple[list[Any], list[str]]:
        db = Db(items=items)
        s, notes = await ready(db)
        llm = PhoneLlm(FakeLlm(("x",)), "Shop", lambda: "en")
        llm.samples = s
        await reply(llm, turn, [{"role": "user" if h[0] == "u" else "assistant", "content": h[2:]} for h in history])
        return [m["photos"] for m in db.sent], notes

    assert asyncio.run(call()) == (([photos], []) if photos else ([], ["todo"]))


def test_a_sample_that_is_a_thing_is_no_photo() -> None:
    for text in ("క్లాత్ శాంపుల్ పంపండి", "శాంపుల్ కొరియర్ లో పంపండి", "స్కిన్ శాంపుల్ పంపండి", "పర్ఫ్యూమ్ శాంపుల్ పంపండి", "శాంపుల్ ఇంటికి పంపండి", "कपड़े का सैंपल कूरियर से भेजिए", "ಬಟ್ಟೆ ಸ್ಯಾಂಪಲ್ ಕೊರಿಯರ್ ಮಾಡಿ ಕಳಿಸಿ", "send a cloth sample by courier"):
        assert cs.wish(text) is None, text
    assert cs.wish("శాంపుల్స్ వాట్సాప్ లో పంపండి") == "send" and cs.wish("send photos of skin peel") == "send"


def test_a_large_shop_is_read_once_and_answers_fast() -> None:
    names = [f"{c} {p} saree number {n} with gold border" for n in range(19) for c in ("Green", "Red", "Teal green", "Purple") for p in ("peacock", "mango", "checks", "elephant")][:300]
    whole = cs._Shop(shop(*names))
    ours = "అవునండీ, గ్రీన్ సారీస్ ఉన్నాయి. " + OFFER
    cs.choose(["ఆ వాట్సాప్ లో పంపండి"], [ours, "గ్రీన్ చీర కావాలి"], whole, (ours,))
    began = time.perf_counter()
    for _ in range(5):
        assert len(cs.choose(["ఆ వాట్సాప్ లో పంపండి"], [ours, "గ్రీన్ చీర కావాలి"], whole, (ours,)).photo_ids) == cs.MAX_PHOTOS
    assert (time.perf_counter() - began) / 5 < 0.25   # about 5 ms on a MacBook; wide, for a busy test machine
