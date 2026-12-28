# ruff: noqa: E501
"""Prices in the automatic WhatsApp reply (owner, 28 Dec 2026): when the customer ASKS what something costs, the reply may say the shop's OWN saved prices and ranges, word for word. Pure: no I/O, nothing is logged.

  * the only source is public.scheduler_price_reply_facts (migration 20261231998864): the price list, the items and what the shop sells. The owner's notes and the approved facts are NO source: a note can hold an internal lowest price.
  * `asked`: a plain price question, and nothing else about money in it. A discount, a total, a number of pieces, wholesale, GST, an advance, a delivery charge a delivery charge or a bid: the owner answers, as before.
  * `Prices.check`: every amount of a written reply is a saved one AND stands behind the name it belongs to, with its "per month" or "per kg"; a range only whole and only where one is saved; what is not surely right gives None, and that reply is not sent.
The database looks at the amounts once more (scheduler_price_reply_submit)."""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace
from typing import Any

from app.agents.register.address import clean
from app.outgoing.goal import normalise
from app.telephony.fact_pack import PERIODS, UNITS, rupees_in, says_an_amount

MAX_SHOWN = 30     # at most this many prices reach the model, those that share words with the conversation first
MAX_AMOUNTS = 6    # the database's own limit for one reply
_IN = "\u0900-\u0d7f"   # the letters and signs of the Indian scripts (\b does not know them)
_W0, _W1 = rf"(?<![\w{_IN}])", rf"(?![\w{_IN}])"


def _rx(pattern: str) -> re.Pattern[str]:
    return re.compile(unicodedata.normalize("NFC", pattern).replace("\u093c", ""), re.IGNORECASE)


def _plain(text: str) -> str:
    return unicodedata.normalize("NFC", normalise(text)).replace("\u093c", "")


# ---------------------------------------------------------------- does the customer ask for a price, and only for that?
# a word for "price" (its endings too), and the "how much" words, which can also ask for a time, a distance or a number of things: they count only before what a price question goes on with
_NOUN = _rx(
    rf"{_W0}(?:prices?|pricing|rates?|costs?|mrp|fees?|charges?|dharalu|dhara|dharlu|ratelu|rateu|khareedu|keemat|kimat|qeemat|daam|bhaav|bhav|bele|beleyu|kimmat){_W1}"
    r"|ధర|రేటు|రేట్|ఖరీదు|ఫీజు|ఛార్జ్|చార్జ్|कीमत|(?<![\u0900-\u097f])दाम(?![\u0900-\u097f])|रेट|(?<![\u0900-\u097f])भाव(?![\u0900-\u097f])|फीस|चार्ज|शुल्क|किंमत|ಬೆಲೆ|ರೇಟ್|(?<![\u0c80-\u0cff])ದರ|ಫೀಸ್|ಶುಲ್ಕ|ಚಾರ್ಜ್|விலை|(?<![\u0d00-\u0d7f])വില(?![\u0d15-\u0d39])")
_END = r"\s*(?:[?.!,।]|$)"
_HOW_MUCH = _rx(
    rf"{_W0}how much(?:{_END}|\s+(?:is|are|for|does|do|will|would|it|this|that|the|these|those|per|one|each|please|pls)\b)"
    rf"|{_W0}(?:entha|enta|yentha|yenta)(?:{_END}|\s*(?:andi|undi|undhi|untundi|avuthundi|avutundi|ki|cheppandi|cheppu|rupayalu|idi|ee|ivi)\b)"
    rf"|{_W0}kitn[aei](?:{_END}|\s+(?:ka|ki|ke|me|mein|mai|hai|hain|hoga|hogi|lagega|lagta|padega|padta|rupaye|rupay|rupees|rs|ji)\b)"
    rf"|{_W0}(?:eshtu|yeshtu|estu|eshta)(?:{_END}|\s+(?:ide|idhe|agutte|aagutte|agatte|aguthe|heli|rupayi)\b)"
    rf"|ఎంత(?:{_END}|\s*(?:అండి|అండీ|ండి|ండీ|కి|కు|ఉంది|ఉంటుంది|అవుతుంది|పడుతుంది|చెప్పండి|చెప్పు|రూపాయ|ఇది|ఈ){_W1})"
    rf"|{_W0}कितन[ाीे](?:{_END}|\s*(?:का|की|के|में|है|हैं|होगा|होगी|लगेगा|लगेंगे|लगता|पडेगा|पडता|रुपये|रुपए|जी){_W1})|{_W0}कितीला?(?:{_END}|\s*(?:आहे|रुपये|ला){_W1})"
    rf"|ಎಷ್ಟಕ್ಕೆ|ಎಷ್ಟು(?:{_END}|\s*(?:ಇದೆ|ಆಗುತ್ತೆ|ಆಗುತ್ತದೆ|ಆಗತ್ತೆ|ಹೇಳಿ|ರೂಪಾಯಿ|ಇದು|ಈ){_W1})|எவ்வளவு(?:{_END}|\s*(?:ஆகும்|இது))|എത്ര(?:യാ|യാണ്)?(?:{_END}|\s*(?:ആണ്|ആകും|രൂപ))")
_NO_PRICE_THING = _rx(
    rf"{_W0}(?:time|times|timing|long|stock|left|remaining|distance|far|km|size|length|width|weight|age|quantity|pieces|people|members|days?|hours?|minutes?|marks|samayam|dooram|duram|sepu|samay|doori|hottu|samaya|doora){_W1}"
    r"|టైమ్|టైం|సమయం|సేపు|దూరం|స్టాక్|సైజ్|సైజు|పొడవు|బరువు|వయసు|మంది|రోజులు|टाइम|समय|दूर|स्टॉक|साइज|लंबाई|वजन|उम्र|लोग|दिन|ಟೈಮ್|ಸಮಯ|ಹೊತ್ತು|ದೂರ|ಸ್ಟಾಕ್|ಸೈಜ್|ಉದ್ದ|ತೂಕ|ವಯಸ್ಸು|ಜನ|ದಿನ")
