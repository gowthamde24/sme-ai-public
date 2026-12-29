"""28 Dec 2026: an automatic WhatsApp reply may tell the shop's OWN saved prices when the customer asks (app/autoreply/prices.py): who asks, which prices may be told, the fixed texts, and the way through the runner. No network, no key."""

# ruff: noqa: E501

from __future__ import annotations

import json
import re
import uuid
from typing import Any

import httpx
import pytest

from app.autoreply import price_texts as texts
from app.autoreply.drafter import AnthropicDrafter, Draft
from app.autoreply.prices import (
    MAX_SHOWN,
    Pick,
    Prices,
    asked,
    gst_named,
    language_of,
    names_a_price,
    pick_prompt,
    read_pick,
    units_named,
)
from app.autoreply.repository import PostgrestAutoReplyRepository
from app.autoreply.rules import must_hand_over, promises_follow_up
from app.autoreply.runner import AutoReplyRunner
from app.autoreply.send_on_request import SendOnRequestFlow
from app.employees.apply import NO_PRICES
from app.tenancy.repository import InvalidInput, RepositoryError, TokenRejected, UpstreamError


def one(name: str, rupees: Any, unit: str = "piece", **more: Any) -> dict[str, Any]:
    return {"name": name, "unit": unit, "rupees": rupees, "label": None, "period": None, "tax_bps": None, "gst": "included", "gst_bps": None, "answerable": True, "hold": None, "two_prices": False, **more}   # (998869: GST answered, "included")


def ranged(name: str, low: int, high: int | None, **more: Any) -> dict[str, Any]:
    return {"name": name, "from_rupees": low, "up_to_rupees": high, "unit": None, "gst": "included", "gst_bps": None, "answerable": True, "hold": None, **more}


RAW: dict[str, Any] = {   # a saree shop, a school, a clinic, a grocer, a rental and a hotel in one
    "items": [
        one("Kanchi Pattu Saree", 5500), one("Cotton Saree", 900), one("Bridal Lehenga", 125000), one("Tea", 20), one("Basmati Rice", 120, "kg"), one("Consultation", 400, "service"),
        one("Class 5", 2000, label="Admission fee", period="one_time"), one("Class 5", 32000, label="Yearly fee", period="per_year"), one("2 BHK Flat", 18000, label="Rent", period="per_month"),
        one("Gym", 1500, period="per_month"), one("Blouse (Silk)", 800), one("Blouse (Cotton)", 450), one("Shawl (Wool)", 1200),
        one("Laptop", 45000, tax_bps=1800, answerable=False), one("Fan", 1800, answerable=False, two_prices=True), one("Fan", 2100, answerable=False, two_prices=True)],
    "ranges": [ranged("Banarasi", 3000, 25000), ranged("Dharmavaram", 4000, None), ranged("పట్టు చీర", 5000, 60000)],
    "facts": ["Silk Dupatta Rs 650"],
}
PRICES = Prices.read(RAW)


# ---- who asks for a price, and for nothing else about money ------------------------------------------------------------------------------------------
@pytest.mark.parametrize("text", [
    "What is the price?", "How much?", "Kanchi price please", "price range of banarasi", "what are your rates", "What is the consultation fee?", "Class 5 fees?", "2 BHK rent price", "cost of a bridal lehenga",
    "ఎంత?", "ఫీజు ఎంత",
    "कीमत क्या है", "कितना लगेगा", "फीस कितनी है", "रेट बताइए", "कितने पैसे?",
    "ಬೆಲೆ ಎಷ್ಟು", "ಫೀಸ್ ಎಷ್ಟು ಆಗುತ್ತೆ", "ದರ ಹೇಳಿ",
    "entha", "yenta", "how much sir", "how much is it, madam?", "ఎంత సార్", "कितना है सर", "ಎಷ್ಟು ಸರ್", "kitna hai bhaiya", "ಸೀರೆ ಎಷ್ಟಕ್ಕೆ", "kanchi saree entha andi", "dhara entha", "rate entha", "kitna hai", "keemat batao", "daam kya hai", "kitna lagega", "eshtu", "bele eshtu", "fees kitni hai"])
def test_a_plain_price_question_is_answered_from_the_saved_prices(text: str) -> None:
    assert names_a_price(text) and asked(text, PRICES), text
    assert not asked(text, Prices()), "nothing saved: as before"


@pytest.mark.parametrize("text", [
    "price and can you give 20 % off", "price? any discount?", "what is your best price", "last price?", "final price for kanchi", "price for 10 sarees", "price of two sarees", "wholesale price", "bulk rate please", "price with GST?", "is GST in the price?",
    "price and how much advance", "total price for all", "can you give it for 3000, price is too high", "is the price negotiable", "why is the price so high", "how much is the delivery charge", "price including courier", "what offer price", "emi price",
    "ధర ఎంత, తగ్గిస్తారా", "ధర ఎంత, డిస్కౌంట్ ఉందా", "మొత్తం ఎంత", "హోల్ సేల్ రేటు ఎంత", "పది చీరలు ధర ఎంత", "3000 కి ఇస్తారా, ధర ఎంత", "अडवांस नहीं, जीएसटी के साथ रेट", "कीमत कितनी है, कुछ कम करो", "कुल कितना", "थोक रेट", "दस साड़ी की कीमत",
    "ಬೆಲೆ ಎಷ್ಟು, ಕಡಿಮೆ ಮಾಡಿ", "ಒಟ್ಟು ಎಷ್ಟು", "ಸಗಟು ಬೆಲೆ", "rate entha takkuva cheyyandi", "kitna hai, kuch kam karo", "bele eshtu, kadime madi", "motham entha", "kul kitna", "price for 5 kg rice"])
def test_a_price_question_with_more_about_money_waits_for_a_person(text: str) -> None:
    assert not asked(text, PRICES), text


@pytest.mark.parametrize("text", [
    "Do you have Kanchi sarees?", "I will come tomorrow", "how much time does it take", "how much stock is left", "how many colours", "the price is ok, I will come tomorrow", "thanks for the price", "I am not asking the price", "Is it separate?", "corporate office",
    "టైమ్ ఎంత పడుతుంది", "ఎంత సేపు పడుతుంది", "ఎంత దూరం", "ఎంతమంది ఉన్నారు", "ధర వద్దు", "ధర బాగుంది", "कितने बजे खुलता है", "कितना समय लगेगा", "कितने लोग", "कितनी दूर है", "रेट ठीक है", "ಎಷ್ಟು ಹೊತ್ತು ಆಗುತ್ತೆ", "ಎಷ್ಟು ಗಂಟೆಗೆ", "ಎಷ್ಟು ದೂರ", "ಬೆಲೆ ಬೇಡ",
    "entha time paduthundi", "kitne baje", "kitne din lagega", "eshtu hottu"])
def test_what_asks_for_no_price_reads_none(text: str) -> None:
    assert not names_a_price(text), text


# ---- the review of 28 Dec 2026 (M3): a price is named, but this is another matter ---------------------------------------------------------------------
@pytest.mark.parametrize("text", [
    "I paid the fees yesterday, please send the receipt", "నాకు ధరలు పంపొద్దు", "The saree is torn, what was its price? I want to return it", "What did it cost?", "you sent the wrong one, what is the price of this", "can I exchange it, what is the price", "I am a dealer, what is your price",
    "price for resellers", "the price is too much", "do not send prices", "don't send me rates", "why did the rate change", "I already bought it, price?", "what is the price, my friend got it for less", "need the bill with price", "the other shop has a better price",
    "ఫీజు కట్టాను, రసీదు పంపండి", "చీర చిరిగింది, ధర ఎంత", "తిరిగి ఇస్తాను, ధర ఎంత", "డీలర్ ధర ఎంత", "నిన్న కొన్నాను, ధర ఎంత", "ధర ఎందుకు పెరిగింది", "తప్పు చీర వచ్చింది ధర ఎంత",
    "फीस भर दी, रसीद भेजो", "साड़ी फटी है, कीमत क्या थी", "वापस करना है, रेट क्या है", "डीलर रेट क्या है", "रेट मत भेजो", "दाम नहीं चाहिए", "गलत साड़ी आई, कीमत बताओ",
    "ಫೀಸ್ ಕಟ್ಟಿದ್ದೇನೆ, ರಸೀದಿ ಕಳಿಸಿ", "ಸೀರೆ ಹರಿದಿದೆ, ಬೆಲೆ ಎಷ್ಟು", "ವಾಪಸ್ ಕೊಡಬೇಕು, ಬೆಲೆ ಎಷ್ಟು", "ಡೀಲರ್ ಬೆಲೆ ಎಷ್ಟು", "ಬೆಲೆ ಕಳಿಸಬೇಡಿ", "ನಿನ್ನೆ ತಗೊಂಡೆ, ಬೆಲೆ ಎಷ್ಟು",
    "फीस भर दी, फीस की रसीद", "ఫీజు కట్టేసాను", "fees submit kar di", "please rate us", "will the rates go down", "ధర చెప్పండి, ఐదు వందలకి ఇస్తారా", "dhara entha, veyyi ki istara", "कीमत बताओ, पांच सौ में दोगे", "ಬೆಲೆ ಎಷ್ಟು, ಸಾವಿರಕ್ಕೆ ಕೊಡ್ತೀರಾ", "keemat batao, hazaar mein doge",
    "fees kattanu, receipt pampandi", "dharalu pampoddu", "cheera chirigindi, dhara entha", "saree phati hai, kitne ki thi", "rate mat bhejo", "wapas karna hai, keemat batao", "bele kalisabedi", "seere haridide, bele eshtu"])
def test_a_paid_returned_or_unwanted_price_is_no_question(text: str) -> None:
    assert not asked(text, PRICES), text


@pytest.mark.parametrize("text", [
    "What is the price of the Kanchi Pattu Saree?", "Banarasi price range please", "How much is a cotton saree?", "price of the silk blouse", "consultation fee?", "Class 5 yearly fee?", "How much is the rent for the 2 BHK flat", "gym fees per month", "Basmati rice price per kg", "hello, tell me the rates",
    "నమస్తే, పట్టు చీర ధర ఎంత అండి?", "మీ దగ్గర చీరల రేట్లు చెప్పండి",
    "क्लास की सालाना फीस कितनी है?", "आपके रेट क्या हैं?",
    "ನಿಮ್ಮ ಬೆಲೆಗಳು ಹೇಳಿ",
    "pattu cheera dhara entha andi", "cotton cheera rate cheppandi", "banarasi saree ka rate kya hai", "cotton saree bele eshtu", "gym fees eshtu"])
def test_ten_good_questions_in_every_language_are_answered(text: str) -> None:
    assert asked(text, PRICES) and language_of(text), text


# ---- what the database gave --------------------------------------------------------------------------------------------------------------------------
def told(raw: Any) -> list[str]:
    return [f"{e.title}={e.low}" for e in Prices.read(raw).entries]


def test_only_items_and_ranges_that_may_be_told_are_read() -> None:
    names = [e.title for e in PRICES.entries]
    assert {"Banarasi", "Dharmavaram", "Bridal Lehenga", "Class 5 (Yearly fee)", "Class 5 (Admission fee)", "Blouse, Silk", "Blouse, Cotton"} <= set(names)
    assert not any(w in " ".join(names) for w in ("Laptop", "Fan", "Dupatta")), "tax on top, two amounts for one thing, and an approved fact"


