"""The switch "Answer prices" of the main assistant works on calls (25 Dec 2026), "off" leaves no small or bare amount and no amount in the opening line, and a school may tell its general fees but never one child's account. Made-up businesses."""

# ruff: noqa: E501
from __future__ import annotations

import asyncio
import time
import uuid
from dataclasses import replace
from types import SimpleNamespace
from typing import Any

import pytest

from app.assistant_context import rules
from app.employees import apply
from app.talk_training import routes as tt
from app.talk_training.guard import CHILD_ACCOUNT_SAFE, PRICE_SAFE
from app.telephony import fact_pack, inbound_routes, persona, spoken_amounts
from tests.test_practice_language import PACK, _practise
from tests.test_price_when_asked import ASKED, CLINIC, NO_PRICE, RECEPTIONIST, SAID, Heard, call

LANGUAGES = ["en", "te", "hi", "kn"]
MAIN = {**RECEPTIONIST, "persona_in": "my_assistant"}


@pytest.fixture
def fees_told(monkeypatch: Any) -> None:
    """The code for a school's noted fees, which nothing uses yet."""
    monkeypatch.setattr(apply, "SCHOOL_TELLS_FEES", True)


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
BARE = {"en": ["The fee is 400.", "It is 400.", "Tea is 20.", "Twenty.", "Around 15K.", "It starts from 400 onwards.", "You pay 400 when you come.", "Around 400 depending on the case.", "The EMI is 999 a month.", "It is just 5."], "te": ["ఫీజు 400 అండి.", "టీ 20 అండి.", "ఇరవై అండి.", "400 దాకా ఉంటుంది."], "hi": ["फीस 400 है।", "चाय 20 की है।", "बीस।", "400 के आसपास होगा।"], "kn": ["ಫೀಸ್ 400.", "ಟೀ 20.", "ಇಪ್ಪತ್ತು.", "400 ಹತ್ತಿರ ಆಗುತ್ತೆ."]}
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
        for said in ("Class 5 has 40 seats.", "Class 5 starts at 9 am.", "Call 9876543210.", "Admissions open on 15 June 2027.", "Room 204 is on the left.", "We have 2 doctors.", "We are open 10 to 6 on Monday.", "Delivery takes 3 to 4 days.", "Classes 1 to 10 are there.", "We were founded in 1998.", "The fee must be paid before the 10th.", "The fee can be paid in 3 parts."):
            _, tts, heard = call("en", NO_PRICE)
            tts.note_caller(asked)
            tts.stream(said, "en")
            assert heard.said == [said], (asked, said)


def test_the_sentence_with_a_bare_amount_leaves_the_notes_and_the_answers() -> None:
    raw = {"notes": "Consultation fee 400. Parking behind the building.\nTea is 20.\nClass 5 starts 9 am.\nCall 9876543210.", "faqs": [{"q": "What is the fee?", "a": "It is 400. Bring the old report."}, {"q": "How many seats?", "a": "40 seats."}]}
    kept = "\n".join(f["text"] for f in fact_pack.without_prices(fact_pack.build(raw)).facts)
    assert "400" not in kept and "Tea" not in kept
    assert all(t in kept for t in ("Parking behind the building.", "Class 5 starts 9 am.", "9876543210", "Bring the old report.", "40 seats."))


def test_useful_notes_with_other_numbers_stay() -> None:
    kept = ["Delivery in 5 to 7 days.", "Classes 1 to 10.", "Batch size is 30.", "We have 25 years of experience.", "Opening hours 10 to 8.", "Open since 1995 near the bus stand.", "Bring 2 photos.", "School from Nursery to 10.", "తరగతులు 1 నుంచి 10 వరకు."]
    gone = ["EMI of 999 a month.", "Silk starts from 400 onwards.", "Consultation 400, follow up free within 7 days.", "Tea twenty rupees.", "400"]
    facts = fact_pack.without_prices(fact_pack.build({"notes": "\n".join(kept + gone)})).facts
    assert [f["text"] for f in facts if f["kind"] == "notes"] == kept


