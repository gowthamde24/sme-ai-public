"""28 Dec 2026: an automatic WhatsApp reply may tell the shop's OWN saved prices when the customer asks (app/autoreply/prices.py): who asks, what a reply may say, and the way through the runner. No network, no key."""

# ruff: noqa: E501

from __future__ import annotations

import json
import uuid
from typing import Any

import httpx
import pytest

from app.autoreply.drafter import AnthropicDrafter, Draft, build_prompt, parse
from app.autoreply.prices import MAX_SHOWN, Prices, asked, names_a_price, without_amounts
from app.autoreply.repository import PostgrestAutoReplyRepository
from app.autoreply.rules import must_hand_over
from app.autoreply.runner import AutoReplyRunner
from app.employees.apply import NO_PRICES
from app.tenancy.repository import InvalidInput, RepositoryError, TokenRejected, UpstreamError


def one(name: str, rupees: Any, unit: str = "piece", **more: Any) -> dict[str, Any]:
    return {"name": name, "unit": unit, "rupees": rupees, "label": None, "period": None, "tax_bps": None, "answerable": True, "two_prices": False, **more}


def ranged(name: str, low: int, high: int | None) -> dict[str, Any]:
    return {"name": name, "from_rupees": low, "up_to_rupees": high}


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
    "What is the price?", "how much for this one", "How much?", "Kanchi price please", "price range of banarasi", "what are your rates", "What is the consultation fee?", "Class 5 fees?", "2 BHK rent price", "cost of a bridal lehenga",
    "ఈ చీర ధర ఎంత?", "కాంచి పట్టు ఎంత అండి", "ఎంత?", "ఫీజు ఎంత", "కాటన్ చీర రేటు చెప్పండి", "కన్సల్టేషన్ ఫీజు ఎంత ఉంటుంది",
    "कीमत क्या है", "यह साड़ी कितने की है?", "कितना लगेगा", "फीस कितनी है", "रेट बताइए", "कितने पैसे?",
    "ಬೆಲೆ ಎಷ್ಟು", "ಈ ಸೀರೆ ಎಷ್ಟು?", "ಫೀಸ್ ಎಷ್ಟು ಆಗುತ್ತೆ", "ದರ ಹೇಳಿ",
    "entha", "yenta", "how much sir", "how much is it, madam?", "ఎంత సార్", "कितना है सर", "ಎಷ್ಟು ಸರ್", "kitna hai bhaiya", "ಸೀರೆ ಎಷ್ಟಕ್ಕೆ", "kanchi saree entha andi", "dhara entha", "rate entha", "ee saree entha ki", "kitna hai", "ye saree kitne ki hai", "keemat batao", "daam kya hai", "kitna lagega", "eshtu", "bele eshtu", "idu eshtu agutte", "fees kitni hai"])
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


# ---- what the database gave --------------------------------------------------------------------------------------------------------------------------
def test_only_items_and_ranges_that_may_be_told_are_read() -> None:
    lines = [e.line for e in PRICES.entries]
    assert "Banarasi: from Rs 3,000 to Rs 25,000" in lines and "Dharmavaram: from Rs 4,000" in lines and "Bridal Lehenga: Rs 1,25,000" in lines and "Basmati Rice: Rs 120 per kg" in lines
    assert "Class 5, Yearly fee: Rs 32,000 per year" in lines and "Class 5, Admission fee: Rs 2,000" in lines and "Blouse, Silk: Rs 800" in lines
    assert not any(w in " ".join(lines) for w in ("Laptop", "Fan", "Dupatta", "650")), "tax on top, two amounts for one thing, and an approved fact"


def test_the_older_shape_without_the_new_fields_is_read_and_doubtful_rows_are_left_out() -> None:
    old = Prices.read({"items": [{"name": "Tea", "unit": "piece", "rupees": 20}, {"name": "Class 5", "unit": "piece", "rupees": 2000}, {"name": "Class 5", "unit": "piece", "rupees": 32000}, {"name": "Tea", "unit": "piece", "rupees": 20}], "ranges": []})
    assert [e.line for e in old.entries] == ["Tea: Rs 20"]
    doubtful: list[Any] = [None, [], "x", {}, {"items": None}, {"items": [None, 3, {}, {"name": "A"}, one("", 5), one("Ok", 0), one("Ok", True), one("Ok", "5"), one("Combo Offer", 999), one("Rs 499 Saree", 499), one("Soap", 30, "crate")]}]
    for raw in doubtful:
        assert not Prices.read(raw), raw


