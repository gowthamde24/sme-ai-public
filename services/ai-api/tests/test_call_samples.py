"""25 Dec 2026: a caller asks on the phone to see photos, and the assistant puts them on WhatsApp while the call goes on (app/telephony/call_samples.py). The database side is pgTAP 478. Synthetic names and +00 numbers only."""

# ruff: noqa: E501

from __future__ import annotations

import asyncio
import inspect
import logging
import time
import uuid
from typing import Any

import pytest

from app.conversation.fakes import FakeLlm
from app.telephony import call_samples as cs
from app.telephony import promises
from app.telephony.call_back_number import NumberKeeper
from app.telephony.call_session import run_call
from app.telephony.phone_llm import PhoneLlm
from tests.test_call_back_number import NumberStore, inbound_plan
from tests.test_dv_browser_voice import arun, until
from tests.test_ph_call import CALL, TENANT, Call, FakeCallStore, parts_for

PHONE = "+00987650001"


def item(name: str, photo: str, *colours: str, fabric: str | None = None) -> dict[str, Any]:
    return {"item_id": f"i-{photo}", "name": name, "fabric": fabric, "colours": list(colours), "photo_id": photo}


SAREES = [
    item("Kanjivaram Maroon Zari", "p1", "maroon", fabric="kanchi_pattu"), item("Banarasi Green", "p2", "green", fabric="banarasi"), item("Uppada Blue", "p3", "blue", fabric="uppada"),
    item("Kanjivaram Green", "p4", "green", fabric="kanchi_pattu"), item("Pure Cotton Yellow", "p5", "yellow", fabric="pure_cotton"), item("కంజీవరం ఎరుపు", "p6", "red", fabric="kanchi_pattu"),
]
FLATS = [item("2 BHK Flat Whitefield", "f1"), item("3 BHK Flat Whitefield", "f2"), item("Villa Sarjapur", "f3")]
MENU = [item("Chicken Biryani", "m1"), item("Paneer Tikka", "m2"), item("Veg Biryani", "m3")]


# ---- what is a wish to see photos -----------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("text", [
    "Can you send me photos on WhatsApp?", "Please send some samples.", "Send me the pictures of maroon sarees", "I want to see photos of the flats", "can i get some pics", "No, just send me the photos",
    "share the catalogue please", "WhatsApp me the designs", "send me the menu on WhatsApp", "if you don't mind, send me photos", "Could you show me a few samples?", "I want you to send photos",
    "photos pampandi", "naku konni photos pampistara", "saree photos WhatsApp lo pettandi", "ఫోటోలు పంపండి", "కొన్ని శాంపిల్స్ పంపిస్తారా", "నాకు ఫోటోలు కావాలి", "ఫొటోస్ వాట్సాప్ లో పెట్టండి",
    "photo bhejo", "photos bhej dijiye", "फोटो भेज दीजिए", "फ़ोटो भेजिए", "मुझे फोटो चाहिए", "कुछ सैंपल दिखाइए", "photo kalisi", "ಫೋಟೋ ಕಳಿಸಿ", "ಫೋಟೋಸ್ ಕಳುಹಿಸ್ತೀರಾ", "ಸ್ಯಾಂಪಲ್ ತೋರಿಸಿ",
])
def test_a_wish_for_photos_is_heard(text: str) -> None:
    assert cs.wanted(text), text


@pytest.mark.parametrize("text", [
    "I sent you photos yesterday", "I will send you a photo", "can I send you a photo?", "we'll share pictures with you", "don't send photos", "please do not send me any photos", "no need to send photos", "send me the price", "what time do you open?",
    "do you have photos?", "my photo is on your wall, please send it", "email me the photos", "send the photos to my husband's number", "send the photos to another number", "do you take photos? I need someone to take photos",
    "photos vaddu", "photos pampinchanu", "నేను ఫోటోలు పంపాను", "ఫోటోలు పంపకండి", "ఫోటోలు వద్దు", "photo mat bhejo", "मैंने फोटो भेजा था", "मैं फोटो भेज रहा हूँ", "फोटो मत भेजो", "ಫೋಟೋ ಬೇಡ", "ನಾನು ಫೋಟೋ ಕಳಿಸ್ತೀನಿ", "", "yes",
    "I want to see the shop", "send someone home", "I want a sample piece of the cloth",
    "I want to see samples at the shop", "I need to get my saree from the photo", "why did you send me photos", "do you want me to send photos?", "I want photos printed", "photo pettina saree kavali", "what is the price of the one in the photo you sent", "मुझे फोटो मिल गई", "ಫೋಟೋ ನೋಡಿ ಹೇಳ್ತೀನಿ",
])
def test_anything_else_is_left_to_the_model(text: str) -> None:
    assert not cs.wanted(text), text