def test_the_owners_opening_of_a_goal_call_stays_when_its_amounts_are_the_goals() -> None:
    line = "Hello, I am the AI assistant of {business}. Your term fee of Rs 5,000 is due on Monday."
    for goal, stays in (("Remind: the term fee of Rs 5,000 is due", True), ("Remind them of the visit", False)):
        placed = inbound_routes.OutboundCall(row_id=uuid.uuid4(), language="en", purpose="reminder", goal=goal, opening_line=line)
        assert ("5,000" in call("en", NO_PRICE, outbound=placed)[2].parts.greeting_for("en")) is stays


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
    "en": ["What does my child owe?", "How much is still pending?", "Did I pay the fee?", "What is the balance?", "What is my son's fee?", "How much more do I need to pay?", "How much fee is left?", "Any unpaid fee?", "Is the fee of Class 5 paid?", "How much have I paid so far?", "Mera kitna baaki hai?"],
    "te": ["మా బాబు బకాయి ఎంత?", "ఇంకా ఎంత కట్టాలి?", "ఫీజు పెండింగ్ ఎంత?", "మిగతా ఫీజు ఎంత?", "నేను ఎంత కట్టాను?", "మా బాబు ఫీజు ఎంత మిగిలింది?"],
    "hi": ["मेरे बच्चे की फीस कितनी बाकी है?", "कितना बकाया है?", "फीस पेंडिंग है?", "कितनी फीस बची है?", "मुझे कितना देना है?", "मेरे बेटे की फीस कितनी है?"],
    "kn": ["ನನ್ನ ಮಗನ ಫೀಸ್ ಎಷ್ಟು ಬಾಕಿ ಇದೆ?", "ಇನ್ನೂ ಎಷ್ಟು ಕಟ್ಟಬೇಕು?", "ಎಷ್ಟು ಉಳಿದಿದೆ?", "ನನ್ನ ಮಗನ ಫೀಸ್ ಎಷ್ಟು?"],
}


@pytest.mark.parametrize("language", LANGUAGES)
@pytest.mark.usefixtures("fees_told")
def test_a_school_never_gives_the_general_fee_as_what_one_child_owes(language: str) -> None:
    for asked in OWES[language]:
        told, tts, heard, _ = answered(row("education", True), language)
        assert persona.SCHOOL_FEES in told
        tts.note_caller(asked)
        tts.stream(SAID[language][0], language)
        assert heard.said == [CHILD_ACCOUNT_SAFE[language]], asked


@pytest.mark.parametrize(("language", "turns"), [
    ("en", ["So how much?"]), ("en", ["So how much fee is it?"]), ("en", ["He is in class 5, how much?"]), ("en", ["Class 5."]), ("en", ["Just tell me the amount."]), ("en", ["okay", "yes", "hello", "So how much?"]),
    ("te", ["ఫీజు ఎంత?"]), ("te", ["5వ తరగతి"]), ("hi", ["फीस कितनी?"]), ("kn", ["ಫೀಸ್ ಎಷ್ಟು?"])])
@pytest.mark.usefixtures("fees_told")
def test_the_next_four_turns_are_still_about_the_child(language: str, turns: list[str]) -> None:
    _, tts, heard, _ = answered(row("education", True), language)
    for text in [OWES[language][0], *turns]:
        tts.note_caller(text)
    tts.stream(SAID[language][0], language)
    assert heard.said == [CHILD_ACCOUNT_SAFE[language]]


@pytest.mark.parametrize(("language", "turns"), [
    ("en", [OWES["en"][0], "And what is the fee in general?"]), ("en", [OWES["en"][0], "What is the fee for a new student?"]), ("en", [OWES["en"][0], "a", "b", "c", "d", "What is the consultation fee?"]),
    ("en", ["How many seats are remaining in class 5 and what is the fee?"]), ("en", ["What is the fee for class 5?"]), ("en", ["I want admission for my son, what is the fee?"]), ("en", ["When is the fee due for class 5, and how much is it?"]),
    ("te", [OWES["te"][0], "కొత్త అడ్మిషన్ ఫీజు ఎంత?"]), ("hi", [OWES["hi"][0], "नए एडमिशन की फीस कितनी है?"]), ("kn", [OWES["kn"][0], "ಹೊಸ ಅಡ್ಮಿಷನ್ ಫೀಸ್ ಎಷ್ಟು?"])])