_NOT_ASKED = _rx(   # a price is named, but not asked for
    r"\b(?:not|don'?t|do not|didn'?t|no need|never|without)\b[^.?!]{0,30}\b(?:price|prices|rate|rates|cost|fees?)\b|\b(?:price|prices|rate|rates|cost|fees?|dhara|keemat|bele)\s+(?:(?:is|are|was|were|also)\s+)?(?:ok|okay|k|fine|good|nice|reasonable|noted|vaddu|voddu|nahi|beda|bagundi|theek)\b"
    r"|\b(?:saw|seen|know|knew|got|noted|thanks for|thank you for)\b[^.?!]{0,15}\b(?:price|prices|rate|rates|cost|fees?)\b"
    r"|(?:ధర|రేటు|రేట్|ఫీజు)\S*\s*(?:వద్దు|ఓకే|బాగుంది|తెలుసు|పర్వాలేదు|కాదు)|(?:कीमत|दाम|रेट|फीस)\s*(?:नहीं|मत|ठीक|ओके|अच्छ|पता है|मालूम है)|(?:ಬೆಲೆ|ರೇಟ್|ಫೀಸ್)\S*\s*(?:ಬೇಡ|ಸರಿ|ಓಕೆ|ಗೊತ್ತು|ಚೆನ್ನಾಗಿದೆ)")
# what makes it more than a price question (beside the money words of the gate): a sum, a quantity, tax, a bid, a complaint about the price
_MORE = _rx(
    rf"{_W0}(?:best|last|final|lowest|least|minimum|special|cheap\w*|less|reduc\w*|totals?|altogether|gst|tax(?:es)?|wholesale|bulk|dozens?|percent|percentage|negotiable|fixed|difference|minimum order|moq|quantity|costly|expensive|high|higher|takkuva|thakkuva|tagginchandi|thagginchandi|ekkuva|kam|kum|mehenga|mahenga|zyada|kadime|kammi|jasti|jaasti"
    rf"|motham|mottham|kul|thok|ottu|both|two|three|four|five|six|seven|eight|nine|ten|twenty|fifty|hundred|thousand|lakh|lakhs|lac|k|crore|per ?cent|discount\w*|offers?|extra|delivery|shipping|courier|transport|deliver){_W1}|%"
    r"|బెస్ట్|చివరి|ఫైనల్|లాస్ట్|మొత్తం|హోల్\s?సేల్|టోకు|బల్క్|జీఎస్టీ|జిఎస్టి|టాక్స్|పన్ను|డజన్|ఎక్కువ|శాతం|రెండు|మూడు|నాలుగు|ఐదు|పది|డెలివరీ|కొరియర్|ఫిక్స్"
    rf"|(?<![\u0900-\u097f])(?:कुल|दोनों|तीन|चार|पांच|पाँच|दस){_W1}|बेस्ट|आखिरी|फाइनल|लास्ट|थोक|होलसेल|बल्क|जीएसटी|टैक्स|दर्जन|महंग|ज्यादा|प्रतिशत|डिलीवरी|कूरियर|फिक्स|ಬೆಸ್ಟ್|ಕೊನೆಯ|ಫೈನಲ್|ಲಾಸ್ಟ್|ಒಟ್ಟು|ಸಗಟು|ಹೋಲ್\s?ಸೇಲ್|ಬಲ್ಕ್|ಜಿಎಸ್\s?ಟಿ|ತೆರಿಗೆ|ಡಜನ್|ಜಾಸ್ತಿ|ದುಬಾರಿ|ಶೇಕಡ|ಎರಡು|ಮೂರು|ನಾಲ್ಕು|ಐದು|ಹತ್ತು|ಡೆಲಿವರಿ|ಕೊರಿಯರ್|ಫಿಕ್ಸ್")
_HOW_MANY_RUPEES = _rx(rf"{_W0}kitn[aei]\s+(?:paise|paisa|rupaye|rupay|rupees|rs){_W1}|{_W0}entha\s+(?:rupayalu|dabbu|dabbulu){_W1}|ఎన్ని\s+రూపాయలు|ఎంత\s+డబ్బు|कितन[ाे]\s*(?:पैसे|पैसा|रुपये|रुपए)|ಎಷ್ಟು\s*(?:ಹಣ|ದುಡ್ಡು|ರೂಪಾಯಿ)")
_NUMBER = re.compile(r"\d(?:[\d,]*\d)?(?:\.\d+)?")


def _asking(text: str) -> str:
    return _plain(clean(text))   # (how they speak to us, a title, says nothing about what they ask)


def names_a_price(text: str) -> bool:
    """Does this message ask what something costs? In English, Telugu, Hindi and Kannada, in their own letters and in English ones."""
    t = _asking(text)
    if _NOT_ASKED.search(t):
        return False
    return _NOUN.search(t) is not None or _HOW_MANY_RUPEES.search(t) is not None or (_HOW_MUCH.search(t) is not None and _NO_PRICE_THING.search(t) is None)


