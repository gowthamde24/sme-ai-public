# ruff: noqa: E501
"""A copy of the main assistant ("another assistant like Vijaya"): what is its own, what comes live from the shop, a man's grammar, the owner's rules held by code, and that nothing changes for the main assistant."""

from __future__ import annotations

from typing import Any, cast

import pytest

from app.employees import apply as ea
from app.employees import copies
from app.telephony.inbound_routes import phone_parts
from app.telephony.persona import INBOUND_OPENING
from tests.test_dv_browser_voice import arun
from tests.test_tg_phone_greeting import voice

MAIN: dict[str, Any] = {"id": "m", "name": "Vijaya", "role_code": "receptionist", "role_title": None, "responsibilities": ["enquiry_reply", "channel_phone"], "persona_in": "my_assistant", "never_say": ["cheapest"], "extra_instructions": "Ask the fabric first.",
                        "voices": {"te": "te-kavitha"}, "ask_first": ["send_message"], "autonomy": {}, "is_default": True}


def copy(**own: Any) -> dict[str, Any]:
    return {**MAIN, "id": "k", "name": "Arjun", "copy": {"main_id": "m", "main_name": "Vijaya", "voice_gender": "male", "voices": {"te": "te-aman"}, "job": "Answer wholesale buyers.", "never_say": [], "rules": [], **own}}


SOUND = {"choices": {"te": "te-kavitha"}, "gender": "female", "speed": 1.1, "style": "quick", "may_answer_prices": True}


def test_only_voice_name_job_and_its_own_rules_are_a_copys_everything_else_is_the_shops() -> None:
    row, train, name = ea.apply(copy(never_say=["free gift"]), SOUND, {"never_say": ["free"], "background": "shop"}, "Vijaya")
    assert row == {**SOUND, "choices": {"te": "te-aman"}, "gender": "male"} and name == "Arjun"
    assert train == {"never_say": ["free gift", "free", "cheapest"], "background": "shop"}
    text = ea.block(copy())
    assert text.startswith("YOU ARE Arjun") and "answer enquiries" in text and "Ask the fabric first." in text and "Answer wholesale buyers." in text
    assert set(ea.own_words(text).split("\n")) == {"Ask the fabric first.", "Answer wholesale buyers."}, "both are the owner's words, below the rules"


def test_the_main_assistant_is_the_same_to_the_letter() -> None:
    assert ea.block(MAIN) == ea.block(copies.main_again(copy()) or {}) and "Arjun" not in ea.block(MAIN) and "man's voice" not in ea.block(MAIN)
    assert ea.apply(MAIN, SOUND, {"never_say": ["free"]}, "Vijaya") == (SOUND, {"never_say": ["free", "cheapest"]}, "Vijaya")
    assert copies.main_again(copy()) == MAIN and copies.main_again(MAIN) is MAIN and copies.own(MAIN) is None and copies.own(None) is None
    male_shop = {**SOUND, "gender": "male"}
    parts, _ = phone_parts(voice(), "Padma Silks", "hi", "haiku", {}, assistant="Vijay", employee=ea.block(MAIN), own=copies.own(MAIN))
    assert parts.greeting_for("hi") == INBOUND_OPENING["hi"].replace("{business}", "Padma Silks").replace("{assistant}", "Vijay") and ea.apply(MAIN, male_shop, None, "Vijay")[0] == male_shop


def test_the_main_switch_for_prices_holds_for_a_copy_and_a_copy_may_have_the_rule_alone() -> None:
    assert ea.may_say_prices(ea.block(copy())) and not ea.may_say_prices(ea.block(copy(), main_prices_off=True)) and not ea.may_say_prices(ea.block(copy(rules=["prices"]))) and ea.may_say_prices(ea.block(MAIN))


@pytest.mark.parametrize(("greeting", "said"), [
    ("Hello, this is Vijaya, the AI assistant of {business}.", "Hello, this is Arjun, the AI assistant of {business}."),
    ("Hello, VIJAYA here, your AI helper.", "Hello, Arjun here, your AI helper."),
    ("Hello, {assistant} here.", "Hello, {assistant} here."),
    ("Hello, this is {business}.", "Hello, this is {business}."),
    ("నమస్కారం, నేను విజయ, AI అసిస్టెంట్.", None),
])
def test_the_shops_greeting_carries_the_copys_name_or_is_not_used(greeting: str, said: str | None) -> None:
    assert copies.greeting_of(greeting, "Vijaya", "Arjun") == said


@pytest.mark.parametrize("language", ["te", "hi", "kn", "en"])
def test_the_opening_names_the_copy_in_every_language_and_the_model_knows_it(language: str) -> None:
    for say_ai in (True, False):
        parts, _ = phone_parts(voice(), "Padma Silks", language, "haiku", {}, assistant="Arjun", mention_ai=say_ai, employee=ea.block(copy()), own=copies.own(copy()))
        heard = parts.greeting_for(language)
        assert heard is not None and "Arjun" in heard and "Vijaya" not in heard and ("AI" in heard) is say_ai and heard in str(parts.system_for(language))
        assert "रही हूँ" not in heard and "सकती" not in heard


