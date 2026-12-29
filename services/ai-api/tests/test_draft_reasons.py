"""29 Dec 2026, the owner's first live test ("Mee daggara pattu cheeralu vunnaya?") got no reply: the model answered, and the check threw the answer away without a word. Now every refusal has a
closed reason, the model is asked once more with that reason, a reply in Telugu (Hindi, Kannada) letters to the same language in English letters is a good answer, a reply with a price the owner wrote
is kept for one tap, and nothing ends silently: the message waits for the owner. Plus the words of "do you have ...?" price questions in every language. No network, no key, made-up shops only."""

# ruff: noqa: E501

from __future__ import annotations

import json
import uuid
from typing import Any

import httpx
import pytest

from app.assistant.language import Language, detect_language, detect_owner_language
from app.autoreply import drafter as drafter_mod
from app.autoreply.drafter import REFUSED, RETRY_HINTS, AnthropicDrafter, Draft, parse_why
from app.autoreply.prices import Prices, asked
from app.autoreply.runner import WAIT_TEXT, AutoReplyRunner
from tests.test_reply_prices import ITEM, Model, Repo, YesModel, one, ranged


def answer(text: str, gloss: str = "We have them.", confidence: Any = 0.9) -> str:
    return json.dumps({"text": text, "gloss_en": gloss, "confidence": confidence})


# ---- every refusal has its closed reason ---------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize(("raw", "why"), [
    ("no json here", "no_json"), ("[1, 2]", "no_json"), (answer("Yes, we have them.", confidence="sure"), "confidence"), (answer("x"), "length"), (answer("Yes, we have them.", gloss=""), "gloss"),
    (answer("అవును అండి, మా దగ్గర ఉన్నాయి."), "language"), (answer("Yes, see https://example.com"), "link"), (answer("Which one? Which colour? Which size? When?"), "questions"),
    (answer("Yes, they are Rs 4,500."), "amount")])
def test_every_refusal_has_its_reason(raw: str, why: str) -> None:
    made, reason = parse_why(raw, "en")
    assert made is None and reason == why and reason in REFUSED and set(RETRY_HINTS) == set(REFUSED)


def test_a_good_answer_has_no_reason() -> None:
    made, reason = parse_why(answer("Yes, we have silk sarees. Which kind would you like?"), "en")
    assert made is not None and reason is None and not made.money_hold


# ---- Tenglish, Hinglish, Kanglish -----------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize(("question", "roman"), [("Mee daggara pattu cheeralu vunnaya?", "te"), ("aapke paas silk saadi milegi kya", "hi"), ("nimma hatra pattu saree idiya? bele eshtu", "kn")])
def test_the_language_in_english_letters_is_known(question: str, roman: str) -> None:
    assert detect_language(question) == "en" and detect_owner_language(question) == roman


@pytest.mark.parametrize(("reply", "also", "written"), [
    ("Hi Ravi, మా దగ్గర Dharmavaram pattu, Kanchi pattu, soft silk చీరలు ఉన్నాయి అండి. మీకు ఏ రకం కావాలి?", "te", "te"),
    ("Avunandi, maa daggara Dharmavaram pattu, Kanchi pattu unnayi. Photos pampamantara?", "te", "en"),
    ("जी, हमारे पास Banarasi और Kanchi silk साड़ियाँ हैं। कौन सी देखनी है?", "hi", "hi"),
    ("ಹೌದು, ನಮ್ಮ ಹತ್ರ Mysore silk ಸೀರೆಗಳು ಇವೆ. ಯಾವುದು ಬೇಕು?", "kn", "kn")])
def test_a_reply_in_the_script_or_in_english_letters_to_a_roman_question_passes(reply: str, also: Language, written: str) -> None:
    made, reason = parse_why(answer(reply), "en", also)
    assert reason is None and made is not None and made.language == written


def test_a_reply_in_another_indian_script_is_still_refused() -> None:
    assert parse_why(answer("ಹೌದು, ನಮ್ಮ ಹತ್ರ ಸೀರೆಗಳು ಇವೆ."), "en", "te")[1] == "language"


def test_the_letters_for_a_roman_question_are_one_constant() -> None:
    assert drafter_mod.ROMAN_LETTERS in ("latin", "script") and "ENGLISH LETTERS" in drafter_mod.ROMAN


# ---- once more, with the reason -------------------------------------------------------------------------------------------------------------------------
def _drafter(*texts: Any, seen: list[dict[str, Any]] | None = None) -> AnthropicDrafter:
    left = list(texts)

    def reply(request: httpx.Request) -> httpx.Response:
        if seen is not None:
            seen.append(json.loads(request.content))
        nxt = left.pop(0)
        return nxt if isinstance(nxt, httpx.Response) else httpx.Response(200, json={"content": [{"type": "text", "text": nxt}], "usage": {"input_tokens": 100, "output_tokens": 10}})

    return AnthropicDrafter("sk-test", "claude-haiku-5-5", client=httpx.Client(transport=httpx.MockTransport(reply)))