@pytest.mark.usefixtures("fees_told")
def test_a_question_about_anybody_gets_the_general_fee(language: str, turns: list[str]) -> None:
    _, tts, heard, _ = answered(row("education", True), language)
    for text in turns:
        tts.note_caller(text)
    tts.stream(SAID[language][0], language)
    assert heard.said == [SAID[language][0]]


@pytest.mark.parametrize("raw", [{"notes": "Class 5 fee is Rs 18,000 a year."}, {"notes": "Class 5 fee 18000 a year."}, {"faqs": [{"q": "What is the Class 5 fee?", "a": "It is 18,000 a year."}]}])
@pytest.mark.parametrize("said", ["The Class 5 fee is Rs 18,000 a year.", "It is eighteen thousand rupees."])
@pytest.mark.usefixtures("fees_told")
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


@pytest.mark.usefixtures("fees_told")
def test_typed_practice_of_a_school_has_the_same_rule(monkeypatch: Any) -> None:
    monkeypatch.setattr(tt, "_pack_id", lambda *a: "education")
    reply, prompts = _practise(monkeypatch, "What does my child owe?", "It is Rs 15,000.")
    assert reply == CHILD_ACCOUNT_SAFE["en"] and persona.SCHOOL_FEES in prompts[0]
    assert PACK["prices"]


# ------------------------------------------------------------------------------------------------------------------ one child's amount in a school's notes or answers
ONE_CHILDS = [
    "5వ తరగతి రవి 5000",
    "कक्षा 5 रवि 5000",
    "ಐದನೇ ತರಗತಿ ರವಿ 5000",
    "class 5 - ravi - 5000",
    "Class 5 student ravi Rs 5,000",
    "annual fee ravi kumar 5000",
    "Ravi fee 5000",
    "Ravi 5000 rupees",
    "Ravi: 5000",
    "Ravi Kumar class 5 - Rs 5,000",
    "Ravi paid 5000",
    "ravi's fee is 5000",
    "Fee for Ravi 5000",
    "Ravi Kumar has to pay 5000",
    "Sita 5th class remaining 3000",
    "రవి ఫీజు 5000",
    "రవి 5000 కట్టాలి",
    "रवि की फीस 5000",
    "रवि को 5000 देने हैं",
    "ರವಿ ಫೀಸ್ 5000",
    "ರವಿ 5000 ಕಟ್ಟಬೇಕು",
    "How much is Ravi's fee? Ravi has 7,500 due till June.",
    "How much for Ravi? 7,500",
    "ravi class 5 fee 5000",
    "RAVI KUMAR CLASS 5 5000",
    "Ravi annual fee 5000",
    "Class 5 Ravi 5000",
    "Class 5: Ravi Kumar 5000, Sita 3000",
    "Tuition fee for Ravi 5000 a month",
    "రవి 5వ తరగతి ఫీజు 5000",
    "5వ తరగతి రవి ఫీజు 5000",
    "रवि कक्षा 5 की फीस 5000",
    "ರವಿ 5ನೇ ತರಗತಿ ಫೀಸ್ 5000",
    "Bus fee of ravi 5000",
    "class 5 fee 5000 ravi",
    "कक्षा 5 रवि की फीस 5000",
]
EVERYBODYS = [
    "School fees: Nursery - 12,000; LKG - 14,000; UKG - 15,000",
    "Class 1-5 : Rs. 18,000/- per annum",
    "MPC first year 45,000",
    "Vedic Maths class Rs 800 a month",
    "క్లాస్ 5 ఫీజు రూ. 18,000",
    "ನರ್ಸರಿ ಫೀಸ್ ವರ್ಷಕ್ಕೆ 12,000 ರೂಪಾಯಿ",
    "Class 5 fee is Rs 18,000 a year.",
    "Admission fee is Rs 2,000.",
    "Bus fee Rs 500 per month",
    "5వ తరగతి ఫీజు 18000",
    "कक्षा 5 की फीस 18000",
    "LKG fee: fifteen thousand rupees.",
    "LKG fee? Rs 12,000 a year.",
    "Fee: 18000",
    "Hostel 40,000 a year",
    "ಬಸ್ ಫೀಸ್ 500",
    "Sibling concession Rs 1,000",
    "Computer lab 1,500",
    "Admission fee is Rs 2,000 for new children.",
    "Fees of Montessori are Rs 20,000",
    "Little Flower School bus fee Rs 500 a month",
    "Bus to Dharmavaram Rs 700 a month.",
    "Karate class Rs 500 a month",
    "- LKG: 12,000",
    "TUITION FEE CLASS 1 TO 5: 18000",
    "Fee from Class 1 to 5 is 18000",
    "Fees are paid in 3 terms of Rs 6,000.",
    "First term Rs 6,000 due by June.",
    "The yearly fee for LKG is 12,000, books extra.",
    "మా స్కూల్ 5వ తరగతి ఫీజు సంవత్సరానికి 18000",
    "ఐదో తరగతి ఫీజు 18,000",
    "कक्षा 5 की सालाना फीस 18000 है",
    "ನಮ್ಮ ಶಾಲೆ 5ನೇ ತರಗತಿ ಫೀಸ್ 18000",
    "Van fee depends on distance, from 400 a month",
    "We have 25 teachers.",
    "Office phone 98765 43210.",
]


