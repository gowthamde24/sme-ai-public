"""The reading call of "What you sell" (28 Nov 2026; contract docs/contracts/what-you-sell.md "The reading call"): a sheet, a photo or the owner's own words become DRAFT entries the owner checks and saves one by one. NOTHING is saved here.

All CODE, no model decides a number: the file is read by the assistant's own file reader (a sheet's cells; a picture by local OCR, and by the AI model's vision only when that found nothing and only under the owner's rules: never a school's), a
table of item and price is found by its heading, and each price is the digits the file holds, turned into whole paise. A price that is not clearly one is NOT guessed: the draft carries `price_paise: null` and the note `price_missing` with its row. A unit is
never guessed either: a draft without `unit` waits for the owner, and `unit_said` holds the sheet's own word when we do not know it.
At most 20 drafts come back (`too_many` says there were more). The closed notes the web has a sentence for: price_missing, unit_missing, too_many, unreadable."""

# ruff: noqa: E501

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from typing import Any, cast

from app.units import for_many, for_one_unit, sell_unit_of

MAX_DRAFTS = 20
MAX_PAISE = 1_000_000_000          # Rs 1 crore
MAX_UNIT_WORD = 24
MAX_SAID = 600   # one line of the owner's words
MAX_LEFT = 600   # a part left out comes back whole: the owner corrects it in the box
_NAME_HEAD = re.compile(r"(?i)\b(item|item name|name|product|description|particulars|design|article|saree|service|course|property)\b|పేరు|नाम|ಹೆಸರು")
_PRICE_HEAD = re.compile(r"(?i)\b(price|rate|mrp|cost|amount|fee|fees|charge|rs\.?)\b|₹|ధర|రేటు|कीमत|दाम|रेट|ಬೆಲೆ")
_MOQ_HEAD = re.compile(r"(?i)\b(moq|min(imum)?\.? ?(qty|quantity|order)?)\b")
_UNIT_HEAD = re.compile(r"(?i)\b(unit|per|uom)\b")
_MONEY = re.compile(r"^(?:₹|rs\.?|inr)?\s*(\d{1,3}(?:,\d{2,3})+|\d+)(?:\.(\d{1,2}))?\s*(?:/-|/|only)?$", re.IGNORECASE)


@dataclass
class Reading:
    drafts: list[dict[str, Any]] = field(default_factory=list)
    notes: list[dict[str, Any]] = field(default_factory=list)
    unclear: bool = False
    left: list[str] = field(default_factory=list)   # what the owner said and was not read, word for word


def paise_of(cell: str) -> int | None:
    """"₹1,250", "Rs 1250.50", "1250/-" -> whole paise; anything else (a range, "call us", words around the number) is not a price."""
    m = _MONEY.match((cell or "").strip().replace(" ", " "))
    if not m:
        return None
    try:
        rupees = Decimal(m.group(1).replace(",", "")) + (Decimal(m.group(2)) / (10 ** len(m.group(2))) if m.group(2) else Decimal(0))
    except InvalidOperation:
        return None
    paise = int(rupees * 100)
    return paise if 100 <= paise <= MAX_PAISE else None


def _split_line(ln: str) -> tuple[str, str] | None:
    """"Haircut: Rs 300/-" -> ("Haircut", "300"). Linear: the amount is the digits, commas and dots at the END of the line (no pattern with a lazy name in front of it, which could backtrack on a long hostile line)."""
    ln = ln[:200].strip()
    for tail in ("/-", " only", "/"):
        if ln.lower().endswith(tail):
            ln = ln[: -len(tail)].rstrip()
            break
    i = len(ln)
    while i > 0 and (ln[i - 1].isdigit() or ln[i - 1] in ",."):
        i -= 1
    token = ln[i:]
    if not token or not token[0].isdigit() or paise_of(token) is None:
        return None
    if re.search(r"\d\s?(?:[-–—~/x×*]|to|or)\s?$", ln[:i][-6:], re.IGNORECASE):   # "300 to 400", "300-400", "12x12": which one is the price is not ours to say
        return None
    name = ln[:i].rstrip(" :-–—=")
    for cur in ("₹", "rs.", "rs", "inr"):
        if name.lower().endswith(cur):
            name = name[: -len(cur)].rstrip(" :-–—=")
            break
    return (name, token) if len(name) >= 2 else None


def table_from_text(text: str) -> list[list[str]]:
    """The owner's words or a printed list, one item and its price a line ("Fall and pico 150", "Haircut: Rs 300/-"): a two-column table with a heading, or [] when most lines are not that."""
    lines = [ln for ln in (raw.strip() for raw in text.splitlines()) if ln]
    rows = []
    for ln in lines[:200]:
        got = _split_line(ln)
        if got is not None:
            rows.append([got[0], got[1]])
    return [["Item", "Price"], *rows] if rows and len(rows) * 2 >= len(lines) else []


_PER = ("per", "प्रति", "ప్రతి", "ಪ್ರತಿ")
_RUPEE = ("rs", "rs.", "₹", "inr", "rupees", "rupee", "/-", "only", "रुपये", "रुपए", "रु", "रु.", "రూపాయలు", "రూ", "రూ.", "ರೂಪಾಯಿ", "ರೂ", "ರೂ.")
_SLASH = re.compile(r"(?<=\d)(/-)?/\s?([^\W\d_][^\d/,]{0,20})$")   # "380/bag" at the end of what was said


def _is_per(word: str) -> bool:
    return word.casefold() in _PER or for_one_unit(word) is not None


def _tail_price(words: list[str]) -> tuple[list[str], str] | None:
    """(the words before it, the amount) when the words end in a price ("... Rs 380/-", "... 380 rupees"), else None."""
    n = len(words)
    while n > 0 and words[n - 1].casefold().rstrip(".,") in _RUPEE:
        n -= 1
    if n == 0:
        return None
    amount = words[n - 1].rstrip(".,;:")
    if paise_of(amount) is None:
        return None
    n -= 1
    while n > 0 and words[n - 1].casefold() in _RUPEE:
        n -= 1
    return words[:n], amount