def asked(text: str, prices: Prices) -> bool:
    """A price question that the saved prices may answer: nothing else about money is in it, and no number that is not in the name of something the shop sells ("Class 5", "2 BHK"; "10 sarees" is a sum, "for 3000" a bid)."""
    from app.send_on_request.gate import (
        money_needs_the_owner,  # (it reads the rules beside this module)
    )

    if not prices or not names_a_price(text):
        return False
    t = _asking(text)
    rest = _NOUN.sub(" ", _HOW_MANY_RUPEES.sub(" ", t))
    for entry in prices.entries:
        rest = entry.name_rx.sub(" ", rest)
    words = set(re.findall(rf"[^\W\d_{_IN}]{{3,}}|[{_IN}]{{2,}}", t))   # ("5th class", "2bhk": the number of a name, when the message has another word of that name too)
    if any(entry.unit == "dozen" and entry.name_rx.search(t) for entry in prices.entries):   # it is sold by the dozen: that word is no quantity ("2 dozen" is, by its number)
        rest = _UNIT["dozen"].sub(" ", rest)
    named = {n for entry in prices.entries if words & set(re.findall(rf"[^\W\d_{_IN}]{{3,}}|[{_IN}]{{2,}}", _plain(entry.name))) for n in _NUMBER.findall(entry.name)}
    return _MORE.search(rest) is None and not money_needs_the_owner(rest) and all(n in named for n in _NUMBER.findall(rest))


# ---------------------------------------------------------------- the saved prices
# the words the database refuses in such a reply (migration 20261231998864)
_REFUSED = _rx(
    rf"%|{_W0}(?:percent|percentage|discounts?|off|offers?|sale|deal|totals?|altogether|wholesale|bulk|dozens?|negotiable|negotiate|bargain|best price|lowest|last price|final price|special price|gst|tax(?:es)?|advance|emi){_W1}"
    r"|తగ్గింపు|డిస్కౌంట్|మొత్తం|హోల్\u200c?\s?సేల్|టోకు|ఆఫర్|జీఎస్టీ|అడ్వాన్స్|छूट|डिस्काउंट|कुल|थोक|होलसेल|ऑफर|जीएसटी|एडवांस|ರಿಯಾಯಿತಿ|ಡಿಸ್ಕೌಂಟ್|ಒಟ್ಟು|ಸಗಟು|ಆಫರ್|ಜಿಎಸ್ಟಿ|ಅಡ್ವಾನ್ಸ್|தள்ளுபடி|மொத்தம்|മൊത്തം|കിഴിവ്|सवलत|एकूण|घाऊक")
_SCALE = _rx(
    rf"\d\s*(?:lakhs?|lacs?|crores?|cr|k|thousands?|hundreds?|vela|velu|veyyi|hazaa?r|hajaa?r|saa?vira|sau|vandala?u?|nooru){_W1}|\d\s*(?:వేల|వేలు|వెయ్యి|వందల|వంద|लाख|हजार|सौ|करोड|ಸಾವಿರ|ನೂರು|ஆயிரம்|ആയിരം)|లక్ష|కోటి|लाख|करोड|ಲಕ್ಷ|ಕೋಟಿ|லட்சம்|கோடி|ലക്ഷം|കോടി|कोटी")
_UNIT_WORDS: dict[str, str] = {
    "kg": rf"{_W0}(?:kgs?|kilos?|kilograms?){_W1}|కిలో|కేజీ|किलो|केजी|ಕಿಲೋ|ಕೆಜಿ|ಕೆ\.ಜಿ", "gram": rf"{_W0}(?:gms?|grams?){_W1}|గ్రామ|ग्राम|ಗ್ರಾಂ", "litre": rf"{_W0}(?:lit(?:re|er)s?|ltrs?){_W1}|లీటర్|लीटर|ಲೀಟರ್",
    "month": rf"{_W0}(?:months?|monthly|nelaki|nelaku|mahina|mahine|tingalige){_W1}|నెల|महीन|माह|मासिक|ತಿಂಗಳ", "year": rf"{_W0}(?:years?|yearly|annual|annually|samvatsaraniki|saal|varshakke){_W1}|సంవత్సర|ఏడాది|साल|वर्ष|ವರ್ಷ",
    "day": rf"{_W0}(?:per day|a day|daily|rojuki|din|dinakke){_W1}|రోజుకి|రోజుకు|(?<![\u0900-\u097f])दिन|ದಿನಕ್ಕೆ", "hour": rf"{_W0}(?:hours?|hourly|hrs?|gantaki|ghante|gantege){_W1}|గంటకు|గంటకి|घंट|ಗಂಟೆಗೆ",
    "person": rf"{_W0}(?:persons?|per head|plates?){_W1}|ప్లేట్|మనిషికి|व्यक्ति|प्लेट|ಪ್ಲೇಟ್", "sqft": rf"{_W0}(?:sq\.? ?ft|square (?:feet|foot)|sft|sqft){_W1}|చదరపు|वर्ग फुट|ಚದರ ಅಡಿ", "metre": rf"{_W0}(?:met(?:re|er)s?|mtrs?){_W1}|మీటర్|मीटर|ಮೀಟರ್",
    "box": rf"{_W0}(?:box|boxes){_W1}|బాక్స్|बॉक्स|ಬಾಕ್ಸ್", "pack": rf"{_W0}(?:packs?|packets?){_W1}|ప్యాక్|పాకెట్|पैक|ಪ್ಯಾಕ್", "set": rf"{_W0}sets?{_W1}|సెట్|सेट|ಸೆಟ್", "pair": rf"{_W0}pairs?{_W1}|జత|जोड|ಜೋಡಿ|ಜೊತೆ",
    "bag": rf"{_W0}bags?{_W1}|బ్యాగ్|బస్తా|बैग|बोरी|ಬ್ಯಾಗ್|ಚೀಲ", "tonne": rf"{_W0}(?:tonnes?|tons?){_W1}|టన్ను|टन|ಟನ್", "truckload": rf"{_W0}(?:truckloads?|loads?){_W1}|లోడ్|लोड|ಲೋಡ್", "dozen": rf"{_W0}dozens?{_W1}|డజన్|दर्जन|ಡಜನ್", "cubic": rf"{_W0}(?:cubic foot|cubic feet|cft){_W1}",
}
_UNIT = {name: _rx(words) for name, words in _UNIT_WORDS.items()}
_NEUTRAL = frozenset({"", "piece", "pieces", "pc", "pcs", "service", "course", "listing", "each", "unit", "item", "nos"})
_CATEGORY = re.compile(r"^(.*\S)\s*\(([^()]+)\)$")   # a row of the owner's lists: "Kanchi Pattu (Silk)", said without the brackets