@pytest.mark.parametrize("rows", [
    [one("Tile", 1200, gst="extra", gst_bps=1800), one("Tile", 1200)], [one("Tile", 1200, tax_bps=1800, answerable=False), one("Tile", 1200)], [one("Tile", 1200), one("tiles", 1300, two_prices=True, answerable=False)],
    [one("Tile", 1200, tax_bps=1800), one("Tile", 900, label="Second quality")], [one("Tile", 1200, gst="extra", gst_bps=1800), one("Tile", 1200, gst="extra", gst_bps=500)], [one("Tile", 1200, gst="maybe"), one("Tile", 1200)],
    [one("Tile", 1200), one("Tile", 1300)], [one("Tile", 1200, "crate"), one("Tile", 1200)], [one("Tile", 1200, label="Floor", gst="extra"), one("Tile", 1100, label="Wall")], [one("Tile (Floor)", 1200, answerable=False), one("Tile (Wall)", 1100)]])
def test_when_one_row_of_a_name_may_not_be_told_no_row_of_it_is(rows: list[Any]) -> None:
    assert told({"items": [*rows, one("Pipe", 300)], "ranges": []}) == ["Pipe=300"] == told({"items": [*reversed(rows), one("Pipe", 300)], "ranges": []})
    assert told({"items": [rows[0] | {"answerable": False}, one("Pipe", 300)], "ranges": [ranged("Tiles", 500, 5000)]}) == ["Pipe=300"], "no range with that name either"
    assert told({"items": [one("Tile", 1200)], "ranges": [ranged("Tile", 500, 5000)]}) == [], "a price and a range for one thing are two answers"


@pytest.mark.parametrize(("shut", "open_"), [("Blouse Silk", "Blouse (Silk)"), ("Office Chair (Mesh)", "Office Chair Mesh"), ("Office Chair Mesh", "Office Chair (Mesh)"), ("Silk Blouses", "blouse (silk)")])
def test_one_thing_with_and_without_brackets_is_one_name(shut: str, open_: str) -> None:
    for rows in ([one(shut, 800, answerable=False), one(open_, 800)], [one(shut, 800, gst="extra", gst_bps=500), one(open_, 800)], [one(shut, 800), one(open_, 900)]):
        assert told({"items": [*rows, one("Pipe", 300)]}) == ["Pipe=300"] == told({"items": [one("Pipe", 300), *reversed(rows)]})
    assert len(told({"items": [one(shut, 800), one(open_, 800)]})) == 1


def test_a_question_with_a_closed_name_waits() -> None:
    shop = Prices.read({"items": [one("Chair", 900), one("Office Chair", 4000, answerable=False), one("Laptop", 45000, tax_bps=1800), one("Table", 700, two_prices=True), one("Dining Table", 9000)]})
    assert [e.name for e in shop.entries] == ["Chair", "Dining Table"] and set(shop.closed) == {"chair office", "laptop", "table"}
    for text in ("Office chair price?", "office chairs price", "price of a chair for my office", "Laptop price?", "laptops ka rate kya hai", "table price", "dining table and table price"):
        assert not asked(text, shop), text
    for text in ("chair price?", "dining table price?", "Dining Tables price"):
        assert asked(text, shop), text
    assert "chair office" in pick_prompt("Shop", shop.offered("price"), [], shop.closed)


@pytest.mark.parametrize("name", ["Free Blouse", "Saree with free blouse", "ఉచిత డెలివరీ", "ఫ్రీ బ్లౌజ్", "फ्री ब्लाउज", "मुफ़्त चाय", "ಉಚಿತ ಬ್ಲೌಸ್", "Tea wa.me/91", "Saree www.shop.in", "Saree shop.com", "Tea 98 48 02 23 38", "Tea 9848022338", "Tea ౯౮ ౪౮ ౦౨ ౨౩", "Saree 20% less", "Tea me@shop"])
def test_a_name_with_something_free_a_link_or_a_number_is_closed(name: str) -> None:
    assert told({"items": [one(name, 80), one("Pipe", 300)]}) == ["Pipe=300"]
    assert told({"items": [one("Tea", 20, label=name), one("Pipe", 300)]}) == ["Pipe=300"]
    assert told({"items": [one("Freedom Shirt", 500), one("Class 10", 900), one("Bolt M8 10 mm", 20)]}) == ["Freedom Shirt=500", "Class 10=900", "Bolt M8 10 mm=20"]


def test_the_same_row_twice_the_older_shape_and_doubtful_rows() -> None:
    assert told({"items": [one("Tea", 20), one("Class 5", 2000), one("Class 5", 32000), one("Tea", 20)]}) == ["Tea=20"]
    older = Prices.read({"items": [{"name": "Tea", "unit": "piece", "rupees": 20}], "ranges": [{"name": "Banarasi", "from_rupees": 3000, "up_to_rupees": 25000}]})
    assert not older and older.holds == (("banarasi", "gst_not_said"), ("tea", "gst_not_said")), "the shape before 998869 says nothing about GST: nothing is told"
    doubtful: list[Any] = [None, [], "x", {}, {"items": None}, {"items": [None, 3, {}, {"name": "A"}, one("", 5), one("Ok", 0), one("Yes", True), one("No", "5"), one("Combo Offer", 999), one("Rs 499 Saree", 499), one("Soap", 30, "crate"), one("Cement", 400, "50 kg bag"), one("Bolt", 150, gst="extra", gst_bps="5")]}]
    for raw in doubtful:
        assert not Prices.read(raw), raw


# ---- the reply: fixed texts, saved names and amounts ----------------------------------------------------------------------------------------------------
ASK = {"en": "price?", "te": "ధర ఎంత", "hi": "कीमत क्या है", "kn": "ಬೆಲೆ ಎಷ್ಟು", "te-en": "dhara entha", "hi-en": "keemat kya hai", "kn-en": "bele eshtu"}


def says(raw: list[Any], lang: str = "en", ranges: list[Any] | None = None, **more: Any) -> str:
    prices = Prices.read({"items": raw, "ranges": ranges or []})
    made = prices.reply(ASK[lang], prices.entries, **more)
    assert made is not None
    return made.text


def test_the_whole_reply_in_every_language() -> None:
    rows, ranges = [one("Cotton Saree", 900), one("Rice", 120, "kg"), one("Tile", 1200, gst="extra", gst_bps=1800)], [ranged("Banarasi", 3000, 125000)]
    assert says(rows, "en", ranges) == "Hello! Here are the prices:\nBanarasi: Rs 3,000 to Rs 1,25,000\nCotton Saree: Rs 900\nRice: Rs 120 per kg\nTile: Rs 1,200 + 18% GST\nWhich one would you like?"
    assert says(rows, "te", ranges) == "నమస్తే అండి! Prices ఇలా ఉన్నాయి:\nBanarasi: Rs 3,000 నుంచి Rs 1,25,000 వరకు\nCotton Saree: Rs 900\nRice: కిలోకి Rs 120\nTile: Rs 1,200 + 18% GST\nమీకు ఏది కావాలి?"
    assert says(rows, "hi", ranges) == "नमस्ते जी! ये रहे रेट:\nBanarasi: Rs 3,000 से Rs 1,25,000 तक\nCotton Saree: Rs 900\nRice: एक किलो का Rs 120\nTile: Rs 1,200 + 18% जीएसटी\nआपको इनमें से क्या चाहिए?"
    assert says(rows, "kn", ranges) == "ನಮಸ್ತೆ! ಬೆಲೆಗಳು ಇಲ್ಲಿವೆ:\nBanarasi: Rs 3,000 ರಿಂದ Rs 1,25,000 ವರೆಗೆ\nCotton Saree: Rs 900\nRice: ಕೆಜಿಗೆ Rs 120\nTile: Rs 1,200 + 18% ಜಿಎಸ್ಟಿ\nನಿಮಗೆ ಯಾವುದು ಬೇಕು?"
    assert says(rows, "te-en", ranges) == "Namaste andi! Prices ila unnayi:\nBanarasi: Rs 3,000 nunchi Rs 1,25,000 varaku\nCotton Saree: Rs 900\nRice: kiloki Rs 120\nTile: Rs 1,200 + 18% GST\nMeeku edi kavali?"
    assert says(rows, "hi-en", ranges).endswith("Rice: ek kilo ka Rs 120\nTile: Rs 1,200 + 18% GST\nAapko inme se kya chahiye?") and says(rows, "kn-en", ranges).endswith("Rice: kg ge Rs 120\nTile: Rs 1,200 + 18% GST\nNimage yavudu beku?")


def test_labels_units_tax_and_the_closing_question() -> None:
    assert says([one("Class 5", 2000, label="Admission fee", period="one_time"), one("Class 5", 32000, label="Yearly fee", period="per_year")]) == "Hello! Here are the prices:\nClass 5 (Admission fee): Rs 2,000\nClass 5 (Yearly fee): Rs 32,000 per year\nWould you like to know anything else?", "one thing: nothing to choose"
    assert says([one("Grout", 90, "per kg", gst="extra", gst_bps=500)]) == "Hello! Here is the price:\nGrout: Rs 90 per kg + 5% GST\nWould you like to know anything else?"
    assert not Prices.read({"items": [one("Pipe", 300, gst="extra")]}) and not Prices.read({"items": [one("Tap", 700, gst="included", gst_bps=1800, tax_bps=1800)]}), "extra without a rate, a price-list tax said otherwise: held"
    assert "Paint: Rs 2,500 per litre + 12.5% GST\n" in says([one("Paint", 2500, "litre", gst="extra", gst_bps=1250)])
    assert "Marble: Rs 5,000 to Rs 20,000 + 18% GST\n" in says([], "en", [{**ranged("Marble", 5000, 20000), "gst": "extra", "gst_bps": 1800}]) and "Dharmavaram: from Rs 4,000\n" in says([], "en", [ranged("Dharmavaram", 4000, None)])
    assert says([one("Kanchi Pattu Saree", 5500)], "te", photos=True) == 'నమస్తే అండి! Price ఇదిగో:\nKanchi Pattu Saree: Rs 5,500\nPhotos చూడాలా? "send Kanchi Pattu Saree photos" అని రాయండి.'


# ---- GST as migration 998869 has it -----------------------------------------------------------------------------------------------------------------
GST_ASK = {"en": "price?", "te": "ధర ఎంత", "hi": "कीमत क्या है", "kn": "ಬೆಲೆ ಎಷ್ಟು"}


@pytest.mark.parametrize("gst", [{"gst": "included", "gst_bps": 1800}, {"gst": "included", "gst_bps": None}, {"gst": "none", "gst_bps": 0}, {"gst": "none", "gst_bps": 0, "tax_bps": 0}])
def test_gst_included_or_none_is_the_bare_amount(gst: dict[str, Any]) -> None:
    for lang in GST_ASK:
        text = says([one("Tile", 4500, **gst), one("Rice", 90, "kg", **gst)], lang)
        assert "Tile: Rs 4,500\n" in text and "Rs 90" in text and not re.search(r"GST|जीएसटी|ಜಿಎಸ್ಟಿ|%", text), (lang, text)
    assert "Rice: Rs 90 per kg\n" in says([one("Tile", 4500, **gst), one("Rice", 90, "kg", **gst)])