def test_a_plain_yes_counts_only_after_our_own_offer() -> None:
    assert cs.accepts("yes please", "Shall I send you photos on WhatsApp?")
    assert cs.accepts("అవును", "ఫోటోలు WhatsApp లో పంపమంటారా?")
    assert not cs.accepts("yes", "Shall I book a visit for Saturday?") and not cs.accepts("no", "Shall I send you photos on WhatsApp?") and not cs.accepts("yes", "I am sending the photos now.")


@pytest.mark.parametrize("text,rest", [
    ("can you send me the photos of flats on whatsapp and what is the price", "what is the price?"), ("photos pampandi, price entha?", "price entha?"), ("Send photos. What time do you open?", "What time do you open?"),
    ("ఫోటోలు పంపండి, ధర ఎంత?", "ధర ఎంత?"), ("send me photos of maroon and green sarees", None), ("send me photos", None),
])
def test_what_else_was_asked_is_not_lost(text: str, rest: str | None) -> None:
    assert cs.beside(text) == rest


# ---- which photos ---------------------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("text,items,photos", [
    ("send me photos", SAREES, ["p1", "p2", "p3", "p4"]),
    ("send me two photos", SAREES, ["p1", "p2"]),
    ("photos of kanjivaram sarees please", SAREES, ["p1", "p4", "p6"]),
    ("send photos of kanjeevaram in green", SAREES, ["p4"]),
    ("ఆకుపచ్చ చీర ఫోటోలు పంపండి", SAREES, ["p2", "p4"]),
    ("కంజీవరంలో ఫోటోలు పంపండి", SAREES, ["p1", "p4", "p6"]),
    ("पीली साड़ी की फोटो भेजिए", SAREES, ["p5"]),
    ("silk saree photos pampandi", SAREES, ["p1", "p2", "p3", "p4"]),
    ("ఫోటోలు పంపండి, పట్టు చీరలు", SAREES, ["p1", "p2", "p3", "p4"]),
    ("కాటన్ చీర ఫోటోలు పంపండి", SAREES, ["p5"]),
    ("send photos of green, not maroon", SAREES, ["p2", "p4"]),
    ("send photos of the 3 bhk", FLATS, ["f2"]),
    ("send photos of the two bhk flat", FLATS, ["f1"]),
    ("photos of flats", FLATS, ["f1", "f2"]),
    ("send me the menu photos on WhatsApp", MENU, ["m1", "m2", "m3"]),
    ("बिरयानी की फोटो भेजिए", MENU, ["m1", "m3"]),
    ("మంచి ఫోటోలు పంపండి", SAREES, ["p1", "p2", "p3", "p4"]),
    ("నాకు కొత్త డిజైన్ల ఫోటోలు పంపండి", SAREES, ["p1", "p2", "p3", "p4"]),
    ("नई डिज़ाइन की फोटो भेजिए", SAREES, ["p1", "p2", "p3", "p4"]),
    ("ಹೊಸ ಫೋಟೋಸ್ ಕಳಿಸಿ", SAREES, ["p1", "p2", "p3", "p4"]),
    ("send photos for my daughter's wedding", SAREES, ["p1", "p2", "p3", "p4"]),
])
def test_the_photos_follow_the_callers_words(text: str, items: list[dict[str, Any]], photos: list[str]) -> None:
    assert list(cs.choose([text], [], items).photo_ids) == photos


@pytest.mark.parametrize("text,items,asked", [
    ("send photos of patola sarees", SAREES, "patola"), ("send purple saree photos", SAREES, "purple"), ("photos of maroon banarasi", SAREES, "maroon banarasi"), ("send photos of the 4 bhk", FLATS, "4 bhk"),
    ("ఊదా రంగు చీర ఫోటోలు పంపండి", SAREES, "purple"), ("green patola photos bhejo", SAREES, "green patola"),
])
def test_what_is_not_found_is_never_replaced_by_something_else(text: str, items: list[dict[str, Any]], asked: str) -> None:
    got = cs.choose([text], [], items)
    assert got.photo_ids == () and got.asked == asked