def test_the_prices_that_share_words_with_the_conversation_come_first_and_not_all_of_them() -> None:
    many = Prices.read({"items": [one(f"Thing {chr(97 + i // 26)}{chr(97 + i % 26)}", 100 + i) for i in range(200)] + [one("Kanchi Pattu Saree", 5500)], "ranges": []})
    lines = many.lines("price of kanchi sarees")
    assert len(lines) == MAX_SHOWN and lines[0] == "Kanchi Pattu Saree: Rs 5,500"


# ---- what a reply may say ----------------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize(("said", "sent"), [
    ("Kanchi Pattu Saree is Rs 5,500. Is it for a wedding?", None), ("Kanchi Pattu sarees are ₹5,500 each.", None), ("Bridal Lehenga is Rs 125000.", "Bridal Lehenga is Rs 1,25,000."), ("Bridal Lehenga: Rs 125,000", "Bridal Lehenga: Rs 1,25,000"),
    ("Banarasi is from Rs 3,000 to Rs 25,000.", None), ("Banarasi: Rs 3,000 - Rs 25,000. Dharmavaram: from Rs 4,000.", None), ("Cotton Saree is Rs 900 and Kanchi Pattu Saree is Rs 5,500.", None), ("Kanchi Pattu Saree? It is Rs 5,500.", None),
    ("We have Banarasi, Cotton Saree and more. Cotton Saree is Rs 900.", None), ("Tea is Rs 20.", None), ("Basmati Rice is Rs 120 per kg.", None), ("The Consultation fee is Rs 400. We are open from 10 am.", None),
    ("Class 5: Admission fee Rs 2,000, Yearly fee Rs 32,000 per year.", None), ("Class 5 yearly fee is Rs 32,000 per year.", None), ("2 BHK Flat rent is Rs 18,000 per month.", None), ("Gym is Rs 1,500 per month.", None),
    ("Blouse, Silk is Rs 800 and Blouse Cotton is Rs 450.", None), ("Shawl is Rs 1,200.", None), ("Shawl (Wool) is Rs 1,200.", None),
    ("Kanchi Pattu Saree ధర Rs 5,500 అండి. పెళ్లికా?", None), ("Banarasi Rs 3,000 నుంచి Rs 25,000 వరకు ఉంది.", None), ("పట్టు చీర Rs 5,000 నుంచి Rs 60,000 వరకు.", None), ("Kanchi Pattu Saree ధర రూ. ౫,౫౦౦.", "Kanchi Pattu Saree ధర రూ. 5,500."), ("Gym నెలకి Rs 1,500 అండి.", None),
    ("Kanchi Pattu Saree Rs 5,500 की है।", None), ("Banarasi Rs 3,000 से Rs 25,000 तक है।", None), ("Dharmavaram Rs 4,000 से शुरू है।", None), ("Basmati Rice 120 रुपये किलो है।", None),
    ("Kanchi Pattu Saree ಬೆಲೆ Rs 5,500.", None), ("Banarasi Rs 3,000 ರಿಂದ Rs 25,000 ವರೆಗೆ ಇದೆ.", None), ("Gym ತಿಂಗಳಿಗೆ Rs 1,500.", None),
    ("Kanchi Pattu Saree Rs 5,500 andi. Pelli kosama?", None), ("Banarasi Rs 3,000 nunchi Rs 25,000 varaku undi.", None), ("Banarasi Rs 3,000 se Rs 25,000 tak hai.", None)])
def test_a_saved_price_behind_its_own_name_is_said_with_indian_commas(said: str, sent: str | None) -> None:
    assert PRICES.check(said) == (sent or said)