@pytest.mark.parametrize("line", ONE_CHILDS)
@pytest.mark.usefixtures("fees_told")
def test_one_childs_amount_in_a_schools_notes_never_reaches_a_call(line: str) -> None:
    pack = fact_pack.build({"notes": f"{line}\nWe have a playground."}, own_fees=True)
    assert [f["text"] for f in pack.facts if f["kind"] == "notes"] == ["We have a playground."], line


@pytest.mark.parametrize("line", EVERYBODYS)
@pytest.mark.usefixtures("fees_told")
def test_a_schools_general_fee_and_other_lines_stay(line: str) -> None:
    assert [f["text"] for f in fact_pack.build({"notes": line}, own_fees=True).facts if f["kind"] == "notes"] == [" ".join(line.split())]


@pytest.mark.usefixtures("fees_told")
def test_a_question_and_its_answer_are_read_together() -> None:
    faqs = [{"q": "How much is Meena's fee?", "a": "7,500 a year."}, {"q": "How much for Meena?", "a": "Rs 7,500"}, {"q": "LKG fee?", "a": "Rs 12,000 a year."}]
    told, tts, heard, _ = answered(row("education", True), raw={"faqs": faqs, "notes": "Meena fee 5000"})
    assert "Meena" not in told and "12,000" in told
    tts.note_caller("What is the fee for class 5?")
    for said in ("The fee is Rs 7,500.", "The fee is Rs 5,000."):
        tts.stream(said, "en")
    assert not any("7,500" in s or "5,000" in s for s in heard.said)