# What says that the number after it is not the price of the item: a range or a choice, a multiplier, a size, a smallest order, a year, a phone number ...
_RANGE = {"to", "or", "till", "until", "upto", "from", "x", "×", "*", "by", "and", "&", "నుంచి", "నుండి", "లేదా", "వరకు", "से", "या", "तक", "लेकर", "और", "ರಿಂದ", "ಇಂದ", "ಅಥವಾ", "ವರೆಗೆ", "మరియు", "ಮತ್ತು"}
_NOT_A_PRICE = _RANGE | {
    "about", "around", "approx", "approximately", "lakh", "lakhs", "lac", "lacs", "crore", "crores", "cr", "koti", "karod", "కోట్ల", "కోట్లు", "కోటీ", "करोड", "thousand", "hundred", "లక్ష", "లక్షల", "వేలు", "వేల", "కోటి", "लाख", "हजार", "हज़ार", "करोड़", "ಲಕ್ಷ", "ಸಾವಿರ", "ಕೋಟಿ",
    "min", "minimum", "moq", "least", "since", "year", "model", "size", "no", "number", "phone", "ph", "call", "mobile", "whatsapp", "code", "pin", "pincode", "grade", "fe", "between", "కనీసం", "కనీస", "न्यूनतम", "ಕನಿಷ್ಠ",
}  # fmt: skip
_DASH = {"-", "–", "—", "~"}
_NUMBER = re.compile(r"^[₹(]?(?:rs\.?)?\d[\d,.]*(?:/-|[-–—~/]\d[\d,./-]*|[-–—~/])?\)?(?:[^\W\d_a-z]+[^\x00-\x7f]*)?$", re.IGNORECASE)   # 380, ₹1,250, 380-400, 380/-, 380ರಿಂದ; not 40s, M20 or 12x12
_MINIMUM = re.compile(r"(?i)^(?:min(?:imum)?|moq|at least)(?![^\W\d_])|^(?:కనీసం|కనీస|न्यूनतम|कम से कम|ಕನಿಷ್ಠ)")


# Amounts in words. One word more here only means that a part is left out and named; a word that is missing could turn "half a kilo for 30" into 30 a kilo.
_ONE = {"1", "one", "a", "an", "single", "ఒక", "ఒక్క", "ఒకటి", "एक", "ಒಂದು"}
_COUNTS = frozenset("""
half quarter third two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty thirty forty fifty sixty seventy eighty ninety hundred hundreds thousand thousands
lakh lakhs crore crores koti karod double triple couple several few sau hazar hazaar hajar adha aadha paav pav paavu ara ardha
అర పావు ముప్పావు సగం ఒకటిన్నర రెండున్నర మూడున్నర రెండు మూడు నాలుగు ఐదు అయిదు ఆరు ఏడు ఎనిమిది తొమ్మిది పది పదకొండు పన్నెండు పదమూడు పద్నాలుగు పదిహేను పదహారు పదిహేడు పద్దెనిమిది పందొమ్మిది ఇరవై పాతిక ముప్పై నలభై యాభై యాబై అరవై డెబ్బై డెబ్భై ఎనభై తొంభై
వంద వందల వందలు నూరు వెయ్యి వేయి వేలు వేల లక్ష లక్షలు లక్షల కోటి కోటీ కోట్లు కోట్ల
आधा आधी आधे पाव पौना पौने पौन सवा डेढ़ ढाई साढ़े दो तीन चार पांच पाँच छह छः छे सात आठ नौ दस ग्यारह बारह तेरह चौदह पंद्रह सोलह सत्रह अठारह उन्नीस बीस पच्चीस तीस चालीस पचास साठ सत्तर अस्सी नब्बे सौ करोड हजार हज़ार लाख करोड़
ಅರ್ಧ ಕಾಲು ಮುಕ್ಕಾಲು ಒಂದೂವರೆ ಎರಡೂವರೆ ಎರಡು ಮೂರು ನಾಲ್ಕು ಐದು ಆರು ಏಳು ಎಂಟು ಒಂಬತ್ತು ಹತ್ತು ಹನ್ನೊಂದು ಹನ್ನೆರಡು ಹದಿನೈದು ಇಪ್ಪತ್ತು ಇಪ್ಪತ್ತೈದು ಮೂವತ್ತು ನಲವತ್ತು ಐವತ್ತು ಅರವತ್ತು ಎಪ್ಪತ್ತು ಎಂಬತ್ತು ತೊಂಬತ್ತು ನೂರು ಸಾವಿರ ಲಕ್ಷ ಕೋಟಿ
""".split())
# What a number may stand with inside a name. A size only describes the item ("2 inch pipe"); an amount is what the price is for ("4 litre", "30 minutes"), as with every unit we know.
_SIZE = frozenset("inch inches in\" mm cm ft feet foot gsm micron w watt watts v volt volts hp amp gb mb ఇంచు ఇంచులు అంగుళాలు इंच ಇಂಚು".split())
_AMOUNT = frozenset("""
g gm gms gram grams mg l lt ltr ltrs litre litres liter liters ml minutes minute mins min hour hours hrs hr session sessions sitting sittings day days week weeks month months year years pack packs packet packets pair pairs bottle bottles tin tins roll rolls sheet sheets
bundle bundles sq yard yards acre acres cent cents bhk quintal quintals గ్రాములు గ్రా లీటర్ లీటర్లు నిమిషాలు గంట గంటలు రోజులు నెలలు ग्राम लीटर मिनट घंटा घंटे दिन महीना महीने ಗ್ರಾಂ ಲೀಟರ್ ನಿಮಿಷ ನಿಮಿಷಗಳು ಗಂಟೆ ದಿನ ತಿಂಗಳು
కేజీలు కిలోలు బస్తాలు మీటర్లు పీసులు సెట్లు డజన్లు బాక్సులు టన్నులు కేజీల కిలోల బస్తాల बोरियाँ बोरियां दर्जनों ಚೀಲಗಳು ಕೆಜಿಗಳು ಮೀಟರ್ಗಳು
""".split())
_NO_AMOUNT = {"saree", "sarees", "no", "nos", "number", "numbers", "each", "unit", "units"}   # they mean "piece" in a unit column; in a name "half saree" is an item
# A remark about the price or the stock, never an item ("GST 18", "above 100 bags 370").
_REMARK = {
    "gst", "cgst", "sgst", "igst", "tax", "vat", "cess", "hsn", "stock", "discount", "disc", "off", "above", "below", "over", "under", "order", "orders", "delivery", "freight", "transport", "loading", "advance", "balance", "total",
    "qty", "quantity", "max", "maximum", "starting", "గరిష్టం", "अधिकतम", "ಗರಿಷ್ಠ", "extra", "plus", "minus", "less", "save", "offer", "profit", "margin", "credit", "due", "స్టాక్", "డిస్కౌంట్", "ఆర్డర్", "స్టాకు", "స్టాక్లో", "पर", "स्टॉक", "छूट", "ऑर्डर", "ಸ್ಟಾಕ್", "ರಿಯಾಯಿತಿ", "ಆರ್ಡರ್",
}  # fmt: skip