@pytest.mark.parametrize("said", [
    "Kanchi Pattu Saree is Rs 5,501.", "Kanchi Pattu Saree is Rs 5,499.", "Kanchi Pattu Saree is Rs 550.", "Kanchi Pattu Saree is Rs 5,500.50.", "Tea is Rs 21.", "Cotton Saree is Rs 20.",   # a wrong amount
    "Banarasi is from Rs 3,001 to Rs 25,000.", "Banarasi is from Rs 2,999 to Rs 25,000.", "Banarasi is Rs 3,000 to Rs 24,999.", "Banarasi is Rs 3,000 to Rs 25,001.", "Banarasi Rs 3,000 నుంచి Rs 25,001 వరకు.",   # a bound that is one off
    "Banarasi is Rs 3,000.", "Banarasi starts from Rs 3,000.", "Banarasi is up to Rs 25,000.", "Banarasi is Rs 25,000 to Rs 3,000.", "Dharmavaram is Rs 4,000.", "Dharmavaram is up to Rs 4,000.",   # half a range, or a range as one price
    "Kanchi Pattu Saree starts from Rs 5,500.", "Kanchi Pattu Saree is around Rs 5,500.", "Kanchi Pattu Saree is Rs 900 to Rs 5,500.", "Kanchi Pattu Saree Rs 5,500 నుంచి.", "Kanchi Pattu Saree Rs 5,500 से शुरू.", "Kanchi Pattu Saree Rs 5,500 onwards.",   # a range nobody saved
    "Cotton Saree is Rs 5,500.", "Kanchi Pattu Saree is Rs 900 and Cotton Saree is Rs 5,500.", "It is Rs 5,500.", "Our sarees are Rs 900.", "Rs 900 for the Cotton Saree.", "Cotton Saree is Rs 900, Tea also.", "Cotton Saree and Kanchi Pattu Saree are Rs 900.",   # the price of something else, or of nothing named
    "Class 5 is Rs 32,000 per year.", "Class 5 yearly fee is Rs 2,000.", "Class 5 yearly fee is Rs 32,000.", "Class 5: Admission fee Rs 32,000, Yearly fee Rs 2,000 per year.", "Class 6 yearly fee is Rs 32,000 per year.", "Blouse is Rs 800.",   # which of its prices?
    "Gym is Rs 1,500.", "Gym is Rs 1,500 per year.", "Basmati Rice is Rs 120.", "Basmati Rice is Rs 120 per bag.", "Kanchi Pattu Saree is Rs 5,500 per month.",   # the unit or the period is missing or another
    "Laptop is Rs 45,000.", "Fan is Rs 1,800.", "Silk Dupatta is Rs 650.",   # tax on top, two amounts, only an approved fact
    "Kanchi Pattu Saree is Rs 5,500, 10% off today.", "Kanchi Pattu Saree is Rs 5,500, best price.", "Kanchi Pattu Saree is Rs 5,500 plus GST.", "Kanchi Pattu Saree is Rs 5,500, total.", "Kanchi Pattu Saree Rs 5,500, డిస్కౌంట్ ఉంది.", "Cotton Saree Rs 900, कुल.", "Cotton Saree Rs 900 ಒಟ್ಟು.", "Tea is Rs 20, advance needed.",
    "Kanchi Pattu Saree is five thousand five hundred rupees.", "Kanchi Pattu Saree is Rs 5,500, or five thousand for you.", "Bridal Lehenga is 1.25 lakh.", "Kanchi Pattu Saree is 5.5k.", "Cotton Saree is Rs 900 thousand.", "Kanchi Pattu Saree ఐదు వేల ఐదు వందలు.",   # not in digits
    "Cotton Saree is Rs 900 and we have 12 pieces.", "Cotton Saree is Rs 900, only 3 left.", "Cotton Saree is Rs 900, five pieces in stock.", "Cotton Saree Rs 900, 4 పీస్ ఉన్నాయి.", "Cotton Saree is Rs 900, 7 colours.",   # how many
    "Kanchi Pattu Saree is Rs 5,500 (KP-5500).", "Call 9845012345, Tea is Rs 20.", "Kanchi Pattu Saree is nice.", "Tea is Rs 20. " * 7, "Tea is 20."])