def test_send_photos_of_that_looks_at_what_was_spoken_about() -> None:
    assert list(cs.choose(["please send the photo"], ["We have Banarasi Green in stock.", "what about banarasi?"], SAREES).photo_ids) == ["p2"]
    assert list(cs.choose(["send photos"], ["We open at nine.", "what time do you open?"], SAREES).photo_ids) == ["p1", "p2", "p3", "p4"]


def test_the_note_for_the_shop_holds_no_number_and_stays_short() -> None:
    got = cs.choose(["send photos of patola 9876543210 " + "abcdefghij " * 20], [], SAREES)
    assert got.photo_ids == () and len(got.asked) <= 60 and "98765" not in got.asked


# ---- the lines ------------------------------------------------------------------------------------------------------------------------------------
def test_every_line_is_there_in_four_languages_and_none_says_sent_or_promises_a_call() -> None:
    assert set(cs.LINES) == {"en", "te", "hi", "kn"}
    for language, lines in cs.LINES.items():
        assert set(lines) == set(cs.LINES["en"]), language
        for name, line in lines.items():
            assert not promises.follow_up_promised([line]), (language, name)
            assert not any(w in line.lower() for w in ("have sent", "i sent", "been sent", "పంపాను", "पंपించాను", "भेज दी", "भेज दिए", "ಕಳಿಸಿದ್ದೇನೆ", "ಕಳಿಸಿದೆ", "₹", "price")), (language, name)
            assert not any(w in line.lower() for w in ("don't have", "do not have", "not available")), (language, name)
    assert not any("a" <= ch.lower() <= "z" for line in cs.LINES["kn"].values() for ch in line), "Kannada lines are in Kannada letters only"
    assert not any("a" <= ch.lower() <= "z" for ch in cs.INTRO["kn"])


# ---- one ask, through the object ------------------------------------------------------------------------------------------------------------------
class Db:
    """What the phone server's two database calls would answer."""

    def __init__(self, choice: str = "whatsapp", items: list[dict[str, Any]] | None = None, outcomes: tuple[str, ...] = ("sending",), reason: str | None = None, slow: float = 0, boom: bool = False, starts: bool | None = None) -> None:
        self.choice, self.items, self.outcomes, self.reason, self.slow, self.boom = choice, SAREES if items is None else items, list(outcomes), reason, slow, boom
        self.starts = starts
        self.sent: list[dict[str, Any]] = []
        self.reads = 0

    def call_samples(self, tenant_id: uuid.UUID) -> dict[str, Any]:
        self.reads += 1
        return {"samples": self.choice, "items": self.items if self.choice == "whatsapp" else []} | ({} if self.starts is None else {"starts": self.starts})

    def send_call_samples(self, tenant_id: uuid.UUID, call_id: uuid.UUID, phone: str, keys: dict[str, Any], also: dict[str, Any], photo_ids: list[str], intro: str, language: str) -> dict[str, Any]:
        time.sleep(self.slow)
        if self.boom:
            raise RuntimeError(f"down for {phone}")
        self.sent.append({"call": call_id, "phone": phone, "photos": photo_ids, "language": language, "intro": intro})
        return {"outcome": self.outcomes.pop(0) if len(self.outcomes) > 1 else self.outcomes[0], "reason": self.reason}


def keys(_phone: str) -> tuple[dict[str, Any], dict[str, Any]]:
    return {"version": 1, "phone": "ab" * 32}, {}


async def ready(db: Db, phone: str | None = PHONE, todo: bool = True) -> tuple[cs.CallSamples, list[str]]:
    notes: list[str] = []
    s = cs.CallSamples(db, TENANT, phone, keys)

    async def call_id() -> uuid.UUID:
        return CALL

    async def write() -> bool:
        notes.append("todo")
        return todo

    s.begin(call_id, write)
    await s.loaded()
    return s, notes


async def said(s: cs.CallSamples, text: str = "send me photos of the green banarasi", language: str = "en") -> list[str]:
    return [line async for line in s.lines([text], [], language)]


@arun
async def test_the_first_line_comes_before_the_database_and_claims_nothing() -> None:
    s, notes = await ready(Db(slow=0.3))
    lines = s.lines(["send me photos"], [], "en")
    began = time.monotonic()
    first = await anext(lines)
    assert first == cs.LINES["en"]["first"] and time.monotonic() - began < 0.1
    assert await anext(lines) == cs.LINES["en"]["sending"] and notes == []


