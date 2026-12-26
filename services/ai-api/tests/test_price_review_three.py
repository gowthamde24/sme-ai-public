"""Third independent review of the price check (24 Dec 2026): digits said one by one, parts of a lakh, prices by the metre, goal calls, and one safe line in a reply."""

# ruff: noqa: E501
from __future__ import annotations

import inspect
from types import SimpleNamespace
from typing import Any

import pytest

from app.talk_training import follow_up as follow_up_mod
from app.talk_training.guard import PRICE_SAFE, PRICE_UNSURE, SAFE, GuardedTts
from app.talk_training.routes import _as_a_call_would_say
from app.telephony import fact_pack, inbound_routes, promises
from app.telephony import spoken_amounts as sa
from app.telephony.fact_pack import all_amounts_paise
from tests.test_phone_fact_pack import _bv
from tests.test_thousand_amounts import Voice


def heard(text: str) -> list[int]:
    return [*all_amounts_paise(text), *sa.bare_paise(text)]


@pytest.mark.parametrize("text", [
    "It is one four zero zero zero rupees.", "It is Rs one four zero zero zero.", "fourteen double zero rupees", "It is 1 4 0 0 0 rupees.", "one-four-zero-zero-zero rupees", "one, four, five, zero rupees",
    "ఒకటి నాలుగు సున్నా సున్నా సున్నా రూపాయలు.", "एक चार शून्य शून्य शून्य रुपये।", "एक चार ज़ीरो ज़ीरो ज़ीरो रुपये।", "ಒಂದು ನಾಲ್ಕು ಸೊನ್ನೆ ಸೊನ್ನೆ ಸೊನ್ನೆ ರೂಪಾಯಿ."])
def test_digits_said_one_by_one_are_not_clear(text: str) -> None:
    assert sa.UNKNOWN in all_amounts_paise(text)


@pytest.mark.parametrize("text", ["Delivery is zero rupees.", "Our number is nine eight four zero zero one two.", "Rs 500, zero delivery charge.", "డెలివరీకి సున్నా రూపాయలు."])
def test_a_zero_alone_or_a_phone_number_is_not_an_unclear_amount(text: str) -> None:
    assert sa.UNKNOWN not in all_amounts_paise(text)


@pytest.mark.parametrize(("text", "rupees"), [
    ("a quarter of a lakh", 25000), ("It is three quarters of a lakh rupees.", 75000), ("half of a lakh", 50000), ("one half of a lakh", 50000), ("half of one lakh", 50000), ("half a lakh", 50000), ("one and a half lakh", 150000),
    ("లక్షలో సగం", 50000), ("एक लाख का आधा", 50000), ("ಲಕ್ಷದ ಅರ್ಧ", 50000), ("ముప్పాతిక లక్ష", 75000), ("ఒక లక్షలో పావు", 25000),
    ("లక్షా పాతిక అండి.", 125000), ("एक लाख पच्चीस की है।", 125000), ("one lakh twenty five", 125000), ("ఒక లక్ష యాభై అండి.", 150000), ("ಒಂದು ಲಕ್ಷ ಇಪ್ಪತ್ತೈದು", 125000), ("ఒక లక్ష పాతిక వేలు", 125000)])
def test_a_part_of_a_lakh_and_a_lakh_with_tens(text: str, rupees: int) -> None:
    assert heard(text) == [rupees * 100]


def test_a_lakh_and_tens_with_a_rupee_word_is_not_clear() -> None:
    assert heard("एक लाख पच्चीस रुपये") == [sa.UNKNOWN]   # 1,25,000 or 1,00,025
    assert heard("half of our one lakh customers") == [] and heard("one lakh twenty five customers") == []


@pytest.mark.parametrize("text", [
    "It is 475 a metre.", "475 per metre", "475 for one metre", "475/metre", "One metre is 475.", "A metre costs 475 only.", "four hundred seventy five a metre", "It is four hundred and seventy five per metre.",
    "475 मीटर के लगेंगे", "475 प्रति मीटर है", "मीटर का 475 है", "चार सौ पचहत्तर मीटर के लगेंगे", "మీటరు 475 అండి", "475 మీటరుకి", "మీటరుకు 475 అవుతుంది", "నాలుగు వందల డెబ్బై ఐదు మీటరు అండి.",
    "ಮೀಟರ್‌ಗೆ 475 ಆಗುತ್ತೆ", "ಒಂದು ಮೀಟರ್ 475", "ಮೀಟರ್‌ಗೆ ನಾನೂರ ಎಪ್ಪತ್ತೈದು ಆಗುತ್ತೆ"])