def test_everything_else_is_not_said(said: str) -> None:
    assert PRICES.check(said) is None


# ---- another product with a saved name in it (28 Dec 2026): never the price of the saved one
SILK = Prices.read({"items": [one("Silk", 800), one("Silk Saree", 5500), one("సిల్క్", 700), one("సిల్క్ చీర", 5600), one("सिल्क", 750), one("ಸಿಲ್ಕ್", 850), one("Cotton Cloth", 180, "metre"), one("Sweets", 600, "kg"), one("Bangles", 240, "dozen"), one("Dinner Set", 2400, "set")], "ranges": [ranged("Pattu", 3000, 9000)]})


@pytest.mark.parametrize("said", [
    "Silk Dupatta is Rs 800.", "Soft Silk is Rs 800.", "Pure Silk is Rs 800.", "Silk blouse piece is Rs 800.", "Soft Silk Saree is Rs 5,500.", "Silk Saree Dupatta is Rs 5,500.", "Silk Saree is Rs 800.", "Silk-Dupatta is Rs 800.", "Silk (Dupatta) is Rs 800.",
    "Silk is Rs 800 for the dupatta.", "Silk, Dupatta: Rs 800.", "Chanderi and Silk are Rs 800.", "Chanderi, Silk: Rs 800.", "Silk and Chanderi are Rs 800.", "Silk is Rs 800, dupatta too.", "We have Silk. The dupatta is Rs 800.", "Silk is Rs 800. The dupatta has the same price.",
    "Hello Silk Dupatta, Rs 800.", "Thank you Soft Silk, Rs 800.", "Dupatta\nSilk Rs 800", "Soft\nSilk Rs 800", "Silk is Rs 800. Dupatta too.", "సిల్క్ Rs 700. దుపట్టా కూడా.", "Silk Rs 800\nDupatta also",
    "Pattu Dupatta is Rs 3,000 to Rs 9,000.", "Soft Pattu is Rs 3,000 to Rs 9,000.", "Silk without blouse is Rs 800.", "Silk is not Rs 800.",
    "సిల్క్ దుపట్టా ధర Rs 700 అండి.", "సాఫ్ట్ సిల్క్ ధర Rs 700 అండి.", "Soft సిల్క్ ధర Rs 700 అండి.", "సాఫ్ట్ సిల్క్ చీర Rs 5,600.", "Silk దుపట్టా Rs 800.", "సిల్క్ Rs 700, దుపట్టా కూడా అదే ధర.", "సిల్క్ బ్లౌజ్ కి Rs 700.",
    "सिल्क दुपट्टा Rs 750 का है।", "सॉफ्ट सिल्क की कीमत Rs 750 है।", "Silk दुपट्टा Rs 800 का है।", "सिल्क Rs 750, दुपट्टा भी वही दाम।", "सिल्क के ब्लाउज़ की कीमत Rs 750 है।",
    "ಸಿಲ್ಕ್ ದುಪಟ್ಟಾ ಬೆಲೆ Rs 850.", "ಸಾಫ್ಟ್ ಸಿಲ್ಕ್ ಬೆಲೆ Rs 850.", "Silk ದುಪಟ್ಟಾ Rs 800.", "ಸಿಲ್ಕ್ Rs 850, ದುಪಟ್ಟಾ ಅದೇ ಬೆಲೆ.",
    "Soft Silk Rs 800 andi.", "Silk dupatta Rs 800 andi.", "Soft silk Rs 800 ka hai.", "Silk dupatta bele Rs 800."])
def test_a_longer_name_never_gets_the_price_of_the_saved_one(said: str) -> None:
    assert SILK.check(said) is None