@arun
async def test_each_answer_of_the_database_has_its_own_true_line() -> None:
    for outcome in ("sending", "later", "greeting", "greeting_later", "greeted", "held"):
        s, notes = await ready(Db(outcomes=(outcome,)))
        assert (await said(s))[1] == cs.LINES["en"][outcome] and notes == [], outcome


@arun
async def test_a_refusal_becomes_a_to_do_and_is_never_called_sent() -> None:
    for reason in ("stopped", "not_customer", "not_connected", "first_message_not_approved", "daily_limit", "no_mobile", "failed", "cannot_start"):
        s, notes = await ready(Db(outcomes=("no",), reason=reason))
        assert (await said(s))[1] == cs.LINES["en"]["todo"] and notes == ["todo"] and s.asked_for == "green banarasi", reason
    s, notes = await ready(Db(outcomes=("no",)), todo=False)
    assert (await said(s))[1] == cs.LINES["en"]["cannot"], "a to-do that was not written is not claimed"


@arun
async def test_a_database_that_fails_is_never_called_sent() -> None:
    s, notes = await ready(Db(boom=True))
    assert (await said(s))[1] == cs.LINES["en"]["todo"] and notes == ["todo"]


def test_a_failure_never_logs_the_number(caplog: pytest.LogCaptureFixture) -> None:
    async def go() -> None:
        s, _ = await ready(Db(boom=True))
        await said(s)

    with caplog.at_level(logging.INFO):
        asyncio.run(go())
    assert "call_samples not_sent why=RuntimeError" in caplog.text and PHONE[3:] not in caplog.text


@arun
async def test_a_slow_database_is_never_called_sent_and_a_late_refusal_is_still_a_to_do() -> None:
    before, cs.SEND_WAIT_S = cs.SEND_WAIT_S, 0.05
    try:
        s, notes = await ready(Db(outcomes=("no",), slow=0.3))
        assert (await said(s))[1] == cs.LINES["en"]["slow"] and notes == []
        await s.settle()
        assert notes == ["todo"] and s.asked_for == "green banarasi"
    finally:
        cs.SEND_WAIT_S = before


@arun
async def test_what_is_not_found_is_a_to_do_with_their_words_and_nothing_is_sent() -> None:
    db = Db()
    s, notes = await ready(db)
    assert (await said(s, "send photos of patola sarees"))[1] == cs.LINES["en"]["noted"]
    assert db.sent == [] and notes == ["todo"] and s.asked_for == "patola"


@arun
async def test_a_hidden_number_gets_no_promise_and_no_message() -> None:
    db = Db()
    s, notes = await ready(db, phone=None)
    assert await said(s) == [cs.LINES["en"]["hidden"]] and db.sent == [] and notes == []


@arun
async def test_asked_twice() -> None:
    s, _ = await ready(Db(outcomes=("sending", "already")))
    await said(s)
    assert (await said(s))[1] == cs.LINES["en"]["already"]
    s, _ = await ready(Db(outcomes=("greeting", "already")))
    await said(s)
    assert (await said(s))[1] == cs.LINES["en"]["greeted"], "the photos wait for their answer: not on their way"


@arun
async def test_a_shop_that_chose_a_to_do_is_not_on_at_all() -> None:
    db = Db(choice="todo")
    s, _ = await ready(db)
    assert not s.on and s.asked(["send me photos"], "", "en") is None
    s2, _ = await ready(Db())
    assert s2.on and s2.asked(["send me photos"], "", "en") == "send me photos" and s2.asked(["send me photos"], "", "ta") is None, "only in the four languages it can speak"


# ---- in the phone's own reply order ---------------------------------------------------------------------------------------------------------------
async def reply(llm: PhoneLlm, text: str, history: list[dict[str, str]] | None = None) -> str:
    return "".join([p async for p in llm.stream("SYSTEM", [*(history or []), {"role": "user", "content": text}], "m")])


class Recording(FakeLlm):
    def __init__(self) -> None:
        super().__init__(("It costs nine hundred. ",))
        self.asked: list[tuple[str, list[dict[str, str]]]] = []

    async def stream(self, system: str, messages: list[dict[str, str]], model: str) -> Any:
        self.asked.append((system, [dict(m) for m in messages]))
        async for piece in super().stream(system, messages, model):
            yield piece


