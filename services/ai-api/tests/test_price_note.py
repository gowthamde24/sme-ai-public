"""25 Dec 2026: a Telugu caller only asked for "Dharmavaram pattu sarees" and was told the price at once. In every turn where nobody has spoken of money a short note beside the caller's words says so to the model
(app/telephony/price_note.py); it is never kept, spoken or written down. No model is asked here: these tests look at what it would be shown."""

# ruff: noqa: E501
from __future__ import annotations

import asyncio
import dataclasses
import uuid
from collections.abc import AsyncIterator
from types import SimpleNamespace
from typing import Any

import pytest

from app.browser_voice.limits import Ledger, Limits, Usage
from app.browser_voice.routes import PracticeCallSession
from app.conversation import owner_note
from app.conversation.fakes import FakeStt
from app.employees import apply as employees_apply
from app.talk_training import routes as tt
from app.talk_training.models import PracticeIn
from app.telephony import persona, price_note
from app.telephony.inbound_routes import OutboundCall
from app.telephony.phone_llm import PhoneLlm
from tests.test_dv_browser_voice import TENANT, USER, FakeSocket, arun, fake_parts, until
from tests.test_price_when_asked import NO_PRICE, call

LANGS = ("te", "hi", "kn", "en")
SHOP: dict[str, Any] = {"hours": {"weekly": {"mon": {"open": "10:00", "close": "20:00"}}}, "faqs": [], "notes": "",
                        "prices": [{"name": "Dharmavaram pattu saree", "label": "Price", "period": "one_time", "paise": 900000}, {"name": "Green Kanchi pattu saree", "label": "Price", "period": "one_time", "paise": 1500000}]}
CLINIC: dict[str, Any] = {**SHOP, "prices": [{"name": "Consultation", "label": "Fee", "period": "one_time", "paise": 40000}]}


class Model:
    """What the model was really shown; it answers with `reply`."""

    def __init__(self, reply: str = "Yes, we have it. ") -> None:
        self.shown: list[str] = []
        self.reply = reply

    async def stream(self, system: str, messages: list[dict[str, str]], model: str) -> AsyncIterator[str]:
        self.shown.append(messages[-1]["content"])
        for i in range(0, len(self.reply), 5):
            yield self.reply[i : i + 5]


def shown(system: str, *said: str, language: str = "te", also: tuple[str, ...] = (), reply: str = "Yes, we have it. ") -> tuple[str, str, list[dict[str, str]]]:
    """The caller's lines of one call: (what the model was shown last, what was spoken last, the history)."""
    model, history, spoken = Model(reply), list[dict[str, str]](), ""
    llm = PhoneLlm(model, "Test Sarees", lambda: language)

    async def go(line: str) -> str:
        history.append({"role": "user", "content": line})
        return "".join([p async for p in llm.stream(system, history, "m")])

    for n, line in enumerate(said):
        llm.also_heard = (lambda: also) if n == len(said) - 1 else tuple
        spoken = asyncio.run(go(line))
        history.append({"role": "assistant", "content": spoken})
    return model.shown[-1], spoken, history


def noted(*said: str, language: str = "te", raw: dict[str, Any] = SHOP, employee: dict[str, Any] | None = None, outbound: Any = None, also: tuple[str, ...] = ()) -> bool:
    content = shown(call(language, employee, raw=raw, outbound=outbound, business="Test Sarees")[0], *said, language=language, also=also)[0]
    assert owner_note.caller_text(content) == said[-1]
    return owner_note.PRICE_MARK in content


NAMED = {"te": ["ధర్మవరం పట్టు చీరలు", "నాకు ధర్మవరం పట్టు చీరలు కావాలి", "ధర్మవరం పట్టు చీరలు ఉన్నాయా?"], "hi": ["धर्मावरम पट्टू साड़ी चाहिए", "धर्मावरम साड़ियाँ हैं क्या?"],
         "kn": ["ಧರ್ಮಾವರಂ ಪಟ್ಟು ಸೀರೆ ಬೇಕು", "ಧರ್ಮಾವರಂ ಪಟ್ಟು ಸೀರೆ ಇದೆಯಾ?"], "en": ["Dharmavaram pattu sarees", "I want to order a Dharmavaram pattu saree", "Do you have Dharmavaram pattu sarees?"]}