@pytest.mark.parametrize("said", [
    "Silk is Rs 800.", "The price of our Silk is Rs 800 each.", "Silk Saree is Rs 5,500 and Silk is Rs 800.", "Hello Ravi garu, Silk is Rs 800. Do you want the dupatta too?", "We have Chanderi and more. Silk is Rs 800.", "Hello Ravi garu\nSilk: Rs 800\nSilk Saree: Rs 5,500\nWhich one do you want?", "Here are our prices:\nSilk Rs 800",
    "సిల్క్ ధర Rs 700 అండి.", "సిల్క్\u200cది Rs 700 అండి.", "సిల్క్ చీరల ధర Rs 5,600.", "Silkకి Rs 800 అండి.", "నమస్తే రవి గారు, మా సిల్క్ చీర Rs 5,600 ఉంటుంది. పెళ్లికా?",
    "सिल्क की कीमत Rs 750 है।", "हमारे Pattu की कीमत Rs 3,000 से Rs 9,000 तक है।", "ಸಿಲ್ಕ್ ಬೆಲೆ Rs 850 ಇದೆ.", "ಸಿಲ್ಕ್\u200cಗೆ Rs 850.", "Silk Rs 800 andi. Pelli kosama?", "Silk ki keemat Rs 800 hai.", "Silk bele Rs 800."])
def test_the_saved_name_with_small_words_and_endings_is_said(said: str) -> None:
    assert SILK.check(said) == said


def test_what_is_sold_by_the_metre_kilo_set_or_dozen_is_told_with_its_unit() -> None:
    for said in ("Cotton Cloth is Rs 180 per metre.", "Cotton Cloth మీటర్ Rs 180 అండి.", "Sweets are Rs 600 per kg.", "Bangles are Rs 240 per dozen.", "Bangles Rs 240 दर्जन है।", "Dinner Set is Rs 2,400 per set."):
        assert SILK.check(said) == said, said
    for said in ("Cotton Cloth is Rs 180.", "Cotton Cloth is Rs 180 per kg.", "Bangles are Rs 240.", "Bangles are Rs 240 per set.", "Silk is Rs 800 per dozen.", "Sweets are Rs 600 per dozen."):
        assert SILK.check(said) is None, said
    assert PRICES.check("Tea is Rs 20 per dozen.") is None
    assert asked("bangles price per dozen", SILK) and not asked("price of 2 dozen bangles", SILK) and not asked("silk price per dozen", SILK) and asked("cloth price per metre", SILK)


# ---- GST on top (the owner, 28 Dec 2026: some shops' prices are without GST): set by code behind every such amount -----------------------------------
TAXED = Prices.read({"items": [one("Tile", 1200, gst="extra", gst_bps=1800), one("Pipe", 300, gst="extra", gst_bps=None), one("Paint", 2500, "litre", gst="extra", gst_bps=1250), one("Tap", 700, gst="included", gst_bps=1800, tax_bps=1800), one("Door", 9000, gst=None),
                               one("Lock", 450, tax_bps=1800), one("Bolt", 150, gst="extra", gst_bps="5"), one("Hinge", 160, gst="extra", gst_bps=500), one("Hinge", 160, gst="included"), one("Grout", 90, "per kg", gst="extra", gst_bps=500)],
                     "ranges": [{**ranged("Marble", 5000, 20000), "gst": "extra", "gst_bps": 1800}]})


@pytest.mark.parametrize(("said", "sent"), [
    ("Tile is Rs 1200.", "Tile is Rs 1,200 + 18% GST."), ("Pipe is Rs 300 each.", "Pipe is Rs 300 + GST each."), ("Paint is Rs 2,500 per litre.", "Paint is Rs 2,500 + 12.5% GST per litre."), ("Tile is ₹1,200/-.", "Tile is ₹1,200/- + 18% GST."),
    ("Marble is from Rs 5,000 to Rs 20,000.", "Marble is from Rs 5,000 + 18% GST to Rs 20,000 + 18% GST."), ("Tile is Rs 1,200, Tap is Rs 700 and Door is Rs 9,000.", "Tile is Rs 1,200 + 18% GST, Tap is Rs 700 and Door is Rs 9,000."),
    ("Tile is Rs 1,200 + 18% GST.", "Tile is Rs 1,200 + 18% GST."), ("Tile is Rs 1,200 plus GST.", "Tile is Rs 1,200 + 18% GST."),
    ("Tile ధర Rs 1,200 అండి.", "Tile ధర Rs 1,200 + 18% GST అండి."), ("Marble Rs 5,000 నుంచి Rs 20,000 వరకు ఉంది.", "Marble Rs 5,000 + 18% GST నుంచి Rs 20,000 + 18% GST వరకు ఉంది."), ("Tile 1200 రూపాయలు.", "Tile 1,200 రూపాయలు + 18% GST."),
    ("Tile की कीमत Rs 1,200 है।", "Tile की कीमत Rs 1,200 + 18% जीएसटी है।"), ("Pipe ಬೆಲೆ Rs 300 ಇದೆ.", "Pipe ಬೆಲೆ Rs 300 + ಜಿಎಸ್ಟಿ ಇದೆ."), ("Tile Rs 1,200 andi.", "Tile Rs 1,200 + 18% GST andi."), ("Tap is Rs 700.", "Tap is Rs 700."), ("Grout is Rs 90 per kg.", "Grout is Rs 90 + 5% GST per kg.")])