# what Telugu, Kannada and Hindi hang on a name: many of them, "for", "of", "in" ("పట్టు చీరల", "Banarasiకి", "ಸೀರೆಗಳ")
_ENDING = unicodedata.normalize("NFC", r"(?:[-\u200c]?(?:లకి|లకు|లలో|లవి|లు|ల|కి|కు|లో|ది|వి|ಗಳಿಗೆ|ಗಳು|ಗಳ|ಗೆ|ಯದು|ಯ|ನ|ದು|को|की|का|के|में))?")


def _tokens(words: str) -> str:
    parts = re.findall(rf"[\w{_IN}\u200c\u200d]+", _plain(words))
    each = [re.escape(p[:-1] if len(p) > 3 and p.endswith("s") and p.isascii() and not p.endswith("ss") else p) + ("s?" if p.isascii() and p.isalpha() and len(p) > 2 else "") for p in parts]
    return rf"[^\w{_IN}]{{1,3}}".join(each)


def _phrase(words: str, category: str = "", needed: bool = False) -> re.Pattern[str]:
    """The name as people write it: any space or dash between the words, capital or small, one or many ("saree", "sarees"); the category of a list row behind it, which may be left out unless it is needed to tell two things apart."""
    behind = rf"(?:[^\w{_IN}]{{1,3}}{_tokens(category)})" + ("" if needed else "?") if category else ""
    return re.compile(_W0 + _tokens(words) + behind + _ENDING + _W1, re.IGNORECASE)


@dataclass(frozen=True)
class Entry:
    name: str
    category: str     # of a list row, or ""
    label: str        # the name of the price column ("Yearly fee"), or ""
    per: str          # " per kg", " per month" or ""
    low: int          # rupees; an exact price, or where a range begins
    high: int | None  # the end of a range
    is_range: bool
    unit: str | None  # what `per` is, as _UNIT names it
    gst: str | None   # GST comes on top: its rate ("5"), "" when the rate is not saved. None: it does not, or nothing is known
    name_rx: re.Pattern[str]
    label_rx: re.Pattern[str] | None = None   # set when the name has another price too: the label must then be said

    @property
    def line(self) -> str:
        price = rupees_in(self.low * 100) if not self.is_range else f"from {rupees_in(self.low * 100)}" + (f" to {rupees_in(self.high * 100)}" if self.high is not None else "")
        return f"{', '.join(x for x in (self.name, self.category, self.label) if x)}: {price}{self.per}"


def _whole(value: Any) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) and 0 < value < 10**12 else None


def _entry(row: Any, is_range: bool) -> Entry | None:
    if not isinstance(row, Mapping) or row.get("answerable") is False or row.get("two_prices") is True or row.get("tier") is True or row.get("tax_bps") and row.get("gst") not in ("extra", "included"):
        return None   # a tax we do not know how to say, or the same thing has two amounts: the owner answers
    gst, bps = None, row.get("gst_bps") or row.get("tax_bps") or 0
    if row.get("gst") == "extra":
        if not isinstance(bps, int) or isinstance(bps, bool) or not 0 <= bps < 10000:
            return None
        gst = f"{bps / 100:g}" if bps else ""
    name, label = " ".join(str(row.get("name") or "").split()), " ".join(str(row.get("label") or "").split())[:40]
    low, high = _whole(row.get("from_rupees" if is_range else "rupees")), _whole(row.get("up_to_rupees")) if is_range else None
    if low is None or not 2 <= len(name) <= 90 or not re.search(rf"[^\W\d_]|[{_IN}]", name) or (high is not None and high < low) or (is_range and row.get("up_to_rupees") is not None and high is None):
        return None
    period, raw_unit = str(row.get("period") or ""), str(row.get("unit") or "").strip()
    if period and period not in PERIODS:
        return None
    unit = re.sub(r"^(?:per|a|an)\s+", "", UNITS.get(raw_unit, raw_unit), flags=re.IGNORECASE)
    per = PERIODS.get(period) or ("" if unit.lower() in _NEUTRAL else f" per {unit}")
    if per == PERIODS["per_unit"]:
        per = ""
    kind = next((k for k, rx in _UNIT.items() if rx.search(per)), None)
    every = _plain(f"{name} {label}")
    if per and kind is None or _REFUSED.search(every) or any(float(n.replace(",", "")) >= 100 for n in _NUMBER.findall(_digits(every))):
        return None   # a unit we could not check, a word the database refuses, or a number of three digits in the name, which it reads as an amount
    if high == low:
        is_range, high = False, None
    split = _CATEGORY.match(name)
    name, category = (split.group(1), " ".join(split.group(2).split())) if split else (name, "")
    return Entry(name, category, label, per, low, high, is_range, kind, gst, _phrase(name, category))