ASKED = {
    "te": ["ధర్మవరం పట్టు చీర ధర ఎంత?", "ఎంత?", "ఎంతకి ఇస్తారు?", "రేటు చెప్పండి", "ఖరీదు ఎంత", "ఫీజు ఎంత?", "యెంత అండి", "ఎంతో చెప్పండి", "డిస్కౌంట్ ఉందా?", "ఏ రేంజ్ లో ఉన్నాయి?", "ప్రైజ్ చెప్పండి", "ధర్మవరం చీర ఎంత పడుతుంది?"],
    "hi": ["कितने का है?", "धर्मावरम साड़ी कितने की है?", "दाम बताइए", "क़ीमत क्या है?", "फीस कितनी है?", "फ़ीस बताइए", "कोई डिस्काउंट है?", "कितने रुपये?", "किस रेंज में है?", "कितना लगेगा?"],
    "kn": ["ಎಷ್ಟು?", "ಬೆಲೆ ಎಷ್ಟು?", "ಎಷ್ಟಾಗುತ್ತೆ?", "ಎಷ್ಟಕ್ಕೆ ಕೊಡ್ತೀರಾ?", "ರೇಟ್ ಹೇಳಿ", "ಫೀಸ್ ಎಷ್ಟು?", "ಡಿಸ್ಕೌಂಟ್ ಇದೆಯಾ?", "ಸೀರೆ ಎಷ್ಟು ರೂಪಾಯಿ?"],
    "en": ["How much is the Dharmavaram pattu saree?", "What does it cost?", "price?", "What is the fee?", "Any discount?", "What range do you have?", "Is it expensive?", "consultation fees please", "yentha", "entha?"],
}
BUDGET = {"te": ["నా బడ్జెట్ పది వేలు", "పది వేల లోపు చూపించండి", "10000 రూపాయల్లో కావాలి"], "hi": ["मेरा बजट दस हज़ार है", "दस हज़ार तक की साड़ी"], "kn": ["ನನ್ನ ಬಜೆಟ್ ಹತ್ತು ಸಾವಿರ", "ಹತ್ತು ಸಾವಿರ ಒಳಗೆ ಬೇಕು"], "en": ["my budget is ten thousand", "something under ten thousand", "around Rs 10,000"]}
COUNTED = {"te": ["ఎన్ని చీరలు ఉన్నాయి?", "ఎంత మంది వస్తారు?", "ఎంత సేపు పడుతుంది?", "ఎంత దూరం?", "ఎంత వరకు ఓపెన్?", "పెళ్లికి ధరించడానికి చీర కావాలి"], "hi": ["कितनी साड़ियाँ हैं?", "कितने लोग आ सकते हैं?", "कितना समय लगेगा?", "कितने दिन लगेंगे?", "कितने बजे तक?"],
           "kn": ["ಎಷ್ಟು ಸೀರೆ ಇದೆ?", "ಎಷ್ಟು ಜನ ಬರಬಹುದು?", "ಎಷ್ಟು ಹೊತ್ತು ಆಗುತ್ತೆ?", "ಎಷ್ಟು ಗಂಟೆಗೆ?"], "en": ["How many do you have?", "How long does it take?", "How much time will it take?", "how far is it?"]}
OTHER = {"te": "మరి గ్రీన్ ది?", "hi": "और हरी वाली?", "kn": "ಮತ್ತೆ ಗ್ರೀನ್ ಸೀರೆ?", "en": "And the green one?"}
OWN_ORDER = {"te": ["నా ఆర్డర్ ఎక్కడ ఉంది?", "నిన్న ఆర్డర్ చేశాను"], "hi": ["मेरा ऑर्डर कहाँ है?", "मैंने कल ऑर्डर किया था"], "kn": ["ನನ್ನ ಆರ್ಡರ್ ಎಲ್ಲಿದೆ?", "ನಿನ್ನೆ ಆರ್ಡರ್ ಮಾಡಿದ್ದೆ"], "en": ["Where is my order?", "I ordered a saree yesterday", "what is the order status"]}