CONTEXT = {**ITEM, "text": "Do you have silk sarees?", "facts": [{"kind": "notes", "text": "We sell silk sarees: Dharmavaram pattu, Kanchi pattu, soft silk."}]}


def test_a_refused_answer_is_asked_for_once_more_with_its_reason() -> None:
    seen: list[dict[str, Any]] = []
    d = _drafter(answer("Yes, they are Rs 4,500."), answer("Yes, we have Dharmavaram and Kanchi silk sarees. Which kind would you like?"), seen=seen)
    made = d.draft(CONTEXT)
    assert made is not None and d.why is None and len(seen) == 2
    assert RETRY_HINTS["amount"] in seen[1]["messages"][0]["content"] and RETRY_HINTS["amount"] not in seen[0]["messages"][0]["content"]


def test_twice_unusable_or_unreachable_is_no_draft_with_its_reason() -> None:
    d = _drafter("no json", "still no json")
    assert d.draft(CONTEXT) is None and d.why == "no_json"
    gone = _drafter(httpx.Response(529, json={}))
    assert gone.draft(CONTEXT) is None and gone.why == "unreachable"


# ---- a price the owner wrote: kept for one tap ----------------------------------------------------------------------------------------------------------
def test_a_reply_with_only_the_owners_amounts_is_kept_and_held() -> None:
    made, reason = parse_why(answer("Our silk sarees start from Rs 1,500 and go up to Rs 1,00,000."), "en", None, frozenset({150000, 10000000}))
    assert reason is None and made is not None and made.money_hold
    assert parse_why(answer("Our silk sarees are Rs 2,000."), "en", None, frozenset({150000}))[1] == "amount", "an amount the owner did not write is never kept"


class Fixed:
    """A drafter that gives one fixed Draft (or None) and says why."""

    def __init__(self, made: Draft | None, why: str | None = None) -> None:
        self.made, self.why = made, why
        self.contexts: list[dict[str, Any]] = []

    def draft(self, context: dict[str, Any]) -> Draft | None:
        self.contexts.append(context)
        return self.made


def test_the_runner_holds_a_priced_reply_for_the_owner_and_hands_the_saved_amounts_to_the_drafter() -> None:
    shop = {"ranges": [ranged("Pattu sarees", 1500, 100000, gst="included")]}
    made = Draft("Our pattu sarees start from Rs 1,500.", "en", "From Rs 1,500.", 0.9, False, money_hold=True)
    repo, fixed = Repo({**ITEM, "text": "pattu sarees price and do you deliver?"}, shop), Fixed(made)
    AutoReplyRunner(repo, fixed).run("tok")
    assert repo.priced == [] and repo.plain == [(made.text, True)], "kept, never sent by itself"
    assert 150000 in fixed.contexts[0]["allowed_amounts"] and 10000000 in fixed.contexts[0]["allowed_amounts"]


def test_never_silent_in_every_language() -> None:
    for text, lang in (("Do you open on Sunday?", "en"), ("ఆదివారం తెరిచి ఉంటుందా?", "te"), ("क्या रविवार को खुला है?", "hi"), ("ಭಾನುವಾರ ತೆರೆದಿರುತ್ತಾ?", "kn")):
        repo = Repo({**ITEM, "text": text})
        result = AutoReplyRunner(repo, Fixed(None, "language")).run("tok")
        assert result.held == 1 and repo.plain == [(WAIT_TEXT[lang], True)] and repo.skipped == [], text


def test_the_prompt_says_yes_first_speaks_as_the_shop_and_asks_nothing_unasked() -> None:
    system, _ = drafter_mod.build_prompt({**CONTEXT, "tenant_id": str(uuid.uuid4())}, "en")
    for part in ("answer YES first", "maa daggara", "never the customer's words 'you have'", "Do not mention prices or a budget unless", "do not ask about delivery unless", "rooms, dishes, repairs"):
        assert part in system, part
    assert "where it is to be delivered ONLY when they asked about delivery" in system