@dataclass(frozen=True)
class Prices:
    entries: tuple[Entry, ...] = ()

    def __bool__(self) -> bool:
        return bool(self.entries)

    @classmethod
    def read(cls, raw: Any) -> Prices:
        """What the database gave. The same thing with two different amounts is left out: nobody could say which is right. Its "facts" are not read (owner's rule: price list, items and what we sell only)."""
        if not isinstance(raw, Mapping):
            return cls()
        found: dict[tuple[str, ...], dict[tuple[int, int | None, str | None], Entry]] = {}
        for key, is_range in (("ranges", True), ("items", False)):
            rows = raw.get(key)
            for row in rows if isinstance(rows, list) else []:
                if (one := _entry(row, is_range)) is not None:
                    found.setdefault((_plain(one.name), _plain(one.category), _plain(one.label), one.per, str(one.is_range)), {}).setdefault((one.low, one.high, one.gst), one)
        kept = [one for same in found.values() if len(same) == 1 for one in same.values()]
        out = []
        for one in kept:
            alike = [x for x in kept if x is not one and _plain(x.name) == _plain(one.name)]
            if any(_plain(x.category) != _plain(one.category) for x in alike) and one.category:
                one = replace(one, name_rx=_phrase(one.name, one.category, needed=True))
            if any(_plain(x.category) == _plain(one.category) and _plain(x.label) != _plain(one.label) for x in alike) and one.label:
                one = replace(one, label_rx=_phrase(one.label))
            out.append(one)
        return cls(tuple(out))

    def lines(self, *said: str) -> list[str]:
        """The prices for the prompt, at most MAX_SHOWN: those that share words with what was said first, then the ranges, then the rest."""
        stems = {w.rstrip("s") for w in re.findall(rf"[\w{_IN}]{{3,}}", _plain(" ".join(said)))}

        def near(one: Entry) -> int:
            return sum(1 for w in re.findall(rf"[\w{_IN}]{{3,}}", _plain(one.line)) if w.rstrip("s") in stems)

        return [one.line for one in sorted(self.entries, key=lambda one: (-near(one), not one.is_range))[:MAX_SHOWN]]

    @property
    def gst_rates(self) -> frozenset[str]:
        return frozenset(one.gst for one in self.entries if one.gst)

    def check(self, reply: str) -> str | None:
        """The reply with its amounts written the Indian way ("Rs 1,00,000") and "+ 5% GST" behind each one that has it on top; or None: it says something that is not surely the shop's own price for exactly that thing."""
        text = _digits(reply)
        word = "जीएसटी" if re.search(r"[\u0900-\u097f]", text) else "ಜಿಎಸ್ಟಿ" if re.search(r"[\u0c80-\u0cff]", text) else "GST"   # (Telugu keeps the English letters, as people write it)
        written = [m.group("rate") or "" for m in _GST_BEHIND.finditer(text)]   # what the model wrote itself is taken out, and set again by code
        text = _GST_BEHIND.sub(lambda m: m.group("amount").rstrip(), text)
        gst: list[str | None] = []
        plain = text.lower()
        by_dozen = any(one.unit == "dozen" for one in self.entries)
        if len(plain) != len(text) or _SAME.search("\n".join(map(_plain, text.split("\n")))) or _REFUSED.search(_UNIT["dozen"].sub(" ", _plain(text)) if by_dozen else _plain(text)) or _SCALE.search(_plain(text)) or _PIECES.search(text):
            return None
        names = _spans(plain, self.entries)
        amounts: list[re.Match[str]] = []
        for m in _NUMBER.finditer(text):
            marked = _MARK_BEFORE.search(text[: m.start()]) is not None or _MARK_AFTER.match(text[m.end():]) is not None
            small = float(m.group().replace(",", "")) < 100
            if any(a <= m.start() < b for a, b in names) or small and not marked and _CLOCK.match(text, m.end()):
                continue   # "Class 5", "10 am"
            if small and not marked:
                return None   # a number that is neither a price nor a time: how many there are, a size ...
            amounts.append(m)
        values = [_value(m.group()) for m in amounts]
        if not 1 <= len(amounts) <= MAX_AMOUNTS or None in values or any(_glued(text, m) for m in amounts):
            return None
        i, start, owner = 0, 0, ""   # `start`: where the words of this price begin; `owner`: the name of the price before it
        while i < len(amounts):
            pair = i + 1 < len(amounts) and _TO.fullmatch(text[amounts[i].end(): amounts[i + 1].start()]) is not None
            last = i + 1 if pair else i
            words = _words_of(plain, names, start, amounts[i].start())
            if words is None:   # "Class 5: admission fee Rs 2,000, yearly fee Rs 32,000 per year"
                between = plain[start: amounts[i].start()]
                if not owner or _SENTENCE.search(between) or not any(one.label_rx is not None and one.label_rx.search(between) for one in self.entries):
                    return None
                words = f"{owner} {between}"
            after = _SENTENCE.split(text[amounts[last].end(): amounts[last + 1].start() if last + 1 < len(amounts) else len(text)], maxsplit=1)[0]
            theirs = _spans(words, self.entries)
            if not self._only_small_words(words) or not self._only_small_words(after):   # "Silk Dupatta", "Soft Silk": another product, whose price we do not have
                return None
            fits = [[one for one in self.entries if self._fits(one, words[a:b], words, text[: amounts[i].start()], after, values[i] or 0, values[last] if pair else None)] for a, b in theirs]
            taxes = {one.gst for some in fits for one in some}
            if not all(fits) or len(taxes) != 1:
                return None
            tax = taxes.pop()
            if any(tax is None or rate not in ("", tax) for rate in written):   # the model wrote "+ GST" where none comes on top, or another rate
                return None
            gst.extend([tax] * (last - i + 1))
            owner = words[theirs[-1][0]: theirs[-1][1]]
            start, i = amounts[last].end(), last + 1
        if _spans(_SENTENCE.split(plain[start:], maxsplit=1)[0], self.entries):   # "Cotton is Rs 500, silk also"
            return None
        rest = text
        for a, b, cut in sorted([(m.start(), m.end(), True) for m in amounts] + [(a, b, False) for a, b in names], reverse=True):
            rest = (_MARK_BEFORE.sub(" ", rest[:a]) + " ; " + _MARK_AFTER.sub(" ", rest[b:])) if cut else rest[:a] + " ; " + rest[b:]
        if says_an_amount(rest) or _bare(rest):   # an amount in words
            return None
        for m, value, tax in sorted(zip(amounts, values, gst, strict=True), key=lambda one: -one[0].start()):
            end = m.end() + (mark.end() if (mark := _MARK_AFTER.match(text[m.end():])) else 0)
            on_top = "" if tax is None else f" + {tax}% {word}" if tax else f" + {word}"
            text = text[: m.start()] + rupees_in((value or 0) * 100).removeprefix("Rs ") + text[m.end(): end] + on_top + text[end:]
        return text

    def _only_small_words(self, words: str) -> bool:
        """Nothing is said here but the shop's names, the labels of their prices, units and small words of the language. Any other word may make another product of a saved name."""
        words = "\n".join(map(_plain, words.split("\n")))   # (a line break ends a greeting)
        if (hello := _GREETING.match(words)) and not _spans(hello.group(), self.entries):   # ("Hello Silk Dupatta, Rs 800" is no greeting of a person)
            words = words[hello.end():]
        spans = _spans(words, self.entries)
        here = [one for one in self.entries if any(one.name_rx.fullmatch(words[a:b]) for a, b in spans)] or list(self.entries)   # (the words behind a price have no name of their own)
        for a, b in reversed(spans):
            words = words[:a] + " " + words[b:]
        for one in here:
            if one.label:
                words = _phrase(one.label).sub(" ", words)
        return all(w in _SMALL or any(rx.match(w) for rx in _UNIT.values()) for w in re.findall(rf"[^\W\d_{_IN}]+|[{_IN}\u200c\u200d]+", words))

    @staticmethod
    def _fits(one: Entry, name: str, words: str, before: str, after: str, low: int, high: int | None) -> bool:
        """Is this name's price exactly this amount (or this whole range), said the way it is saved?"""
        if one.name_rx.fullmatch(name) is None or one.label_rx is not None and one.label_rx.search(words) is None:
            return False
        from_ = _FROM_BEFORE.search(before) is not None or _FROM_AFTER.match(after) is not None
        up_to = _UP_TO_BEFORE.search(before) is not None or _UP_TO_AFTER.match(after) is not None
        if high is not None:
            if not one.is_range or (one.low, one.high) != (low, high):
                return False
        elif one.is_range:
            if one.high is not None or one.low != low or not from_ or up_to:
                return False
        elif one.low != low or from_ or up_to:
            return False
        near = one.name_rx.sub(" ", words)
        if one.label:
            near = _phrase(one.label).sub(" ", near)
        behind = _NEXT.split(after, maxsplit=1)[0]   # not the words of the next price
        said = {k for k, rx in _UNIT.items() if rx.search(near) or rx.search(behind)}
        return said == ({one.unit} if one.unit else set())