def test_a_price_by_the_metre_is_a_price_without_a_question(text: str) -> None:
    assert heard(text) == [47500]


def test_small_prices_and_ranges_by_the_metre() -> None:
    assert heard("ninety a metre") == [9000] and heard("90 per metre") == [9000]
    assert sorted(heard("450 to 475 a metre")) == [45000, 47500]


@pytest.mark.parametrize("text", [
    "The shop is 200 metres away.", "200 मीटर की दूरी पर है।", "A metre is 100 centimetres.", "షాపు 200 మీటర్ల దూరంలో ఉంది.", "షాపు 200 మీటర్ దూరం అండి.", "ಅಂಗಡಿ 200 ಮೀಟರ್ ದೂರದಲ್ಲಿದೆ.", "We have 475 metres in stock.",
    "The roll is 100 metres.", "दुकान 100 मीटर आगे है।", "100 मीटर कपड़ा है।", "There are 12 pieces per set.", "100 threads per metre", "It needs 2 metres a blouse.", "The saree is 6 metre long.", "చీర 6 మీటర్లు ఉంటుంది."])
def test_a_length_is_no_price(text: str) -> None:
    assert heard(text) == []


# ---------------------------------------------------------------- the safe line
def call(*, goal: str | None = None, allowed: frozenset[int] = frozenset({1500000}), never: tuple[str, ...] = ()) -> tuple[GuardedTts, Voice]:
    voice = Voice()
    guard = GuardedTts(voice, list(never), goal_tone=goal, allowed_paise=allowed)
    guard.item_names, guard.own_numbers = frozenset(), frozenset()
    return guard, voice


def test_the_safe_line_is_said_once_in_a_reply_and_again_in_the_next() -> None:
    guard, voice = call(never=("guaranteed",))
    guard.note_caller("how much?")
    for part in ("It is Rs 14,000.", "Or Rs 13,000 today.", "It is guaranteed.", "Come and see it."):
        guard.stream(part, "en")
    assert voice.said == [PRICE_SAFE["en"], "Come and see it."] and guard.amounts_blocked == 2 and guard.blocked == 1
    guard.note_caller("and that one?")
    guard.stream("It is Rs 14,000.", "en")
    assert voice.said[-1] == PRICE_SAFE["en"] and len(voice.said) == 3


def test_lines_before_any_caller_stand_alone() -> None:
    guard, voice = call(never=("guaranteed",))   # an opening line, the lines of a voice preview
    guard.stream("It is guaranteed.", "en")
    guard.stream("Fully guaranteed.", "en")
    assert voice.said == [SAFE["en"], SAFE["en"]]


@pytest.mark.parametrize("language", ["en", "te", "hi", "kn"])
def test_the_price_line_is_a_follow_up_on_an_incoming_call_and_no_promise_on_a_goal_call(language: str) -> None:
    named = [follow_up_mod.price_line(language, f) for f in (follow_up_mod.FollowUp("owner"), follow_up_mod.TEAM)]
    for line in (PRICE_SAFE[language], *named):
        assert promises.follow_up_promised([line]) and heard(line) == [] and line.startswith(PRICE_UNSURE[language])
    assert promises.find(PRICE_UNSURE[language]) is None and not promises.follow_up_promised([PRICE_UNSURE[language]])


# ---------------------------------------------------------------- goal calls
@pytest.mark.parametrize(("language", "wrong", "right"), [
    ("en", "It is Rs 14,000.", "It is Rs 15,000."), ("te", "ధర పద్నాలుగు వేలు.", "ధర పదిహేను వేలు."), ("hi", "कीमत चौदह हजार है।", "कीमत पंद्रह हजार है।"), ("kn", "ಬೆಲೆ ಹದಿನಾಲ್ಕು ಸಾವಿರ.", "ಬೆಲೆ ಹದಿನೈದು ಸಾವಿರ.")])
def test_a_goal_call_says_only_allowed_prices(language: str, wrong: str, right: str) -> None:
    guard, voice = call(goal="friendly")
    guard.note_caller("ok")
    for part in (wrong, right, wrong):
        guard.stream(part, language)
    assert voice.said == [PRICE_UNSURE[language], right] and guard.said_lines == voice.said


def test_the_other_rules_of_a_goal_call_stay() -> None:
    guard, voice = call(goal="friendly")
    guard.stream("Our team will call you back.", "en")
    guard.stream("How are you today?", "en")
    assert voice.said == [promises.SAFE_EN, "How are you today?"] and guard.amounts_blocked == 0


