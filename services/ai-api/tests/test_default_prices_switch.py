"""The switch "Answer prices" of the main assistant works on calls (25 Dec 2026), "off" leaves no small or bare amount and no amount in the opening line, and a school may tell its general fees but never one child's account. Made-up businesses."""

# ruff: noqa: E501
from __future__ import annotations

import asyncio
import uuid
from dataclasses import replace
from types import SimpleNamespace
from typing import Any

import pytest

from app.employees import apply
from app.talk_training import routes as tt
from app.talk_training.guard import CHILD_ACCOUNT_SAFE, PRICE_SAFE
from app.telephony import fact_pack, inbound_routes, persona, spoken_amounts
from tests.test_practice_language import PACK, _practise
from tests.test_price_when_asked import ASKED, CLINIC, NO_PRICE, RECEPTIONIST, SAID, Heard, call

LANGUAGES = ["en", "te", "hi", "kn"]
MAIN = {**RECEPTIONIST, "persona_in": "my_assistant"}


def row(pack: str | None, prices: Any = "missing") -> dict[str, Any]:
    out: dict[str, Any] = {"pack_id": pack, "choices": {}}
    if prices != "missing":
        out["may_answer_prices"] = prices
    return out


def answered(sound: Any, language: str = "en", employee: dict[str, Any] | None = None, training: dict[str, Any] | None = None, raw: dict[str, Any] | None = CLINIC) -> tuple[str, Any, Heard, Any]:
    """A call as the server builds it: gather_call_inputs over the phone door's rows, then the one builder calls and rehearsals share."""
    def none(*args: Any, **kwargs: Any) -> Any:
        return None

    class Store:
        def __getattr__(self, name: str) -> Any:
            return {"call_sound": lambda *a, **k: sound, "fact_pack": lambda *a, **k: raw, "talk_training": lambda *a, **k: training}.get(name, none)

    service: Any = SimpleNamespace(store=Store(), language="te", employees_on=False, monitor_allowed=False, llm_choice="haiku", first_token_s=1.0, recording_notice=False)
    inputs = asyncio.run(inbound_routes.gather_call_inputs(service, uuid.uuid4()))
    built: Any = inputs if employee is None else replace(inputs, employee=employee)
    told, tts, heard = call(language, None, inputs=built)
    return told, tts, heard, heard.parts


# ------------------------------------------------------------------------------------------------------------------ the main assistant's switch
@pytest.mark.parametrize("employee", [None, MAIN])
@pytest.mark.parametrize("pack", ["textiles", "clinic", "education", None])
@pytest.mark.parametrize("language", LANGUAGES)
def test_a_saved_off_is_obeyed_in_every_business_type(language: str, pack: str | None, employee: Any) -> None:
    told, tts, heard, _ = answered(row(pack, False), language, employee)
    assert "Rs 400" not in told and apply.NO_PRICES in told and persona.PRICE_WHEN_ASKED not in told
    tts.note_caller(ASKED[language])
    for said in SAID[language]:
        tts.stream(said, language)
    assert len(heard.said) == 1 and not any(c.isdigit() for c in heard.said[0])


@pytest.mark.parametrize("employee", [None, MAIN])
@pytest.mark.parametrize("sound", [None, row("textiles"), row("textiles", None), row("clinic", True), row("education", True), row("education", None)])
def test_never_saved_on_or_an_older_database_says_a_listed_price_when_asked(sound: Any, employee: Any) -> None:
    told, tts, heard, _ = answered(sound, "en", employee)
    assert "Consultation, Fee: Rs 400" in told and persona.PRICE_WHEN_ASKED in told and apply.NO_PRICES not in told
    tts.note_caller(ASKED["en"])
    tts.stream(SAID["en"][0], "en")
    assert heard.said == [SAID["en"][0]]


def test_another_employee_has_its_own_switch_and_a_missing_key_is_on() -> None:
    assert "Rs 400" in answered(row("textiles", False), "en", RECEPTIONIST)[0]
    assert "Rs 400" in answered(row("textiles", True), "en", {**RECEPTIONIST, "autonomy": {}})[0]
    assert "Rs 400" not in answered(row("textiles", True), "en", NO_PRICE)[0]


@pytest.mark.parametrize(("saved", "prices", "off"), [(True, False, True), (True, True, False), (False, False, False)])
def test_typed_practice_obeys_the_same_switch(monkeypatch: Any, saved: bool, prices: bool, off: bool) -> None:
    got = SimpleNamespace(saved=saved, business_type="textiles", settings=SimpleNamespace(may_answer_prices=prices))
    runtime: Any = SimpleNamespace(assistant_settings=SimpleNamespace(get=lambda token, tenant: got))
    ctx: Any = SimpleNamespace(principal=SimpleNamespace(token="tok"), tenant=SimpleNamespace(id=uuid.uuid4()))
    assert tt._main_prices_off(runtime, ctx) is off
    monkeypatch.setattr(tt, "_main_prices_off", lambda *a: off)
    reply, prompts = _practise(monkeypatch, "How much is the green saree?", "It is Rs 15,000.")
    assert reply == (PRICE_SAFE["en"] if off else "It is Rs 15,000.") and ("Rs 15,000" in prompts[0]) is not off