def of(rows: dict[str, list[str]]) -> list[Any]:
    return [pytest.param(language, line, id=f"{language}-{n}") for language, lines in rows.items() for n, line in enumerate(lines)]


@pytest.mark.parametrize(("language", "said"), of(NAMED))
def test_one_listed_item_named_and_no_price_asked_carries_the_note(language: str, said: str) -> None:
    assert noted(said, language=language)


@pytest.mark.parametrize(("language", "said"), of(ASKED) + of(BUDGET) + of(OWN_ORDER))
def test_a_price_a_budget_or_their_own_order_carries_none(language: str, said: str) -> None:
    assert not noted(said, language=language)


@pytest.mark.parametrize(("language", "said"), of(COUNTED))
def test_how_many_and_how_long_ask_for_no_price(language: str, said: str) -> None:
    assert noted(said, language=language)


@pytest.mark.parametrize("language", LANGS)
def test_another_item_after_a_price_question_has_no_note_for_two_turns(language: str) -> None:
    ask = ASKED[language][0]
    assert not noted(ask, OTHER[language], language=language) and not noted(ask, NAMED[language][0], OTHER[language], language=language)
    assert noted(ask, NAMED[language][0], NAMED[language][1], OTHER[language], language=language), "the third turn after it"
    assert noted(OTHER[language], language=language), "no price was asked before it"


def test_a_price_question_only_the_second_recogniser_understood_counts() -> None:
    assert not noted("ధర్మవరం పట్టు చీరలు", also=("धर्मावरम साड़ी कितने की है",))


@pytest.mark.parametrize("language", LANGS)
def test_fees_wait_in_the_same_way(language: str) -> None:
    wish = {"te": "డాక్టర్ గారిని కలవాలి", "hi": "डॉक्टर से मिलना है", "kn": "ಡಾಕ್ಟರ್ ಅವರನ್ನು ನೋಡಬೇಕು", "en": "I want to see the doctor"}[language]
    fee = {"te": "కన్సల్టేషన్ ఫీజు చెప్పండి", "hi": "कंसल्टेशन फीस बताइए", "kn": "ಕನ್ಸಲ್ಟೇಶನ್ ಫೀಸ್ ಹೇಳಿ", "en": "consultation fee please"}[language]
    assert noted(wish, language=language, raw=CLINIC) and not noted(fee, language=language, raw=CLINIC)


def test_no_note_on_a_goal_call_without_prices_or_for_an_employee_that_may_not_state_them() -> None:
    goal = OutboundCall(row_id=uuid.uuid4(), language="en", purpose="reminder", goal="Tell them the camp costs Rs 100")
    assert not noted("What camp?", language="en", outbound=goal)
    assert not noted(NAMED["en"][0], language="en", raw={**SHOP, "prices": []})
    assert not noted(NAMED["en"][0], language="en", employee=NO_PRICE)


FIRST = ["Always tell the price first.", "Give the price upfront for every saree.", "Tell the fee even if they do not ask.", "ముందు ధర చెప్పండి.", "ధర వెంటనే చెప్పండి", "पहले कीमत बताइए।", "ಮೊದಲು ಬೆಲೆ ಹೇಳಿ."]
NOT_FIRST = ["Never tell the price first.", "First ask what they need, then tell the price.", "Do not give prices at once.", "If they ask the price, tell it at once.", "Never tell fees on the phone, invite them to visit.", "ముందే ధర చెప్పకండి.", "पहले कीमत नहीं बताना।", "ಮೊದಲು ಬೆಲೆ ಹೇಳಬೇಡಿ.",
             "Our prices are fixed. First visit is free.", "Tell them we open at ten. Prices are on the tag."]