# A label says what the number AFTER it is, up to this value ("class 10", "grade 43", "Fe 500"); a higher one is a price ("Dance class 500").
_LABEL = {"class": 12, "level": 12, "grade": 100, "opc": 60, "fe": 700}
_SQUARE = {"yard", "yards", "feet", "foot", "ft", "metre", "metres", "meter", "meters"}
_HALF = re.compile(r"^(half|quarter|adha|aadha|paav|అర|పావు|ముప్పావు|आधा|आधी|आधे|पाव|ಅರ್ಧ|ಕಾಲು|ಮುಕ್ಕಾಲು)(.+)$", re.IGNORECASE)   # "halfkg", అరకేజీకి
_FILLED = frozenset("g gm gms gram grams l lt ltr ltrs litre litres liter liters ml గ్రాములు గ్రా లీటర్ లీటర్లు కేజీలు కిలోలు కేజీల కిలోల ग्राम लीटर ಗ್ರಾಂ ಲೀಟರ್ ಕೆಜಿಗಳು ಕೆಜಿಯ".split())   # what a bag or a box is filled with, beside kg
_AND = re.compile(r"\s+(?:and|&|और|మరియు|ಮತ್ತು)\s+", re.IGNORECASE)
_AND_FIRST = re.compile(r"^(?:and|&|और|మరియు|ಮತ್ತು)\s+", re.IGNORECASE)
_STOP = re.compile(r"(?i)(?<!\brs)(?<!\bno)(?<!రూ)(?<!రు)(?<!ರೂ)(?<!रु)\.\s+|(?<=\d)\.(?=[^\W\d_])")
# How words begin that say more about the item before them, not a new item ("and for kids 150", "now 380", "price 400").
_NO_START = frozenset("""
for with without from on after before per if in at of then than now was old new earlier only extra also next first second mrp price prices rate rates cost costs actual weekend weekends sunday sundays monday mondays today tomorrow kids child children
ఇప్పుడు ముందు ధర రేటు पहले अब पुराना नया रेट दाम कीमत ಈಗ ಮೊದಲು ಬೆಲೆ ರೇಟ್
""".split())
_LAKH = {"lakh": 100_000, "lakhs": 100_000, "lac": 100_000, "lacs": 100_000, "లక్షలు": 100_000, "లక్షల": 100_000, "लाख": 100_000, "ಲಕ್ಷ": 100_000}


_CRORE = re.compile(r"crore|caror|karo[rd]|\bko(?:ti|tla|tlu|di)\b|\d\s?crs?\b|\bcrs?\b|కోటి|కోటీ|కోట్ల|करोड|करोङ|कोटि|कोटी|ಕೋಟಿ|ಕೋಟ್ಯ", re.IGNORECASE)
# Only to see that a text speaks of lakhs, never to read a price: "50lakh", "50L", "50 lacks", 50 లక్ష; not the name Lakshmi (లక్ష్మి).
_LAKHISH = re.compile(r"\d\s?l\b|(?:\b|\d)(?:la+(?:kh|ck|c|k)s?|laksh(?:a|alu|am|ala)?|lkhs?|lks?|लख)\b|లక్ష(?!్మ)|लाख|ಲಕ್ಷ(?!್ಮ)", re.IGNORECASE)
_LINE_NO = re.compile(r"^\(?\d{1,2}[.)]\s*(?=[^\W\d_])")   # "1. Haircut 200", "1) Haircut 200"; not "1.5 kg"
_LINE_NO_ROOMS = re.compile(r"^\(?\d{1,2}(?:\.\s+|\)\s*)(?=\d)")
_ROOM = frozenset("""
bhk rk bed bedroom bedrooms room rooms బెడ్ బెడ్రూమ్ బెడ్రూమ్స్ బెడ్రూం రూమ్ రూమ్స్ రూములు రూముల గది గదులు గదుల बीएचके बेड बेडरूम रूम कमरा कमरे कमरों ಬೆಡ್ ಬೆಡ್ರೂಮ್ ಬೆಡ್ರೂಂ ರೂಮ್ ರೂಮುಗಳು ಕೋಣೆ ಕೋಣೆಗಳು
""".split())   # "two bedroom flat", "2 BHK": how many rooms, never a price
_LIMIT = {"max", "maximum", "starting", "min", "minimum"}
_BEFORE_PRICE = {"at", "from", "price", "prices", "rate", "rates", "is", "charge", "charges", "cost"}


def _nfc(text: str) -> str:
    """One spelling for every letter: ड़ is typed as one character or as two (the word lists of this file hold the two)."""
    return unicodedata.normalize("NFC", text)


def _speaks_of_lakhs(text: str) -> bool:
    plain = text.replace("\u200c", "").replace("\u200d", "")
    return bool(_LAKHISH.search(plain) or _CRORE.search(plain))


def _number(word: str) -> bool:
    return bool(_NUMBER.match(word.strip(".,;:")))


def _bare(word: str) -> str:
    return _nfc(word).casefold().replace("\u200c", "").replace("\u200d", "").strip(".,;:()")


def _count(word: str) -> bool:
    """A number, a fraction or a number word: 25, ½, 2½, half, అర, दो."""
    return _number(word) or _bare(word) in _COUNTS or any(unicodedata.category(c) == "No" for c in word)