def test_gst_on_top_stands_behind_every_such_amount(said: str, sent: str) -> None:
    assert TAXED.check(said) == sent


@pytest.mark.parametrize("said", [
    "Tile is Rs 1,200 + 5% GST.", "Tap is Rs 700 + GST.", "Door is Rs 9,000 + 18% GST.", "Tile is Rs 1,416.", "Tile is Rs 1,200, with GST Rs 1,416.", "Tile is Rs 1,200 including GST.", "Tile is Rs 1,200. GST is 18%.", "Pipe is Rs 300 + 18% GST.",
    "Lock is Rs 450.", "Bolt is Rs 150.", "Hinge is Rs 160.", "Tile and Door are Rs 1,200."])
def test_a_wrong_word_about_gst_and_any_sum_with_it_is_not_said(said: str) -> None:
    assert TAXED.check(said) is None


def test_a_question_about_gst_itself_waits_for_a_person() -> None:
    for text in ("tile price with GST?", "is GST in the price", "ధర జీఎస్టీతో ఎంత", "जीएसटी के साथ कीमत", "ಜಿಎಸ್‌ಟಿ ಸೇರಿ ಬೆಲೆ ಎಷ್ಟು"):
        assert not asked(text, TAXED), text


def test_every_saved_price_can_be_said_and_no_other_name_takes_it() -> None:
    """Every entry with every other one's price: only the right pair passes."""
    singles = [e for e in PRICES.entries if not e.is_range]
    for a in singles:
        for b in singles:
            name = " ".join(x for x in (a.name, a.category, a.label) if x)
            said = PRICES.check(f"{name} is Rs {b.low}{a.per}.")
            assert (said is not None) == (a.low == b.low), (a.line, b.low)


# ---- the prompt --------------------------------------------------------------------------------------------------------------------------------------
FACTS = [{"kind": "price", "text": "Silk Dupatta Rs 650"}, {"kind": "hours", "text": "Open 10 am to 8 pm."}, {"kind": "notes", "text": "Never go below 4200 for Kanchi. We are closed on Tuesday."}, {"kind": "notes", "text": "Kanchi lowest Rs 4,200"}]
ITEM: dict[str, Any] = {"enquiry_id": str(uuid.uuid4()), "tenant_id": str(uuid.uuid4()), "text": "Kanchi price please", "business": "Lakshmi Silks", "assistant_name": "Vijaya", "customer_name": "Ravi", "history": [], "facts": FACTS}


def test_the_model_sees_the_saved_prices_and_no_amount_of_a_note_or_a_fact() -> None:
    kept = without_amounts(FACTS)
    assert [f["text"] for f in kept] == ["Open 10 am to 8 pm.", "We are closed on Tuesday."]
    system, _ = build_prompt({**ITEM, "facts": kept, "price_list": PRICES.lines(ITEM["text"])}, "en")
    assert "Kanchi Pattu Saree: Rs 5,500" in system and "THE CUSTOMER ASKS WHAT SOMETHING COSTS" in system and "Do not state any price" not in system
    assert "650" not in system and "4200" not in system and "4,200" not in system
    plain, _ = build_prompt({**ITEM, "facts": kept}, "en")
    assert "Do not state any price" in plain and "THE CUSTOMER ASKS" not in plain and "5,500" not in plain


