"""Prices and fees wait for the question (owner, 25 Dec 2026): one general rule in the instructions of a call and of Talk now, only where prices are listed; the price guard behind it is as before."""

# ruff: noqa: E501
from __future__ import annotations

import uuid
from types import SimpleNamespace
from typing import Any

import httpx
import pytest

from app.autoreply.drafter import build_prompt
from app.browser_voice.limits import Ledger, Limits
from app.browser_voice.runtime import BrowserVoice
from app.conversation.sound import Stored
from app.conversation.voices import default_config
from app.employees import apply
from app.talk_training.guard import PRICE_UNSURE
from app.telephony import fact_pack, inbound_routes, persona, shop_hours

PRICES = [{"name": "Class 5", "label": "Yearly fee", "period": "per_year", "paise": 3200000}]


def prompt(language: str, prices: list[dict[str, Any]], notes: str = "", employee: str = "") -> str:
    pack = fact_pack.build({"hours": {"weekly": {"mon": {"open": "10:00", "close": "18:00"}}}, "notes": notes, "faqs": [], "prices": prices})
    return persona.system_prompt(business="Test School", assistant="Asha", language=language, purpose="inbound", facts=shop_hours.facts_for(pack, language), customer_first_name=None, allow_prices=pack.has_prices, employee=employee)


@pytest.mark.parametrize("language", ["te", "kn", "hi", "en"])
def test_the_rule_stands_once_after_the_prices(language: str) -> None:
    text = prompt(language, PRICES)
    assert text.count(persona.PRICE_WHEN_ASKED) == 1
    assert "Class 5, Yearly fee: Rs 32,000 per year" in text and text.index("Rs 32,000") < text.index(persona.PRICE_WHEN_ASKED)


@pytest.mark.parametrize("language", ["te", "kn", "hi", "en"])
def test_without_a_listed_price_nothing_changes(language: str) -> None:
    text = prompt(language, [])
    assert "PRICES AND FEES" not in text and "Do not state any price or amount." in text


def test_the_rule_names_no_kind_of_business_and_keeps_the_owners_own_wish() -> None:
    assert not any(w in persona.PRICE_WHEN_ASKED.lower() for w in ("saree", "shop", "school", "clinic", "colour"))
    assert persona.PRICE_WHEN_ASKED.endswith("The owner's own notes and instructions come first: if they say not to tell prices or fees on the phone, never tell them, even when asked; if they say to tell prices first, do that.")


@pytest.mark.parametrize("note", ["Always tell the price first.", "Never tell fees on the phone, invite them to visit."])
def test_the_owners_note_about_prices_reaches_the_call_with_the_rule_that_gives_way_to_it(note: str) -> None:
    text = prompt("en", PRICES, note)
    assert note in text and "come first: if they say not to tell prices" in text


def test_going_on_to_another_item_asks_for_its_price_too() -> None:
    assert "or go on from a price question to another item (\"and the other one?\"), give the listed amount" in persona.PRICE_WHEN_ASKED


RECEPTIONIST = {"name": "Asha", "role_code": "receptionist", "responsibilities": ["enquiry_reply"]}


@pytest.mark.parametrize("limit", [{"autonomy": {"may_answer_prices": False}}, {"ask_first": ["share_price"]}, {"ask_first": ["give_discount", "share_price", "book_visit"]}])
def test_an_employee_that_may_not_state_a_price_is_not_told_to_give_it(limit: dict[str, Any]) -> None:
    lines = apply.block({**RECEPTIONIST, **limit})
    text = prompt("en", PRICES, employee=lines)
    assert lines in text and "PRICES AND FEES" not in text


@pytest.mark.parametrize("free", [{}, {"autonomy": {"may_answer_prices": True}}, {"ask_first": ["give_discount"]}, {"extra_instructions": "You never do these on your own: state a price wrongly."},
                                  {"persona_in": "my_assistant", "ask_first": ["share_price"], "autonomy": {"may_answer_prices": False}}])
def test_every_other_employee_has_the_rule(free: dict[str, Any]) -> None:
    assert persona.PRICE_WHEN_ASKED in prompt("en", PRICES, employee=apply.block({**RECEPTIONIST, **free}))


def test_whatsapp_replies_still_never_state_a_price() -> None:
    system, _ = build_prompt({"business": "Test School", "facts": [{"kind": "price", "text": "Class 5: Rs 32,000"}], "text": "What is the fee?"}, "en")
    assert "32,000" not in system and "PRICES AND FEES" not in system