def _labelled(label: str, number: str) -> bool:
    """"class" + "10", "grade" + "43": is the number the label's own?"""
    top = _LABEL.get(_bare(label))
    plain = number.strip(".,;:()")
    return top is not None and plain.isdecimal() and len(plain) <= 3 and int(plain) <= top


def _rooms(words: list[str], j: int) -> bool:
    """Is the word at j how many rooms ("2 BHK", "two bedroom", బెడ్‌రూమ్ after రెండు)? In digits only one figure: "Haircut 200 room 500" is not."""
    if j + 1 >= len(words) or _bare(words[j + 1]) not in _ROOM:
        return False
    said = _bare(words[j])
    return said in _COUNTS or said in _ONE or (len(said) == 1 and said.isdecimal())


def _is_amount(word: str) -> bool:
    said = _bare(word)
    return said in _AMOUNT or (said not in _NO_AMOUNT and sell_unit_of(said) is not None) or for_many(word)


def whole_amount(said: str) -> bool:
    """Is this word of a unit an amount of its own ("25 kg", "half kg", "hundred pieces", "dozen pieces", "25kg")? Then the price is for all of it, and choosing "kg" would make it wrong."""
    words = said.split()
    if not words:
        return False
    return _count(words[0]) or words[0][:1].isdigit() or (len(words) > 1 and sell_unit_of(words[0]) is not None and _is_amount(words[1]) and sell_unit_of(said) is None)


def _unit_first(words: list[str]) -> tuple[str, list[str]] | None:
    """After "per": (the unit said, the words after it). A unit we know; an amount as a whole ("half kg", "50 kg bag"); else the word itself ("roll"). None when a range or a second number stands there."""
    if len(words) > 1 and _bare(words[0]) in _ONE:   # "per 1 kg" is per kg
        words = words[1:]
    if whole_amount(" ".join(words[:2])):
        k = 1
        while k < len(words) and (_is_amount(words[k]) or (_count(words[k]) and not _number(words[k]))):
            k += 1
        if k == 1 and len(words) > 1:   # "per 100 pages": the word it counts
            k = 2
        said, rest = " ".join(words[:k]), words[k:]
    else:
        k = next((k for k in (2, 1) if len(words) >= k and sell_unit_of(" ".join(words[:k]).strip(".,;:"))), 0)
        said, rest = (str(sell_unit_of(" ".join(words[:k]).strip(".,;:"))), words[k:]) if k else (" ".join(words), []) if len(words) <= 2 else (words[0].strip(".,;:"), words[1:])
    if any(_count(w) or _bare(w) in _RANGE for w in rest) or any(_bare(w) in _RANGE for w in said.split()) or any(_number(w) for w in said.split()[1:]):
        return None
    return said, rest


def _clear(name: list[str]) -> bool:
    """Is the amount after these words the one price of the item? Every number in the words must say what it is: a size or an amount ("2 inch", "25 kg"). A number with anything else beside it ("380 to", "380 plus", "2 hazar", "set of 6",
    "Haircut 200 facial") may be a second price, a range or a count, so the part is left out. Neither a label nor a number, in digits or words, stands directly before the price."""
    if not name:
        return True
    last = _bare(name[-1])
    graded = last == "grade" and len(name) > 1 and _labelled("grade", name[-2])   # "43 grade 380"
    if _count(name[-1]) or (last in _NOT_A_PRICE and not graded) or last in _REMARK or (last in _DASH and len(name) > 1 and _count(name[-2])):
        return False
    k = len(name)
    while k > 1 and _bare(name[k - 1]) in _BEFORE_PRICE:   # "Haircut starting at 500", "max price 500"
        k -= 1
    if _bare(name[k - 1]) in _LIMIT:
        return False
    if for_many(name[-1]) and (len(name) < 2 or not _count(name[-2])):   # "కేజీలకి 100": for how many?
        return False
    if _bare(name[0]) in _REMARK and len(name) > 1 and _count(name[1]):
        return False
    for j, w in enumerate(name):
        if not _number(w):
            continue
        after = _bare(name[j + 1]) if j + 1 < len(name) else ""
        before = _bare(name[j - 1]) if j else ""
        if w.startswith("₹") or before in _RUPEE:
            return False
        if (j and _labelled(name[j - 1], w)) or (after == "grade" and before not in _RANGE and _labelled("grade", w)):   # "class 10", "43 grade"
            continue
        if _rooms(name, j) and before not in _NOT_A_PRICE and before not in _REMARK:
            continue
        square = after == "square" and j + 2 < len(name) and _bare(name[j + 2]) in _SQUARE
        if before in _NOT_A_PRICE or before in _REMARK or not (after in _SIZE or square or _is_amount(name[j + 1])):
            return False
    return True


def _apart(words: list[str]) -> list[str]:
    """"halfkg" -> "half kg", అరకేజీకి -> అర కేజీకి: half a kilo written as one word is still half a kilo."""
    out: list[str] = []
    for w in words:
        m = _HALF.match(w)
        out += [m.group(1), m.group(2)] if m and (_is_amount(m.group(2)) or for_one_unit(m.group(2))) else [w]
    return out


def _bag_of(name: list[str]) -> str | None:
    """"Cement 50 kg bag" + a price: the unit is the bag, and "50 kg" says how much is in it. Only one bag or box, straight before the price, with something named beside it."""
    unit = sell_unit_of(_bare(name[-1])) if name else None
    if unit not in ("bag", "box") or _bare(name[-1]) in ("bags", "boxes"):
        return None
    glued = re.match(r"^\d[\d.]*([^\W\d_]+)$", _bare(name[-2])) if len(name) > 2 else None
    filled = glued.group(1) if glued else _bare(name[-2]) if len(name) > 3 and re.match(r"^\d[\d.]*$", name[-3]) else ""
    rest = name[: -2 if glued else -3]
    return unit if (sell_unit_of(filled) == "kg" or filled in _FILLED) and any(not _is_amount(w) and not _count(w) and _bare(w) not in ("a", "an", "per") for w in rest) and _amount_in(rest) is None else None