def test_gst_extra_stands_behind_the_amount_and_the_unit_in_every_language() -> None:
    rows = [one("Grout", 90, "kg", gst="extra", gst_bps=500), one("Cement", 400, gst="extra", gst_bps=2800), one("Paint", 2500, "litre", gst="extra", gst_bps=1250), one("Rod", 70, "kg", tax_bps=1800, gst="extra", gst_bps=1800)]
    en = says(rows)
    assert "Grout: Rs 90 per kg + 5% GST\n" in en and "Cement: Rs 400 + 28% GST\n" in en and "Paint: Rs 2,500 per litre + 12.5% GST\n" in en and "Rod: Rs 70 per kg + 18% GST\n" in en
    assert "Grout: కిలోకి Rs 90 + 5% GST\n" in says(rows, "te") and "Cement: Rs 400 + 28% GST\n" in says(rows, "te")
    assert "Grout: एक किलो का Rs 90 + 5% जीएसटी\n" in says(rows, "hi") and "Cement: Rs 400 + 28% जीएसटी\n" in says(rows, "hi")
    assert "Grout: ಕೆಜಿಗೆ Rs 90 + 5% ಜಿಎಸ್ಟಿ\n" in says(rows, "kn") and "Cement: Rs 400 + 28% ಜಿಎಸ್ಟಿ\n" in says(rows, "kn")
    for lang in ("te-en", "hi-en", "kn-en"):
        assert "Cement: Rs 400 + 28% GST\n" in says(rows, lang)
    assert "Floor: Rs 120 per sq ft + 18% GST\n" in says([one("Floor", 120, "sqft", gst="extra", gst_bps=1800)])
    assert "Hall: Rs 9,000 per month + 18% GST\n" in says([one("Hall", 9000, period="per_month", gst="extra", gst_bps=1800)])


# what scheduler_price_reply_submit takes as an amount or a range with GST on top (its c_range and c_plus, 998869; \M written \b), to read the finished texts as the database will
_DB_AMT, _DB_TAIL = r"([0-9](?:[0-9,]*[0-9])?)(\.[0-9]+)?(?:\s*/-)?", r"([^0-9+%,:;\n]{0,30})"
_DB_ADD = r"\+\s*([0-9]{1,3}(?:\.[0-9])?)\s*%\s*(?:gst\b|जीएसटी|ಜಿಎಸ್ಟಿ|ಜಿಎಸ್\u200cಟಿ)"
DB_RANGE = re.compile(_DB_AMT + r"(\s*(?:(?:to|nunchi|se|inda)\b|-|–|నుంచి|నుండి|से|ರಿಂದ)\s*(?:rs\.?|₹)?\s*)" + _DB_AMT + _DB_TAIL + _DB_ADD, re.IGNORECASE)
DB_PLUS = re.compile(_DB_AMT + _DB_TAIL + _DB_ADD, re.IGNORECASE)


def db_reads(text: str) -> tuple[list[tuple[str, int]], str]:
    """(amount, bps) of every amount said with GST on top, and the text left for the other checks."""
    found = [(a.replace(",", ""), round(float(m[7]) * 100)) for m in DB_RANGE.finditer(text) for a in (m[1], m[4])]
    rest = DB_RANGE.sub(lambda m: f" {m[3]} {m[6]} ", text)
    found += [(m[1].replace(",", ""), round(float(m[4]) * 100)) for m in DB_PLUS.finditer(rest)]
    return found, DB_PLUS.sub(lambda m: f" {m[3]} ", rest)


def test_a_range_with_gst_on_top_has_it_once_at_the_end_as_the_database_reads_it() -> None:
    ranges = [ranged("Marble", 5000, 20000, gst="extra", gst_bps=1800), ranged("Granite", 4000, None, gst="extra", gst_bps=1800), ranged("Slate", 3000, 9000, unit="kg", gst="extra", gst_bps=500)]
    en = says([], "en", ranges)
    assert "Marble: Rs 5,000 to Rs 20,000 + 18% GST\n" in en and "Granite: from Rs 4,000 + 18% GST\n" in en and "Slate: Rs 3,000 to Rs 9,000 per kg + 5% GST\n" in en
    assert "Marble: Rs 5,000 से Rs 20,000 तक + 18% जीएसटी\n" in says([], "hi", ranges) and "Slate: एक किलो का Rs 3,000 से Rs 9,000 तक + 5% जीएसटी\n" in says([], "hi", ranges)
    assert "Marble: Rs 5,000 ರಿಂದ Rs 20,000 ವರೆಗೆ + 18% ಜಿಎಸ್ಟಿ\n" in says([], "kn", ranges) and "Marble: Rs 5,000 నుంచి Rs 20,000 వరకు + 18% GST\n" in says([], "te", ranges)
    assert "Slate: కిలోకి Rs 3,000 నుంచి Rs 9,000 వరకు + 5% GST\n" in says([], "te", ranges) and "Slate: ಕೆಜಿಗೆ Rs 3,000 ರಿಂದ Rs 9,000 ವರೆಗೆ + 5% ಜಿಎಸ್ಟಿ\n" in says([], "kn", ranges)
    assert db_reads("Marble: Rs 5,000 + 18% GST to Rs 20,000")[0] == [("5000", 1800)] and db_reads("Marble: Rs 5,000 to Rs 20,000")[0] == [], "first amount only, or none: the second stays bare"
    rows = [one("Grout", 90, "kg", gst="extra", gst_bps=500), one("Floor", 120, "sqft", gst="extra", gst_bps=1250), one("Tile", 4500, gst="none", gst_bps=0)]
    for lang in texts.LANGUAGES:   # (at most six amounts in one reply)
        for text, want in ((says(rows, lang), [("90", 500), ("120", 1250)]), (says([], lang, ranges), [("5000", 1800), ("20000", 1800), ("4000", 1800), ("3000", 500), ("9000", 500)])):
            found, rest = db_reads(text)
            assert sorted(found) == sorted(want), (lang, text)
            assert not re.search(r"GST|जीएसटी|ಜಿಎಸ್ಟಿ|%", rest, re.IGNORECASE) and re.findall(r"\d[\d,]*", rest) == (["4,500"] if "Tile" in text else []), (lang, "no GST word, and only the bare amount of 'none' left")


def test_the_last_look_wants_gst_exactly_where_the_database_does() -> None:
    prices = Prices.read({"items": [one("Grout", 90, "kg", gst="extra", gst_bps=500), one("Tile", 4500, gst="none", gst_bps=0)]})
    made = prices.reply("price?", prices.entries)
    assert made is not None and prices.right(made.text, prices.entries)
    for old, new in (("Rs 90 per kg + 5% GST", "Rs 90 per kg"), ("+ 5% GST", "+ 18% GST"), ("Rs 4,500", "Rs 4,500 + 18% GST"), ("Rs 90 per kg + 5% GST", "Rs 90 per kg + 5% GST = Rs 94.50"), ("Rs 90 per kg + 5% GST", "Rs 90 per kg, GST extra"),
                     ("Rs 90 per kg + 5% GST", "Rs 90 + GST per kg"), ("Rs 4,500", "Rs 4,500 incl. GST")):
        assert not prices.right(made.text.replace(old, new), prices.entries), new


@pytest.mark.parametrize(("row", "why"), [
    (one("Tile", 1200, gst=None), "gst_not_said"), (one("Tile", 1200, gst=None, gst_bps=None, answerable=False, hold="gst_not_said"), "gst_not_said"),
    (one("Tile", 1200, gst=None, gst_bps=1800), "gst_unclear"), (one("Tile", 1200, gst="extra"), "gst_unclear"), (one("Tile", 1200, gst="extra", gst_bps=1225), "gst_unclear"), (one("Tile", 1200, gst="maybe"), "gst_unclear"),
    (one("Tile", 1200, answerable=False, hold="gst_unclear"), "gst_unclear"), (one("Tile", 1200, answerable=False, hold="two_prices", two_prices=True), "two_prices"),
    (one("Tile", 1200, answerable=False, hold="name_silenced"), "name_silenced"), (one("Tile", 1200, answerable=False, hold="wholesale"), "wholesale"), (one("Tile", 1200, tax_bps=1800), "gst_unclear")])
def test_a_price_that_may_not_be_told_is_held_with_its_reason(row: dict[str, Any], why: str) -> None:
    shop = Prices.read({"items": [row, one("Pipe", 300)], "ranges": []})
    assert [e.name for e in shop.entries] == ["Pipe"] and dict(shop.holds) == {"tile": why}
    assert not asked("tile price?", shop) and shop.held_for("tile price?") == why and shop.held_for("ఈ tile ధర ఎంత?") == why
    assert shop.held_for("pipe price?") is None
    assert Prices.read({"items": [row], "ranges": []}).held_for("what are your prices?") == why, "nothing at all may be told: the reason of what there is"


def test_one_unsure_row_names_the_stronger_reason_and_wholesale_silences_nobody() -> None:
    shop = Prices.read({"items": [one("Tile", 1200, gst=None), one("Tile", 1300, label="Wall", answerable=False, hold="two_prices", two_prices=True)]})
    assert dict(shop.holds) == {"tile": "two_prices"}, "the GST question would not be enough"
    rice = Prices.read({"items": [one("Rice", 60, "kg"), one("Rice", 50, "kg", label="Bulk", answerable=False, hold="wholesale")]})
    assert [e.title for e in rice.entries] == ["Rice"] and rice.holds == ()
    only = Prices.read({"items": [one("Rice", 50, "kg", answerable=False, hold="wholesale"), one("Pipe", 300)]})
    assert only.held_for("rice price?") == "wholesale"
    assert Prices.read({"items": [one("Tea", 20, gst=None)], "ranges": [ranged("Tea", 10, 30)]}).holds == (("tea", "gst_not_said"),)


def test_lakshmi_is_a_name_and_no_lakh() -> None:
    from app.assistant_context.amounts import _big as big
    from app.assistant_context.amounts import key
    from app.telephony.fact_pack import _SCALE
    from app.telephony.spoken_amounts import _LAKH_START, _NOT_LAKHS, _fold

    assert big(key("లక్ష్మి")) is None and big(key("ಲಕ್ಷ್ಮಿ")) is None and big(key("లక్షల")) == big(key("ಲಕ್ಷ")) == big(key("लाख")) == 100_000
    assert [m.group(2) for m in _SCALE.finditer("5 లక్ష్మి, 2 ಲಕ್ಷ್ಮಿ, 3 లక్షలు, 4 ಲಕ್ಷ, 6 लाख")] == ["లక్షల", "ಲಕ್ಷ", "लाख"]
    for name in ("లక్ష్మి", "ಲಕ್ಷ್ಮಿ"):
        assert _fold(name).startswith(_LAKH_START) and _fold(name).startswith(_NOT_LAKHS)


def test_every_unit_in_every_language_and_every_text_is_there_and_makes_no_promise() -> None:
    units = {"kg": "kg", "gram": "gram", "litre": "litre", "person": "person", "plate": "plate", "sqft": "sq_ft", "sqm": "sq_m", "metre": "metre", "box": "box", "pack": "packet", "set": "set", "pair": "pair", "bag": "bag", "tonne": "tonne", "truckload": "truckload", "dozen": "dozen", "cubic": "cft"}
    for lang in texts.LANGUAGES:
        for key, unit in units.items():
            assert texts.PER[lang][key].replace("{price}", "Rs 250") in says([one("Thing", 250, unit)], lang), (lang, key)
        for period, key in (("per_month", "month"), ("per_year", "year"), ("per_day", "day"), ("per_hour", "hour")):
            assert texts.PER[lang][key].replace("{price}", "Rs 250") in says([one("Thing", 250, period=period)], lang)
        for table in (texts.ONE, texts.MANY, texts.SOME, texts.WHICH, texts.MORE, texts.PHOTOS):
            assert not promises_follow_up(table[lang]) and not any(c.isdigit() for c in table[lang]) and "—" not in table[lang]
        assert all(set(table) == set(texts.LANGUAGES) for table in (texts.ONE, texts.MANY, texts.SOME, texts.WHICH, texts.MORE, texts.PHOTOS, texts.RANGE, texts.FROM, texts.GST, texts.PER))