def test_the_amounts_of_a_goal() -> None:
    assert inbound_routes.goal_amounts("Tell them the green saree is 14,000 and the blouse Rs 850") == {1400000, 85000}
    assert inbound_routes.goal_amounts("వాళ్ళకి చీర పద్నాలుగు వేలు అని చెప్పు") == {1400000}
    assert inbound_routes.goal_amounts("Ask when they can visit") == frozenset()
    assert -1 not in inbound_routes.goal_amounts("Tell them it is Rs one four zero zero")


def built(monkeypatch: pytest.MonkeyPatch, outbound: Any, raw: Any) -> dict[str, Any]:
    kept: dict[str, Any] = {}

    def parts(*args: Any, **kwargs: Any) -> tuple[Any, str]:
        kept.update(inspect.signature(real).bind(*args, **kwargs).arguments)
        return None, ""

    real = inbound_routes.phone_parts
    monkeypatch.setattr(inbound_routes, "phone_parts", parts)
    inputs: Any = SimpleNamespace(slots=[], pack_raw=raw, employee=None, training=None, monitored=False, assistant=None, corrections=[], main_prices_off=False, stored=None)
    service: Any = SimpleNamespace(llm_choice="haiku", first_token_s=1.0, recording_notice=False)
    inbound_routes.build_call_parts(service, None, "Shop", "en", inputs, outbound)
    return kept


def test_a_goal_call_gets_the_price_list_for_its_voice_only(monkeypatch: pytest.MonkeyPatch) -> None:
    raw = {"prices": [{"name": "Kanchi", "paise": 1500000, "unit": "piece"}]}
    goal = built(monkeypatch, SimpleNamespace(goal="Ask them to visit", kind="follow_up"), raw)
    assert goal["pack"] is None and 1500000 in goal["goal_pack"].allowed_paise


def test_an_incoming_call_and_a_reminder_are_as_before(monkeypatch: pytest.MonkeyPatch) -> None:
    raw = {"prices": [{"name": "Kanchi", "paise": 1500000, "unit": "piece"}]}
    assert built(monkeypatch, None, raw)["goal_pack"] is None
    monkeypatch.undo()
    assert built(monkeypatch, SimpleNamespace(goal=None, kind="appointment_reminder"), raw)["goal_pack"] is None


# ---------------------------------------------------------------- a price in the shop's own name
SHOPS = ("Rs 499 Sarees", "₹999 Shop")
REACHED = {"en": "You've reached {}.", "te": "ఇది {} అండి.", "hi": "यह {} है।", "kn": "ಇದು {}."}
OTHER = {"en": "It is Rs 14,000.", "te": "ధర పద్నాలుగు వేలు.", "hi": "कीमत चौदह हजार है।", "kn": "ಬೆಲೆ ಹದಿನಾಲ್ಕು ಸಾವಿರ."}


@pytest.mark.parametrize("shop", SHOPS)
@pytest.mark.parametrize("language", ["en", "te", "hi", "kn"])
def test_a_shop_with_a_price_in_its_name_can_say_its_name(language: str, shop: str) -> None:
    pack = fact_pack.build({"prices": [{"name": "Kanchi", "paise": 1500000, "unit": "piece"}]})
    parts, _ = inbound_routes.phone_parts(_bv(), shop, language, "haiku", pack=pack)   # a real call and Talk now are both built here
    voice = Voice()
    guard: Any = parts.tts
    guard._inner = voice  # noqa: SLF001
    greeting = parts.greeting_for(language) or ""
    guard.stream(greeting, language)
    assert shop in greeting and voice.said == [greeting] and not guard.replaced and guard.amounts_blocked == 0
    guard.note_caller("how much?")
    guard.stream(REACHED[language].format(shop), language)
    assert shop in voice.said[-1] and guard.amounts_blocked == 0
    guard.stream(OTHER[language], language)
    assert guard.amounts_blocked == 1 and voice.said[-1].startswith(PRICE_UNSURE[language])


@pytest.mark.parametrize("language", ["en", "te", "hi", "kn"])
def test_typed_practice_says_the_name_of_the_shop_too(language: str) -> None:
    pack = fact_pack.build({"prices": [{"name": "Kanchi", "paise": 1500000, "unit": "piece"}]})
    line = REACHED[language].format(SHOPS[0])
    assert _as_a_call_would_say(line, language, None, pack, None, "how much?", SHOPS[0]) == line
    assert _as_a_call_would_say(OTHER[language], language, None, pack, None, "how much?", SHOPS[0]) == PRICE_SAFE[language]