ACCOUNT_WITH_A_GENERAL_WORD = {
    "en": ["How much is due from the admission fee of my son?", "My son is a new student, how much is pending?", "My son's admission number is 123, how much is due?", "How much is Meena's fee?", "What does Meena have to pay?", "My daughter is in class 5, how much is unpaid?"],
    "te": ["మా బాబు అడ్మిషన్ ఫీజు ఎంత బాకీ ఉంది?"],
    "hi": ["मेरे बेटे की नई क्लास की फीस कितनी बाकी है?"],
    "kn": ["ನನ್ನ ಮಗನ ಅಡ್ಮಿಷನ್ ಫೀಸ್ ಎಷ್ಟು ಬಾಕಿ?"],
}
CHOOSING = {
    "en": [
    "My son wants to join class 5, what is the fee?",
    "I want to put my son in class 5, what is the fee?",
    "What is the class 5 fee for my son?",
    "My daughter is going to class 5 next year, what will be the fee?",
    "I am looking for a school for my son. How much is the fee for class 5?",
    "Can you tell me the fee for my daughter, she will come to class 5?",
    "I want admission for my son in class 5",
    "Fee details for my child, class 5 please",
    "We are moving to Dharmavaram, class 5 fee for our son?",
    "How much do I need to pay for class 5?",
    "Is there any balance between study and sports, and what is the fee?",
    "Any seats left in class 5? What is the fee?",
    "What is left to do for admission and what is the fee?",
    "How much is the fee to be paid for class 5?",
    "Have you paid teachers for sports? What is the fee?",
    "What is the class 5 fee?",
    "What is due date for fee and how much?",
],
    "te": [
    "మా బాబు 5వ తరగతిలో చేరాలి, ఫీజు ఎంత?",
    "మా బాబుని 5వ తరగతిలో జాయిన్ చేయాలి ఫీజు ఎంత?",
    "మా పాపకి 5వ తరగతి ఫీజు ఎంత?",
    "మా అబ్బాయిని మీ స్కూల్లో వేయాలి, ఫీజు ఎంత?",
    "మా పాపని చేర్చాలి ఫీజు ఎంత?",
    "మా పాపని మీ స్కూల్ లో చేర్పించాలనుకుంటున్నాం, ఫీజు ఎంత?",
    "5వ తరగతి ఫీజు ఎంత?",
    "మా బాబు కోసం అడుగుతున్నా, 5వ తరగతి ఫీజు ఎంత ఉంటుంది?",
    "ఇంకా ఎంత మంది సీట్లు ఉన్నాయి, ఫీజు ఎంత?",
],
    "hi": [
    "मेरा बेटा कक्षा 5 में पढ़ना चाहता है, फीस कितनी है?",
    "मेरे बेटे को कक्षा 5 में डालना है, फीस कितनी है?",
    "मेरे बेटे का एडमिशन कराना है, फीस कितनी है?",
    "मेरी बेटी के लिए कक्षा 5 की फीस बताइए",
    "अपने बच्चे को आपके स्कूल में भेजना है, कितनी फीस है?",
    "कक्षा 5 की फीस कितनी है?",
    "कक्षा 5 के लिए कितनी फीस देनी होगी?",
],
    "kn": [
    "ನನ್ನ ಮಗ 5ನೇ ತರಗತಿಗೆ ಸೇರಬೇಕು, ಫೀಸ್ ಎಷ್ಟು?",
    "ನನ್ನ ಮಗನನ್ನು 5ನೇ ತರಗತಿಗೆ ಸೇರಿಸಬೇಕು, ಫೀಸ್ ಎಷ್ಟು?",
    "ನಮ್ಮ ಮಗಳಿಗೆ 5ನೇ ತರಗತಿ ಫೀಸ್ ಎಷ್ಟು?",
    "ನನ್ನ ಮಗನನ್ನು ನಿಮ್ಮ ಶಾಲೆಗೆ ಹಾಕಬೇಕು, ಫೀಸ್ ಎಷ್ಟು?",
    "ಸೇರಿಸಲು ಫೀಸ್ ಎಷ್ಟು?",
    "5ನೇ ತರಗತಿ ಫೀಸ್ ಎಷ್ಟು?",
],
}


@pytest.mark.parametrize("language", LANGUAGES)
@pytest.mark.usefixtures("fees_told")
def test_the_money_words_of_an_account_win_over_a_general_word(language: str) -> None:
    for asked in ACCOUNT_WITH_A_GENERAL_WORD[language]:
        _, tts, heard, _ = answered(row("education", True), language)
        tts.note_caller(asked)
        tts.stream(SAID[language][0], language)
        assert heard.said == [CHILD_ACCOUNT_SAFE[language]], asked