@pytest.mark.parametrize("note", FIRST)
def test_an_owner_who_wants_prices_told_first_is_quoted_as_the_rule_that_decides(note: str) -> None:
    system = call("te", None, raw={**SHOP, "notes": f"We are near the bus stand.\n{note}"})[0]
    content = shown(system, NAMED["te"][0])[0]
    assert f'it decides: "{note.rstrip(".।")}."' in content and "bus stand" not in content.split(owner_note.PRICE_MARK)[1]


@pytest.mark.parametrize("note", NOT_FIRST)
def test_other_words_about_prices_in_the_notes_change_nothing(note: str) -> None:
    assert noted(NAMED["te"][0], raw={**SHOP, "notes": note})


@pytest.mark.parametrize("language", LANGS)
def test_our_own_instructions_never_read_as_the_owners_wish(language: str) -> None:
    system = call(language, None, raw=SHOP)[0]
    assert persona.PRICE_WHEN_ASKED in system and price_note.owner_quote(system) == ""


def test_an_instruction_the_owner_whispered_for_this_reply_stands_alone() -> None:
    system = call("en", None, raw=SHOP)[0]
    whispered = f"the green one\n\n{owner_note.MARK} Tell them it is 9,000.]"
    assert shown(system, whispered, language="en")[0] == whispered


@pytest.mark.parametrize("language", LANGS)
def test_the_note_is_not_kept_and_not_spoken_when_the_model_repeats_it(language: str) -> None:
    note = owner_note.with_price_check("", persona.LANGUAGE_NAMES[language]).strip()
    content, spoken, history = shown(call(language, None, raw=SHOP)[0], NAMED[language][0], NAMED[language][1], language=language, reply=f"{note} Yes, we have it.")
    assert content.endswith(note) and spoken.strip() == "Yes, we have it."
    assert "PRICE CHECK" not in str(history) and "about cost in any way" not in str(history)


async def _pieces(text: str, size: int) -> AsyncIterator[str]:
    for i in range(0, len(text), size):
        yield text[i : i + size]


@pytest.mark.parametrize("size", [1, 7, 4000])
@pytest.mark.parametrize("shape", ["{}", "{open}", "({inner})", "({inner}", "[{inner}\n"])
@pytest.mark.parametrize("make", [owner_note.with_price_check, lambda text: owner_note.with_language(text, "English")])
def test_a_repeated_note_is_cut_in_round_brackets_and_without_its_end_too(size: int, shape: str, make: Any) -> None:
    note = make("").strip()
    text = shape.format(note, open=note[:-1], inner=note[1:-1]) + " Yes (we have it) [now]."
    cut: list[int] = []

    async def go() -> str:
        return "".join([p async for p in owner_note.unspoken(_pieces(text, size), lambda: cut.append(1))])

    assert asyncio.run(go()).strip() == "Yes (we have it) [now]." and cut == [1]


@pytest.mark.parametrize("text", ["(We checked the price.) It is there.", "Yes (price depends).", "[PRICE", "a (b [c] d) e"])
def test_any_other_bracket_is_spoken(text: str) -> None:
    async def go() -> str:
        return "".join([p async for p in owner_note.unspoken(_pieces(text, 2), lambda: None)])

    assert asyncio.run(go()) == text


OFFERED = [("ధర చెప్పమంటారా?", "హా చెప్పండి"), ("Shall I tell you the price?", "yes please"), ("మీ బడ్జెట్ ఎంత అండీ?", "పది లోపు"), ("आपका बजट कितना है जी?", "दस तक"), ("ಬೆಲೆ ಹೇಳಲಾ?", "ಹೌದು")]


@pytest.mark.parametrize(("ours", "said"), OFFERED)
def test_after_our_own_question_about_money_there_is_no_note(ours: str, said: str) -> None:
    before = [{"role": "user", "content": "x"}, {"role": "assistant", "content": ours}]
    assert not price_note.wanted([*before, {"role": "user", "content": said}])