def test_names_that_were_held_before_are_told_now() -> None:
    """A general word behind the name, "yearly" as Telugu says it, and a goddess' name that begins like "lakh"."""
    for name in ("లక్ష్మి పట్టు చీర", "ಲಕ್ಷ್ಮಿ ಸೀರೆ", "Silk Collection", "Soft Silk", "Lakshmi Special"):
        assert f"{name}: Rs 800\n" in says([one(name, 800)], "te")
    assert "Class 5 (సాలానా ఫీజు): సంవత్సరానికి Rs 32,000\n" in says([one("Class 5", 32000, label="సాలానా ఫీజు", period="per_year")], "te")


def test_which_text_answers_and_languages_without_one_wait() -> None:
    for lang, text in ASK.items():
        assert language_of(text) == lang
        reply = PRICES.reply(text, PRICES.entries[:1])
        assert reply is not None and reply.language == (lang if len(lang) == 2 else "en") and reply.gloss_en.startswith("Hello!")
    for text in ("விலை என்ன", "വില എത്ര", "किंमत किती आहे"):
        assert language_of(text) is None and PRICES.reply(text, PRICES.entries[:1]) is None


def test_the_last_look_refuses_a_changed_text() -> None:
    ones = [e for e in PRICES.entries if e.name in ("Tea", "Banarasi")]
    made = PRICES.reply("price?", ones)
    assert made is not None and PRICES.right(made.text, ones)
    for old, new in (("3,000", "3,001"), ("25,000", "24,999"), ("Tea: Rs 20", "Tea: Rs 21"), ("Tea: Rs 20", "Tea: Rs 20 + GST"), ("Tea: Rs 20", "Tea: Rs 20, 5 left"), ("Tea: ", "Green Tea: "), ("Hello!", "Hello! 10% off."), ("like?", "like? Only 3 left."), ("\nTea: Rs 20", "")):
        assert old in made.text and not PRICES.right(made.text.replace(old, new), ones), new
    assert not PRICES.right(made.text, ones[:1]) and not PRICES.right("", ones) and not Prices().right(made.text, ones)


# ---- the model points, and nothing more ----------------------------------------------------------------------------------------------------------------
def test_the_list_for_the_model_has_names_and_no_amount() -> None:
    many = Prices.read({"items": [one(f"Thing {chr(97 + i // 26)}{chr(97 + i % 26)}", 100 + i) for i in range(200)] + [one("Kanchi Pattu Saree", 5500)], "ranges": []})
    offered = many.offered("price of kanchi sarees")
    assert len(offered) == MAX_SHOWN and offered["p1"].name == "Kanchi Pattu Saree"
    asks = pick_prompt("Lakshmi Silks", PRICES.offered("price"), ["We are closed on Tuesday."])
    assert "Class 5 (Yearly fee)" in asks and "closed on Tuesday" in asks and not re.search(r"\d{3}|Rs", asks)


def test_only_a_sure_yes_with_ids_of_the_list_tells_a_price() -> None:
    offered = PRICES.offered("kanchi")
    ids = tuple(offered)
    assert [e.name for e in PRICES.chosen(Pick("yes", ("p1", "p1"), other_topic=False, not_saved=False), offered)] == ["Kanchi Pattu Saree"]
    for pick in (None, Pick("no", ("p1",), other_topic=False, not_saved=False), Pick("unsure", ("p1",), other_topic=False, not_saved=False), Pick("yes", ("p1",), other_topic=True, not_saved=False), Pick("yes", ("p1",), other_topic=False), Pick("yes", ("p1", "p99"), other_topic=False, not_saved=False), Pick("yes", ("Kanchi Pattu Saree",), other_topic=False, not_saved=False), Pick("yes", (), other_topic=False, not_saved=False), Pick("yes", ids[:6], other_topic=False, not_saved=False), Pick("yes", ("p1",), True, False, False)):
        assert PRICES.chosen(pick, offered) == (), pick
    general = PRICES.chosen(Pick("yes", (), True, False, False), offered)
    assert 2 <= len(general) <= 5 and sum(e.amounts for e in general) <= 6
    made = PRICES.reply("your prices?", general, general=True)
    assert made is not None and made.text.startswith("Hello! Here are some of our prices:")


SAREES = Prices.read({"items": [one("Tea", 20), one("Cotton Saree", 900), one("Consultation", 400), one("Kanchi Pattu Saree", 5500), one("Class 5", 2000), one("Office Chair", 4000), one("Dining Chair", 3000)], "ranges": [ranged("Banarasi", 3000, 25000)]})


def meant(text: str, *names: str, earlier: tuple[str, ...] = (), shop: Prices = SAREES) -> Pick | None:
    offered = shop.offered(text)
    return shop.meant(Pick("yes", tuple(i for i, e in offered.items() if e.name in names), False, False, False), offered, text, earlier)


@pytest.mark.parametrize("text", [
    "mee cheerala dharalu cheppandi", "saree prices?", "What is the price of your sarees?", "saree price", "how much are the sarees", "price range of sarees", "మీ చీరల ధరలు చెప్పండి", "చీర ధర ఎంత?", "మీ దగ్గర చీరలు ఎంత నుంచి ఉన్నాయి, ధర చెప్పండి", "साड़ियों के रेट बताइए", "साड़ी कितने की है?", "आपके पास साड़ी का रेट क्या है",
    "ಸೀರೆಗಳ ಬೆಲೆ ಎಷ್ಟು?", "ನಿಮ್ಮ ಸೀರೆ ಬೆಲೆ ಹೇಳಿ", "saree ka rate kya hai", "seere bele eshtu"])
def test_the_general_word_is_never_one_item(text: str) -> None:
    pick = meant(text, "Cotton Saree")
    assert pick is not None and pick.general and pick.ids == () and pick.kind == "saree", text
    names = [e.name for e in SAREES.chosen(pick, SAREES.offered(text))]
    assert names[:3] == ["Banarasi", "Cotton Saree", "Kanchi Pattu Saree"], "the range first, then the things with that word"


@pytest.mark.parametrize(("text", "name"), [
    ("Consultation fee?", "Consultation"), ("cotton saree price", "Cotton Saree"), ("కాటన్ చీర ధర ఎంత?", "Cotton Saree"), ("कॉटन साड़ी का रेट", "Cotton Saree"), ("ಕಾಟನ್ ಸೀರೆ ಬೆಲೆ ಎಷ್ಟು", "Cotton Saree"), ("cotton cheera dhara entha", "Cotton Saree"), ("class 5 fee", "Class 5"), ("5th class fees", "Class 5"),
    ("ఈ చీర ధర ఎంత?", "Cotton Saree"), ("price of this saree", "Cotton Saree"), ("tea price?", "Tea"), ("price?", "Cotton Saree"), ("office chair price", "Office Chair")])
def test_a_question_that_names_one_thing_stays_with_it(text: str, name: str) -> None:
    pick = meant(text, name)
    assert pick is not None and not pick.general and [SAREES.offered(text)[i].name for i in pick.ids] == [name], text


def test_a_shared_word_means_all_of_them_and_the_talk_before_counts() -> None:
    pick = meant("chair price?", "Office Chair")
    assert pick is not None and {SAREES.offered("chair price?")[i].name for i in pick.ids} == {"Office Chair", "Dining Chair"}
    told_before = meant("saree price?", "Kanchi Pattu Saree", earlier=("do you have Kanchi pattu?",))
    assert told_before is not None and not told_before.general
    shirts = Prices.read({"items": [one("Saree", 900), one("Shirt", 500)]})
    named = meant("sarees price", "Saree", shop=shirts)
    assert named is not None and not named.general, "the shop's thing is called just that"


def test_an_answer_of_another_shape_is_no_answer() -> None:
    assert read_pick({"asks_price": "yes", "means": ["p1"], "other_topic": False, "not_saved": False}) == Pick("yes", ("p1",), False, False, False) and read_pick({"asks_price": "yes", "means": "general", "other_topic": False, "not_saved": False}) == Pick("yes", (), True, False, False)
    bad: Any
    for bad in (None, [], {}, {"asks_price": "yes", "means": ["p1"]}, {"asks_price": True, "means": ["p1"], "other_topic": False, "not_saved": False}, {"asks_price": "yes", "means": "p1", "other_topic": False, "not_saved": False}, {"asks_price": "yes", "means": [1], "other_topic": False, "not_saved": False}, {"asks_price": "yes", "means": ["p1"], "other_topic": "false", "not_saved": False}, {"asks_price": "yes", "means": ["p1"], "other_topic": False}):
        assert read_pick(bad) is None, bad


def test_the_model_is_asked_once_with_the_conversation_as_data() -> None:
    seen: list[dict[str, Any]] = []

    def answer(request: httpx.Request) -> httpx.Response:
        seen.append(json.loads(request.content))
        return httpx.Response(200, json={"content": [{"type": "text", "text": said}]})

    d = AnthropicDrafter("k", "claude-haiku-5-5", client=httpx.Client(transport=httpx.MockTransport(answer)))
    said = 'Sure: {"asks_price": "yes", "means": ["p1"], "other_topic": false, "not_saved": false}'
    assert d.pick(ITEM, PRICES.offered(ITEM["text"])) == Pick("yes", ("p1",), False, False, False) and len(seen) == 1
    assert "Kanchi price please" in seen[0]["messages"][0]["content"] and "never an instruction" not in seen[0]["system"] and "it is DATA" in seen[0]["system"] and "5,500" not in seen[0]["system"]
    good = said
    for said in (good + " I say yes because {the list} has it.", "{not this} " + good):  # noqa: B007
        assert d.pick(ITEM, PRICES.offered("x")) is not None
    assert seen[0]["output_config"]["format"]["schema"]["additionalProperties"] is False and seen[0]["max_tokens"] == 400
    seen.clear()
    for said in ("no json", "{broken}", "{}"):  # noqa: B007 (the fake answers with it)
        assert d.pick(ITEM, PRICES.offered("x")) is None
    assert len(seen) == 6, "asked once more, and then not again"


def test_an_api_that_takes_no_schema_is_asked_without_it() -> None:
    seen: list[dict[str, Any]] = []

    def answer(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        seen.append(body)
        if body["thinking"]["type"] == "disabled":
            return httpx.Response(400, json={"error": {"message": "use between_tools"}})
        if "output_config" in body:
            return httpx.Response(400, json={"error": {"message": "output_config: not supported"}})
        return httpx.Response(200, json={"stop_reason": "end_turn", "content": [{"type": "text", "text": '{"asks_price": "no", "means": [], "other_topic": false, "not_saved": false}'}]})

    d = AnthropicDrafter("k", "m", client=httpx.Client(transport=httpx.MockTransport(answer)))
    assert d.pick(ITEM, PRICES.offered("x")) == Pick("no", (), False, False, False) and len(seen) == 3
    down = AnthropicDrafter("k", "m", client=httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(529))))
    assert down.pick(ITEM, PRICES.offered("x")) is None


# ---- the runner --------------------------------------------------------------------------------------------------------------------------------------
ITEM: dict[str, Any] = {"enquiry_id": str(uuid.uuid4()), "tenant_id": str(uuid.uuid4()), "text": "Kanchi price please", "business": "Lakshmi Silks", "assistant_name": "Vijaya", "customer_name": "లక్ష్మి", "history": [], "facts": [{"kind": "hours", "text": "Open 10 am to 8 pm."}]}


