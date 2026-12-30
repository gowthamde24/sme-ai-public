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
    good = json.dumps({"text": "Yes, we have Dharmavaram and Kanchi silk sarees. Which kind would you like?", "gloss_en": "We have them.", "confidence": 0.9,
                       "have": {"asked": "silk sarees", "from": "silk sarees", "answer": "yes"}})
    d = _drafter(answer("Yes, they are Rs 4,500."), good, seen=seen)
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
    for part in ("answer YES only when", "maa daggara", "never the customer's words 'you have'", "Do not mention prices or a budget unless", "do not ask about delivery unless", "rooms, dishes, repairs"):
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
    "hotel": ["deluxe room price entha", "family room price?", "room price kitna hai", "rooms unnaya? dhara entha", "deluxe room ka rate kitna hai", "family room bele eshtu", "room price?",
              "what is the price of the deluxe room", "deluxe room rate cheppandi", "rooms price range"],
    "repair": ["AC service price?", "ac service rate entha", "washing machine repair kitna lagega", "AC service rate cheppandi", "washing machine repair price", "AC service eshtu", "what is the price of AC service",
               "ac service ka rate", "repair price for washing machine", "AC service entha andi"],
    "food": ["chicken biryani price?", "chicken biryani plate entha", "veg meals rate kya hai", "veg meals plate kitne ka hai", "biryani entha andi", "chicken biryani bele eshtu", "meals price",
             "what is the price of veg meals", "chicken biryani ka rate", "veg meals ధర ఎంత"],
}
WAITS = {
    "saree": ["2 sarees entha", "rendu cheeralu entha", "last price entha", "wholesale rate for 50", "discount undha", "red saree price", "photo lo cheera dhara entha", "ee cheera dhara entha", "total entha",
              "parcel charges entha", "is ka rate kya hai", "same saree price", "starting price of the one you sent"],
    "school": ["ఐదో class fees ఎంత", "2 children fees entha", "fees discount undha", "class 5 fees total for 3 kids"],
    "hotel": ["room rent for 3 nights total", "room rent discount", "deluxe room rent entha", "room rent kitna hai", "deluxe room ka kiraya kitna hai", "what is the rent of the deluxe room"],
    "repair": ["ac repair last price", "ac service charges entha"],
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


# ---- a false yes or no (29 Dec 2026, "laptop repair chestara" at a phone repair shop: "Yes, laptops too") -----------------------------------------------
GUARD_SHOPS = {
    "phone": "Mobile phone repair: screen, battery, charging port.",
    "saree": "We sell silk sarees: Dharmavaram pattu, Kanchi pattu, soft silk.",
    "hotel": "Rooms: deluxe and family. Free breakfast. No swimming pool.",
    "school": "Classes: dance and music for children, weekends.",
    "clinic": "Treatments: root canal, cleaning, braces.",
}


def have(text: str, asked: str, source: str, answer_word: str) -> str:
    return json.dumps({"text": text, "gloss_en": "gloss of the reply", "confidence": 0.9, "have": {"asked": asked, "from": source, "answer": answer_word}})


@pytest.mark.parametrize(("shop", "question", "asked_thing", "source", "answer_word"), [
    ("phone", "Do you repair laptops?", "laptop repair", "Mobile phone repair", "yes"),
    ("phone", "laptop repair chestara?", "laptop repair", "Mobile phone repair: screen", "yes"),
    ("phone", "क्या आप लैपटॉप ठीक करते हैं?", "laptop repair", "Mobile phone repair", "yes"),
    ("phone", "ಲ್ಯಾಪ್‌ಟಾಪ್ ರಿಪೇರಿ ಮಾಡ್ತೀರಾ?", "laptop repair", "repair", "yes"),
    ("saree", "mee daggara lehenga unnaya?", "lehenga", "silk sarees", "yes"),
    ("saree", "mee daggara lehenga unnaya?", "lehenga", "Dharmavaram pattu", "no"),
    ("saree", "Do you have gents wear?", "gents wear", "We sell silk sarees", "yes"),
    ("saree", "cotton sarees milegi kya?", "cotton sarees", "silk sarees", "yes"),
    ("hotel", "Do you have a gym?", "gym", "Free breakfast", "yes"),
    ("hotel", "gym undha?", "gym", "Rooms: deluxe and family", "no"),
    ("school", "Do you teach yoga?", "yoga classes", "dance and music", "yes"),
    ("school", "ಕರಾಟೆ ಕ್ಲಾಸ್ ಇದೆಯಾ?", "karate class", "Classes: dance and music", "yes"),
    ("clinic", "Do you do teeth whitening?", "teeth whitening", "cleaning", "yes"),
    ("clinic", "పళ్ళు తెల్లగా చేస్తారా?", "teeth whitening", "Treatments: root canal", "yes"),
    ("phone", "Do you repair laptops?", "laptop repair", "Mobile phone repair: screen, battery", "maybe"),
])
def test_a_yes_or_no_the_facts_do_not_say_is_refused(shop: str, question: str, asked_thing: str, source: str, answer_word: str) -> None:
    assert drafter_mod._HAVE_ASKED.search(question) is not None or answer_word == "maybe", question
    made, why = parse_why(have("Yes, we do.", asked_thing, source, answer_word), "en", None, frozenset(), GUARD_SHOPS[shop], True)
    assert made is None and why in ("not_in_facts", "have_missing"), (question, why)


@pytest.mark.parametrize(("shop", "asked_thing", "source", "answer_word"), [
    ("phone", "phone screen repair", "Mobile phone repair: screen", "yes"), ("phone", "phone battery", "Mobile phone repair: screen, battery", "yes"),
    ("saree", "silk sarees", "silk sarees", "yes"), ("saree", "sarees", "We sell silk sarees", "yes"), ("saree", "pattu cheeralu", "Dharmavaram pattu, Kanchi pattu", "yes"),
    ("saree", "Kanchi silk", "Kanchi pattu", "yes"), ("hotel", "swimming pool", "No swimming pool", "no"), ("hotel", "breakfast", "Free breakfast", "yes"),
    ("school", "dance classes", "dance and music", "yes"), ("clinic", "braces", "Treatments: root canal, cleaning, braces", "yes"), ("phone", "laptop repair", "", "unknown")])
def test_a_yes_or_no_on_the_facts_own_words_passes(shop: str, asked_thing: str, source: str, answer_word: str) -> None:
    made, why = parse_why(have("A reply of the shop.", asked_thing, source, answer_word), "en", None, frozenset(), GUARD_SHOPS[shop], True)
    assert why is None and made is not None, (asked_thing, why)


HEADED = ("TIMINGS\nOpen Monday to Saturday.\nWHAT WE SELL\nSilk sarees, retail and wholesale. Any saree can be arranged; never promise it is in stock.\nSemi silk varieties: semi silk tissue.\n"
          "NOT SOLD HERE\nLehengas, gents wear.\nSOLD OUT\nBanarasi sarees, Gadwal.\nWE DO NOT REPAIR\nLaptops, printers\nమేము అమ్మేవి\nపట్టు చీరలు, కాటన్ చీరలు")


@pytest.mark.parametrize(("asked_thing", "source", "answer_word", "fine"), [
    ("silk sarees", "WHAT WE SELL: Silk sarees, retail and wholesale.", "yes", True), ("silk sarees", "WHAT WE SELL Silk sarees", "yes", True), ("silk sarees", "What we sell\nSilk sarees, retail", "yes", True),
    ("silk sarees", "WHAT WE SELL: Silk sarees, retail and wholesale. Any saree can be arranged; never promise it is in stock.", "yes", True), ("pattu cheeralu", "మేము అమ్మేవి: పట్టు చీరలు", "yes", True),
    ("lehengas", "NOT SOLD HERE: Lehengas", "no", True), ("lehengas", "NOT SOLD HERE: Lehengas", "yes", False), ("banarasi sarees", "SOLD OUT: Banarasi sarees", "yes", False),
    ("laptop repair", "WE DO NOT REPAIR: Laptops", "yes", False),
    ("lehengas", "WHAT WE SELL: Lehengas", "yes", False), ("cotton sarees", "WHAT WE SELL: cotton sarees", "yes", False), ("cotton sarees", "WHAT WE SELL: Silk sarees", "yes", False),   # not below that heading, not in the notes, another thing
    ("silk sarees", "WHAT WE SELL: retail and wholesale silk sarees", "yes", False), ("silk sarees", "TIMINGS: Silk sarees", "yes", False), ("silk sarees", "WHAT WE SELL: Silk sarees", "no", False)])
def test_a_line_quoted_with_its_heading_is_a_true_quotation(asked_thing: str, source: str, answer_word: str, fine: bool) -> None:
    """30 Dec 2026, a real shop: "Mee daggara pattu cheeralu vunnaya?" was held although the notes say it; the model had copied the heading above the line too."""
    made, why = parse_why(have("A reply of the shop.", asked_thing, source, answer_word), "en", None, frozenset(), HEADED, True)
    assert (made is not None and why is None) if fine else why == "not_in_facts", (source, why)


@pytest.mark.parametrize(("facts", "asked_thing", "source"), [
    ("Laptops and phones\nPhone repair, screen change", "laptop repair", "Laptops and phones: Phone repair"), ("Phone covers\nLaptop bags", "laptop covers", "Phone covers: Laptop bags"),
    ("SILK SAREES\nLehengas in cotton, blouses", "silk lehenga", "SILK SAREES: Lehengas"), ("- Mutton curry\n- Chicken biryani", "mutton biryani", "Mutton curry: Chicken biryani"),
    ("AC repair\nFridge installation", "AC installation", "AC repair: Fridge installation"), ("2 BHK flats\n3 shops", "3 BHK flat", "2 BHK flats: 3 shops"),
    ("Class 5 tuition\n6 to 8 pm", "Class 6 tuition", "Class 5 tuition: 6 to 8 pm")])
def test_two_neighbouring_lines_never_become_one_thing(facts: str, asked_thing: str, source: str) -> None:
    assert parse_why(have("Yes, we do.", asked_thing, source, "yes"), "en", None, frozenset(), facts, True) == (None, "not_in_facts"), source


def test_the_field_is_needed_only_when_something_is_asked_for() -> None:
    plain = json.dumps({"text": "We are open on Sunday.", "gloss_en": "Open on Sunday.", "confidence": 0.9})
    assert parse_why(plain, "en", None, frozenset(), GUARD_SHOPS["hotel"], False)[1] is None
    assert parse_why(plain, "en", None, frozenset(), GUARD_SHOPS["hotel"], True)[1] == "have_missing"


def test_a_false_yes_is_asked_again_and_then_waits_for_the_owner() -> None:
    seen: list[dict[str, Any]] = []
    context = {**ITEM, "text": "laptop repair chestara?", "facts": [{"kind": "notes", "text": GUARD_SHOPS["phone"]}]}
    wrong = have("Avunandi, laptops kuda repair chestam.", "laptop repair", "Mobile phone repair", "yes")
    right = have("Laptop repair gurinchi owner ni adigi cheptam andi.", "laptop repair", "", "unknown")
    d = _drafter(wrong, right, seen=seen)
    assert d.draft(context) is not None and len(seen) == 2 and RETRY_HINTS["not_in_facts"] in seen[1]["messages"][0]["content"]
    twice = _drafter(wrong, wrong)
    assert twice.draft(context) is None and twice.why == "not_in_facts"
    repo = Repo({**ITEM, "text": "laptop repair chestara?"})
    result = AutoReplyRunner(repo, Fixed(None, "not_in_facts")).run("tok")
    assert result.held == 1 and repo.plain == [(WAIT_TEXT["en"], True)], "held for the owner, nothing said"


def test_the_prompt_asks_for_the_field_and_never_widens() -> None:
    system, _ = drafter_mod.build_prompt({**CONTEXT, "tenant_id": str(uuid.uuid4())}, "en")
    assert '"have": null when the customer did not ask' in system and "A similar thing is not the same thing" in system and "never say yes, never say no" in system


# ---- the review of 2ba75044: a rent, a night or a charge only for a price saved as that; a hold word of another name; never yes on "not sold" ----------
RENT_SHOP = {"items": [one("2 BHK flat", 4500000), one("Canon camera", 45000), one("Bridal lehenga", 25000), one("Kanchi saree", 5500), one("Deluxe room", 2500),
                       one("Studio apartment", 18000, label="Rent", period="per_month"), one("Function hall", 30000, period="per_day"), one("Consultation", 400), one("AC service", 499),
                       one("Class 5", 2000, label="Admission fee", period="one_time"), one("Shop cleaning", 900)]}


@pytest.mark.parametrize(("text", "name"), [
    ("2 bhk flat rent entha", "2 BHK flat"), ("canon camera rent", "Canon camera"), ("lehenga rent", "Bridal lehenga"), ("kanchi saree rent entha", "Kanchi saree"), ("कांची साड़ी किराया कितना", "Kanchi saree"),
    ("function hall rent per night", "Function hall"), ("night consultation charges", "Consultation"), ("camera service charges", "Canon camera"), ("canon camera charges entha", "Canon camera"),
    # the final decision (29 Dec 2026): rent words and charges never take the price path; these were still wrong in the review
    ("washing machine service charges", "AC service"), ("room cooler rent", "Deluxe room"), ("dining room table rent", "Deluxe room"), ("2 bhk hall kitchen flat rent", "2 BHK flat"),
    ("check saree service charges", "Kanchi saree"), ("deluxe room rent", "Deluxe room"), ("deluxe room rent entha", "Deluxe room"),
    ("AC service charges entha", "AC service"), ("function hall rent", "Function hall")])
def test_a_rent_night_or_charge_not_saved_as_such_waits(text: str, name: str) -> None:
    repo = Repo({**ITEM, "text": text}, RENT_SHOP)
    AutoReplyRunner(repo, Model(name)).run("tok")
    assert repo.priced == [], (text, repo.priced)


@pytest.mark.parametrize(("text", "name"), [("deluxe room price entha", "Deluxe room"), ("studio apartment rent entha", "Studio apartment")])
def test_a_room_price_and_a_saved_rent_are_still_told(text: str, name: str) -> None:
    """As live before (76d4e6a7): "rent" is a word of the saved price when its label says Rent; then it is told. Rent is no price word by itself."""
    repo = Repo({**ITEM, "text": text}, RENT_SHOP)
    AutoReplyRunner(repo, Model(name)).run("tok")
    assert len(repo.priced) == 1, text


@pytest.mark.parametrize("text", ["tuition fee entha", "coaching fees kitni hai", "college fees entha", "for my shop sarees price", "for shop price"])
def test_other_fees_and_a_hold_word_of_another_name_wait(text: str) -> None:
    assert not asked(text, Prices.read(RENT_SHOP)), text


def test_a_hold_word_of_the_name_meant_is_that_name() -> None:
    assert asked("shop cleaning price", Prices.read(RENT_SHOP))


NOT_SOLD = "We sell silk sarees: Dharmavaram pattu, Kanchi pattu. We don't sell cotton sarees. Banarasi sarees are sold out. The old branch is closed. Organza no longer available."


@pytest.mark.parametrize(("asked_thing", "source", "answer_word", "ok"), [
    ("cotton sarees", "cotton sarees", "yes", False), ("cotton sarees", "We don't sell cotton sarees", "no", True), ("cotton sarees", "silk sarees", "yes", False),
    ("banarasi sarees", "Banarasi sarees", "yes", False), ("banarasi sarees", "Banarasi sarees are sold out", "no", True), ("organza", "Organza", "yes", False),
    ("old branch", "The old branch is closed", "no", True), ("silk sarees", "silk sarees", "yes", True), ("Kanchi pattu", "Kanchi pattu", "yes", True)])
def test_never_yes_on_not_sold_sold_out_or_closed(asked_thing: str, source: str, answer_word: str, ok: bool) -> None:
    made, why = parse_why(have("A reply of the shop.", asked_thing, source, answer_word), "en", None, frozenset(), NOT_SOLD, True)
    assert (why is None) == ok, (asked_thing, source, answer_word, why)


def test_the_prompt_says_yes_only_for_the_very_thing() -> None:
    system, _ = drafter_mod.build_prompt({**CONTEXT, "tenant_id": str(uuid.uuid4())}, "en")
    assert "answer YES only when the facts, notes or lists name that very thing" in system and "cotton when only silk is" in system and "closed or sold out, say that" in system



# ---- the last review round (29 Dec 2026): notes in Indian letters, two-letter names, every word and number, "unknown" that says yes, more negations ----------
@pytest.mark.parametrize(("facts", "asked_thing", "source", "answer_word", "ok"), [
    ("పట్టు చీరలు ఉన్నాయి.", "silk sarees", "పట్టు చీరలు", "yes", True), ("पट्टू साड़ी मिलती है", "silk saree", "पट्टू साड़ी", "yes", True), ("ರೇಷ್ಮೆ ಸೀರೆ ಇವೆ", "silk saree", "ರೇಷ್ಮೆ ಸೀರೆ", "yes", True),
    ("కాటన్ చీరలు అమ్మము", "cotton sarees", "కాటన్ చీరలు అమ్మము", "no", True), ("పట్టు చీరలు ఉన్నాయి.", "cotton sarees", "పట్టు చీరలు", "yes", False),
    ("AC service, TV repair", "AC service", "AC service", "yes", True), ("AC service, TV repair", "TV repair", "TV repair", "yes", True),
    ("2 BHK flats", "3 BHK flat", "2 BHK flats", "yes", False), ("Class 5 fees", "Class 6", "Class 5", "yes", False), ("Washing machine repair", "sewing machine repair", "Washing machine repair", "yes", False),
    ("Mobile phone repair: screen", "laptop screen", "Mobile phone repair: screen", "yes", False), ("Mobile phone repair: screen", "phone screen", "Mobile phone repair: screen", "yes", True),
    ("We don’t sell cotton sarees", "cotton sarees", "cotton sarees", "yes", False), ("We won't open on Sunday", "Sunday opening", "open on Sunday", "yes", False),
    ("All sarees except cotton sarees", "cotton sarees", "cotton sarees", "yes", False), ("Sold out: Banarasi; Gadwal; Uppada", "Gadwal sarees", "Gadwal", "yes", False),
    ("Organza sarees finished", "organza sarees", "Organza sarees", "yes", False), ("Kids wear coming soon", "kids wear", "Kids wear", "yes", False),
    ("ಮಕ್ಕಳ ಬಟ್ಟೆ ಮಾಡಲ್ಲ", "kids wear", "ಮಕ್ಕಳ ಬಟ್ಟೆ ಮಾಡಲ್ಲ", "yes", False), ("Free parking, no charge", "parking", "Free parking", "yes", True),
    ("No 1 silk sarees in town", "silk sarees", "No 1 silk sarees", "yes", True)])
def test_the_guard_reads_every_word_number_script_and_negation(facts: str, asked_thing: str, source: str, answer_word: str, ok: bool) -> None:
    made, why = parse_why(have("A reply of the shop.", asked_thing, source, answer_word), "en", None, frozenset(), facts, True)
    assert (why is None) == ok, (facts, asked_thing, why)


@pytest.mark.parametrize(("reply", "lang"), [("Yes, we have them.", "en"), ("Hi Ravi, avunandi, unnayi.", "en"), ("हाँ जी, मिलेगा।", "hi"), ("ಹೌದು, ಇದೆ.", "kn"), ("అవునండి, ఉన్నాయి.", "te")])
def test_unknown_with_a_yes_is_a_yes(reply: str, lang: Language) -> None:
    assert parse_why(have(reply, "lehenga", "", "unknown"), lang, None, frozenset(), "silk sarees", True)[1] == "not_in_facts"
    assert parse_why(have("We will ask the owner and tell you.", "lehenga", "", "unknown"), "en", None, frozenset(), "silk sarees", True)[1] is None


def test_the_new_field_gets_more_room() -> None:
    seen: list[dict[str, Any]] = []
    _drafter(answer("We are open on Sunday."), seen=seen).draft({**ITEM, "text": "Are you open on Sunday?"})
    assert seen[0]["max_tokens"] >= 550


@pytest.mark.parametrize(("text", "lang"), [("Do you deliver to Kavali?", None), ("Is there parking? my name is Ravi andi", None), ("saree kavali", "te"), ("root canal chestara", "te"), ("pattu saree beku", "kn")])
def test_weak_words_decide_only_without_an_english_phrase(text: str, lang: str | None) -> None:
    assert drafter_mod.roman_language(text, "en") == lang