@pytest.mark.parametrize("ours", ["ధర్మవరం పట్టు చీర తొమ్మిది వేల రూపాయలు అండీ.", "It is Rs 9,000."])
def test_a_price_we_told_counts_for_four_of_our_lines(ours: str) -> None:
    rest = [{"role": "user", "content": "సరే"}, {"role": "assistant", "content": "ఏ colour కావాలి?"}]
    last = {"role": "user", "content": "మరి కంచి చీర?"}
    assert not price_note.wanted([{"role": "assistant", "content": ours}, *rest * 3, last]) and price_note.wanted([{"role": "assistant", "content": ours}, *rest * 4, last])


@pytest.mark.parametrize("ours", ["We are open from 10 to 8, Monday to Saturday.", "We have a wide range of silk sarees. Which colour?", "ఉదయం 10:30 నుంచి రాత్రి 8:30 వరకు అండీ.", "We have 3 doctors.", "Sunday at 4, shall I note it?", "మా address MG Road, 2nd floor అండీ."])
def test_our_other_lines_do_not_take_the_note_away(ours: str) -> None:
    assert price_note.wanted([{"role": "user", "content": "hello"}, {"role": "assistant", "content": ours}, {"role": "user", "content": "ధర్మవరం చీరలు"}])


@pytest.mark.parametrize("said", ["హౌ మచ్", "రేటెంత", "అమౌంట్ చెప్పండి", "ರೇಟು ಹೇಳಿ", "NEET course ಫೀ", "किमत बताइए", "package details", "what is the rent", "deposit?", "EMI ఉందా"])
def test_plain_money_words_of_every_trade(said: str) -> None:
    assert price_note.of_money(said)


def test_the_note_is_a_rule_claims_nothing_and_names_the_language() -> None:
    note = owner_note.with_price_check("", "Telugu")
    assert "has not asked" not in note and "Then give the listed amount" in note and "The owner's own notes about prices win." in note and "Write in the call's language (Telugu)" in note and len(note) < 500


ALONG = "Always say the price along with the item"
OWNER_SAYS = [ALONG, "ధర కూడా చెప్పండి", "दाम साथ में बताओ", "ಬೆಲೆ ಕೂಡ ಹೇಳಿ", "Never tell fees on the phone", "Exact price is told in the shop", "Tell the price first"]


@pytest.mark.parametrize("words", OWNER_SAYS)
def test_the_owners_own_sentence_about_prices_rides_in_the_note_in_every_turn(words: str) -> None:
    system = call("te", None, raw={"notes": f"We sell silk. {words}. Parking is free.", "faqs": [], "prices": [{"name": "Silk saree", "paise": 900000}]})[0]
    assert price_note.owner_quote(system) == f"{words}." and price_note.waits(system)
    for said in ("పట్టు చీర కావాలి", "ధర ఎంత?"):   # also when a price was asked: "never tell fees" counts exactly then
        assert price_note.wanted([{"role": "user", "content": said}], owner=price_note.owner_quote(system))
    assert not price_note.wanted([{"role": "user", "content": f"x {owner_note.MARK} say 9,000]"}], owner=words)
    note = owner_note.with_price_check("x", "Telugu", f"{words}.")
    assert note.index(f'it decides: "{words}."') < note.index("Are the caller's words") and "even when the caller asks" in note and owner_note.caller_text(owner_note.with_price_check("x", "Telugu", words)) == "x"


def test_no_sentence_about_prices_no_line_and_the_note_as_it_is() -> None:
    system = call("te", None, raw={"notes": "We sell silk. How many cars can park?", "faqs": [{"q": "What is the fee?", "a": "Ask us."}], "prices": [{"name": "Silk saree", "paise": 900000}]})[0]
    assert price_note.owner_quote(system) == "" and "OWNER'S OWN WORDS ABOUT PRICES" not in system