# ---------------------------------------------------------------- an AI employee that may not state a price (25 Dec 2026): by code, not by asking the model
NO_PRICE = {**RECEPTIONIST, "autonomy": {"may_answer_prices": False}}
CLINIC: dict[str, Any] = {
    "hours": {"weekly": {"mon": {"open": "10:00", "close": "18:00"}}},
    "prices": [{"name": "Consultation", "label": "Fee", "period": "one_time", "paise": 40000}],
    "price_ranges": [{"name": "Implant", "from_paise": 1500000, "up_to_paise": 2500000}],
    "catalogue": [{"name": "Whitening kit Rs 999", "stock": "in_stock"}],
    "items": [{"name": "Night guard", "description": "Made to measure, Rs 3,300"}],
    "faqs": [{"q": "Is the X-ray free?", "a": "No, it is Rs 350."}],
    "notes": "Cleaning costs 850.\nFollow-up visit Rs 250.\nParking behind the building.",
    "orders": [{"number": "A-17", "status": "confirmed", "payment": "cod", "paise": 720000}],
}
AMOUNTS = ("400", "15,000", "25,000", "999", "3,300", "350", "250", "7,200")
# what a model might say all the same: the listed price, a range, the note's bare number, in digits and in words
SAID = {
    "en": ["The consultation fee is Rs 400.", "An implant is Rs 15,000 to Rs 25,000.", "Cleaning costs 850.", "It is four hundred rupees."],
    "te": ["కన్సల్టేషన్ ఫీజు Rs 400 అండి.", "ఇంప్లాంట్ Rs 15,000 నుంచి Rs 25,000.", "క్లీనింగ్ ధర 850.", "ఫీజు నాలుగు వందల రూపాయలు."],
    "hi": ["कंसल्टेशन फीस Rs 400 है।", "इम्प्लांट Rs 15,000 से Rs 25,000 है।", "क्लीनिंग की कीमत 850 है।", "फीस चार सौ रुपये है।"],
    "kn": ["ಕನ್ಸಲ್ಟೇಶನ್ ಫೀಸ್ Rs 400.", "ಇಂಪ್ಲಾಂಟ್ Rs 15,000 ರಿಂದ Rs 25,000.", "ಕ್ಲೀನಿಂಗ್ ಬೆಲೆ 850.", "ಫೀಸ್ ನಾಲ್ಕು ನೂರು ರೂಪಾಯಿ."],
}
ASKED = {"en": "How much is it?", "te": "ధర ఎంత?", "hi": "कीमत कितनी है?", "kn": "ಬೆಲೆ ಎಷ್ಟು?"}


class Heard:
    parts: Any = None

    def __init__(self) -> None:
        self.said: list[str] = []

    def stream(self, text: str, language: str, *args: Any, **kwargs: Any) -> Any:
        self.said.append(text)

        async def none() -> Any:
            if False:
                yield b""

        return none()


def call(language: str, employee: dict[str, Any] | None, raw: dict[str, Any] | None = CLINIC, outbound: Any = None, business: str = "Test Clinic", inputs: Any = None) -> tuple[str, Any, Heard]:
    """The instructions and the guarded voice of a real call (and of a rehearsal: the same function builds both)."""
    bv = BrowserVoice(config=default_config(), factory=lambda choice, lang: None, sarvam_key="k", anthropic_key="k", fast_model="m", turn_model="claude", limits=Limits(), ledger=Ledger(Limits()), allowed_origins=(), client=httpx.AsyncClient())  # type: ignore[arg-type,return-value]
    inputs = inputs or SimpleNamespace(slots=[], pack_raw=raw, employee=employee, training=None, monitored=False, assistant=None, corrections=[], main_prices_off=False, stored=Stored())
    service: Any = SimpleNamespace(llm_choice="haiku", first_token_s=1.0, recording_notice=False)
    parts, _ = inbound_routes.build_call_parts(service, bv, business, language, inputs, outbound)
    heard = Heard()
    heard.parts = parts
    parts.tts._inner = heard  # noqa: SLF001
    return parts.system_for(language), parts.tts, heard


@pytest.mark.parametrize("language", ["en", "te", "hi", "kn"])
def test_no_amount_reaches_the_model_of_an_employee_without_prices(language: str) -> None:
    told, facts = call(language, NO_PRICE)[0], fact_pack.without_prices(fact_pack.build(CLINIC)).facts
    text = "\n".join(f["text"] for f in facts)
    assert not any(a in text for a in AMOUNTS) and not any(f["kind"] == "price" for f in facts)
    assert all(f"Rs {a}" not in told for a in AMOUNTS) and "Do not state any price or amount." in told and apply.NO_PRICES in told and "PRICES AND FEES" not in told
    assert "The business offers (price: the team will share it): Implant; Consultation." in told, "what the business offers is still known"
    assert "Parking behind the building" in told and "A-17" in told