def test_settings_that_cannot_be_read_are_not_off() -> None:
    def broken(*args: Any) -> Any:
        raise RuntimeError

    ctx: Any = SimpleNamespace(principal=SimpleNamespace(token="tok"), tenant=SimpleNamespace(id=uuid.uuid4()))
    for runtime in (SimpleNamespace(), SimpleNamespace(assistant_settings=SimpleNamespace(get=broken))):
        assert tt._main_prices_off(runtime, ctx) is False


# ------------------------------------------------------------------------------------------------------------------ "off": nothing gets out
BARE = {"en": ["The fee is 400.", "It is 400.", "Tea is 20.", "Twenty.", "Around 15K."], "te": ["ఫీజు 400 అండి.", "టీ 20 అండి.", "ఇరవై అండి."], "hi": ["फीस 400 है।", "चाय 20 की है।", "बीस।"], "kn": ["ಫೀಸ್ 400.", "ಟೀ 20.", "ಇಪ್ಪತ್ತು."]}
FEE_ASKED = {"en": "What is the consultation fee?", "te": "ఫీజు చెప్పండి", "hi": "फीस बताइए", "kn": "ಫೀಸ್ ಹೇಳಿ"}


@pytest.mark.parametrize("language", LANGUAGES)
def test_small_and_bare_amounts_are_not_said_either(language: str) -> None:
    for asked in (ASKED[language], FEE_ASKED[language]):
        for said in BARE[language]:
            _, tts, heard = call(language, NO_PRICE)
            tts.note_caller(asked)
            tts.stream(said, language)
            assert heard.said and heard.said != [said], said


def test_other_numbers_are_still_said_with_prices_off() -> None:
    for asked in ("What is the fee?", "Hello"):
        for said in ("Class 5 has 40 seats.", "Class 5 starts at 9 am.", "Call 9876543210.", "Admissions open on 15 June 2027.", "Room 204 is on the left.", "We have 2 doctors."):
            _, tts, heard = call("en", NO_PRICE)
            tts.note_caller(asked)
            tts.stream(said, "en")
            assert heard.said == [said], (asked, said)


def test_the_sentence_with_a_bare_amount_leaves_the_notes_and_the_answers() -> None:
    raw = {"notes": "Consultation fee 400. Parking behind the building.\nTea is 20.\nClass 5 starts 9 am.\nCall 9876543210.", "faqs": [{"q": "What is the fee?", "a": "It is 400. Bring the old report."}, {"q": "How many seats?", "a": "40 seats."}]}
    kept = "\n".join(f["text"] for f in fact_pack.without_prices(fact_pack.build(raw)).facts)
    assert "400" not in kept and "Tea" not in kept
    assert all(t in kept for t in ("Parking behind the building.", "Class 5 starts 9 am.", "9876543210", "Bring the old report.", "40 seats."))


def test_an_opening_line_with_an_amount_becomes_the_standard_one_before_any_kept_audio_is_looked_up() -> None:
    training = {"greeting": {"en": "Hello from {business}. Consultation is Rs 400 only."}}
    usual = answered(row("clinic", False), "en")[3].greeting_for("en")
    assert answered(row("clinic", False), "en", training=training)[3].greeting_for("en") == usual and "AI" in usual
    on = answered(row("clinic", True), "en", training=training)[3].greeting_for("en")
    assert on == answered(None, "en", training=training)[3].greeting_for("en")
    plain = {"greeting": {"en": "Welcome to {business}."}}
    assert answered(row("clinic", False), "en", training=plain)[3].greeting_for("en") == answered(None, "en", training=plain)[3].greeting_for("en"), "an opening without an amount stays"


@pytest.mark.parametrize("outbound", [None, "goal", "none"])
@pytest.mark.parametrize("employee", [None, RECEPTIONIST, MAIN, {**RECEPTIONIST, "autonomy": {"may_answer_prices": True}}])
@pytest.mark.parametrize("language", LANGUAGES)
def test_with_prices_on_none_of_the_strict_reading_is_used(monkeypatch: Any, language: str, employee: Any, outbound: str | None) -> None:
    def never(*args: Any, **kwargs: Any) -> Any:
        raise AssertionError("only a call without prices reads this way")

    for module, name in ((spoken_amounts, "possible_prices"), (fact_pack, "says_an_amount"), (fact_pack, "without_prices")):
        monkeypatch.setattr(module, name, never)
    placed = None if outbound is None else inbound_routes.OutboundCall(row_id=uuid.uuid4(), language=language, purpose="reminder", goal="Tell them the camp costs Rs 100" if outbound == "goal" else None)
    told, tts, heard = call(language, employee, outbound=placed)
    tts.note_caller(ASKED[language])
    tts.stream(SAID[language][0], language)
    assert heard.said and persona.SCHOOL_FEES not in told and tts.no_prices is False and tts.school is False