def test_an_amount_passes_the_parser_only_when_the_prices_were_given() -> None:
    raw = json.dumps({"text": "Kanchi Pattu Saree is Rs 5,500.", "gloss_en": "price", "confidence": 0.9})
    assert parse(raw, "en") is None and parse(raw, "en", priced=True) is not None
    d = AnthropicDrafter("k", "claude-haiku-5-5", client=httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(200, json={"content": [{"type": "text", "text": raw}]}))))
    assert d.draft(ITEM) is None and d.draft({**ITEM, "price_list": ["Kanchi Pattu Saree: Rs 5,500"]}) is not None


# ---- the runner --------------------------------------------------------------------------------------------------------------------------------------
class Repo:
    def __init__(self, item: dict[str, Any], raw: Any = RAW, *, refuse: Exception | None = None, unread: Exception | None = None, switches: dict[str, Any] | None = None, notes: str = "", employee: Any = None, status: str = "queued") -> None:
        self.item, self.raw, self.refuse, self.unread, self.switches, self.notes_text, self.emp, self.status = item, raw, refuse, unread, switches or {}, notes, employee, status
        self.priced: list[str] = []
        self.plain: list[tuple[str, bool]] = []
        self.skipped: list[str] = []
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
        return {"outcome": "submitted", "message": {"status": "needs_approval" if hold else "queued"}}

    def skip(self, token: str, enquiry_id: uuid.UUID, note: str) -> dict[str, Any]:
        self.skipped.append(note)
        return {"outcome": "skipped"}

    def note(self, *args: Any) -> dict[str, Any]:
        return {"outcome": "recorded"}


class Model:
    """Says one thing when it has the prices, another when it has not."""

    def __init__(self, with_prices: str | None, confidence: float = 0.9) -> None:
        self.said, self.confidence = with_prices, confidence
        self.contexts: list[dict[str, Any]] = []

    def draft(self, context: dict[str, Any]) -> Draft | None:
        self.contexts.append(context)
        if context.get("price_list"):
            return Draft(self.said, "en", "gloss", self.confidence, False) if self.said else None
        return Draft(PLAIN, "en", "gloss", self.confidence, False)


PLAIN = "I will ask the owner. Which colour do you need?"
RIGHT = "Kanchi Pattu Saree is Rs 5,500. Is it for a wedding?"


def go(repo: Repo, model: Model, **more: Any) -> Any:
    return AutoReplyRunner(repo, model, **more).run("tok")


def test_a_price_question_is_answered_through_the_checked_way() -> None:
    repo, model = Repo(ITEM), Model(RIGHT)
    result = go(repo, model)
    assert repo.priced == [RIGHT] and repo.plain == [] and (result.answered, result.held) == (1, 0) and len(model.contexts) == 1
    held = Repo(ITEM, status="needs_approval")
    assert go(held, Model(RIGHT)).held == 1, "the shop sends by hand: the outbox holds it"


@pytest.mark.parametrize("said", ["Kanchi Pattu Saree is Rs 5,501.", "Banarasi is Rs 3,000 to Rs 24,999.", "Kanchi Pattu Saree is Rs 4,200.", "Silk Dupatta is Rs 650.", "Laptop is Rs 45,000.", "Kanchi Pattu Saree is Rs 5,500, 10% off.", "Kanchi Pattu Saree is Rs 5,500, 12 pieces.", None])
def test_a_reply_that_is_not_surely_right_is_never_used_and_the_owner_gets_the_usual_one(said: str | None) -> None:
    repo, model = Repo(ITEM, notes="Kanchi lowest Rs 4,200"), Model(said)
    result = go(repo, model)
    assert repo.priced == [] and repo.plain == [(PLAIN, True)] and result.held == 1
    assert "4,200" not in json.dumps(model.contexts[0]), "the note's amount never reached the model that writes prices"


