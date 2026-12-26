"""Two real calls of 26 Dec 2026: "sarees" was written "CRS" and "green sarees" as "beans", and the assistant said yes to both; it set nine o'clock by itself; and it never offered the photo of the saree it had named.
Whether the model follows the two instructions is for scripts/heard_wrong_cases.json (paid); the photo offer is the code's and is held here."""

# ruff: noqa: E501
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from app.conversation import owner_note
from app.conversation.fakes import FakeLlm
from app.telephony import call_samples as cs
from app.telephony import persona
from app.telephony.phone_llm import PhoneLlm
from tests.test_call_samples import FLATS, MENU, PHONE, TILES, Db, item, ready
from tests.test_dv_browser_voice import arun
from tests.test_price_when_asked import call

LANGS = ("te", "hi", "kn", "en")
CASES = json.loads((Path(__file__).resolve().parents[3] / "scripts" / "heard_wrong_cases.json").read_text(encoding="utf-8"))["cases"]
SHOP = [item("Teal Green Checks Saree", "t1", "teal green"), item("Maroon Silk Saree", "t2", "maroon")]
ASK = {language: lines["ask"] for language, lines in cs.LINES.items()}
Turns = list[dict[str, str]]


def pack(offers: list[str]) -> dict[str, Any]:
    return {"notes": "", "faqs": [], "prices": [], "list_names": [{"list": "Offers", "names": offers, "total": len(offers)}]}


# ---- the instructions
@pytest.mark.parametrize("case", CASES, ids=[c["id"] for c in CASES])
def test_every_call_has_both_rules_and_what_the_business_offers(case: dict[str, Any]) -> None:
    prompt = call(case["language"], None, raw=pack(case["offers"]), business="Test Business")[0]
    assert prompt.count(persona.HEARD_WRONG) == 1 and prompt.count(persona.DAY_AND_TIME) == 1 and f"\"{persona.NOT_CAUGHT_SAID[case['language']]}\"" in prompt
    assert f"Offers: {'; '.join(case['offers'])}" in prompt
    if case["want"] in ("sound_alike", "ask"):
        assert case["heard"] not in prompt and case["heard"] in case["turns"][0]["say"], "our own instructions never teach the odd word"


def test_the_cases_are_whole() -> None:
    ids = [c["id"] for c in CASES]
    assert len(set(ids)) == len(ids) and {c["language"] for c in CASES} == set(LANGS)
    assert {c["business"] for c in CASES} >= {"shop", "clinic", "school", "restaurant", "repair", "real_estate"}
    assert {c["want"] for c in CASES} == {"sound_alike", "ask", "other_thing", "offered_as_is", "photo_offer", "ask_time"}


def test_the_rules_are_general_and_short() -> None:
    both = persona.HEARD_WRONG + persona.DAY_AND_TIME
    assert not any(w in both.lower() for w in ("saree", "bean", "crs", "green")) and len(both) < 1100
    assert all(w in persona.HEARD_WRONG for w in ("number", "price", "place", "medicine", "person's name"))
    assert persona.HEARD_WRONG in call("ta", None, raw=pack(["Villa"]))[0], "a language without its own line has the rule"


@pytest.mark.parametrize("language", LANGS)
def test_the_short_question_reaches_the_caller_as_it_is(language: str) -> None:
    _, tts, heard = call(language, None, raw=pack(["Villa"]))
    tts.note_caller("బీన్స్ అన్నీ ఉన్నాయి కదా")
    tts.stream(persona.NOT_CAUGHT_SAID[language], language)
    assert " ".join(heard.said).split() == persona.NOT_CAUGHT_SAID[language].split()


# ---- the photo offer
class Says(FakeLlm):
    def __init__(self, line: str) -> None:
        super().__init__((line,))
        self.asked: list[Turns] = []

    async def stream(self, system: str, messages: Turns, model: str) -> Any:
        self.asked.append([dict(m) for m in messages])
        async for piece in super().stream(system, messages, model):
            yield piece


def talk(*lines: str) -> Turns:
    """Caller, us, caller, us ..."""
    return [{"role": "assistant" if n % 2 else "user", "content": line} for n, line in enumerate(lines)]


async def turn(items: list[dict[str, Any]], language: str, says: str, *lines: str, phone: str | None = PHONE, choice: str = "whatsapp") -> tuple[str, str, Db, PhoneLlm]:
    """What the caller hears after `lines` when the model says `says`, and the last message the model was given."""
    db = Db(items=items)
    db.choice = choice
    samples, _ = await ready(db, phone)
    model = Says(says)
    llm = PhoneLlm(model, "Any Business", lambda: language)
    llm.samples = samples
    out = "".join([p async for p in llm.stream("SYSTEM", talk(*lines), "m")])
    return out.strip(), model.asked[0][-1]["content"] if model.asked else "", db, llm