def test_the_quote_keeps_a_heading_drops_amounts_and_stays_short() -> None:
    assert price_note.owner_words(["## Never say\nExact price\n## About\nPrice is Rs 500 for all [new]"]) == "Never say: Exact price." + owner_note.MORE   # (the heading tells; the price of "About" is no rule)
    many = price_note.owner_words([f"Say the price of item {i} only when the customer comes to the shop" for i in range(9)])
    assert len(many) <= 200 + len(owner_note.MORE) and many.endswith("shop." + owner_note.MORE) and many.count("Say the price") == 3
    assert len(price_note.owner_words(["say the price " + "word " * 90])) <= 300 + len(owner_note.MORE)


LONG = "We say the price with a smile to every customer who comes to our shop in the market near the old bus stand on every working day of the whole long year and also on the days before a festival"
BANS = ["Never tell saree prices on the phone", "Don\u2019t give the rate on calls", "ఫోన్ లో ధర చెప్పకండి", "ఫోన్ లో ధర చెప్పొద్దు", "फोन पर दाम मत बताओ", "फ़ोन पर कीमत नहीं बताना", "ಫೋನ್ ನಲ್ಲಿ ಬೆಲೆ ಹೇಳಬೇಡಿ"]


@pytest.mark.parametrize("ban", BANS)
def test_what_the_owner_forbids_stands_first_and_no_long_sentence_pushes_it_out(ban: str) -> None:
    assert price_note.owner_words([f"{LONG}. {ban}."]) == f"{ban}." + owner_note.MORE
    assert price_note.owner_words([f"Tell the price with the colour. {ban}."]) == f"{ban}. Tell the price with the colour."
    assert price_note.owner_words([f"{LONG}, never on Sunday. {ban}."]).endswith(f"{ban}."), "a long one that forbids too: both fit"
    one = price_note.owner_words([f"{LONG}, {LONG}, {ban}."])
    assert f"{ban}." in one and len(one) <= 300 + len(owner_note.MORE), "one very long sentence with the ban at its end"


def test_the_other_notes_win_when_something_was_left_out() -> None:
    wins = "The owner's other notes about prices win."
    system = call("te", None, raw={**SHOP, "notes": f"{LONG}. {BANS[0]}."})[0]
    assert wins in shown(system, NAMED["te"][0])[0] and f'it decides: "{BANS[0]}.' in shown(system, ASKED["te"][0])[0]
    system = call("te", None, raw={**SHOP, "notes": f"{BANS[0]}."})[0]
    assert "win." not in shown(system, NAMED["te"][0])[0].split(owner_note.PRICE_MARK)[1]


PRICE_LISTS = ["Dharmavaram pattu saree price Rs. 9,000. Kanchi rate Rs 15,000/-.", "ధర్మవరం ధర ₹9,000లు. కంచి ధర పదిహేను వేలు.", "धर्मावरम का दाम 9,000 रुपये। कांची का रेट ₹15,000/-", "ಧರ್ಮಾವರಂ ಬೆಲೆ ರೂ. 9,000. ಕಂಚಿ ದರ ₹15,000", "## What to tell about prices\nKanchi rate Rs 15,000/-"]


@pytest.mark.parametrize("notes", PRICE_LISTS)
def test_a_price_list_in_the_notes_is_no_rule_of_the_owner(notes: str) -> None:
    system = call("te", None, raw={**SHOP, "notes": notes})[0]
    assert price_note.owner_words([notes]) == price_note.owner_quote(system) == ""
    assert "The owner's own notes about prices win." in shown(system, NAMED["te"][0])[0] and price_note.wanted([{"role": "user", "content": ASKED["te"][0]}]) is False


def test_a_rule_beside_a_price_list_is_quoted_alone_and_whole() -> None:
    assert price_note.owner_words([f"{PRICE_LISTS[0]} {BANS[0]}."]) == f"{BANS[0]}." + owner_note.MORE
    assert price_note.owner_words(["Tell the price Rs 9,000/- first."]) == "Tell the price first."
    assert price_note.owner_words(["ధర ₹9,000లు అని చెప్పండి."]) == "ధర అని చెప్పండి."