@pytest.mark.parametrize(("woman", "man"), [
    ("जी, मैं चेक करती हूँ।", "जी, मैं चेक करता हूँ।"), ("मैं बोल रही हूँ।", "मैं बोल रहा हूँ।"), ("मैं आपको बता दूँगी।", "मैं आपको बता दूँगा।"), ("कल बताऊंगी, पूछ लूंगी।", "कल बताऊंगा, पूछ लूंगा।"),
    ("यह मैं इस कॉल में नहीं कर सकती।", "यह मैं इस कॉल में नहीं कर सकता।"), ("उस तारीख का अभी पक्का नहीं कह सकती जी।", "उस तारीख का अभी पक्का नहीं कह सकता जी।"), ("मैं सुन नहीं पाई।", "मैं सुन नहीं पाया।"),
])
def test_a_man_speaks_as_a_man(woman: str, man: str) -> None:
    assert copies.as_a_man(woman) == man and copies.as_a_man(man) == man


@pytest.mark.parametrize("line", ["आप कल आ सकती हैं।", "हमारी टीम आपको कॉल करेगी।", "क्या आप मुझे बता सकती हैं?", "वो अभी आ रही हैं।", "यह साड़ी मिल सकती है।", "మీకు చెప్తాను అండీ.", "ನಾನು ಹೇಳ್ತೀನಿ.", "I will tell you."])
def test_what_is_said_to_or_about_somebody_else_stays(line: str) -> None:
    assert copies.as_a_man(line) == line


class Heard:
    def __init__(self) -> None:
        self.lines: list[str] = []


def _spoken(parts: Any, text: str, language: str) -> str:
    said: list[str] = []

    class Inner:
        primary_chars = 0

        def stream(self, words: str, *_: Any, **__: Any) -> Any:
            said.append(words)

            async def none() -> Any:
                if False:
                    yield b""

            return none()

    parts.tts._inner = Inner()
    parts.tts.note_caller("hello")
    parts.tts.stream(text, language)
    return " ".join(said)


@arun
async def test_the_voice_puts_a_mans_words_right_also_in_our_own_lines_and_the_record_shows_what_was_said() -> None:
    parts, _ = phone_parts(voice(), "Padma Silks", "hi", "haiku", {}, assistant="Arjun", employee=ea.block(copy()), own=copies.own(copy()))
    assert _spoken(parts, "जी, मैं अभी बता देती हूँ।", "hi") == "जी, मैं अभी बता देता हूँ।" and cast(Any, parts.tts).last_said == "जी, मैं अभी बता देता हूँ।"
    woman, _ = phone_parts(voice(), "Padma Silks", "hi", "haiku", {}, assistant="Vijaya", employee=ea.block(MAIN), own=None)
    assert _spoken(woman, "जी, मैं अभी बता देती हूँ।", "hi") == "जी, मैं अभी बता देती हूँ।"


@arun
async def test_the_owners_rules_hold_against_what_the_model_writes() -> None:
    def parts_of(emp: dict[str, Any]) -> Any:
        row, train, name = ea.apply(emp, SOUND, {}, "Vijaya")
        return phone_parts(voice(), "Padma Silks", "en", "haiku", train, assistant=name, employee=ea.block(emp), own=copies.own(emp))[0]

    assert "1,200" not in _spoken(parts_of(copy(rules=["prices"])), "The saree is Rs 1,200.", "en")
    assert "discount" not in _spoken(parts_of(copy(rules=["discounts"])), "I can give you a discount.", "en")
    assert "20" not in _spoken(parts_of(copy(rules=["discounts"])), "You get 20 percent off.", "en")
    assert "refund" not in _spoken(parts_of(copy(rules=["refunds"])), "You will get a refund.", "en")
    assert "discount" in _spoken(parts_of(copy()), "I can give you a discount.", "en"), "without the rule the main assistant's own rules hold, nothing more"


@pytest.mark.parametrize(("text", "rules"), [
    ("Answer wholesale buyers. Never say a final price.", ["prices"]), ("Don't promise discounts or refunds", ["discounts", "refunds"]), ("ధర చెప్పొద్దు", ["prices"]), ("डिस्काउंट मत देना", ["discounts"]), ("ಬೆಲೆ ಹೇಳಬೇಡ", ["prices"]),
    ("Tell them the price of silk sarees", []), ("Don’t forget to say the price", []), ("Answer wholesale buyers", []), ("", []),
])
def test_a_rule_written_in_the_owners_words_becomes_a_rule_of_the_code(text: str, rules: list[str]) -> None:
    assert copies.rules_in([text]) == rules


def test_a_greeting_that_breaks_the_copys_rule_is_not_spoken() -> None:
    _, train, _ = ea.apply(copy(rules=["discounts"]), SOUND, {"greeting": {"en": "Hello, this is Vijaya, big discount today!"}}, "Vijaya")
    assert train is not None and train["greeting"] == {}