def _marked_per(words: list[str]) -> list[str]:
    """"60 रुपये किलो", "380 a bag", "₹380 bag" -> with "per" before the unit: a price that says it is one, and a unit we know at the end. A plural ("380 rupees bags") is left as it was said."""
    for k in (2, 1):
        n = len(words) - k
        said = " ".join(words[n:]) if n > 1 else ""
        if not said or sell_unit_of(said) is None or _bare(said) in _NO_AMOUNT - {"each"} or (k == 1 and re.match(r"^[a-z]+s$", _bare(said)) and _bare(said) not in ("pcs", "kgs")):
            continue
        one = _bare(words[n - 1])
        m = n - 1 if one in _ONE else n
        i = m
        while i > 0 and words[i - 1].casefold() in _RUPEE:
            i -= 1
        if i == 0 or paise_of(words[i - 1]) is None:
            return words
        marked = i < m or not words[i - 1][0].isdigit() or words[i - 1].endswith("/-") or (i > 1 and words[i - 2].casefold() in _RUPEE)
        return [*words[:m], "per", *words[n:]] if (marked and one != "1") or one in ("a", "an") else words
    return words


def _whole_rupees(part: str) -> str:
    """A property's "45 lakh" as rupees, when it stands alone as the price at the end; anything beside it ("40 to 45 lakh", "1 lakh 50000", "45 lakh per acre") stays as it was said and is refused."""
    words = part.split()
    n = len(words)
    while n > 0 and words[n - 1].casefold().rstrip(".,") in _RUPEE:
        n -= 1
    m = re.match(r"^(₹|rs\.?)?(\d{1,3}(?:\.\d{1,2})?)$", words[n - 2], re.IGNORECASE) if n > 2 else None
    by = _LAKH.get(_bare(words[n - 1])) if m else None
    before = words[: max(n - 2, 0)]
    if m is None or by is None or any(_is_per(w) for w in words) or any(_speaks_of_lakhs(w) or (_bare(w) in _COUNTS and not _rooms(before, j)) for j, w in enumerate(before)) or _bare(before[-1]) in _ONE:   # "one koti 20 lakh"
        return part
    return " ".join([*words[: n - 2], str(int(Decimal(m.group(2)) * by))])


def _amount_in(name: list[str]) -> tuple[str, list[str]] | None:
    """The amount the name holds ("Rice 25 kg", "బియ్యం 25 కేజీలకి", "Rice 25kg", "Cement 50 kg bag") and the other words: with no "per" beside it, the price is for that amount. None = it holds none."""
    for j, w in enumerate(name):
        glued = re.match(r"^\d[\d.,]*([^\W\d_]+)$", _bare(w))
        if glued and not _number(w) and _is_amount(glued.group(1)):
            return w, name[:j] + name[j + 1 :]
        if (_count(w) or sell_unit_of(_bare(w)) == "dozen") and j + 1 < len(name) and (_is_amount(name[j + 1]) or (_bare(name[j + 1]) == "square" and j + 2 < len(name) and _bare(name[j + 2]) in _SQUARE)):
            k = j + 2
            while k < len(name) and (_is_amount(name[k]) or (_bare(name[k - 1]) in ("square", "sq") and _bare(name[k]) in _SQUARE)):
                k += 1
            return " ".join(name[j:k]).rstrip(".,;:"), name[:j] + name[k:]
    return None


def _named(name: list[str]) -> str | None:
    said = " ".join(name).strip(" :-–—=,.;")
    return said if len(said) >= 2 else None


def _split_per_unit(part: str) -> tuple[str, str, str] | None:
    """"Cement 380 per bag", "Cement per bag 380", "380/bag", "సిమెంట్ బస్తాకి 380" -> (name, price, unit). None when it is not clear which number is the price of one unit: the owner is told, nothing is guessed."""
    words = _SLASH.sub(lambda m: f"{m.group(1) or ''} per {m.group(2)}" if sell_unit_of(m.group(2)) else m.group(0), part.strip().rstrip(".")).split()
    words = _apart(words)
    if not any(_is_per(w) for w in words):
        words = _marked_per(words)
    at = [i for i, w in enumerate(words) if _is_per(w)]
    if len(at) != 1:
        return None
    i = at[0]
    one = for_one_unit(words[i])
    first, after = words[:i], words[i + 1 :]
    if one is not None and first and _bare(first[-1]) in _ONE:   # "ఒక్క కేజీకి 90" is per kg
        first = first[:-1]
    elif one is not None and first and _count(first[-1]):   # "అర కేజీకి 30": the price of half a kilo
        behind = _tail_price(after)
        if behind is None or behind[0] or not _clear(first[:-1]):
            return None
        name = _named(first[:-1])
        return (name, behind[1], f"{first[-1]} {words[i]}") if name else None
    if one is None and not after:
        return None
    before, behind = _tail_price(first), _tail_price(after)
    if (before is not None and behind is not None) or (behind is not None and behind[0] and _count(behind[0][-1])):   # "grade 43 per bag 380", "380 per bag or 400"; "per 100 380": two numbers side by side
        return None
    if before is not None:
        got = (one, after) if one else _unit_first(after)
        left, price = before
    elif behind is not None and (one or behind[0]):
        got = (one, behind[0]) if one else _unit_first(behind[0])
        left, price = first, behind[1]
    else:
        return None
    if got is None or not _clear(left) or (left and _labelled(left[-1], price)) or any(_count(w) or _bare(w) in _NOT_A_PRICE or _bare(w) in _REMARK for w in got[1]):
        return None
    name = _named(left + got[1])
    return (name, price, str(got[0])) if name else None


def _split_said(part: str, units: bool) -> tuple[str, str, str] | None:
    """"Haircut 300", "Facial: Rs 800/-", "Shave 80 rupees" -> (name, price, ""), under the same rule: one clear price, or None. In a price list "Rice 25 kg 1250" is the price of 25 kg."""
    got = _tail_price(re.sub(r"(?<=[^\W\d_])\s?[:=]\s?(?=[\d₹])", " ", part).split())
    if got is None:
        return None
    words, amount = _apart(got[0]) if units else got[0], ""
    if not _clear(words) or (_labelled(words[-1], got[1]) if words else False):   # "Maths class 10", "Cement OPC 43": the label's number
        return None
    if not units and any(_is_per(w) for w in words) and any(_count(w) for w in words):   # "Rice two per kg 100": this list holds no unit, so what the price is for would be lost
        return None
    bag = _bag_of(words) if units else None
    if bag is not None:
        amount, words = bag, words[:-1]
    elif units:
        held = _amount_in(words)
        if held is not None:
            amount, words = held
            if _amount_in(words) is not None:   # "1 kg or 2 kg 500"
                return None
    name = _named(words)
    return (name, got[1], amount) if name else None