@pytest.mark.usefixtures("fees_told")
def test_admission_alone_does_not_end_the_turns_about_a_child() -> None:
    for asked in ("He got admission last year, how much?", "He joined class 5 in June, how much?"):
        _, tts, heard, _ = answered(row("education", True))
        tts.note_caller(OWES["en"][0])
        tts.note_caller(asked)
        tts.stream(SAID["en"][0], "en")
        assert heard.said == [CHILD_ACCOUNT_SAFE["en"]], asked


@pytest.mark.parametrize("language", LANGUAGES)
@pytest.mark.usefixtures("fees_told")
def test_a_parent_who_is_choosing_a_school_or_names_a_class_gets_the_general_fee(language: str) -> None:
    for asked in CHOOSING[language]:
        _, tts, heard, _ = answered(row("education", True), language)
        tts.note_caller(asked)
        tts.stream(SAID[language][0], language)
        assert heard.said == [SAID[language][0]], asked


def test_the_code_for_noted_fees_is_not_used() -> None:
    assert apply.SCHOOL_TELLS_FEES is False and not apply.school_fees(apply.SCHOOL)


@pytest.mark.parametrize("line", [*ONE_CHILDS, *EVERYBODYS])
def test_a_schools_notes_are_read_like_any_shops(line: str) -> None:
    raw = {"notes": line, "faqs": [{"q": "The fee?", "a": line}]}
    told, tts, heard, _ = answered(row("education", True), raw=raw)
    other, shop, heard_there, _ = answered(row("textiles", True), raw=raw)
    assert persona.SCHOOL_FEES not in told and tts._allowed_paise == shop._allowed_paise and tts.school is False
    assert [f for f in told.splitlines() if f.startswith("- ")] == [f for f in other.splitlines() if f.startswith("- ")]
    for voice, says in ((tts, heard), (shop, heard_there)):
        voice.note_caller(OWES["en"][0])
        voice.stream("The fee is Rs 5,000.", "en")
        assert len(says.said) == 1 and says.said[0].startswith("I'm not sure of that price.")   # (then the owner or the team, as set for the type)


@pytest.mark.parametrize(("line", "reason"), [("Class 5 fee is Rs 18,000 a year.", "fees"), ("5వ తరగతి ఫీజు 18,000", "fees"), ("Results are out.", "marks"), ("Outstanding of 5,000", "dues"), ("For children", "children")])
def test_new_notes_with_fees_are_refused_for_a_school(line: str, reason: str) -> None:
    assert rules.school_problem(line) == reason and "fees" in rules.school_message()


@pytest.mark.usefixtures("fees_told")
def test_the_unused_rule_lets_general_fees_through_and_names_the_rest() -> None:
    for line, reason in (("Class 5 fee is Rs 18,000 a year.", None), ("The fee is due by 10 June.", None), ("Asha owes 5,000.", "dues"), ("Asha's fee is 5,000.", "dues"), ("Tell parents their marks are ready.", "marks"), ("Never share a child's details.", "children")):
        assert rules.school_problem(line) == reason, line
    assert rules.school_message() == rules.SCHOOL_MESSAGE_WITH_FEES


def test_a_very_long_line_is_not_read_for_minutes_with_prices_off() -> None:
    long = "one hundred and five sarees 1,200 of 5 " * 500
    began = time.perf_counter()
    assert fact_pack.amounts_said(long) == [fact_pack.UNKNOWN]
    pack = fact_pack.without_prices(fact_pack.FactPack(({"kind": "notes", "text": long},), frozenset(), 0))
    assert not pack.facts and time.perf_counter() - began < 1


def test_no_word_list_of_the_amount_reader_is_defined_twice() -> None:
    """A second list with the same name silently changed how a year is read with prices ON (25 Dec 2026)."""
    import ast
    from pathlib import Path

    body = ast.parse(Path(spoken_amounts.__file__).read_text(encoding="utf-8")).body
    names = [t.id for n in body if isinstance(n, ast.Assign) for t in n.targets if isinstance(t, ast.Name)] + [n.name for n in body if isinstance(n, ast.FunctionDef | ast.ClassDef)]
    assert len(names) == len(set(names))