# ------------------------------------------------------------------------------------------------------------------ a school
OWES = {
    "en": ["What does my child owe?", "How much is still pending?", "Did I pay the fee?", "What is the balance?"],
    "te": ["మా బాబు బకాయి ఎంత?", "ఇంకా ఎంత కట్టాలి?", "ఫీజు పెండింగ్ ఎంత?"],
    "hi": ["मेरे बच्चे की फीस कितनी बाकी है?", "कितना बकाया है?", "फीस पेंडिंग है?"],
    "kn": ["ನನ್ನ ಮಗನ ಫೀಸ್ ಎಷ್ಟು ಬಾಕಿ ಇದೆ?", "ಇನ್ನೂ ಎಷ್ಟು ಕಟ್ಟಬೇಕು?"],
}


@pytest.mark.parametrize("language", LANGUAGES)
def test_a_school_never_gives_the_general_fee_as_what_one_child_owes(language: str) -> None:
    for asked in OWES[language]:
        told, tts, heard, _ = answered(row("education", True), language)
        assert persona.SCHOOL_FEES in told
        tts.note_caller(asked)
        tts.stream(SAID[language][0], language)
        assert heard.said == [CHILD_ACCOUNT_SAFE[language]], asked


def test_so_how_much_after_it_is_still_the_childs_account_and_a_named_fee_is_a_new_question() -> None:
    _, tts, heard, _ = answered(row("education", True))
    said = SAID["en"][0]
    tts.note_caller("What does my child owe?")
    tts.note_caller("So how much is it?")
    tts.stream(said, "en")
    assert heard.said == [CHILD_ACCOUNT_SAFE["en"]]
    tts.note_caller("And what is the consultation fee in general?")
    tts.stream(said, "en")
    assert heard.said[-1] == said


@pytest.mark.parametrize("raw", [{"notes": "Class 5 fee is Rs 18,000 a year."}, {"notes": "Class 5 fee 18000 a year."}, {"faqs": [{"q": "What is the Class 5 fee?", "a": "It is 18,000 a year."}]}])
@pytest.mark.parametrize("said", ["The Class 5 fee is Rs 18,000 a year.", "It is eighteen thousand rupees."])
def test_the_general_fees_in_a_schools_notes_are_told_when_asked_and_obey_the_switch(raw: dict[str, Any], said: str) -> None:
    told, tts, heard, _ = answered(row("education", True), raw=raw)
    assert "Class 5 fee" in told and "18" in told and persona.PRICE_WHEN_ASKED in told
    tts.note_caller("What is the Class 5 fee?")
    tts.stream("It is 19,000.", "en")
    assert "19,000" not in heard.said[0], "a fee nobody wrote"
    tts.note_caller("What is the Class 5 fee?")
    tts.stream(said, "en")
    assert heard.said[-1] == said
    tts.note_caller("What does my child owe?")
    tts.stream(said, "en")
    assert heard.said[-1] == CHILD_ACCOUNT_SAFE["en"]
    told, tts, heard, _ = answered(row("education", False), raw=raw)
    tts.note_caller("What is the Class 5 fee?")
    tts.stream(said, "en")
    assert "18,000" not in told and "18000" not in told and heard.said != [said]


def test_a_shops_notes_are_read_as_before() -> None:
    raw = {"notes": "Stitching is Rs 900."}
    assert "Rs 900" not in answered(row("textiles", True), raw=raw)[0] and fact_pack.build(raw).facts == fact_pack.build(raw, own_fees=False).facts


def test_a_shop_that_is_no_school_has_neither_the_rule_nor_the_line() -> None:
    told, tts, heard, _ = answered(row("textiles", True))
    tts.note_caller("What is the balance?")
    tts.stream(SAID["en"][0], "en")
    assert persona.SCHOOL_FEES not in told and heard.said == [SAID["en"][0]]


def test_typed_practice_of_a_school_has_the_same_rule(monkeypatch: Any) -> None:
    monkeypatch.setattr(tt, "_pack_id", lambda *a: "education")
    reply, prompts = _practise(monkeypatch, "What does my child owe?", "It is Rs 15,000.")
    assert reply == CHILD_ACCOUNT_SAFE["en"] and persona.SCHOOL_FEES in prompts[0]
    assert PACK["prices"]