def _counted(part: str) -> bool:
    return any(_count(w) or any(c.isdigit() for c in w) for w in part.split())


def _only_price(part: str) -> bool:
    return all(_number(w) or w.casefold() in _RUPEE for w in part.split())


def _joined(pieces: list[str], by: str) -> list[str]:
    """The pieces between two items: words without a number belong to the item after them ("Haircut and beard 200"), or to the one before when none follows."""
    out: list[str] = []
    waiting = ""
    for p in pieces:
        waiting = f"{waiting}{by}{p}" if waiting else p
        if _counted(p):
            out.append(waiting)
            waiting = ""
    if waiting and out:
        out[-1] += by + waiting
    return out if out else [waiting]


def _run(part: str, plain: bool) -> list[str] | None:
    """"Haircut 200 facial 500 shave 80": no comma, no "and". Taken apart only when nothing else can be meant: names without any number, unit, size or remark, each with its price, and every price marked as rupees; or (`plain`: a
    service or a course) three or more prices of 50 or more in whole tens. "Pipe 110 elbow 90" and "Class 10 maths 500" stay whole."""
    pieces: list[str] = []
    marks: list[bool] = []
    name: list[str] = []
    words = part.split()
    i = 0
    while i < len(words):
        w = words[i]
        if w.casefold() in _RUPEE or _number(w):
            j = i
            while j < len(words) and words[j].casefold() in _RUPEE:
                j += 1
            if not name or j == len(words) or paise_of(words[j]) is None or not _number(words[j]):
                return None
            k = j + 1
            while k < len(words) and words[k].casefold().rstrip(".,") in _RUPEE:
                k += 1
            pieces.append(" ".join([*name, *words[i:k]]))
            marks.append(j > i or k > j + 1 or not words[j][0].isdigit() or words[j].endswith("/-"))
            if not marks[-1] and (not words[j].isdecimal() or int(words[j]) < 50 or int(words[j]) % 10):
                plain = False
            name, i = [], k
            continue
        said = _bare(w)
        if _count(w) or any(c.isdigit() for c in w) or said in _NOT_A_PRICE or said in _REMARK or said in _NO_START or said in _SIZE or said in _LABEL or said in _DASH or _is_per(w) or _is_amount(w):
            return None
        name.append(w)
        i += 1
    if name or len(pieces) < 2:
        return None
    return pieces if all(marks) or (plain and not any(marks) and len(pieces) >= 3) else None


def read_said(text: str, units: bool, *, lakh: bool = False, plain: bool = False) -> tuple[list[list[str]], list[str]]:
    """The owner's own words: (a table with a heading, or [] when most of it is not an item and a price; the parts with a number that were not read, word for word, so that the owner is told). One item a line, or several on a line with
    commas, full stops or "and" between them. `units` (a price list): "380 per bag" carries its unit, in a third column. `lakh` (a property): "45 lakh" is a price. `plain` (a service, a course): see _run. A price is never guessed: a range,
    a choice or a smallest order is no item, and a part is taken into pieces only when EVERY piece is an item with one clear price by itself; else the whole part is left out."""
    text = _nfc(text)
    in_lakhs = lakh and _speaks_of_lakhs(text)
    rows: list[list[str]] = []
    unread: list[str] = []

    def one(part: str) -> list[str] | None:
        if lakh and _CRORE.search(part):   # crores are not read; "Villa one kodi 500000" is not five lakhs
            return None
        got = _split_per_unit(part) if units else None
        if got is None and not (units and any(_is_per(w) for w in part.split())):
            got = _split_said(_whole_rupees(part) if lakh else part, units)
        return list(got) if got is not None else None

    def every(pieces: list[str]) -> list[list[str]] | None:
        out: list[list[str]] = []
        for p in pieces:
            row = one(p)
            if row is None or _MINIMUM.match(p) or _bare(p.split()[0]) in _NO_START | _REMARK | _RANGE or (out and out[0][2] and not row[2]):
                return None
            out.append(row)
        return out

    def sentence(part: str) -> list[list[str]] | None:
        pieces = _joined([x for x in _AND.split(part) if x.strip()], " and ")
        if len(pieces) > 1:
            got = every(pieces)
            # "Idli 2 and vada 60", "2 and half litre": a small bare number may be how many, and a piece that begins with a number is no new item
            small = any(r[1].isdecimal() and int(r[1]) < 20 and not r[2] and not re.search(rf"(?i)(?:₹|\brs\.?)\s*{r[1]}|{r[1]}\s*(?:/-|rupees?|రూ|रु|ರೂ)", p) for r, p in zip(got or [], pieces, strict=False))
            if got is not None and not small and not any(_count(p.split()[0]) and not _rooms(p.split(), 0) for p in pieces[1:]):
                return got
            if any(_amount_in(p.split()) for p in pieces[:-1]) and units:   # "Rice 25 kg and dal 90": whose price?
                return None
        row = one(part)
        if row is not None:
            return [row]
        run = _run(part, plain)
        return every(run) if run else None

    def several(part: str) -> list[list[str]] | None:
        part = _AND_FIRST.sub("", part)   # "..., and shave 80"
        pieces: list[str] = []
        for x in _joined([_AND_FIRST.sub("", x.strip()) for x in _STOP.split(part) if x.strip()], ". "):
            if pieces and (_only_price(x) or all(_count(w) or _bare(w) in _SIZE or _is_amount(w) for w in pieces[-1].split())):   # "Haircut. 200", "2 in. pipe 200"
                pieces[-1] += f". {x}"
            else:
                pieces.append(x)
        if len(pieces) < 2:
            return sentence(part)
        out: list[list[str]] = []
        for x in pieces:
            got = sentence(x)
            if got is None or _MINIMUM.match(x) or _bare(x.split()[0]) in _NO_START | _REMARK | _RANGE or (out and out[0][2] and not all(r[2] for r in got)):
                return None
            out += got
        return out

    for ln in [x for x in (raw.strip() for raw in text.splitlines()) if x][:200]:
        if len(ln) > MAX_SAID:   # never cut inside a number
            unread.append(ln)
            continue
        numbered = _LINE_NO.match(ln)
        if numbered is None and (m := _LINE_NO_ROOMS.match(ln)) and _rooms(re.sub(r"^(\d)(?=[^\W\d_])", r"\1 ", ln[m.end() :]).split(), 0):   # "1. 2 BHK flat"
            numbered = m
        first = _bare(ln[numbered.end() :].split()[0]) if numbered else ""
        if numbered and not (first in _SIZE or first in _RUPEE or _is_amount(first)):   # "2. BHK flat", "1.kg rice" keep their number
            ln = ln[numbered.end() :]
        items: list[str] = []
        left: list[str] = []
        waiting = ""   # words without a number belong to the item beside them ("Cement, OPC 380", "Cement 380 per bag, good quality")
        for p in (x.strip() for x in re.split(r"[;|।]|,(?!\d)", ln)):
            if not p:
                continue
            head = p.split()[0]
            if _MINIMUM.match(p):
                left.append(p)
            elif not _counted(p):
                waiting = f"{waiting}, {p}" if waiting else p
            elif items and not waiting and (_number(head) or _bare(head) in _RUPEE or _bare(head) in _RANGE) and one(p) is None:   # "Haircut, 200 rupees" is one item; "Cement 380, 400 per bag" is not clear, so neither number is taken
                items[-1] += f", {p}"
            elif waiting and (not items or _number(head) or _bare(head) in _RUPEE):
                items.append(f"{waiting}, {p}")
                waiting = ""
            else:
                if waiting:
                    items[-1] += f", {waiting}"
                    waiting = ""
                items.append(p)
        if waiting:
            if items:
                items[-1] += f", {waiting}"
        read = [(p, several(p)) for p in items]
        if lakh and _speaks_of_lakhs(ln) and any((paise_of(r[1]) or 0) < 100_000 for _, got in read for r in got or []):   # "Flat 45 and shop 50 lakh": 45 may be lakhs too
            unread.append(ln)
            continue
        unread += left
        priced = any(r[2] for _, got in read for r in got or [])
        for k, (p, got) in enumerate(read):
            if got is None or (priced and k > 0 and not all(r[2] for r in got)):   # after an item with its unit, a number without one is a remark ("freight 20"), or is told as left out
                unread.append(p)
            elif in_lakhs and any((paise_of(r[1]) or 0) < 100_000 for r in got):   # "Flat 45" on a line of its own beside "Shop 50 lakh": only that item; alone in the box ("Parking 500") it is read
                unread.append(p)
            else:
                rows += got
    if not rows:
        return [], unread
    return ([["Item", "Price", "Unit"], *rows] if any(r[2] for r in rows) else [["Item", "Price"], *[r[:2] for r in rows]]), unread