def test_the_saved_gst_rate_is_no_invented_percentage() -> None:
    raw = {"items": [one("Tile", 1200, gst="extra", gst_bps=1800)], "ranges": []}
    repo = Repo({**ITEM, "text": "tile price?"}, raw)
    go(repo, Model("Tile is Rs 1200."), percent_guard=True)
    assert repo.priced == ["Tile is Rs 1,200 + 18% GST."] and repo.plain == []


def test_an_amount_the_customer_said_is_no_price() -> None:
    history = [{"who": "customer", "text": "my friend paid 4800"}, {"who": "business", "text": "ok"}]
    repo = Repo({**ITEM, "history": history})
    go(repo, Model("Kanchi Pattu Saree is Rs 4,800."))
    assert repo.priced == [] and repo.plain == [(PLAIN, True)]
    bid = Repo({**ITEM, "text": "Kanchi price? I pay 4800"})
    go(bid, Model("Kanchi Pattu Saree is Rs 5,500."))
    assert bid.priced == [] and bid.read == 1 and bid.plain == [(PLAIN, True)], "a bid waits for the owner"


def test_the_database_has_the_last_word() -> None:
    for refuse in (InvalidInput("22023"), UpstreamError("no such function"), RepositoryError("x")):
        repo = Repo(ITEM, refuse=refuse)
        result = go(repo, Model(RIGHT))
        assert repo.plain == [(RIGHT, True)] and (result.answered, result.held) == (0, 1)
    with pytest.raises(TokenRejected):
        go(Repo(ITEM, refuse=TokenRejected("401")), Model(RIGHT))


@pytest.mark.parametrize("text", ["Do you have Kanchi sarees?", "I will come tomorrow", "how much time does it take", "the price is ok, I will come tomorrow"])
def test_a_price_nobody_asked_for_is_not_even_read(text: str) -> None:
    repo, model = Repo({**ITEM, "text": text}), Model(RIGHT)
    go(repo, model)
    assert repo.read == 0 and repo.priced == [] and "price_list" not in model.contexts[0]


def test_nothing_saved_no_function_yet_or_an_unreadable_answer_is_as_before() -> None:
    class Old(Repo):
        price_facts = None  # type: ignore[assignment]

    for repo in (Repo(ITEM, {"items": [], "ranges": [], "facts": []}), Repo(ITEM, unread=UpstreamError("404")), Repo(ITEM, "x"), Repo({k: v for k, v in ITEM.items() if k != "tenant_id"})):
        model = Model(RIGHT)
        assert go(repo, model).held == 1 and repo.priced == [] and repo.plain == [(PLAIN, True)] and len(model.contexts) == 1
    old = Old(ITEM)
    assert go(old, Model(RIGHT)).held == 1 and old.priced == []


def test_the_owner_who_turned_prices_off_is_obeyed_on_whatsapp_too() -> None:
    off = Repo(ITEM, switches={"may_answer_prices": False})
    go(off, Model(RIGHT))
    assert off.read == 0 and off.priced == [] and off.plain == [(PLAIN, True)]
    seller = {"name": "Asha", "role_code": "receptionist", "responsibilities": ["enquiry_reply"]}
    for employee, told in ((seller, True), ({**seller, "autonomy": {"may_answer_prices": False}}, False), ({**seller, "ask_first": ["share_price"]}, False)):
        repo = Repo(ITEM, employee=employee, switches={"may_answer_prices": False})
        go(repo, Model(RIGHT), employees_on=True)
        assert (repo.priced == [RIGHT]) is told, "an employee has a switch of its own"
    assert NO_PRICES


def test_the_other_rules_still_hold_a_reply_with_a_right_price() -> None:
    unsure = Repo(ITEM)
    go(unsure, Model(RIGHT, confidence=0.4))
    assert unsure.priced == [] and unsure.plain == [(RIGHT, True)]
    person = Repo({**ITEM, "text": "price? please ask the owner to call me"})
    assert go(person, Model(RIGHT)).held == 1 and person.priced == []
    asks_which = Repo(ITEM)
    go(asks_which, Model("Which one do you like, Kanchi or Banarasi?"))
    assert asks_which.priced == [] and asks_which.plain == [("Which one do you like, Kanchi or Banarasi?", True)], "no price in it: held as before"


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