@arun
async def test_with_the_switch_off_or_a_to_do_the_model_gets_exactly_what_it_got_before() -> None:
    turns = ["send me photos of the green banarasi", "are you a robot? send me photos", "what time do you open?", "please do not call me again", "let me talk to a person", "yes"]
    history = [{"role": "assistant", "content": "Shall I send you photos on WhatsApp?"}]
    todo, _ = await ready(Db(choice="todo"))
    for text in turns:
        out = []
        for samples in (None, todo):
            model = Recording()
            llm = PhoneLlm(model, "Sri Textiles", lambda: "en")
            if samples is not None:
                llm.samples = samples
            out.append((await reply(llm, text, history), model.asked, llm.counts()))
        assert out[0] == out[1], text
        assert all(system == "SYSTEM" for system, _ in out[0][1])


@arun
async def test_the_code_answers_the_wish_and_the_model_answers_the_rest() -> None:
    db = Db()
    s, _ = await ready(db)
    model = Recording()
    llm = PhoneLlm(model, "Sri Textiles", lambda: "en")
    llm.samples = s
    coded: list[str] = []
    llm.code_says = coded.append
    out = await reply(llm, "Send me photos of the green banarasi. What is the price?")
    assert out.startswith(cs.LINES["en"]["first"]) and cs.LINES["en"]["sending"] in out and "nine hundred" in out
    assert model.asked[0][1][-1]["content"].strip().lower() == "what is the price?" and cs.RULE in model.asked[0][0]
    assert coded[:2] == [cs.LINES["en"]["first"], cs.LINES["en"]["sending"]] and db.sent[0]["photos"] == ["p2"]
    model.asked.clear()
    assert await reply(llm, "send me photos") and model.asked == [], "nothing else was asked: the model is not"


@arun
async def test_do_not_call_and_a_person_come_before_photos() -> None:
    db = Db()
    s, _ = await ready(db)
    for text in ("do not call me again, and send me photos", "let me talk to a person, send me photos"):
        llm = PhoneLlm(Recording(), "Sri Textiles", lambda: "en")
        llm.samples = s
        await reply(llm, text)
    assert db.sent == []


# ---- want first asks, and "sample" and "photo" that are something else (the review of 25 Dec 2026) ------------------------------------------------------
@pytest.mark.parametrize("text", ["I want to see photos of the flats", "can i get some pics", "నాకు ఫోటోలు కావాలి", "मुझे फोटो चाहिए", "ನನಗೆ ಫೋಟೋ ಬೇಕು", "can I have photos of the sofa", "naku photos kavali"])
def test_only_wanting_photos_is_asked_back_first(text: str) -> None:
    assert cs.wish(text) == "ask", text


@pytest.mark.parametrize("text", ["send me photos", "I want photos on WhatsApp", "Please send some samples.", "samples on WhatsApp kavali", "show me photos of the dining table", "ఫోటోలు పంపండి", "फोटो भेज दीजिए", "ಸ್ಯಾಂಪಲ್ ತೋರಿಸಿ", "send me photos of your photo frames"])
def test_a_word_of_sending_or_whatsapp_sends(text: str) -> None:
    assert cs.wish(text) == "send", text


@pytest.mark.parametrize("text", [
    "I want sample collection at home", "can you send someone to collect the blood sample", "please send someone for sample collection", "I need to give a urine sample", "send me the blood sample report", "I want a sample", "do you test water samples, I need one tested",
    "బ్లడ్ శాంపిల్ కోసం ఎవరినైనా పంపండి", "ఇంటికి వచ్చి శాంపిల్ కలెక్షన్ కావాలి", "ब्लड सैंपल लेने किसी को भेजिए", "घर से सैंपल कलेक्शन चाहिए", "ಬ್ಲಡ್ ಸ್ಯಾಂಪಲ್ ತಗೊಂಡು ಹೋಗೋಕೆ ಯಾರನ್ನಾದ್ರೂ ಕಳಿಸಿ",
    "can you show me the sample flat", "send me the sample papers for class ten",
    "I want a photo frame", "send me a photo frame", "I need passport size photos", "I want passport photo", "I want a wedding album", "I need a photo album for my daughter", "I want a photo shoot", "ఫోటో ఫ్రేమ్ కావాలి", "పాస్‌పోర్ట్ సైజ్ ఫోటోలు కావాలి",
    "फोटो फ्रेम चाहिए", "पासपोर्ट साइज फोटो चाहिए", "ಫೋಟೋ ಫ್ರೇಮ್ ಬೇಕು", "ಪಾಸ್‌ಪೋರ್ಟ್ ಸೈಜ್ ಫೋಟೋ ಬೇಕು",
])
def test_a_sample_a_lab_takes_and_a_thing_made_of_photos_are_no_wish(text: str) -> None:
    assert cs.wish(text) is None, text