# ---- "do you have ...? price?" in every language and business: the price path takes them, the hold words still win -------------------------------------
SHOPS = {
    "saree": Prices.read({"ranges": [ranged(n, 1500, 100000, gst="extra", gst_bps=500) for n in ("Dharmavaram pattu sarees", "Kanchi pattu sarees", "Soft silk sarees", "Banarasi sarees", "Mysore silk sarees")]}),
    "school": Prices.read({"items": [one("Class 5", 2000, label="Admission fee", period="one_time"), one("Class 5", 32000, label="Yearly fee", period="per_year"), one("Dance class", 1500, period="per_month")]}),
    "hotel": Prices.read({"items": [one("Deluxe room", 2500), one("Family room", 4000)]}),
    "repair": Prices.read({"items": [one("AC service", 499), one("Washing machine repair", 350)]}),
    "food": Prices.read({"items": [one("Chicken biryani", 250, "plate"), one("Veg meals", 120, "plate")]}),
}
ANSWERED = {
    "saree": ["mee daggara pattu cheeralu unnaya? dhara entha?", "mee daggara pattu cheeralu unnaya? dara entha?", "mi daggara pattu chiralu unnaya dhara enta", "mee dhaggara pattu cheeralu unnaya price entha",
              "pattu cheeralu unnaya entha", "kanchipuram pattu sarees entha nunchi untayi", "sarees starting price entha", "మీ దగ్గర పట్టు చీరలు ఉన్నాయా? ధర ఎంత?", "ధర్మవరం పట్టు చీర ఎంత?",
              "nimma hatra pattu saree idiya? bele eshtu", "aapke paas silk saadi hai kya, kitne ki hai", "silk sarees range entha", "saree price?", "Do you have silk sarees? price?", "banarasi saree ka rate kya hai",
              "बनारसी साड़ी का रेट बताइए", "ಮೈಸೂರು silk ಸೀರೆ ಬೆಲೆ ಎಷ್ಟು?", "ಸೀರೆ ಬೆಲೆ ಎಷ್ಟು", "hello madam saree rates pampandi", "cheerala dharalu cheppandi"],
    "school": ["class 5 fees entha", "Class 5 yearly fee?", "class 5 admission fee kitni hai", "dance class fees per month", "5th class fees cheppandi", "dance class fee eshtu",
               "school fees kitni hai class 5", "what are your fees", "fees entha andi"],
    "hotel": ["deluxe room rent entha", "family room price per night?", "room rent kitna hai", "rooms unnaya? rent entha", "deluxe room ka kiraya kitna hai", "family room bele eshtu", "room price?",
              "what is the rent of the deluxe room", "deluxe room rate cheppandi", "rooms price range"],
    "repair": ["AC service price?", "ac service charges entha", "washing machine repair kitna lagega", "AC service rate cheppandi", "washing machine repair price", "AC service eshtu", "what is the price of AC service",
               "ac service ka rate", "repair price for washing machine", "AC service entha andi"],
    "food": ["chicken biryani price?", "chicken biryani plate entha", "veg meals rate kya hai", "veg meals plate kitne ka hai", "biryani entha andi", "chicken biryani bele eshtu", "meals price",
             "what is the price of veg meals", "chicken biryani ka rate", "veg meals ధర ఎంత"],
}
WAITS = {
    "saree": ["2 sarees entha", "rendu cheeralu entha", "last price entha", "wholesale rate for 50", "discount undha", "red saree price", "photo lo cheera dhara entha", "ee cheera dhara entha", "total entha",
              "parcel charges entha", "is ka rate kya hai", "same saree price", "starting price of the one you sent"],
    "school": ["ఐదో class fees ఎంత", "2 children fees entha", "fees discount undha", "class 5 fees total for 3 kids"],
    "hotel": ["room rent for 3 nights total", "room rent discount"],
    "repair": ["ac repair last price"],
    "food": ["50 plates biryani entha"],
}


@pytest.mark.parametrize(("shop", "text"), [(shop, t) for shop, ts in ANSWERED.items() for t in ts])
def test_a_plain_price_question_of_every_business_takes_the_price_path(shop: str, text: str) -> None:
    assert asked(text, SHOPS[shop]), (shop, text)


@pytest.mark.parametrize(("shop", "text"), [(shop, t) for shop, ts in WAITS.items() for t in ts])
def test_counts_totals_discounts_and_one_piece_still_wait(shop: str, text: str) -> None:
    repo = Repo({**ITEM, "text": text}, {"ranges": [], "items": []})
    assert not asked(text, SHOPS[shop]), (shop, text)
    assert repo.priced == []


def test_starting_price_and_range_only_for_saved_ranges() -> None:
    ranges = SHOPS["saree"]
    assert ranges.range_asked_ok("sarees starting price entha", ranges.entries[:3])
    single = Prices.read({"items": [one("Silk saree", 4500)]})
    assert not single.range_asked_ok("silk saree starting price", single.entries), "a single price is no range: a person answers"
    mixed = Prices.read({"items": [one("Silk saree", 4500)], "ranges": [ranged("Cotton saree", 500, 2000)]})
    assert not mixed.range_asked_ok("saree price range", mixed.entries)
    repo = Repo({**ITEM, "text": "silk saree starting price"}, {"items": [one("Silk saree", 4500)]})
    AutoReplyRunner(repo, Model("Silk saree")).run("tok")
    assert repo.priced == [], "held for a person"
    repo = Repo({**ITEM, "text": "silk saree price"}, {"items": [one("Silk saree", 4500)]})
    AutoReplyRunner(repo, Model("Silk saree")).run("tok")
    assert len(repo.priced) == 1


def test_a_yes_saying_model_never_prices_the_waiting_ones() -> None:
    raw = {"ranges": [ranged(n, 1500, 100000, gst="extra", gst_bps=500) for n in ("Dharmavaram pattu sarees", "Kanchi pattu sarees")]}
    for text in WAITS["saree"]:
        repo = Repo({**ITEM, "text": text}, raw)
        AutoReplyRunner(repo, YesModel()).run("tok")
        assert repo.priced == [], text