@pytest.mark.parametrize("employee", [NO_PRICE, {**RECEPTIONIST, "ask_first": ["share_price"]}])
@pytest.mark.parametrize("asked", [True, False])
@pytest.mark.parametrize("language", ["en", "te", "hi", "kn"])
def test_no_amount_leaves_the_voice_of_an_employee_without_prices(language: str, asked: bool, employee: dict[str, Any]) -> None:
    for said in SAID[language]:
        _, tts, heard = call(language, employee)
        if asked:
            tts.note_caller(ASKED[language])
        tts.stream(said, language)
        assert heard.said and heard.said[0].startswith(PRICE_UNSURE[language]), said


@pytest.mark.parametrize("employee", [None, RECEPTIONIST, {**NO_PRICE, "persona_in": "my_assistant"}])
@pytest.mark.parametrize("language", ["en", "te", "hi", "kn"])
def test_with_prices_or_without_an_employee_a_listed_price_is_said_as_before(language: str, employee: dict[str, Any] | None) -> None:
    told, tts, heard = call(language, employee)
    assert "Consultation, Fee: Rs 400" in told and persona.PRICE_WHEN_ASKED in told
    tts.note_caller(ASKED[language])
    tts.stream(SAID[language][0], language)
    assert heard.said == [SAID[language][0]] and tts.amounts_blocked == 0


def test_an_employee_without_prices_says_no_amount_when_the_facts_could_not_be_read_either() -> None:
    _, tts, heard = call("en", NO_PRICE, raw=None)
    tts.stream("The fee is Rs 400.", "en")
    assert heard.said[0].startswith(PRICE_UNSURE["en"])
    _, tts, heard = call("en", RECEPTIONIST, raw=None)
    tts.stream("The fee is Rs 400.", "en")
    assert heard.said == ["The fee is Rs 400."], "without that switch: as before"


def test_an_employee_without_prices_still_says_the_hours_the_shops_own_name_and_other_numbers() -> None:
    _, tts, heard = call("en", NO_PRICE, business="Rs 499 Sarees")
    for line in ("You have reached Rs 499 Sarees.", "We have 2 doctors.", "Please come to the second floor."):
        tts.stream(line, "en")
        assert heard.said[-1] == line


def test_a_goal_call_of_such_an_employee_says_the_goals_amount_and_no_listed_one() -> None:
    from app.telephony.inbound_routes import OutboundCall

    for employee, listed in ((NO_PRICE, False), (RECEPTIONIST, True)):
        out = OutboundCall(row_id=uuid.uuid4(), language="en", purpose="reminder", goal="Tell them the camp costs Rs 100")
        _, tts, heard = call("en", employee, outbound=out)
        tts.stream("The camp costs Rs 100.", "en")
        assert "Rs 100" in heard.said[-1]
        tts.stream("The consultation is Rs 400.", "en")
        assert ("Rs 400" in heard.said[-1]) is listed


def test_a_list_with_one_range_for_everything_names_no_range_without_prices() -> None:
    raw = {"price_ranges": [{"name": "All sarees", "from_paise": 50000, "up_to_paise": 900000}], "list_names": [{"list": "Sarees", "total": 3, "names": ["All sarees", "Kanchi", "Cotton"]}]}
    before = "\n".join(f["text"] for f in fact_pack.build(raw).facts)
    after = "\n".join(f["text"] for f in fact_pack.without_prices(fact_pack.build(raw)).facts)
    assert "only the range of" in before and "a range above" in before
    assert "range" not in after and fact_pack.NAMES_NOTE in after and "Sarees: Kanchi; Cotton" in after and "Rs" not in after


def test_no_question_about_budget_any_price_is_an_answer_and_a_range_has_two_ends() -> None:
    """The live call of 26 Dec 2026: the assistant asked for a budget by itself, "any price is fine" was taken for a price question, and only one end of a range was told."""
    text = persona.PRICE_WHEN_ASKED
    assert "Never ask about budget unless they spoke of price or budget first or the owner's notes say to." in text
    assert '"Any price is fine" or "no budget limit" is an answer, not a price question' in text and "a range with both ends" in text
    assert len(text) < 1150, "paid for by the token on every turn"


def test_a_short_answer_that_does_not_fit_is_asked_for_once_more() -> None:
    text = persona.HEARD_WRONG
    assert "A short reply that does not fit your last question may be its misheard answer" in text
    assert "unless they clearly ask something new" in text and "ask it again briefly, once, no blame" in text