@pytest.mark.parametrize("text", ["yes", "Yes, the 3 BHK one", "ok send", "yes, and how much is it?", "అవును", "हाँ भेज दीजिए", "ಸರಿ"])
def test_a_yes_to_our_question_counts_with_more_behind_it(text: str) -> None:
    for language in cs.LINES:
        for key in ("ask", "not_yet"):
            assert cs.accepts(text, cs.LINES[language][key]), (language, key)
    assert not cs.accepts(text, "Shall I book a visit?")


def test_a_no_to_our_question_sends_nothing() -> None:
    assert not any(cs.accepts(t, cs.LINES["en"]["ask"]) for t in ("no", "no need", "yes but don't send now", "వద్దు", "नहीं", "ಬೇಡ", "What time do you open?"))


TILES = [item("Sofa Milano", "s1", "grey"), item("Dining Table Oak", "s2", "brown")]


@arun
async def test_any_business_asks_first_and_sends_what_was_meant() -> None:
    """A builder, a restaurant and a furniture shop: "I want to see ..." is asked back, the yes sends the items named before."""
    for items, want, photo in ((FLATS, "I want to see photos of the 3 BHK flat", "f2"), (MENU, "I want to see photos of the paneer tikka", "m2"), (TILES, "can I get photos of the dining table", "s2")):
        db = Db(items=items)
        s, notes = await ready(db)
        model = Recording()
        llm = PhoneLlm(model, "Any Business", lambda: "en")
        llm.samples = s
        first = (await reply(llm, want)).strip()
        assert first == cs.LINES["en"]["ask"] and db.sent == [] and model.asked == []
        out = await reply(llm, "yes please", [{"role": "user", "content": want}, {"role": "assistant", "content": first}])
        assert cs.LINES["en"]["sending"] in out and [x["photos"] for x in db.sent] == [[photo]] and notes == []


@arun
async def test_a_yes_with_a_question_gets_both() -> None:
    db = Db(items=MENU)
    s, _ = await ready(db)
    model = Recording()
    llm = PhoneLlm(model, "Any Business", lambda: "en")
    llm.samples = s
    out = await reply(llm, "yes, and how much is it?", [{"role": "user", "content": "I want photos of the veg biryani"}, {"role": "assistant", "content": cs.LINES["en"]["ask"]}])
    assert cs.LINES["en"]["sending"] in out and "nine hundred" in out and "how much" in model.asked[0][1][-1]["content"] and db.sent[0]["photos"] == ["m3"]


@arun
async def test_a_business_without_photos_offers_nothing_and_its_call_is_the_usual_one() -> None:
    """A lab, a clinic, a school, a repair service: WhatsApp was chosen, but nothing is published. The model gets the same words as with no switch at all, for every sentence."""
    lists: list[list[dict[str, Any]]] = [[], [{"item_id": "x", "name": "Blood test at home", "fabric": None, "colours": [], "photo_id": None}]]
    for items in lists:
        empty, _ = await ready(Db(items=items))
        assert not empty.on and empty.state("en") is None
        for text in ("I want sample collection at home", "send me photos", "send someone to collect the sample", "what are your timings?"):
            seen = []
            for samples in (None, empty):
                model = Recording()
                llm = PhoneLlm(model, "City Lab", lambda: "en")
                llm.samples = samples
                seen.append((await reply(llm, text), model.asked))
            assert seen[0] == seen[1] and "PHOTOS" not in seen[0][1][0][0], text


@arun
async def test_a_lab_that_shows_photos_still_understands_a_blood_sample() -> None:
    db = Db(items=[item("Reception and waiting room", "l1")])
    s, _ = await ready(db)
    model = Recording()
    llm = PhoneLlm(model, "City Lab", lambda: "en")
    llm.samples = s
    await reply(llm, "please send someone home to collect the blood sample")
    assert db.sent == [] and len(model.asked) == 1