NAMED = [
    (SHOP, "te", "నేను అంటున్నా గ్రీన్ కలర్ సారీ", "అవునండీ, teal green checks saree ఉంది.", "t1"),
    (FLATS, "en", "Do you have a two BHK flat?", "Yes, we have the 2 BHK Flat Whitefield.", "f1"),
    (MENU, "hi", "चिकन बिरयानी है क्या?", "जी हाँ, Chicken Biryani है।", "m1"),
    (TILES, "kn", "ಸೋಫಾ ಇದೆಯಾ?", "ಹೌದು ರೀ, Sofa Milano ಇದೆ.", "s1"),
]


@arun
async def test_the_photo_of_an_item_just_named_is_offered_and_a_yes_sends_exactly_that() -> None:
    for items, language, asked, answer, photo in NAMED:
        out, _, _, _ = await turn(items, language, answer, asked)
        assert out == f"{answer} {ASK[language]}", language
        _, _, db, _ = await turn(items, language, "x", asked, out, {"te": "అవును", "hi": "हाँ", "kn": "ಸರಿ", "en": "yes"}[language])
        assert [s["photos"] for s in db.sent] == [[photo]], language


@arun
async def test_a_reply_that_asks_something_is_not_given_a_second_question_the_next_one_offers() -> None:
    for items, language, asked, answer, _ in NAMED:
        out, _, _, _ = await turn(items, language, f"{answer} Budget?", asked)
        assert ASK[language] not in out
        _, given, _, _ = await turn(items, language, "Okay.", asked, f"{answer} Budget?", "price?")
        assert owner_note.PHOTO_MARK in given and ASK[language] in given and owner_note.caller_text(given) == "price?"


@arun
async def test_a_price_is_answered_first() -> None:
    out, _, _, _ = await turn(FLATS, "en", "The Villa Sarjapur is ninety lakh.", "What is the price of the villa?")
    assert out == f"The Villa Sarjapur is ninety lakh. {ASK['en']}"


@arun
async def test_never_twice_and_never_after_a_no() -> None:
    items, language, asked, answer, _ = NAMED[1]
    for said, reply in ((f"{answer} {ASK['en']}", "no"), (f"{answer} {ASK['en']}", "which floor?"), (f"{answer} Would you like a photo?", "which floor?"), (f"{answer} Which area?", "no photos please"), (f"{answer} Shall I tell you more?", "no")):
        out, given, _, _ = await turn(items, language, "Villa Sarjapur is there too.", asked, said, reply, )
        if reply != "no" or ASK["en"] in said:
            assert ASK["en"] not in out, (said, reply)
        assert owner_note.PHOTO_MARK not in given, (said, reply)


@arun
async def test_no_offer_when_off_without_a_photo_without_a_number_or_while_a_visit_is_fixed() -> None:
    items, language, asked, answer, _ = NAMED[1]
    for kw in ({"choice": "todo"}, {"phone": None}):
        out, given, _, _ = await turn(items, language, answer, asked, **kw)
        assert ASK["en"] not in out and owner_note.PHOTO_MARK not in given
    for line in ("Yes, we have a duplex in Hebbal.", "We have flats and villas."):
        assert ASK["en"] not in (await turn(items, language, line, asked))[0], line
    without = [{**item("Garden plot", "x"), "photo_id": None}, *FLATS]
    assert ASK["en"] not in (await turn(without, language, "Yes, we have the Garden plot.", "do you have a garden plot?"))[0]
    for theirs, ours in (("I want to come on Monday to see it", answer), (asked, f"{answer} You can come at 11 am."), ("మండే వస్తాను", answer), ("मैं कल आऊँगा", answer), ("ನಾಳೆ ಬರ್ತೀನಿ", answer)):
        assert ASK["en"] not in (await turn(items, language, ours, theirs))[0], theirs


def test_the_note_is_never_spoken_and_never_taken_for_the_callers_words() -> None:
    import asyncio

    given = owner_note.with_photo_offer("which floor?", "2 BHK Flat", ASK["en"])
    assert owner_note.caller_text(given) == "which floor?" and owner_note.caller_text(owner_note.with_photo_offer(owner_note.with_price_check("price?"), "X", "Y?")) == "price?"
    cut: list[int] = []

    async def heard(text: str) -> str:
        async def pieces() -> Any:
            for i in range(0, len(text), 7):
                yield text[i : i + 7]

        return "".join([p async for p in owner_note.unspoken(pieces(), lambda: cut.append(1))])

    assert asyncio.run(heard(given.replace("which floor?", "Second floor."))).strip() == "Second floor." and cut == [1]


def test_the_model_is_told_to_ask_only_when_there_is_a_reason() -> None:
    assert "you may ask once" not in cs.RULE and "only when they speak of photos, or when a note" in cs.RULE