def _digits(text: str) -> str:
    """The text with every digit as 0-9 (a reply can hold ౧ or १)."""
    return "".join(str(unicodedata.decimal(c)) if c.isdecimal() else c for c in unicodedata.normalize("NFC", text))


def _value(raw: str) -> int | None:
    whole, _, part = raw.partition(".")
    whole = whole.replace(",", "")
    return int(whole) if len(whole) <= 12 and not part.strip("0") else None


def _glued(text: str, m: re.Match[str]) -> bool:
    """A number that is part of something else: "KS1204", "A-500", "500gm", "10:30", "+91 ..."."""
    left, right = text[: m.start()], text[m.end():]
    if re.search(r"[A-Za-z0-9]$", left) and not re.search(r"(?i)(?<![a-z])(?:rs|inr)$", left) or re.search(r"[A-Za-z][-/]$|[#+]$|\d:$", left):
        return True
    return re.match(r"[A-Za-z0-9%:]|-[A-Za-z]|/\d", right) is not None


def _spans(text: str, entries: Iterable[Entry]) -> list[tuple[int, int]]:
    """Where the shop's names stand in these words, the longest first, none inside another ("Silk" is not in "Silk Saree" as a thing of its own)."""
    every = sorted({m.span() for one in entries for m in one.name_rx.finditer(text)}, key=lambda s: (s[0] - s[1], s[0]))
    kept: list[tuple[int, int]] = []
    for a, b in every:
        if all(b <= x or a >= y for x, y in kept):
            kept.append((a, b))
    return sorted(kept)