def _col(header: list[str], rx: re.Pattern[str], taken: set[int]) -> int | None:
    for k, h in enumerate(header):
        if k not in taken and rx.search(h or ""):
            return k
    return None


# a heading that IS the word: "Room type" is not a category
_CATEGORY_HEADS = frozenset({"category", "categories", "type", "kind", "group", "section"})


def drafts_from_table(style: str, table: list[list[str]]) -> Reading:
    out = Reading()
    if len(table) < 2:
        out.unclear = True
        out.notes.append({"code": "unreadable"})
        return out
    header = [c or "" for c in table[0]]
    taken: set[int] = set()
    price_at = _col(header, _PRICE_HEAD, taken)
    if price_at is not None:
        taken.add(price_at)
    name_at = _col(header, _NAME_HEAD, taken)
    if name_at is None:
        name_at = next((k for k in range(len(header)) if k not in taken), None)
    if name_at is None or price_at is None:
        out.unclear = True
        out.notes.append({"code": "unreadable"})
        return out
    taken.add(name_at)
    moq_at = _col(header, _MOQ_HEAD, taken)
    unit_at = _col(header, _UNIT_HEAD, taken)
    category_at = next((k for k, h in enumerate(header) if k not in taken and k not in (moq_at, unit_at) and h.strip().strip(":").casefold() in _CATEGORY_HEADS), None)
    rows = [r for r in table[1:] if any((c or "").strip() for c in r)]
    if len(rows) > MAX_DRAFTS:
        out.notes.append({"code": "too_many"})
    unit_noted = False
    said_before: set[str] = set()
    for n, r in enumerate(rows[:MAX_DRAFTS], start=1):
        name = " ".join((r[name_at] if name_at < len(r) else "").split())[:120]
        if not name:
            continue
        price = paise_of(r[price_at]) if price_at < len(r) else None
        if price is None:
            out.notes.append({"code": "price_missing", "row": n})
        draft: dict[str, Any] = {"name": name}
        if style == "pricelist":
            moq = 1
            if moq_at is not None and moq_at < len(r) and (r[moq_at] or "").strip().isdecimal():   # not isdigit: "²" is a digit, and no number
                moq = max(1, min(int(r[moq_at].strip()), 10_000_000))
            draft["moq"] = moq
            said = "".join(c for c in " ".join((r[unit_at] or "").split()) if c.isprintable()) if unit_at is not None and unit_at < len(r) else ""
            unit = sell_unit_of(said) or (sell_unit_of(said.split(maxsplit=1)[1]) if len(said.split()) > 1 and _bare(said.split()[0]) in _ONE else None)
            if unit:
                draft["unit"] = unit
            elif said:   # the sheet DID say a unit, one we do not know: the owner reads the word and chooses
                draft["unit_said"] = said[:MAX_UNIT_WORD]
                if whole_amount(said[:60]):   # a cell can be as long as it likes
                    draft["whole_amount"] = True
                if said.casefold() not in said_before:   # `said`: a web that does not know unit_said yet still tells the owner to look at the unit; a newer one shows the word instead of this note
                    said_before.add(said.casefold())
                    out.notes.append({"code": "unit_missing", "row": n, "said": True})
            elif not unit_noted:
                out.notes.append({"code": "unit_missing", "row": n})
                unit_noted = True
            draft["rates"] = [{"from_qty": moq, "rate_paise": price}]
            draft["good_until"] = None
        elif style == "courses":
            draft["fee_paise"] = price
        else:
            draft["price_paise"] = price
        category = " ".join((r[category_at] or "").split()) if category_at is not None and category_at < len(r) else ""
        if 0 < len(category) <= 60:   # the sheet's own word; the web sends it to /categories/assign after the entry is saved
            draft["category"] = category
        out.drafts.append(draft)
    if not out.drafts:
        out.unclear = True
        out.notes.append({"code": "unreadable"})
    return out