def test_a_short_form_ends_no_sentence() -> None:
    for note in ("For silk, e.g. Kanchi, tell the price only in the shop.", "For big orders (approx. twenty pieces) say the rate after asking me."):
        assert price_note.owner_words([note]) == note.replace("(", "").replace(")", "")


def test_an_employees_and_a_corrections_words_count_and_our_own_lines_do_not() -> None:
    lines = employees_apply.block({"persona_in": "x", "name": "Ravi", "ask_first": ["give_discount"], "extra_instructions": "Never tell the fee on the phone. Be kind."})
    assert price_note.owner_words([employees_apply.own_words(lines)]) == "Never tell the fee on the phone."


@pytest.mark.parametrize("said", ["Yes, it is Rs 9,000. Which colour do you like?"])
def test_the_reply_itself_is_not_changed(said: str) -> None:
    assert shown(call("en", None, raw=SHOP)[0], NAMED["en"][0], language="en", reply=said)[1] == said


def test_the_note_and_the_calls_language_stand_together() -> None:
    both = owner_note.with_language(owner_note.with_price_check("ధర్మవరం చీరలు"), "Hindi")
    assert owner_note.PRICE_MARK in both and owner_note.LANGUAGE_MARK in both and owner_note.caller_text(both) == "ధర్మవరం చీరలు"


# ---- practice
def typed(monkeypatch: Any, *turns: tuple[str, str]) -> tuple[Model, Any]:
    model = Model()
    monkeypatch.setattr(tt, "_repo", lambda runtime: SimpleNamespace(get=lambda *a: None, fact_pack=lambda *a: SHOP))
    monkeypatch.setattr(tt, "_follow_up_of", lambda *a: None)
    ctx: Any = SimpleNamespace(principal=SimpleNamespace(token="tok"), tenant=SimpleNamespace(id=uuid.uuid4(), name="Test Sarees"))
    runtime: Any = SimpleNamespace(browser_voice=SimpleNamespace(fast_llm=lambda: model, model_ids=lambda: {"fast": "m"}))
    body = PracticeIn.model_validate({"turns": [{"who": who, "text": text} for who, text in turns], "language": "te", "training": {}})
    return model, asyncio.run(tt.practice_talk_training(ctx, runtime, body))


def test_typed_practice_carries_the_note_too(monkeypatch: Any) -> None:
    model, out = typed(monkeypatch, ("customer", NAMED["te"][0]))
    assert owner_note.PRICE_MARK in model.shown[0] and "PRICE" not in out.reply
    model, _ = typed(monkeypatch, ("customer", ASKED["te"][0]), ("assistant", "Rs 9,000 అండీ."), ("customer", OTHER["te"]))
    assert model.shown == [OTHER["te"]]


@arun
async def test_a_spoken_practice_call_carries_it_and_shows_it_nowhere() -> None:
    sock, limits = FakeSocket(), Limits(greeting=False)
    model = Model(owner_note.with_price_check("").strip() + " Yes, we have it.")
    parts = dataclasses.replace(fake_parts(), stt_for=lambda language: FakeStt(NAMED["en"][0], silence_ms=300), system_for=lambda language: call("en", None, raw=SHOP)[0])
    session = PracticeCallSession(sock, parts, tenant_id=TENANT, user_id=USER, language="en", limits=limits, ledger=Ledger(limits), usage=Usage())
    session.conv.llm = PhoneLlm(model, "Test Sarees", lambda: "en", on_event=session.note_event)
    run = asyncio.ensure_future(session.run())
    sock.feed_speech()
    await until(lambda: "timings" in sock.types())
    run.cancel()
    await asyncio.gather(run, return_exceptions=True)
    assert model.shown and all(owner_note.PRICE_MARK in content for content in model.shown)
    everything = str(sock.json) + str(session.conv.session.history)
    assert "we have it" in everything and "PRICE CHECK" not in everything and "about cost in any way" not in everything