@arun
async def test_have_you_sent_it_gets_the_real_state() -> None:
    history = [{"role": "user", "content": "photos of the flats please"}, {"role": "assistant", "content": "One moment."}]
    for outcome, line in (("sending", "already"), ("later", "later"), ("greeting", "greeted"), ("held", "held"), ("no", "todo")):
        s, _ = await ready(Db(items=FLATS, outcomes=(outcome,)))
        llm = PhoneLlm(Recording(), "Any Business", lambda: "en")
        llm.samples = s
        llm.photo_line = lambda language, s=s: s.state(language) or ""
        assert (await reply(llm, "did the photos come?", history)).strip() == cs.LINES["en"]["not_yet"], outcome
        await said(s, "send photos of the villa")
        assert (await reply(llm, "Have you sent it?", history)).strip() == cs.LINES["en"][line], outcome


# ---- the first message was refused (26 Dec 2026, migration 20261231998841) ------------------------------------------------------------------------
@arun
async def test_a_business_whose_first_messages_are_refused_offers_and_promises_nothing_on_whatsapp() -> None:
    for language, text in (("en", "I want to see photos of the villa"), ("te", "villa ఫోటోలు పంపండి"), ("hi", "villa की फोटो भेजिए"), ("kn", "villa ಫೋಟೋ ಕಳಿಸಿ")):
        model = Recording()
        s, notes = await ready(Db(items=FLATS, outcomes=("no",), reason="cannot_start", starts=False))
        llm = PhoneLlm(model, "Any Business", lambda language=language: language)  # type: ignore[misc]
        llm.samples = s
        out = await reply(llm, text)
        lines = cs.LINES[language]
        assert lines["todo"] in out and notes == ["todo"], language
        assert not any(lines[k] in out for k in ("ask", "greeting", "greeted", "sending", "not_yet")), language
        assert s.state(language) == lines["todo"]


@arun
async def test_such_a_business_is_not_offered_by_the_model_either() -> None:
    for starts, offers in ((False, False), (True, True), (None, True)):
        model = Recording()
        s, _ = await ready(Db(items=FLATS, starts=starts))
        llm = PhoneLlm(model, "Any Business", lambda: "en")
        llm.samples = s
        await reply(llm, "what time do you open?")
        assert ("may ask once whether they want photos" in model.asked[0][0]) is offers and ("Never offer photos on WhatsApp" in model.asked[0][0]) is not offers
        assert all(("?" in str(s.state(language))) is offers for language in cs.LINES), "have you sent them?: no offer behind the honest answer"
        assert all(str(s.state(language)) and cs.LINES[language]["not_yet"].startswith(str(s.state(language))) for language in cs.LINES)


@arun
async def test_someone_inside_their_24_hours_still_gets_the_photos_then() -> None:
    db = Db(items=FLATS, starts=False)
    s, notes = await ready(db)
    assert (await said(s, "send photos of the villa"))[1] == cs.LINES["en"]["sending"] and len(db.sent) == 1 and notes == []


@arun
async def test_a_whole_call_after_a_refused_first_message_leaves_the_to_do_with_the_words_and_the_number() -> None:
    out, store, numbers = await one_call(Db(outcomes=("no",), reason="cannot_start", starts=False))
    assert store.follow_ups == ["question"] and {n for _, n, _ in numbers.kept} == {PHONE} and out.captured["samples_asked"] == "green banarasi"
    heard = " ".join(t["text"] for t in out.transcript if t["who"] == "assistant")
    assert cs.LINES["en"]["todo"] in heard and "reply" not in heard.lower() and "message" not in heard.lower()


def test_no_line_the_caller_hears_and_no_instruction_names_a_kind_of_business() -> None:
    words = " ".join([*(line for lines in cs.LINES.values() for line in lines.values()), *cs.INTRO.values(), cs.RULE, cs.RULE_NO_OFFER]).lower()
    assert not [w for w in ("shop", "saree", "sari", "silk", "cloth", "షాప్", "చీర", "दुकान", "साड़ी", "ಶಾಪ್", "ಅಂಗಡಿ", "ಸೀರೆ") if w in words]


# ---- through a whole call -------------------------------------------------------------------------------------------------------------------------
class Store(FakeCallStore):
    def __init__(self) -> None:
        super().__init__()
        self.follow_ups: list[str] = []

    def record_follow_up(self, call_id: uuid.UUID, why: str) -> bool:
        self.follow_ups.append(why)
        return True