_RS = r"(?:rs\.?|inr|₹|రూ\.?|रू\.?|रु\.?|ರೂ\.?|ரூ\.?|രൂ\.?)"
_RUPEES = r"(?:/-|₹|rs\b\.?|rupees?|rupayalu|rupayala|rupaye|rupayi|రూపాయలు|రూపాయల|रुपयों|रुपये|रुपए|ರೂಪಾಯಿಗಳು|ರೂಪಾಯಿಗಳ|ರೂಪಾಯಿ|ரூபாய்|രൂപ)"
_FROM_WORD = r"(?:నుంచి|నుండి|से|ರಿಂದ|ಯಿಂದ|ಇಂದ|nunchi|nundi|se|inda|rinda)"
_TO = _rx(rf"\s*{_RUPEES}?\s*(?:to|-|–|—|{_FROM_WORD}(?:\s*लेकर)?)\s*{_RS}?\s*")
_MARK_BEFORE, _MARK_AFTER = _rx(rf"(?<![a-z]){_RS}\s*$"), _rx(rf"^\s*{_RUPEES}")
_GST_BEHIND = _rx(rf"(?P<amount>\d\s*{_RUPEES}?)\s*(?:\+|plus)\s*(?:(?P<rate>\d{{1,2}}(?:\.\d{{1,2}})?)\s*%\s*)?(?:gst|జీఎస్టీ|जीएसटी|ಜಿಎಸ್\u200c?ಟಿ)(?:\s+extra)?{_W1}")
_FROM_BEFORE = _rx(rf"\b(?:from|starts?|starting|starts? (?:at|from)|starting (?:at|from)|begins? (?:at|from)|minimum|above|over|more than)\s*:?\s*{_RS}?\s*$")
_UP_TO_BEFORE = _rx(rf"\b(?:up\s?to|under|below|less than|within|maximum|max|around|about|approx\w*|nearly|almost|roughly)\s*:?\s*{_RS}?\s*$")
_FROM_AFTER = _rx(rf"^\s*{_RUPEES}?\s*(?:{_FROM_WORD}{_W1}|onwards?|and above|\+|plus\b|పైన|ऊपर|ಮೇಲೆ)")
_UP_TO_AFTER = _rx(rf"^\s*{_RUPEES}?\s*(?:వరకు|వరకూ|దాకా|లోపు|तक|ವರೆಗೆ|ಒಳಗೆ|varaku|daaka|tak\b|varege|or less|approx)")
_SENTENCE = _rx(r"(?<!\brs)(?<!\binr)(?<!రూ)(?<!रू)(?<!रु)(?<!ರೂ)[.!?।](?=\s|$)|\n")
_NEXT = _rx(rf"[,;:(]|{_W0}(?:and|మరియు|और|ಮತ್ತು|mariyu|aur|mattu){_W1}")
_CLOCK = _rx(r"(?::\d\d)?\s*(?:am\b|pm\b|a\.m|p\.m|o'?clock|గంట|बजे|ಗಂಟೆ)|:\d\d")
# how many the shop has is never said: a number (in words too) beside pieces, stock or what is left
_COUNT = r"(?:\d+|two|three|four|five|six|seven|eight|nine|ten|twelve|twenty|రెండు|మూడు|నాలుగు|ఐదు|పది|दो|तीन|चार|पांच|पाँच|दस|ಎರಡು|ಮೂರು|ನಾಲ್ಕು|ಐದು|ಹತ್ತು)"
_PIECES = _rx(rf"(?<![\d,.])(?!1\s){_COUNT}\s*(?:more\s+|only\s+)?(?:pieces?|pcs|nos|units?|left|remaining|in stock|పీస్|స్టాక్|మిగిలి|पीस|स्टॉक|बचे|बचा|ಪೀಸ್|ಸ್ಟಾಕ್|ಉಳಿದ)")


def names_no_amount(reply: str) -> bool:
    """A reply to a price question with no figure in it at all, and not how many there are: it can be used as an ordinary reply."""
    return not any(c.isdecimal() for c in reply) and _PIECES.search(_digits(reply)) is None and not says_an_amount(reply) and not _bare(reply)