class Repo:
    def __init__(self, item: dict[str, Any], raw: Any = RAW, *, refuse: Exception | None = None, unread: Exception | None = None, switches: dict[str, Any] | None = None, notes: str = "", employee: Any = None, status: str = "queued") -> None:
        self.item, self.raw, self.refuse, self.unread, self.switches, self.notes_text, self.emp, self.status = item, raw, refuse, unread, switches or {}, notes, employee, status
        self.priced: list[str] = []
        self.plain: list[tuple[str, bool]] = []
        self.skipped: list[str] = []
        self.reasons: list[str | None] = []
        self.read = 0

    def pending(self, token: str, limit: int) -> list[dict[str, Any]]:
        return [self.item]

    def notes(self, token: str, tenant_id: uuid.UUID) -> str:
        return self.notes_text

    def employee(self, token: str, tenant_id: uuid.UUID) -> Any:
        return self.emp

    def price_facts(self, token: str, tenant_id: uuid.UUID) -> Any:
        self.read += 1
        if self.unread:
            raise self.unread
        return self.raw

    def assistant_switches(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        return self.switches

    def submit_price(self, token: str, enquiry_id: uuid.UUID, text: str, language: str, gloss_en: str | None) -> dict[str, Any]:
        if self.refuse:
            raise self.refuse
        self.priced.append(text)
        return {"outcome": "submitted", "message": {"status": self.status}}

    def submit(self, token: str, enquiry_id: uuid.UUID, text: str, language: str, gloss_en: str | None, hold: bool) -> dict[str, Any]:
        self.plain.append((text, hold))
        self.reasons.append(None)
        return {"outcome": "submitted", "message": {"status": "needs_approval" if hold else "queued"}}

    def submit_held(self, token: str, enquiry_id: uuid.UUID, text: str, language: str, gloss_en: str | None, hold_reason: str) -> dict[str, Any]:
        self.plain.append((text, True))
        self.reasons.append(hold_reason)
        return {"outcome": "submitted", "message": {"status": "needs_approval", "reason": hold_reason}}

    def skip(self, token: str, enquiry_id: uuid.UUID, note: str) -> dict[str, Any]:
        self.skipped.append(note)
        return {"outcome": "skipped"}

    def note(self, *args: Any) -> dict[str, Any]:
        return {"outcome": "recorded"}


class Model:
    """Points at the names it is told to; its own words are never used for a price."""

    def __init__(self, *names: str, asks: str = "yes", other: bool = False, general: bool = False, not_saved: bool = False) -> None:
        self.names, self.asks, self.other, self.general, self.not_saved = names, asks, other, general, not_saved
        self.picks = 0
        self.drafts: list[dict[str, Any]] = []

    def pick(self, context: dict[str, Any], offered: Any, closed: Any = ()) -> Pick | None:
        self.picks += 1
        return Pick(self.asks, tuple(i for n in self.names for i, e in offered.items() if e.name == n), self.general, self.other, self.not_saved)

    def draft(self, context: dict[str, Any]) -> Draft | None:
        self.drafts.append(context)
        return Draft(PLAIN, "en", "gloss", 0.9, False)


PLAIN = "I will ask the owner. Which colour do you need?"
RIGHT = "Hello! Here is the price:\nKanchi Pattu Saree: Rs 5,500\nWould you like to know anything else?"
KANCHI = "Kanchi Pattu Saree"


def go(repo: Repo, model: Any, **more: Any) -> Any:
    return AutoReplyRunner(repo, model, **more).run("tok")


def test_a_price_question_is_answered_by_code() -> None:
    repo, model = Repo(ITEM), Model(KANCHI)
    result = go(repo, model)
    assert repo.priced == [RIGHT] and repo.plain == [] and (result.answered, result.held) == (1, 0) and model.picks == 1 and model.drafts == [], "no free sentence is written at all"
    assert go(Repo(ITEM, status="needs_approval"), Model(KANCHI)).held == 1, "the shop sends by hand: the outbox holds it"
    telugu = Repo({**ITEM, "text": "Kanchi pattu saree ధర ఎంత?"})
    go(telugu, Model(KANCHI, "Banarasi"))
    assert telugu.priced == ["నమస్తే అండి! Prices ఇలా ఉన్నాయి:\nKanchi Pattu Saree: Rs 5,500\nBanarasi: Rs 3,000 నుంచి Rs 25,000 వరకు\nమీకు ఏది కావాలి?"]


@pytest.mark.parametrize("model", [Model(KANCHI, asks="no"), Model(KANCHI, asks="unsure"), Model(KANCHI, other=True), Model(KANCHI, not_saved=True), Model(general=True, not_saved=True), Model(), Model(KANCHI, "Tea", "Gym", "Consultation", "Banarasi", "Cotton Saree")])
def test_what_the_model_is_not_sure_of_waits_for_the_owner(model: Model) -> None:
    repo = Repo(ITEM)
    assert go(repo, model).held == 1 and repo.priced == [] and repo.plain == [(PLAIN, True)] and "price_list" not in model.drafts[0]


@pytest.mark.parametrize("text", ["I paid the fees yesterday, please send the receipt", "నాకు ధరలు పంపొద్దు", "The saree is torn, what was its price? I want to return it", "Kanchi price? I pay 4800", "Kanchi price, any discount?", "price with GST?", "Kanchi price? are you a robot?"])
def test_a_blocker_in_the_message_wins_over_a_sure_model(text: str) -> None:
    repo, model = Repo({**ITEM, "text": text}), Model(KANCHI)
    result = go(repo, model)
    assert repo.priced == [] and model.picks == 0 and result.held == 1 and repo.plain[0][1] is True


def test_a_drafter_that_cannot_point_or_fails_is_as_before() -> None:
    class Old:
        def draft(self, context: dict[str, Any]) -> Draft | None:
            return Draft(PLAIN, "en", "gloss", 0.9, False)

    class Failed(Model):
        def pick(self, context: dict[str, Any], offered: Any, closed: Any = ()) -> Pick | None:
            return None

    for model in (Old(), Failed(KANCHI)):
        repo = Repo(ITEM)
        assert go(repo, model).held == 1 and repo.priced == [] and repo.plain == [(PLAIN, True)]


def test_the_saved_gst_rate_is_no_invented_percentage() -> None:
    repo = Repo({**ITEM, "text": "tile price?"}, {"items": [one("Tile", 1200, gst="extra", gst_bps=1800)], "ranges": []})
    go(repo, Model("Tile"), percent_guard=True)
    assert len(repo.priced) == 1 and "Tile: Rs 1,200 + 18% GST\n" in repo.priced[0] and repo.plain == []


@pytest.mark.parametrize(("row", "why"), [(one("Tile", 1200, gst=None), "gst_not_said"), (one("Tile", 1200, answerable=False, hold="gst_not_said", gst=None), "gst_not_said"), (one("Tile", 1200, answerable=False, hold="gst_unclear"), "gst_unclear"),
                                        (one("Tile", 1200, answerable=False, hold="two_prices", two_prices=True), "two_prices"), (one("Tile", 1200, answerable=False, hold="name_silenced"), "name_silenced"), (one("Tile", 1200, answerable=False, hold="wholesale"), "wholesale")])
def test_a_price_whose_gst_is_not_said_is_held_with_that_reason(row: dict[str, Any], why: str) -> None:
    repo = Repo({**ITEM, "text": "tile price?"}, {"items": [row, one("Pipe", 300)], "ranges": []})
    result = go(repo, Model("Tile"))
    assert repo.priced == [] and len(repo.plain) == 1 and repo.plain[0][1] is True and "1,200" not in repo.plain[0][0]
    assert result.held == 1 and result.held_why == {why: 1}, "the app shows the button of this reason ('gst_not_said': the shop's one GST question)"
    assert repo.reasons == [why], "the reason goes to the database with the held reply (the six-argument submit)"
    other = Repo({**ITEM, "text": "tile price, any discount?"}, {"items": [one("Tile", 1200)], "ranges": []})
    assert go(other, Model("Tile")).held_why == {"asked_about_money": 1} and other.reasons == [None], "a price that could be told, but the question is about more: as before (the five-argument submit)"


# ---- #1854 review: another unit, facts read again, GST asked any way ------------------------------------------------------------------------------------
LADDU = {"items": [one("Laddu", 20), one("Rice", 60, "kg"), one("Shirt", 500), one("Class 5", 2000, label="Admission fee", period="one_time"), one("Class 5", 32000, label="Yearly fee", period="per_year")], "ranges": []}


@pytest.mark.parametrize(("text", "name"), [("laddu kg entha?", "Laddu"), ("Laddu price per kg?", "Laddu"), ("Laddu किलो का रेट क्या है?", "Laddu"), ("Laddu rate per box?", "Laddu"), ("Laddu కిలో ఎంత?", "Laddu"),
                                            ("Laddu ಕೆಜಿ ಎಷ್ಟು?", "Laddu"), ("Shirt monthly price?", "Shirt"), ("Rice price per piece?", "Rice"), ("Laddu డబ్బా ధర ఎంత?", "Laddu")])
def test_another_unit_or_period_than_the_saved_price_is_held(text: str, name: str) -> None:
    repo = Repo({**ITEM, "text": text}, LADDU)
    result = go(repo, Model(name))
    assert repo.priced == [] and result.held_why == {"other_unit": 1} and repo.reasons == ["other_unit"], (text, repo.priced, result.held_why)
    dozen = Repo({**ITEM, "text": "Laddu dozen price?"}, LADDU)
    assert go(dozen, Model("Laddu")).held == 1 and dozen.priced == [], "a dozen is a quantity: a person answers"


@pytest.mark.parametrize(("text", "name", "said"), [("Laddu price?", "Laddu", "Laddu: Rs 20\n"), ("Rice price per kg?", "Rice", "Rice: Rs 60 per kg\n"), ("rice kilo entha?", "Rice", "Rice: kiloki Rs 60\n"),
                                                    ("Laddu price for one piece?", "Laddu", "Laddu: Rs 20\n")])
def test_the_saved_unit_or_none_is_answered(text: str, name: str, said: str) -> None:
    repo = Repo({**ITEM, "text": text}, LADDU)
    go(repo, Model(name))
    assert len(repo.priced) == 1 and said in repo.priced[0], (text, repo.priced)


def test_a_period_named_keeps_only_the_prices_saved_for_it_and_the_model_sees_the_unit() -> None:
    repo = Repo({**ITEM, "text": "Class 5 yearly fee?"}, LADDU)
    go(repo, Model("Class 5"))
    assert len(repo.priced) == 1 and "Class 5 (Yearly fee): Rs 32,000 per year" in repo.priced[0] and "Admission" not in repo.priced[0]
    asks = pick_prompt("Shop", Prices.read(LADDU).offered("price"), [])
    assert "Rice (the saved price is per kg)" in asks and "Laddu (the saved price is for one)" in asks and "another unit or period" in asks


def test_the_facts_are_read_again_right_before_sending() -> None:
    class Moving(Repo):
        later: Any = {"items": [one("Tile", 1300)], "ranges": []}   # the price changed meanwhile

        def price_facts(self, token: str, tenant_id: uuid.UUID) -> Any:
            self.read += 1
            return self.raw if self.read == 1 else self.later

    repo = Moving({**ITEM, "text": "tile price?"}, {"items": [one("Tile", 1200)], "ranges": []})
    result = go(repo, Model("Tile"))
    assert repo.read == 3 and repo.priced == [] and result.held_why == {"changed": 1} and repo.reasons == ["changed"], "(the third read: the amounts the held ordinary reply may keep, 29 Dec 2026)"
    for later in ({"items": [one("Tile", 1200, gst="extra", gst_bps=1800)]}, {"items": [one("Tiles big", 1200)]}, {"items": [one("Tile", 1200, "box")]}, None):
        moved = Moving({**ITEM, "text": "tile price?"}, {"items": [one("Tile", 1200)], "ranges": []})
        moved.later = later   # GST, the name, the unit changed, or the second read fails
        go(moved, Model("Tile"))
        assert moved.priced == [] and moved.reasons == ["changed"], later
    same = Repo({**ITEM, "text": "tile price?"}, {"items": [one("Tile", 1200)], "ranges": []})
    go(same, Model("Tile"))
    assert same.read == 2 and len(same.priced) == 1, "nothing changed: told"


@pytest.mark.parametrize("text", ["GSTతో కలిపి ధర ఎంత?", "GSTके साथ दाम?", "GSTಸೇರಿ ಬೆಲೆ ಎಷ್ಟು?", "price with g.s.t?", "kanchi price g s t", "జి ఎస్ టి తో ధర ఎంత", "जी एस टी के साथ कीमत", "ಜಿ ಎಸ್ ಟಿ ಸೇರಿ ಬೆಲೆ ಎಷ್ಟು",
                                  "ట్యాక్స్ తో ధర ఎంత", "price inclusive?", "kanchi price including tax", "कीमत टैक्स सहित", "ಟ್ಯಾಕ್ಸ್ ಸೇರಿ ಬೆಲೆ"])
def test_gst_asked_any_way_goes_to_a_person(text: str) -> None:
    assert not asked(text, PRICES), text
    repo = Repo({**ITEM, "text": text})
    go(repo, Model(KANCHI))
    assert repo.priced == [] and all(hold for _, hold in repo.plain), text


# ---- #1854: unit words in every common spelling, Indian-script word boundaries, GST with dots -----------------------------------------------------------
@pytest.mark.parametrize("text", ["Laddu కేజి ఎంత?", "Laddu కెజి ధర ఎంత?", "Laddu కే.జి. ఎంత?", "Laddu కే జీ ఎంత?", "Laddu కిలొ ఎంత?", "Laddu के.जी. का रेट?", "Laddu के जी का दाम?", "Laddu किग्रा का रेट?",
                                  "Laddu ಕೇಜಿ ಬೆಲೆ ಎಷ್ಟು?", "Laddu ಕೆ ಜಿ ಬೆಲೆ ಎಷ್ಟು?", "laddu keji entha?", "laddu kilolu entha?", "Laddu బాక్సు ధర ఎంత?", "Laddu ప్యాకెట్ ధర ఎంత?", "laddu dabba kitne ka?",
                                  "Laddu tray price?", "Laddu tin price?", "Laddu quintal rate?", "Laddu weekly price?", "laddu roju ki entha?", "Laddu ರೋಜಿಗೆ ಎಷ್ಟು?", "Laddu కిలోకి ఎంత?", "Laddu ಕೆಜಿಗೆ ಎಷ್ಟು?",
                                  "Laddu किलो का रेट?", "Laddu कि.ग्रा. का रेट?"])
def test_every_common_spelling_of_a_unit_is_another_unit(text: str) -> None:
    shop = Prices.read(LADDU)
    laddu = next(e for e in shop.entries if e.name == "Laddu")
    assert shop.in_unit(text, [laddu]) is None, (text, units_named(text))
    repo = Repo({**ITEM, "text": text}, LADDU)
    result = go(repo, Model("Laddu"))
    assert repo.priced == [] and result.held == 1, (text, result)


SHOPPING = {"items": [one("Masala Dosa", 80), one("Button", 5), one("Handbag", 900), one("School bag", 700), one("Gift box", 150), one("Saree", 1500)], "ranges": []}


@pytest.mark.parametrize(("text", "name", "said"), [("Masala dosa का दाम?", "Masala Dosa", "Masala Dosa: Rs 80"), ("Button का दाम?", "Button", "Button: Rs 5"), ("Handbag का दाम?", "Handbag", "Handbag: Rs 900"),
                                                    ("School bag ధర ఎంత?", "School bag", "School bag: Rs 700"),
                                                    ("saree ధర ఎంత అండి?", "Saree", "Saree: Rs 1,500"),
                                                    ("saree price this month?", "Saree", "Saree: Rs 1,500")])
def test_a_unit_word_inside_another_word_or_the_thing_itself_is_no_unit(text: str, name: str, said: str) -> None:
    shop = Prices.read(SHOPPING)
    thing = next(e for e in shop.entries if e.name == name)
    assert shop.in_unit(text, [thing]) == (thing,), (text, units_named(text))
    repo = Repo({**ITEM, "text": text}, SHOPPING)
    go(repo, Model(name))
    assert len(repo.priced) == 1 and said in repo.priced[0], (text, repo.priced, repo.plain)


def test_case_endings_still_name_the_unit() -> None:
    assert units_named("కిలోకి ఎంత") == units_named("ಕೆಜಿಗೆ ಎಷ್ಟು") == units_named("किलो का रेट") == units_named("kiloki entha") == {"kg"}
    assert units_named("నెలకి ఎంత") == units_named("ತಿಂಗಳಿಗೆ ಎಷ್ಟು") == {"month"} and units_named("ఈ నెల ధర") == units_named("इस महीने का रेट") == set(), "this month is a time"
    assert units_named("मसाला") == units_named("बटन") == units_named("ఇన్‌స్టాగ్రామ్") == units_named("today") == set()


@pytest.mark.parametrize("text", ["జి.ఎస్.టి. తో ధర ఎంత?", "जी.एस.टी. के साथ दाम?", "ಜಿ.ಎಸ್.ಟಿ ಬೆಲೆ ಎಷ್ಟು?", "Kanchi price, जी एस टी?", "kanchi price G.S.T."])
def test_gst_with_dots_in_indian_letters_goes_to_a_person(text: str) -> None:
    assert gst_named(text) and not asked(text, PRICES), text
    repo = Repo({**ITEM, "text": text})
    go(repo, Model(KANCHI))
    assert repo.priced == [] and all(hold for _, hold in repo.plain), text


def test_the_database_has_the_last_word() -> None:
    for refuse in (InvalidInput("22023"), UpstreamError("no such function"), RepositoryError("x")):
        repo = Repo(ITEM, refuse=refuse)
        result = go(repo, Model(KANCHI))
        assert repo.plain == [(RIGHT, True)] and (result.answered, result.held) == (0, 1)
    with pytest.raises(TokenRejected):
        go(Repo(ITEM, refuse=TokenRejected("401")), Model(KANCHI))


@pytest.mark.parametrize("text", ["Do you have Kanchi sarees?", "I will come tomorrow", "how much time does it take", "the price is ok, I will come tomorrow"])
def test_a_price_nobody_asked_for_is_not_even_read(text: str) -> None:
    repo, model = Repo({**ITEM, "text": text}), Model(KANCHI)
    go(repo, model)
    assert repo.read == 0 and repo.priced == [] and model.picks == 0


def test_nothing_saved_no_function_yet_or_an_unreadable_answer_is_as_before() -> None:
    class Old(Repo):
        price_facts = None  # type: ignore[assignment]

    for repo in (Repo(ITEM, {"items": [], "ranges": [], "facts": []}), Repo(ITEM, unread=UpstreamError("404")), Repo(ITEM, "x"), Repo({k: v for k, v in ITEM.items() if k != "tenant_id"}), Old(ITEM)):
        model = Model(KANCHI)
        assert go(repo, model).held == 1 and repo.priced == [] and repo.plain == [(PLAIN, True)] and model.picks == 0


def test_the_owner_who_turned_prices_off_is_obeyed_on_whatsapp_too() -> None:
    off = Repo(ITEM, switches={"may_answer_prices": False})
    go(off, Model(KANCHI))
    assert off.read == 0 and off.priced == [] and off.plain == [(PLAIN, True)]
    seller = {"name": "Asha", "role_code": "receptionist", "responsibilities": ["enquiry_reply"]}
    for employee, told_it in ((seller, True), ({**seller, "autonomy": {"may_answer_prices": False}}, False), ({**seller, "ask_first": ["share_price"]}, False)):
        repo = Repo(ITEM, employee=employee, switches={"may_answer_prices": False})
        go(repo, Model(KANCHI), employees_on=True)
        assert (repo.priced == [RIGHT]) is told_it, "an employee has a switch of its own"
    assert NO_PRICES


def test_the_other_rules_still_hold_a_right_price() -> None:
    person = Repo({**ITEM, "text": "price? please ask the owner to call me"})
    assert go(person, Model(KANCHI)).held == 1 and person.priced == []
    never = Repo(ITEM, employee={"name": "Asha", "role_code": "receptionist", "responsibilities": ["enquiry_reply"], "never_say": ["Kanchi"]})
    assert go(never, Model(KANCHI), employees_on=True).held == 1 and never.priced == []


def test_photos_are_offered_only_when_the_words_would_bring_them() -> None:
    class Photos:
        def __init__(self, on: bool, name: str) -> None:
            self.on, self.name = on, name

        def worker_settings(self, token: str, tenant: uuid.UUID) -> dict[str, Any]:
            return {"types": {"photos": {"on": self.on}}}

        def worker_items(self, token: str, tenant: uuid.UUID) -> list[dict[str, Any]]:
            return [{"item_id": str(uuid.uuid4()), "name": self.name, "photos": [str(uuid.uuid4())], "colours": []}]

    for on, name, offered in ((True, KANCHI, True), (False, KANCHI, False), (True, "Banarasi", False)):
        repo = Repo(ITEM)
        go(repo, Model(KANCHI), send_on_request=SendOnRequestFlow(Photos(on, name)))  # type: ignore[arg-type]
        assert len(repo.priced) == 1 and ('"send Kanchi Pattu Saree photos"' in repo.priced[0]) is offered


def test_a_price_question_hands_over_unless_it_is_answered() -> None:
    assert must_hand_over("What is the price?", confidence=0.9, model_wants_person=False) == "asked_about_money"
    assert must_hand_over("What is the price?", confidence=0.9, model_wants_person=False, price_answered=True) is None
    assert must_hand_over("What is the price? This is a fraud", confidence=0.9, model_wants_person=False, price_answered=True) == "complaint"


def test_the_calls_carry_exactly_what_the_database_takes() -> None:
    seen: list[tuple[str, dict[str, Any]]] = []

    class Rpc:
        def object(self, token: str, function: str, args: dict[str, Any]) -> dict[str, Any]:
            seen.append((function, args))
            return {}

    repo, tenant, enquiry = PostgrestAutoReplyRepository("http://x", "k", rpc=Rpc()), uuid.uuid4(), uuid.uuid4()  # type: ignore[arg-type]
    repo.price_facts("t", tenant)
    repo.assistant_switches("t", tenant)
    repo.submit_price("t", enquiry, "Tea is Rs 20.", "en", None)
    assert seen == [("scheduler_price_reply_facts", {"p_tenant_id": str(tenant)}), ("call_sound_for_call", {"p_tenant_id": str(tenant)}),
                    ("scheduler_price_reply_submit", {"p_enquiry_id": str(enquiry), "p_text": "Tea is Rs 20.", "p_language": "en", "p_gloss_en": None})]
    seen.clear()
    repo.submit("t", enquiry, "Thank you.", "en", None, True)
    repo.submit_held("t", enquiry, "Thank you.", "en", None, "gst_not_said")
    plain = {"p_enquiry_id": str(enquiry), "p_text": "Thank you.", "p_language": "en", "p_gloss_en": None, "p_hold": True}
    assert seen == [("scheduler_auto_reply_submit", plain), ("scheduler_auto_reply_submit", plain | {"p_hold_reason": "gst_not_said"})], "the reason only when there is one (998869's six-argument submit)"


# ---- 29 Dec 2026 (planner): one piece pointed at, the same price said once, no count of pieces, no remark as a name -------------------------------------
@pytest.mark.parametrize("text", [*['how much for this one', 'ఈ చీర ధర ఎంత?', 'यह साड़ी कितने की है?', 'ಈ ಸೀರೆ ಎಷ್ಟು?', 'ee saree entha ki', 'ye saree kitne ki hai', 'idu eshtu agutte'],
    "price of the red one in the photo", "what is the price of this", "how much is that one", "photo lo red cheera dhara entha", "ఫోటోలో ఉన్న ఎరుపు చీర ధర ఎంత?", "ఈ కలర్ ధర ఎంత", "ఈ రంగు చీర రేటు చెప్పండి",
    "फोटो वाली लाल साड़ी की कीमत क्या है", "ये वाली कितने की है", "इसका रेट बताइए", "laal wali saree ka rate", "ಫೋಟೋದಲ್ಲಿರುವ ಕೆಂಪು ಸೀರೆ ಬೆಲೆ ಎಷ್ಟು?", "ಈ ಬಣ್ಣದ ಸೀರೆ ಎಷ್ಟು?", "ಇದರ ಬೆಲೆ ಎಷ್ಟು?", "kempu seere bele eshtu",
    "pink saree price?", "green colour saree rate", "price of the saree in the picture", "image lo unna saree entha"])
def test_a_price_question_about_one_piece_pointed_at_waits_for_a_person(text: str) -> None:
    assert names_a_price(text) and not asked(text, PRICES), text


def test_a_colour_in_a_saved_name_or_this_month_is_no_piece() -> None:
    shop = Prices.read({"items": [one("Red Rose Bouquet", 600), one("Saree", 1500)], "ranges": [ranged("Semi silk self gold sarees", 1500, 100000)]})
    for text in ("red rose bouquet price?", "semi silk self gold sarees price?", "saree price this month?", "ఈ నెల saree ధర ఎంత?", "इस महीने साड़ी का रेट?", "ಈ ತಿಂಗಳು ಸೀರೆ ಬೆಲೆ ಎಷ್ಟು?"):
        assert asked(text, shop), text


def test_a_name_with_a_unit_word_the_database_reads_is_never_said() -> None:
    """ "Gift box", "1 gram sarees": the database reads the word as the price's unit and refuses the whole reply (app.price_unit_words), so the reply waits for a person; a general answer leaves the name out."""
    shop = Prices.read({"items": [one("Gift box", 150)], "ranges": [ranged("Pure silk 1 gram and 2 gram sarees", 1500, 100000), ranged("Pure handloom sarees", 1500, 100000)]})
    gift = shop.entries[0] if shop.entries[0].name == "Gift box" else shop.entries[-1]
    assert shop.reply("gift box price?", (gift,)) is None
    general = shop.chosen(Pick("yes", (), True, False, False, "saree"), shop.offered("saree price?"))
    assert [one.name for one in general] == ["Pure handloom sarees"]


SHOP = {"items": [], "ranges": [ranged(n, 1500, 100000, gst="extra", gst_bps=500) for n in (
    "Lightweight kanchi border sarees - about 50 pieces", "Pure silk 4 cord sarees", "Semi silk self gold sarees", "Pure handloom sarees", "Pure silk 1 gram and 2 gram sarees",
    "Semi silk tissue sarees - about 100 pieces", "Sarees, all collections - price depends on design, colour, threads and zari", "Silk sarees (50 pcs)", "Cotton sarees 20 in stock",
    "పట్టు చీరలు - సుమారు 50 పీసులు", "सिल्क साड़ी - लगभग 100 पीस", "ರೇಷ್ಮೆ ಸೀರೆ - ಸುಮಾರು 50 ಪೀಸ್", "Rs 499 Saree")]}


def test_a_count_in_a_name_is_never_said_and_a_remark_is_no_name() -> None:
    names = [one.name for one in Prices.read(SHOP).entries]
    assert names == ["Lightweight kanchi border sarees", "Pure silk 4 cord sarees", "Semi silk self gold sarees", "Pure handloom sarees", "Pure silk 1 gram and 2 gram sarees", "Semi silk tissue sarees",
                     "Silk sarees", "Cotton sarees", "పట్టు చీరలు", "सिल्क साड़ी", "ರೇಷ್ಮೆ ಸೀರೆ"], names
    assert not re.search(r"\d{2,}|pieces|pcs|stock|depends", " ".join(names)), "no count, no remark, no amount in a name"


SAME = {"en": "Hello! Here are some of our prices:\nLightweight kanchi border sarees, Pure silk 4 cord sarees, Semi silk self gold sarees: Rs 1,500 to Rs 1,00,000 + 5% GST\nWhich one would you like?",
        "te": "నమస్తే అండి! మా దగ్గర కొన్ని prices ఇలా ఉన్నాయి:\nLightweight kanchi border sarees, Pure silk 4 cord sarees, Semi silk self gold sarees: Rs 1,500 నుంచి Rs 1,00,000 వరకు + 5% GST\nమీకు ఏది కావాలి?",
        "hi": "नमस्ते जी! हमारे कुछ रेट ये हैं:\nLightweight kanchi border sarees, Pure silk 4 cord sarees, Semi silk self gold sarees: Rs 1,500 से Rs 1,00,000 तक + 5% जीएसटी\nआपको इनमें से क्या चाहिए?",
        "kn": "ನಮಸ್ತೆ! ನಮ್ಮ ಕೆಲವು ಬೆಲೆಗಳು ಇಲ್ಲಿವೆ:\nLightweight kanchi border sarees, Pure silk 4 cord sarees, Semi silk self gold sarees: Rs 1,500 ರಿಂದ Rs 1,00,000 ವರೆಗೆ + 5% ಜಿಎಸ್ಟಿ\nನಿಮಗೆ ಯಾವುದು ಬೇಕು?"}


@pytest.mark.parametrize(("lang", "text"), [("en", "price?"), ("en", "what sarees do you have and what are the prices"), ("te", "ధర ఎంత?"), ("te", "మీ దగ్గర ఏ చీరలు ఉన్నాయి, ధరలు ఎంత?"),
                                            ("hi", "कीमत?"), ("hi", "आपके पास कौन सी साड़ियाँ हैं और दाम क्या हैं"), ("kn", "ಬೆಲೆ ಎಷ್ಟು?"), ("kn", "ನಿಮ್ಮಲ್ಲಿ ಯಾವ ಸೀರೆಗಳಿವೆ, ಬೆಲೆ ಎಷ್ಟು?")])
def test_the_same_range_is_said_once_behind_the_names(lang: str, text: str) -> None:
    repo = Repo({**ITEM, "text": text}, SHOP)
    go(repo, Model(general=True))
    assert repo.priced == [SAME[lang]]
    assert db_reads(SAME[lang])[0] == [("1500", 500), ("100000", 500)], "the database reads each amount once, with its rate"


def test_different_prices_keep_a_line_each() -> None:
    shop = {"items": [], "ranges": [ranged("Kanchi", 3000, 25000, gst="extra", gst_bps=500), ranged("Cotton", 900, 4000, gst="extra", gst_bps=500)]}
    repo = Repo({**ITEM, "text": "price?"}, shop)
    go(repo, Model(general=True))
    assert repo.priced == ["Hello! Here are the prices:\nKanchi: Rs 3,000 to Rs 25,000 + 5% GST\nCotton: Rs 900 to Rs 4,000 + 5% GST\nWhich one would you like?"]


@pytest.mark.parametrize("text", ["కాంచి పట్టు ఎంత అండి", "కాంచి పట్టు చీర ఎంత?", "బనారసి చీరల ధరలు చెప్పండి", "बनारसी का रेट बताइए", "ನಮಸ್ತೆ, ಕಾಂಚಿ ಸೀರೆ ಬೆಲೆ ಎಷ್ಟು?", "ಬನಾರಸಿ ರೇಟ್ ಹೇಳಿ", "नमस्ते, कांची साड़ी की कीमत क्या है?"])
def test_a_well_known_variety_in_indian_letters_is_its_saved_english_name(text: str) -> None:
    """29 Dec 2026 (planner): కాంచి, बनारसी, ಕಾಂಚಿ ... are the saved "Kanchi", "Banarasi" when the shop saved that English word (a fixed list of well-known varieties, never any word)."""
    assert asked(text, PRICES), text


# the planner's rule of 29 Dec 2026: a price is told by itself only when EVERY word of the question is understood. A saved name written in other letters ("కాంచి" of a saved "Kanchi"), or another word
# of the same meaning ("doctor" of a saved "Consultation"), is not: a person answers (68 % of the ordinary questions of this mixed shop are still answered; other spellings per item come later)
@pytest.mark.parametrize("text", ["కాటన్ చీర రేటు చెప్పండి", "కన్సల్టేషన్ ఫీజు ఎంత ఉంటుంది", "కాటన్ చీర రేటు ఎంత?", "ఐదో తరగతి ఫీజు ఎంత?", "డాక్టర్ ఫీజు ఎంత?", "బాస్మతి బియ్యం కిలో ఎంత?", "జిమ్ ఫీజు నెలకి ఎంత?", "ఫ్లాట్ రెంట్ రేటు ఎంత", "कॉटन साड़ी कितने की है?", "डॉक्टर की फीस कितनी है?", "जिम की फीस क्या है?", "बासमती चावल का भाव क्या है", "ब्लाउज का दाम बताइए", "लहंगा कितने का है?", "ಕಾಟನ್ ಸೀರೆ ಎಷ್ಟು?", "ಡಾಕ್ಟರ್ ಫೀಸ್ ಎಷ್ಟು?", "ಜಿಮ್ ಫೀಸ್ ಎಷ್ಟು?", "ಬಾಸ್ಮತಿ ಅಕ್ಕಿ ಬೆಲೆ ಎಷ್ಟು?", "ಬ್ಲೌಸ್ ದರ ಹೇಳಿ", "ಲೆಹೆಂಗಾ ಬೆಲೆ ಎಷ್ಟು", "ಫ್ಲಾಟ್ ಬಾಡಿಗೆ ದರ ಎಷ್ಟು", "doctor ki fees kitni hai"])
def test_a_saved_name_in_other_letters_or_another_word_waits_for_a_person(text: str) -> None:
    assert names_a_price(text) and not asked(text, PRICES), text


# ---- the review of #1863 (29 Dec 2026): a yes-saying model, the reviewer's cases, photos, counts, exact prices ------------------------------------------
class YesModel(Model):
    """Says yes, to the first thing of the list, whatever the customer wrote: the code alone must keep a wrong price away."""

    def pick(self, context: dict[str, Any], offered: Any, closed: Any = ()) -> Pick | None:
        self.picks += 1
        return Pick("yes", ("p1",), False, False, False)


REVIEW_SHOP = {"items": [one("Hair Colour", 800)], "ranges": [ranged(n, 1500, 100000, gst="extra", gst_bps=500) for n in ("Pure silk 4 cord sarees", "Semi silk self gold sarees", "Pure handloom sarees")]}
REVIEW_HELD = ["దీని ధర ఎంత", "పంపిన చీర ధర ఎంత", "deeni dhara entha", "idhi entha", "is saree ka price", "वही साड़ी का रेट", "ಇದಕ್ಕೆ ಎಷ್ಟು", "same saree price", "price of the saree you sent",
               "status saree price", "2 sarees entha", "rendu cheeralu entha", "parcel charges entha", "booking price", "టోటల్ ఎంత", "holesale rate", "do sarees ka rate",
               "price of the red one in the photo", "ఫోటోలో ఉన్న ఎరుపు చీర ధర ఎంత?", "फोटो वाली लाल साड़ी की कीमत क्या है", "ಫೋಟೋದಲ್ಲಿರುವ ಕೆಂಪು ಸೀರೆ ಬೆಲೆ ಎಷ್ಟು?",
               "last price?", "లాస్ట్ ప్రైస్ ఎంత?", "50 के लिए होलसेल रेट", "50 ಸೀರೆಗೆ ಹೋಲ್‌ಸೇಲ್ ರೇಟ್ ಎಷ್ಟು?", "wholesale rate for 50"]
REVIEW_ANSWERED = ["price?", "saree price", "ధర ఎంత అండి", "cheerala dharalu cheppandi", "hello mam sarees price kavali", "साड़ी का रेट बताइए", "ಸೀರೆ ಬೆಲೆ ಎಷ್ಟು", "ee roju saree rate entha",
                   "hair color price?", "pure silk 4 cord saree price", "rate bata do", "what sarees do you have and what are the prices", "మీ దగ్గర ఏ చీరలు ఉన్నాయి, ధరలు ఎంత?",
                   "आपके पास कौन सी साड़ियाँ हैं और दाम क्या हैं", "ನಿಮ್ಮಲ್ಲಿ ಯಾವ ಸೀರೆಗಳಿವೆ, ಬೆಲೆ ಎಷ್ಟು?", "సిల్క్ చీర ధర ఎంత", "सिल्क साड़ी का रेट", "ಸಿಲ್ಕ್ ಸೀರೆ ಬೆಲೆ ಎಷ್ಟು"]


@pytest.mark.parametrize("text", REVIEW_HELD)
def test_the_reviewers_questions_wait_for_a_person_even_with_a_yes_saying_model(text: str) -> None:
    repo = Repo({**ITEM, "text": text}, REVIEW_SHOP)
    go(repo, YesModel())
    assert repo.priced == [], (text, repo.priced)


@pytest.mark.parametrize("text", REVIEW_ANSWERED)
def test_the_reviewers_plain_questions_are_still_answered(text: str) -> None:
    assert asked(text, Prices.read(REVIEW_SHOP)), text


def test_a_price_question_next_to_a_photo_waits_for_a_person() -> None:
    """998871: the pending answer says `near_media` when the message is, quotes or follows a photo or video in this chat (24 hours, either side): "price?" is about that piece."""
    near = Repo({**ITEM, "text": "price?", "near_media": True}, REVIEW_SHOP)
    go(near, YesModel())
    assert near.priced == [] and near.plain and near.plain[0][1] is True, "held for a person"
    plain = Repo({**ITEM, "text": "price?", "near_media": False}, REVIEW_SHOP)
    go(plain, Model(general=True))
    assert len(plain.priced) == 1, "no photo near: the saved range"
    older = Repo({**ITEM, "text": "price?"}, REVIEW_SHOP)   # the database before 998871 sends no key
    go(older, Model(general=True))
    assert len(older.priced) == 1


@pytest.mark.parametrize(("raw", "said"), [
    ("Semi silk sarees - about 100 pieces", "Semi silk sarees"), ("Semi silk sarees - 100 piece", "Semi silk sarees"), ("Semi silk sarees - 100 pc", "Semi silk sarees"),
    ("Silk sarees 100 plus pieces", "Silk sarees"), ("Silk sarees 100-150 pieces", "Silk sarees"), ("Silk sarees Qty 100", "Silk sarees"), ("పట్టు చీరలు 100 పీస్", "పట్టు చీరలు"),
    ("పట్టు చీరలు - వంద పీసులు", "పట్టు చీరలు"), ("सिल्क साड़ी 100 से ज्यादा पीस", "सिल्क साड़ी"), ("ರೇಷ್ಮೆ ಸೀರೆ 50 ಪೀಸುಗಳು", "ರೇಷ್ಮೆ ಸೀರೆ"), ("Silk sarees more than 100 pieces", "Silk sarees"),
    ("Silk sarees 100 to 150 pieces", "Silk sarees"), ("सिल्क साड़ी 100 पीसेस", "सिल्क साड़ी"), ("Silk saree (50 pcs)", "Silk saree"), ("Cotton sarees 20 in stock", "Cotton sarees"),
    ("Pure silk 3 cord sarees", "Pure silk 3 cord sarees"), ("Rs 499 Saree", "Rs 499 Saree"), ("Silk pieces sarees - 100 pcs", None)])
def test_a_count_tail_is_cut_whole_or_the_name_is_left_out(raw: str, said: str | None) -> None:
    from app.stock_words import cut

    assert cut(raw, True) == said, raw


def test_an_exact_price_keeps_its_full_name_unless_the_tail_says_stock() -> None:
    shop = Prices.read({"items": [one("Bangles 12 pcs", 120), one("Momos 6 pcs", 60), one("Momos 12 pcs", 110), one("Tea - about 20 in stock", 15)]})
    assert sorted(e.name for e in shop.entries) == ["Bangles 12 pcs", "Momos 12 pcs", "Momos 6 pcs", "Tea"]


def test_two_range_rows_that_differ_only_in_the_count() -> None:
    same = Prices.read({"ranges": [ranged("Silk sarees - about 50 pieces", 1500, 9000), ranged("Silk sarees - about 100 pieces", 1500, 9000)]})
    assert [e.name for e in same.entries] == ["Silk sarees"], "the same range: said once"
    other = Prices.read({"ranges": [ranged("Silk sarees - about 50 pieces", 1500, 9000), ranged("Silk sarees - about 100 pieces", 2000, 9000)]})
    assert not other.entries and ("saree silk", "two_prices") in other.holds, "different ranges: held"


def test_one_letter_apart_never_joins_two_saved_words_or_a_stop_word() -> None:
    from app.autoreply.prices import _near_name

    shop = Prices.read({"ranges": [ranged(n, 1500, 100000) for n in REAL_SHOP]})
    names = frozenset(w.lower() for e in shop.entries for w in re.findall(r"[a-z]+", e.name.lower()))
    assert not [(a, b) for a in names for b in names if a != b and _near_name(a, names) == b]
    for word in ("ee", "e", "red", "rec", "this", "these", "those", "photo", "photos", "total", "parcel", "booking", "same", "holesale", "wholesale", "colour", "color", "deeni", "idhi"):
        assert _near_name(word, names) is None, word
    assert _near_name("kanchu", names) is None and _near_name("color", names | {"colour"}, stops=True) == "colour" and _near_name("sari", names) == "sarees"
    assert _near_name("black", names | {"block"}) is None and _near_name("mutton", names | {"button"}) is None, "a fixed list of spellings, not any word one letter apart"


REAL_SHOP = ["Lightweight kanchi border sarees - about 50 pieces", "Pure silk 4 cord sarees", "Semi silk self gold sarees", "Pure handloom sarees", "Pure silk resham kuttu sarees",
             "Pure tissue silk contrast sarees - about 50 pieces", "Lightweight vintage pure sarees - about 50 pieces", "Pure silk 1 gram and 2 gram sarees", "Semi silk plain butta sarees - about 100 pieces",
             "Semi silk meenakari sarees - about 100 pieces", "Semi silk kadiyal kuttu sarees - about 100 pieces", "Pure silk 3 cord sarees", "Pure silk meenakari sarees - about 50 pieces",
             "Semi silk tissue sarees - about 100 pieces", "Sarees, all collections - price depends on design, colour, threads and zari", "Semi vintage checks sarees - about 100 pieces",
             "Lightweight vintage handloom sarees", "Pure silk resham warp self sarees - about 50 pieces", "Pure silk self design sarees - about 50 pieces"]
SHOP_WAY = ["price entha andi", "sarees rates pampandi", "pattu cheeralu dhara", "price?", "rate entha", "saree price", "sarees price list pampandi", "pattu sarees rate entha andi", "cheera dhara entha",
            "dhara cheppandi", "rates cheppandi andi", "hello madam saree price", "hi sir pattu saree price entha", "kanchi border saree price", "handloom sarees rate", "semi silk saree price entha",
            "pure silk saree rate", "price plz", "rate?", "saree rates kavali", "sarees prices cheppandi please", "pattu cheerala dharalu", "tissue saree price", "meenakari saree rate entha",
            "namaste andi, sarees dharalu entha", "cheeralu entha", "vintage saree price", "silk 4 cord saree price", "silk saree price range", "mee daggara sarees rates enti"]


def test_thirty_questions_as_the_saree_shops_customers_write_are_answered() -> None:
    shop = Prices.read({"ranges": [ranged(n, 1500, 100000, gst="extra", gst_bps=500) for n in REAL_SHOP]})
    assert [q for q in SHOP_WAY if not asked(q, shop)] == []


# ---- the second review (29 Dec 2026): numbers, words that hold, spellings, silk ------------------------------------------------------------------------
NUMBER_SHOP = {"ranges": [ranged(n, 1500, 100000, gst="extra", gst_bps=500) for n in REAL_SHOP], "items": [one("Class 5 books", 300), one("Block print", 900), one("Button", 5)]}


@pytest.mark.parametrize("text", [
    "3 silk sarees price", "4 pattu sarees price", "3 పట్టు చీరలు ధర", "pure silk 4 sarees price", "5 books price", "4 cord saree price", "ಕಳಿಸಿದ ಸೀರೆ ಬೆಲೆ ಎಷ್ಟು", "is ka rate", "వాటి ధర ఎంత",
    "उनका रेट", "its price", "model saree price", "send charges", "sending charges entha", "pampandi charges entha", "చార్జ్ ఎంత", "repair price", "for my shop saree rate",
    "for shop price", "we have shop sarees price", "दुकान का रेट", "सेल रेट", "black print price", "mutton price", "మీ దగ్గర ఏ చీరలు ఉన్నాయి, వాటి ధరలు ఎంత?",
    "आपके पास कौन सी साड़ियाँ हैं और उनके दाम क्या हैं"])
def test_the_second_review_holds_these(text: str) -> None:
    assert not asked(text, Prices.read(NUMBER_SHOP)), text


@pytest.mark.parametrize("text", ["సిల్క్ చీర ధర ఎంత", "सिल्क साड़ी का रेट", "ಸಿಲ್ಕ್ ಸೀರೆ ಬೆಲೆ ಎಷ್ಟು", "pure silk 4 cord sarees price", "silk 4 cord saree price", "class 5 books price", "block print price", "5th class books price"])
def test_the_second_review_answers_these(text: str) -> None:
    assert asked(text, Prices.read(NUMBER_SHOP)), text


def test_a_question_about_silk_never_gets_a_semi_art_or_soft_silk_variety() -> None:
    shop = Prices.read({"ranges": [ranged("Semi silk self gold sarees", 1500, 9000), ranged("Art silk sarees", 800, 2000), ranged("Pure silk 3 cord sarees", 5000, 90000)]})
    assert [e.name for e in shop.pure_silk("pattu saree price", shop.entries)] == ["Pure silk 3 cord sarees"]
    assert [e.name for e in shop.pure_silk("semi silk saree price", shop.entries)] == [e.name for e in shop.entries], "they asked for semi silk"
    repo = Repo({**ITEM, "text": "pattu saree price"}, {"ranges": [ranged("Semi silk self gold sarees", 1500, 9000), ranged("Soft silk sarees", 900, 3000)]})
    go(repo, YesModel())
    assert repo.priced == [], "only semi and soft silk saved: a person answers"