async def one_call(db: Db, text: str = "send me photos of the green banarasi") -> tuple[Any, Store, NumberStore]:
    numbers, store = NumberStore(), Store()
    keeper = NumberKeeper(numbers, TENANT, PHONE)
    call = await Call(parts_for(text), inbound_plan(PHONE), store, number_keeper=keeper, samples=cs.CallSamples(db, TENANT, PHONE, keys)).start()
    await call.after_opening()
    await call.say()
    await until(lambda: sum(1 for t in call.line.transcript if t["who"] == "assistant") >= 2, 5)
    await call.sim.hang_up()
    return await call.result(), store, numbers


@arun
async def test_a_whole_call_sends_and_says_so() -> None:
    db = Db()
    out, store, numbers = await one_call(db)
    assert [s["photos"] for s in db.sent] == [["p2"]] and db.sent[0]["phone"] == PHONE and db.sent[0]["call"] == CALL
    assert any(cs.LINES["en"]["sending"] in t["text"] for t in out.transcript) and numbers.kept == [] and store.follow_ups == []


@arun
async def test_a_whole_call_that_cannot_send_leaves_a_to_do_with_the_words_and_the_number() -> None:
    db = Db(outcomes=("no",), reason="not_connected")
    out, store, numbers = await one_call(db)
    assert store.follow_ups == ["question"] and {n for _, n, _ in numbers.kept} == {PHONE}
    assert out.captured["samples_asked"] == "green banarasi" and out.captured["follow_up"] == "question"
    assert not any(cs.LINES["en"]["sending"] in t["text"] for t in out.transcript)


# ---- the switch -----------------------------------------------------------------------------------------------------------------------------------
def test_the_switch_is_off_by_default_and_the_service_makes_nothing_then() -> None:
    from app.config import Settings
    from app.telephony import inbound_routes

    assert Settings.model_fields["call_samples"].default is False
    assert inbound_routes.InboundService.__dataclass_fields__["call_samples"].default is False
    assert "samples" in inspect.signature(run_call).parameters

    class S:
        call_samples, key_ring, store = False, None, None

    assert inbound_routes._samples_for(S(), TENANT, PHONE, True) is None  # type: ignore[arg-type]
    S.call_samples = True
    assert inbound_routes._samples_for(S(), TENANT, PHONE, False) is None, "an AI employee that may not send media"  # type: ignore[arg-type]
    assert inbound_routes._samples_for(S(), TENANT, PHONE, True) is not None  # type: ignore[arg-type]


def test_nothing_waits_for_the_reading_of_the_choice() -> None:
    async def go() -> None:
        class Slow(Db):
            def call_samples(self, tenant_id: uuid.UUID) -> dict[str, Any]:
                time.sleep(0.3)
                return super().call_samples(tenant_id)

        s = cs.CallSamples(Slow(), TENANT, PHONE, keys)

        async def call_id() -> uuid.UUID:
            return CALL

        async def write() -> bool:
            return True

        s.begin(call_id, write)
        assert not s.on and s.asked(["send me photos"], "", "en") is None, "not read yet: the call goes on as it always did"
        await s.loaded()
        assert s.on

    asyncio.run(go())


@arun
async def test_a_whole_call_of_a_shop_that_chose_a_to_do_is_the_call_of_today() -> None:
    """The coordinator's remark 3: with CALL_SAMPLES on and the choice "todo", and with the switch off, the same words are said, the same is asked of the model and the same is written."""
    seen = []
    for samples in (None, cs.CallSamples(Db(choice="todo"), TENANT, PHONE, keys)):
        numbers, store, model = NumberStore(), Store(), Recording()
        call = await Call(parts_for("send me photos of the green banarasi", llm=model), inbound_plan(PHONE), store, number_keeper=NumberKeeper(numbers, TENANT, PHONE), samples=samples).start()
        await call.after_opening()
        await call.say()
        await until(lambda c=call: sum(1 for t in c.line.transcript if t["who"] == "assistant") >= 2, 5)  # type: ignore[misc]
        await call.sim.hang_up()
        out = await call.result()
        seen.append(([(t["who"], t["text"]) for t in out.transcript], out.captured, model.asked, store.follow_ups, numbers.kept))
    assert seen[0] == seen[1] and len(seen[0][2]) == 1