# the only other words that may stand in the sentence that says a price. The te, hi and kn words are DRAFTS; a word that is missing here only means that the owner looks at the reply first.
_SMALL = frozenset(_plain("""
the a an our your this that these those it its s is are will be has have comes come for of in at to and or also yes sure ok okay hello hi namaste dear thanks thank you here there price prices priced pricing rate rates cost costs fee fees charge charges only just
each every per piece pieces now currently today we i range ranges from starts start starting between which one both rs inr rupee rupees please
ధర ధరలు ధరల ధరకి రేటు రేట్లు రేట్ ఫీజు ఛార్జ్ చార్జ్ ఖరీదు అండి అండీ ఉంది ఉందండి ఉంటుంది ఉంటుందండి ఉంటాయి ఉన్నాయి అవుతుంది పడుతుంది మా మన మీ మీరు మీకు ఇది ఈ అది ఆ అవి ఇవి దీని దాని నుంచి నుండి వరకు వరకూ మొదలు మొదలవుతుంది మాత్రమే మరియు అలాగే ఇంకా కూడా కి కు ది వి లో
ఒక ఒక్కో ఒక్కటి ఒక్కొక్కటి నమస్తే నమస్కారం హాయ్ హలో అవును సరే రూపాయలు రూపాయల రూ పీస్ పీస్కి
की का के को है हैं कीमत दाम रेट फीस शुल्क चार्ज भाव हमारी हमारे हमारा आपके आपकी यह ये वह वो इसकी इसका इसके इनकी इनका जी हाँ हां नमस्ते नमस्कार हैलो से तक शुरू होती होता होते और भी सिर्फ केवल बस एक में पर रुपये रुपए रु रू मात्र प्रति हर पीस लेकर पास
ಬೆಲೆ ಬೆಲೆಗಳು ದರ ರೇಟ್ ಫೀಸ್ ಶುಲ್ಕ ಚಾರ್ಜ್ ಇದೆ ಇವೆ ಇರುತ್ತೆ ಇರುತ್ತದೆ ಆಗುತ್ತೆ ಆಗುತ್ತದೆ ನಮ್ಮ ನಿಮ್ಮ ನಿಮಗೆ ಇದು ಈ ಅದು ಆ ಇದರ ಅದರ ರಿಂದ ಯಿಂದ ಇಂದ ವರೆಗೆ ಗೆ ನ ದ ಮತ್ತು ಕೂಡ ಸಹ ಮಾತ್ರ ನಮಸ್ತೆ ನಮಸ್ಕಾರ ಹಲೋ ಹೌದು ಸರಿ ಒಂದು ಒಂದಕ್ಕೆ ಶುರು ಪ್ರಾರಂಭ ರೂಪಾಯಿ ರೂಪಾಯಿಗಳು ರೂ ಪೀಸ್
andi undi untundi unnayi avuthundi avutundi padutundi dhara dharalu idi ivi adi ee aa ki ku lo maa mana mee meeru nunchi nundi varaku mariyu kooda kuda matrame oka okkati rupayalu namaskaram avunu sare
ka ke ko hai hain ji haan keemat kimat daam hamare hamari hamara yeh ye woh iski iska aur bhi se tak shuru hoti sirf bas ek mein rupaye har
bele dara idu ide ivattu namma nimma nimage inda rinda varege mattu saha matra ondu haudu sari rupayi aagutte agutte""").split())
_GREETING = _rx(rf"^\s*(?:hello|hi|hey|dear|namaste|namaskaram|thank you|thanks|హలో|హాయ్|నమస్తే|నమస్కారం|हैलो|नमस्ते|नमस्कार|ಹಲೋ|ನಮಸ್ತೆ|ನಮಸ್ಕಾರ)(?:\s+[\w{_IN}]+){{0,2}}\s*[,!\n]")   # "Hello Ravi garu,"
_SAME = _rx(rf"{_W0}(?:same|ade dhara|ade rate|wahi|vahi|ade bele)\b|అదే\s*(?:ధర|రేటు|రేట్)|(?:वही|यही)\s*(?:कीमत|दाम|रेट)|ಅದೇ\s*(?:ಬೆಲೆ|ದರ|ರೇಟ್)|[.!?।\n]\s*(?:[\w{_IN}\u200c-]+\s+){{1,3}}(?:too|also|as well|likewise|kooda|kuda|bhi|కూడా|भी|ಕೂಡ|ಸಹ)\s*(?:[.!?।\n]|$)")   # "the dupatta has the same price", "Silk is Rs 800. Dupatta too."


def _bare(text: str) -> bool:
    from app.assistant.runner import draft_amounts

    return bool(draft_amounts(text))


def _words_of(plain: str, names: list[tuple[int, int]], start: int, end: int) -> str | None:
    """The words a price belongs to: the last sentence before it that has a name of the shop ("Kanchi Pattu? It is Rs 5,000"). None: there is no name since the price before it."""
    here = [n for n in names if start <= n[0] < end]
    if not here:
        return None
    cuts = [start, *(start + m.end() for m in _SENTENCE.finditer(plain[start:end]))]
    first = max(i for i, c in enumerate(cuts) if c <= here[-1][0])
    while first and re.search(r"[^\s.!?।:]\s*$", plain[cuts[first - 1]: cuts[first]]):   # a line that just breaks off goes on in the next one ("Soft" / "Silk Rs 800")
        first -= 1
    return plain[cuts[first]: end]


# ---------------------------------------------------------------- the prompt
RULE = (
    "THE CUSTOMER ASKS WHAT SOMETHING COSTS: give the listed price or price range of what they ask about, in this same reply. When they did not say which one, name at most three listed kinds with their prices and ask ONE short question about what they need. "
    "Write each name exactly as it stands in the list, in the same letters, with no word added to it, and its price right after it, then the next name. In the sentence with a price stand only the name, the price and small words: no description, no other product; say anything else in a sentence of its own. When one name has several prices, say which one each is, in the words of the list (\"admission fee\"). "
    "Amounts stand in digits with Rs, with the commas of the list, never in words. A range is said whole, both amounts (\"Rs 500 to Rs 2,000\", in the customer's language with its own words for from and to); a single price is never \"from\", \"starting at\" or \"about\". "
    "Always keep \"per kg\", \"per metre\", \"per month\" or \"per year\" where the list has it. Say nothing about GST or tax: where it comes on top, it is added to your reply for you. No other amount, also not one the customer, an earlier message, a note or a fact names. No sum, no calculation, no discount, offer, tax or advance, no bargaining, and never how many "
    "pieces there are. What they ask about is not in the list: give no amount at all, say that you will ask the owner. The owner's own notes come first: when they say not to tell prices, give none."
)
_BIG = re.compile(r"\d[\d,]*\d\d")


def without_amounts(facts: Iterable[Any]) -> list[dict[str, Any]]:
    """The other facts for a reply about a price: no price fact, and no sentence with an amount or a number of three digits (an internal lowest price in a note is never even seen by the model)."""
    kept: list[dict[str, Any]] = []
    for fact in facts:
        if not isinstance(fact, Mapping) or fact.get("kind") == "price":
            continue
        whole = _digits(str(fact.get("text") or ""))
        text = " ".join(s for s in re.split(r"(?<=[.!?।;])\s+|\n", whole) if s.strip() and not _BIG.search(s) and not says_an_amount(s) and not _bare(s))
        if text:
            kept.append({**fact, "text": text})
    return kept