def read_file(runtime: Any, ctx: Any, style: str, file_id: Any) -> Reading:
    """The dropped file (assistant file route) read by the assistant's own reader, then turned into drafts. Raises ApiError with a plain word for a file that is gone or cannot be read."""
    from app.assistant_work.extract import ReadRefused
    from app.assistant_work.imports import price_table
    from app.assistant_work.service import AI_ALLOWANCE_CODES, FileTurn
    from app.assistant_work.vision import model_vision
    from app.errors import ApiError, not_found
    from app.jobs.sell_routes import READ_WORDS

    store = getattr(runtime, "assistant_work", None)
    allowed = getattr(runtime, "assistant_work_tenants", None)
    if store is None or (allowed is not None and ctx.tenant.id not in allowed):
        raise not_found()
    token, tenant = ctx.principal.token, ctx.tenant.id
    tasks = runtime.tasks
    turn = FileTurn(store, cast(Any, None), runtime.lead_sources, reader=getattr(runtime, "assistant_file_reader", None), school=(lambda: tasks is None or tasks.is_school(runtime, token, tenant)), vision=model_vision(runtime, token, tenant))
    try:
        f = store.file_get(token, tenant, file_id)
    except Exception:  # noqa: BLE001 - someone else's, expired or deleted: the database says not found
        raise ApiError(404, "file_gone", READ_WORDS["gone"]) from None
    try:
        u = turn._understand(str(f.get("name") or "file"), str(f.get("kind") or ""), str(f.get("data_base64") or ""))  # noqa: SLF001 - the same reading the chat uses
    except ReadRefused as exc:
        raise ApiError(422, "file_unreadable", READ_WORDS.get(exc.code, READ_WORDS["unreadable"]), extra={"reason": exc.code, "fields": [exc.code]}) from None
    except ApiError as exc:
        if exc.code in AI_ALLOWANCE_CODES:
            raise ApiError(429, "ai_limit", READ_WORDS["run_limit_reached"], extra={"reason": "run_limit_reached"}) from None
        raise
    if u is None:
        raise ApiError(422, "file_unreadable", READ_WORDS["unreadable"], extra={"reason": "unreadable", "fields": ["unreadable"]})
    table = next((t for t in u.tables if len(t) >= 2 and any(_PRICE_HEAD.search(h or "") for h in t[0])), None) or price_table(u.tables)
    if table or style != "pricelist":
        return drafts_from_table(style, table or table_from_text(u.text))
    table, unread = read_said(u.text, units=True)
    if len(table) * 2 < len(unread):   # a page that is mostly something else is no price list
        table = []
    out = drafts_from_table(style, table)
    if unread and out.drafts:
        out.notes.append({"code": "unreadable"})   # a printed page: the owner looks at the page itself
    return out


def read_words(style: str, text: str) -> Reading:
    """The owner's own words (said or typed) as drafts, with what was not read named."""
    table, unread = read_said(text, units=style == "pricelist", lakh=style == "properties", plain=style in ("services", "courses"))
    out = drafts_from_table(style, table)
    out.left = [p[:MAX_LEFT] for p in unread[:20]]
    return out


def load_table(runtime: Any, ctx: Any, file_id: Any) -> tuple[list[list[str]], str]:
    """The first usable table of a dropped file (and its text), by the same reading as read_file: for the list import, which maps ANY heading, not only a price table."""
    from app.assistant_work.extract import ReadRefused
    from app.assistant_work.imports import price_table
    from app.assistant_work.service import AI_ALLOWANCE_CODES, FileTurn
    from app.assistant_work.vision import model_vision
    from app.errors import ApiError, not_found
    from app.jobs.sell_routes import READ_WORDS

    store = getattr(runtime, "assistant_work", None)
    allowed = getattr(runtime, "assistant_work_tenants", None)
    if store is None or (allowed is not None and ctx.tenant.id not in allowed):
        raise not_found()
    token, tenant = ctx.principal.token, ctx.tenant.id
    tasks = runtime.tasks
    turn = FileTurn(store, cast(Any, None), runtime.lead_sources, reader=getattr(runtime, "assistant_file_reader", None), school=(lambda: tasks is None or tasks.is_school(runtime, token, tenant)), vision=model_vision(runtime, token, tenant))
    try:
        f = store.file_get(token, tenant, file_id)
    except Exception:  # noqa: BLE001
        raise ApiError(404, "file_gone", READ_WORDS["gone"]) from None
    try:
        u = turn._understand(str(f.get("name") or "file"), str(f.get("kind") or ""), str(f.get("data_base64") or ""))  # noqa: SLF001
    except ReadRefused as exc:
        raise ApiError(422, "file_unreadable", READ_WORDS.get(exc.code, READ_WORDS["unreadable"]), extra={"reason": exc.code, "fields": [exc.code]}) from None
    except ApiError as exc:
        if exc.code in AI_ALLOWANCE_CODES:
            raise ApiError(429, "ai_limit", READ_WORDS["run_limit_reached"], extra={"reason": "run_limit_reached"}) from None
        raise
    if u is None:
        raise ApiError(422, "file_unreadable", READ_WORDS["unreadable"], extra={"reason": "unreadable", "fields": ["unreadable"]})
    table = next((t for t in u.tables if len(t) >= 2), None) or price_table(u.tables) or table_from_text(u.text)
    return table, u.text
