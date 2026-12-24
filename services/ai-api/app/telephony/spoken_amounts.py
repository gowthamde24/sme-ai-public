"""Rupee amounts said with a THOUSAND or a HUNDRED: "15 వేలు", "Rs 15K", "15 हजार रुपये", "पंद्रह हजार", "ಹದಿನೈದು ಸಾವಿರ", "పదిహేనువేల రూపాయలు" (24 Dec 2026).

The older readers (fact_pack.amounts_paise, word_amounts_paise) saw "15 వేలు" as Rs 15 and a lone Rs 1,000, so a LISTED Rs 15,000 was blocked, and did not see the Hindi, Kannada or joined Telugu forms at all, so a WRONG
price was spoken. `read(text)` finds these amounts first and takes them out of the text; what is left goes through the older readers as before (plain digits, Telugu and English words, lakh and crore).

The rule: a run of number words is read whole by a strict grammar, or it is UNKNOWN (-1, never a listed amount: the guard blocks it). It is never read as a part of itself. Everything here is a dictionary look-up over
a list of tokens, one pass, so a long hostile sentence costs what a normal one of its length does."""

# ruff: noqa: E501

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

UNKNOWN = -1

# ---- the words. Each number may have several spellings ("/"); they are compared folded (see _fold)
_HI = """एक|दो|तीन|चार|पांच|छह/छः/छे/छ|सात|आठ|नौ|दस|ग्यारह|बारह|तेरह|चौदह|पंद्रह/पंदरह/पन्द्रह|सोलह|सत्रह/सतरह|अठारह/अट्ठारह|उन्नीस|बीस|इक्कीस|बाईस/बाइस|तेईस/तेइस|चौबीस|पच्चीस|छब्बीस|सत्ताईस/सत्ताइस|अट्ठाईस/अट्ठाइस/अठाईस|उनतीस/उन्तीस|तीस
|इकतीस/इकत्तीस|बत्तीस|तैंतीस/तेंतीस|चौंतीस/चौतीस|पैंतीस|छत्तीस|सैंतीस|अड़तीस|उनतालीस/उन्तालीस|चालीस|इकतालीस|बयालीस/ब्यालीस|तैंतालीस/तेतालीस|चौवालीस/चवालीस|पैंतालीस|छियालीस|सैंतालीस|अड़तालीस|उनचास/उन्चास|पचास
|इक्यावन|बावन|तिरपन/तिरेपन|चौवन/चौअन|पचपन|छप्पन|सत्तावन|अट्ठावन/अठावन|उनसठ|साठ|इकसठ|बासठ|तिरसठ/तिरेसठ|चौंसठ/चौसठ|पैंसठ|छियासठ|सड़सठ|अड़सठ|उनहत्तर|सत्तर
|इकहत्तर|बहत्तर|तिहत्तर|चौहत्तर|पचहत्तर/पिचहत्तर|छिहत्तर|सतहत्तर|अठहत्तर|उनासी/उन्यासी|अस्सी|इक्यासी|बयासी|तिरासी|चौरासी|पचासी|छियासी|सत्तासी|अट्ठासी/अठासी|नवासी|नब्बे
|इक्यानवे/इक्यानबे|बानवे/बानबे|तिरानवे/तिरानबे|चौरानवे/चौरानबे|पचानवे/पंचानवे/पंचानबे|छियानवे/छियानबे|सत्तानवे/सत्तानबे|अट्ठानवे/अट्ठानबे/अठानवे|निन्यानवे/निन्यानबे"""
_TE = """ఒకటి/ఒక/ఒక్క|రెండు|మూడు|నాలుగు|ఐదు/అయిదు|ఆరు|ఏడు|ఎనిమిది|తొమ్మిది|పది|పదకొండు|పన్నెండు|పదమూడు|పద్నాలుగు/పధ్నాలుగు/పదునాలుగు|పదిహేను/పదహైదు/పదైదు|పదహారు|పదిహేడు|పద్దెనిమిది/పద్ధెనిమిది|పందొమ్మిది/పంతొమ్మిది"""
_TE_TENS = {20: "ఇరవై/ఇరవయి/ఇరవయ్యి", 30: "ముప్పై/ముప్పయి/ముప్ఫై/ముప్పయ్యి", 40: "నలభై/నలభయి/నలబై/నలభయ్యి", 50: "యాభై/యాబై/యాభయి/ఏభై/యాభయ్యి", 60: "అరవై/అరవయి/అరవయ్యి", 70: "డెబ్బై/డెబ్భై/డెబ్బయి/డెబ్బయ్యి", 80: "ఎనభై/ఎనబై/ఎనభయి/ఎనభయ్యి", 90: "తొంభై/తొంబై/తొంభయి/తొంభయ్యి"}
_KN = """ಒಂದು|ಎರಡು|ಮೂರು|ನಾಲ್ಕು|ಐದು|ಆರು|ಏಳು|ಎಂಟು|ಒಂಬತ್ತು|ಹತ್ತು|ಹನ್ನೊಂದು|ಹನ್ನೆರಡು|ಹದಿಮೂರು|ಹದಿನಾಲ್ಕು|ಹದಿನೈದು/ಹದ್ನೈದು|ಹದಿನಾರು/ಹದ್ನಾರು|ಹದಿನೇಳು|ಹದಿನೆಂಟು|ಹತ್ತೊಂಬತ್ತು"""
_KN_TENS = {20: "ಇಪ್ಪತ್ತು", 30: "ಮೂವತ್ತು", 40: "ನಲವತ್ತು/ನಲ್ವತ್ತು", 50: "ಐವತ್ತು", 60: "ಅರವತ್ತು/ಅರುವತ್ತು", 70: "ಎಪ್ಪತ್ತು", 80: "ಎಂಬತ್ತು/ಎಂಭತ್ತು", 90: "ತೊಂಬತ್ತು/ತೊಂಭತ್ತು"}
_KN_SIGN = {"ಒ": "ೊ", "ಎ": "ೆ", "ಐ": "ೈ", "ಆ": "ಾ", "ಏ": "ೇ", "ಅ": "", "ಇ": "ಿ"}   # a vowel at the start of the second word becomes a sign on the first ("ಇಪ್ಪತ್ತು" + "ಐದು" = "ಇಪ್ಪತ್ತೈದು")
_EN = "one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
_EN_TENS = {"twenty": 20, "thirty": 30, "forty": 40, "fourty": 40, "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90}

U, H, T, L, D, A, AND = "unit", "hundred", "thousand", "lakh", "digits", "a", "and"
Item = tuple[str, int]   # (kind, value in hundredths of a rupee for digits, plain for words)

_VIRAMA = "\u094d"
_NASAL = re.compile("[\u0919\u091e\u0923\u0928\u092e]" + _VIRAMA + "(?=[\u0915-\u0939])")


def _fold(word: str) -> str:
    """One spelling for the ways a word is typed: composed letters, no nukta dot (हज़ार = हजार), chandrabindu and half nasals as the plain nasal dot (पाँच = पांच, पन्द्रह = पंद्रह), no joiners, small letters."""
    word = unicodedata.normalize("NFC", word).replace("\u200c", "").replace("\u200d", "").replace("\u093c", "").replace("\u0901", "\u0902")
    return _NASAL.sub("\u0902", word).casefold()


def _spellings(cell: str) -> list[str]:
    return [w.strip() for w in cell.split("/")]


def _kn_joined(first: str, second: str) -> list[str]:
    """Kannada: `first` (ends in ು or in a bare consonant) written together with `second`."""
    stem = first.removesuffix("ು")
    out = [first + second, stem + second]
    if second[0] in _KN_SIGN:
        out.append(stem + _KN_SIGN[second[0]] + second[1:])
    return out


def _words() -> dict[str, tuple[Item, ...]]:
    out: dict[str, tuple[Item, ...]] = {}

    def add(word: str, *items: Item) -> None:
        out.setdefault(_fold(word), items)

    hi: list[tuple[str, int]] = [(w, n) for n, cell in enumerate(_HI.replace("\n", "").split("|"), 1) for w in _spellings(cell)]
    te: list[tuple[str, int]] = [(w, n) for n, cell in enumerate(_TE.split("|"), 1) for w in _spellings(cell)]
    te += [(t + u, tens + n) for tens, cell in _TE_TENS.items() for t in _spellings(cell) for u, n in (("", 0), *[x for x in te if x[1] < 10])]
    kn: list[tuple[str, int]] = [(w, n) for n, cell in enumerate(_KN.split("|"), 1) for w in _spellings(cell)]
    kn_small = [x for x in kn if x[1] < 10]
    for tens, cell in _KN_TENS.items():
        for t in _spellings(cell):
            kn.append((t, tens))
            kn += [(j, tens + n) for u, n in kn_small for j in _kn_joined(t, u)]
    # the number words themselves, and joined with their hundred or thousand
    te_h, te_t = ("వంద", "వందల", "వందలు"), ("వేలు", "వేల", "వెయ్యి", "వెయ్యిల", "థౌజండ్", "థౌజెండ్", "థౌసండ్", "తౌజండ్")
    for w, n in te:
        add(w, (U, n))
        for s in te_h:
            add(w + s, (U, n), (H, 0))
        for s in te_t[:2]:
            add(w + s, (U, n), (T, 0))
        for s in ("ందలు", "ందల"):   # "ఐదొందలు", "పదిహేనొందల"
            add(w.rstrip("ుిై") + "ొ" + s, (U, n), (H, 0))
    for w, n in hi:
        add(w, (U, n))
        add(w + "सौ", (U, n), (H, 0))
        add(w + "हजार", (U, n), (T, 0))
    for w, n in kn:
        add(w, (U, n))
        for stem in (w, w.removesuffix("ು"), w.removesuffix("ು") + "್"):
            add(stem + "ಸಾವಿರ", (U, n), (T, 0))
        for s in ("ನೂರು", "ನೂರ"):
            add(w + s, (U, n), (H, 0))
    kn_hundreds = {"ನೂರ": 1, "ಇನ್ನೂರ": 2, "ಮುನ್ನೂರ": 3, "ನಾನೂರ": 4, "ನಾನ್ನೂರ": 4, "ಐನೂರ": 5, "ಆರುನೂರ": 6, "ಆರ್ನೂರ": 6, "ಏಳುನೂರ": 7, "ಏಳ್ನೂರ": 7, "ಎಂಟುನೂರ": 8, "ಎಂಟ್ನೂರ": 8, "ಒಂಬೈನೂರ": 9, "ಒಂಬತ್ತುನೂರ": 9}
    for stem, n in kn_hundreds.items():
        head: tuple[Item, ...] = ((H, 0),) if n == 1 else ((U, n), (H, 0))
        for w in (stem, stem + "ು", stem + "ಾ"):
            add(w, *head)
        for w, k in kn:
            for j in _kn_joined(stem, w):
                add(j, *head, (U, k))
    for w, n in te:   # "నూట యాభై", "నూటయాభై"
        add("నూట" + w, (H, 0), (U, n))
    for w in (*te_h, "నూరు", "నూట", "హండ్రెడ్", "सौ", "हंड्रेड", "ಹಂಡ್ರೆಡ್", "hundred"):
        add(w, (H, 0))
    for w in (*te_t, "हजार", "थाउजेंड", "थाउजंड", "थाउसेंड", "ಸಾವಿರ", "ಥೌಸಂಡ್", "ಥೌಸೆಂಡ್", "ಥೌಸೆಂಡ್ಸ್", "thousand", "k"):
        add(w, (T, 0))
    for w, n in (*[(w, i) for i, w in enumerate(_EN, 1)], *_EN_TENS.items()):
        add(w, (U, n))
    add("a", (A, 0))
    for w in ("and", "మరియు", "और", "ಮತ್ತು"):
        add(w, (AND, 0))
    return out


_WORDS = _words()
_ONLY_AFTER_A_NUMBER = {_fold(w) for w in ("thousands", "hazar", "hazaar", "hajar", "hajaar", "velu", "vela", "veylu", "savira", "saavira", "hundreds")}   # "15 thousands", "15 hazaar", "15 velu": alone they are a plural or a name, never an amount
_HUNDREDS_AFTER = {"hundreds"}
# endings glued to a hundred or a thousand ("రెండు వేలకు", "ಸಾವಿರಕ್ಕೆ", "ಸಾವಿರದ"): cut off before the look-up. "వేలాది", "వేలం", "ಸಾವಿರಾರು", "हजारों" (thousands of; an auction) are not in the list, so they are not numbers
_ENDINGS = tuple(sorted((_fold(e) for e in ("కు", "కి", "లో", "తో", "కే", "కూ", "నుంచి", "నుండి", "వరకు", "దాకా", "కన్నా", "కంటే", "ండి", "అండి", "ే", "ా", "ేనండి", "ేనా",
                                              "ದ", "ಕ್ಕೆ", "ಕ್ಕೇ", "ದಿಂದ", "ವರೆಗೆ", "ದವರೆಗೆ", "ವರೆಗೂ", "ವೇ", "ದಲ್ಲಿ", "ಕ್ಕಿಂತ", "ಕೆ")), key=len, reverse=True))
_THOUSAND_TAIL = ("వేలు", "వేల", "हजार", "ಸಾವಿರ")   # a joined word that ends so and cannot be taken apart, beside a rupee word: UNKNOWN
_LAKH_START = tuple(_fold(w) for w in ("లక్షల", "లక్ష", "लाख", "करोड़", "ಲಕ್ಷ", "ಕೋಟಿ", "కోట్ల", "కోటి"))
_LAKH_LATIN = {"lakh", "lakhs", "lac", "lacs", "crore", "crores"}
_RUPEE_STEMS = tuple(_fold(w) for w in ("రూపాయ", "రుపాయ", "रुपय", "रुपए", "रूपय", "रूपए", "रुपैय", "रुपिय", "ರೂಪಾಯ", "ರುಪಾಯ"))
_RUPEE_WORDS = {_fold(w) for w in ("₹", "rs", "inr", "rupee", "rupees", "రూ", "रु", "रू", "ರೂ", "/-")}
_HALVES = {_fold(w) for w in ("half", "साढ़े", "सवा", "पौने", "पौन", "डेढ़", "ढाई", "अढ़ाई", "ఒకటిన్నర", "ಒಂದೂವರೆ", "ಎರಡೂವರೆ", "quarter")}
_HALF_TAILS = ("న్నర", "ವರೆ")   # "పదిహేనున్నర వేలు", "ಎರಡೂವರೆ ಸಾವಿರ"
_RANGE = {_fold(w) for w in ("to", "or", "నుంచి", "నుండి", "లేదా", "से", "या", "ರಿಂದ", "ಅಥವಾ", "ಇಂದ")}
_DASHES = {"-", "\u2013", "\u2014", "\u2212", "~"}
_CLEAR = {",", *_DASHES}   # inside a run these do not end it; every other mark does
_STOPS = {".", "!", "?", "।", "॥", "\n", ";"}

# a lone "thousand" is Rs 1,000 only after one of these (or at the start): any other word before it may be a number we cannot read ("fiften thousand"), so the amount is UNKNOWN. వెయ్యి is always one thousand
_BEFORE_LONE = {_fold(w) for w in ("a", "only", "just", "about", "around", "is", "are", "for", "at", "of", "from", "to", "or", "and", "price", "costs", "cost", "the", "by", "under", "above", "over",
                                    "सिर्फ", "केवल", "बस", "मात्र", "करीब", "लगभग", "कीमत", "दाम", "रेट", "है", "का", "की", "के", "से", "में", "तो", "भी", "या", "यह", "ये", "और",
                                    "ಕೇವಲ", "ಬರೀ", "ಸುಮಾರು", "ಬೆಲೆ", "ಇದು", "ಅದು", "ಇದರ", "ಅದರ", "ರಿಂದ", "ಮಾತ್ರ", "ಸೀರೆ", "ಅಥವಾ", "ಮತ್ತು")}
_ALWAYS_ONE = {_fold(w) for w in ("వెయ్యి", "వంద", "నూరు", "ನೂರು", "सौ", "hundred")}
_LONE_NEVER = {_fold(w) for w in ("వేలు", "వేల", "k", "వందల", "వందలు")}   # "వేలు" without its number is never one thousand

# what is counted and is not money: only when the word comes right AFTER the number and no rupee word is beside it (start of the word)
_NOT_MONEY = tuple(_fold(w) for w in ("people", "person", "customer", "famil", "member", "follower", "visitor", "steps", "km", "kilomet", "years", "year", "percent", "%", "times", "weaver", "women", "students", "employee", "workers", "calls", "messages", "square", "sq",
                                       "మంది", "కస్టమర్", "కుటుంబ", "సంవత్సర", "ఏళ్ల", "ఏళ్ళ", "ఏండ్ల", "శాతం", "కిలోమీటర్", "కి.మీ", "సార్లు", "ఫాలోవర్",
                                       "लोग", "ग्राहक", "कस्टमर", "परिवार", "साल", "वर्ष", "प्रतिशत", "फीसदी", "परसेंट", "किलोमीटर", "बार", "बुनकर", "फॉलोअर", "सदस्य",
                                       "ಜನ", "ಗ್ರಾಹಕ", "ಕಸ್ಟಮರ್", "ಕುಟುಂಬ", "ವರ್ಷ", "ಪ್ರತಿಶತ", "ಪರ್ಸೆಂಟ್", "ಶೇಕಡ", "ಕಿಲೋಮೀಟರ್", "ಬಾರಿ", "ನೇಕಾರ", "ಸದಸ್ಯ", "ಮಂದಿ", "ಫಾಲೋವರ್"))
_PERCENT_BEFORE = {_fold(w) for w in ("ಶೇಕಡ", "ಶೇಕಡಾ", "ಶೇ")}
# things counted after a price ("two thousand, 2 pieces left"): a small number before one of them is not a part of the amount
_COUNTED = tuple(_fold(w) for w in ("piece", "pcs", "pc", "left", "colour", "color", "metre", "meter", "day", "week", "month", "hour", "saree", "blouse", "set", "size", "design", "shop",
                                     "చీర", "పీస్", "పీసు", "రంగు", "రోజు", "కలర్", "మీటర్", "వారం", "వారా", "నెల", "డిజైన్", "సెట్", "బ్లౌజ్",
                                     "साड़ी", "साड़िय", "पीस", "रंग", "दिन", "मीटर", "हफ्त", "महीन", "कलर", "डिजाइन", "सेट", "ब्लाउज",
                                     "ಸೀರೆ", "ಪೀಸ್", "ಬಣ್ಣ", "ದಿನ", "ಮೀಟರ್", "ವಾರ", "ತಿಂಗಳು", "ಕಲರ್", "ಡಿಸೈನ್", "ಸೆಟ್", "ಬ್ಲೌಸ್"))
_GOLD = tuple(_fold(w) for w in ("gold", "karat", "carat", "hallmark", "jewel", "బంగార", "క్యారెట్", "सोन", "कैरेट", "ಚಿನ್ನ", "ಬಂಗಾರ", "ಕ್ಯಾರೆಟ್"))   # "22K gold" is a purity
_SCREEN = ("tv", "video", "camera", "resolution", "display", "ultra", "screen", "run", "marathon")   # "4K TV", "5K run"
_YEAR_BEFORE = {_fold(w) for w in ("year", "since", "सन", "साल", "वर्ष", "సంవత్సరం", "ವರ್ಷ", "ಇಸವಿ")}
_YEAR_AFTER = {_fold(w) for w in ("में", "से", "ರಲ್ಲಿ", "ರಿಂದ")}


@dataclass(frozen=True)
class _Token:
    start: int
    end: int
    word: str                    # folded; digits as they are
    items: tuple[Item, ...]      # () when it is not a number word


_TOKEN = re.compile(r"\d[\d,]*(?:\.\d+)?|/-|[A-Za-z]+|(?:(?!\d)[\u0900-\u0963\u0970-\u0dff\u200c\u200d])+|[^\s]|\n")


def _digits(raw: str) -> tuple[Item, ...]:
    whole, _, frac = raw.replace(",", "").partition(".")
    return ((D, int(whole[:12]) * 100 + int((frac + "00")[:2])),)


def _look_up(word: str) -> tuple[Item, ...]:
    got = _WORDS.get(word)
    if got is not None:
        return got
    if word in _LAKH_LATIN or word.startswith(_LAKH_START) and not word.startswith("ಲಕ್ಷ್"):   # (ಲಕ್ಷ್ಮಿ is a name, not a lakh)
        return ((L, 0),)
    for ending in _ENDINGS:
        if word.endswith(ending):
            base = _WORDS.get(word[: -len(ending)])
            if base is not None and base[-1][0] in (H, T):   # only a hundred or a thousand carries an ending here
                return base
    return ()


def _tokens(text: str) -> list[_Token]:
    out: list[_Token] = []
    for m in _TOKEN.finditer(text):
        raw, start = m.group(0), m.start()
        if raw[0].isdigit():
            raw = raw.rstrip(",")   # "15," before a space: the comma is a mark of the sentence
            out.append(_Token(start, start + len(raw), raw, _digits(raw)))
            if start + len(raw) < m.end():
                out.append(_Token(start + len(raw), m.end(), ",", ()))
            continue
        cut = next((i for i in (raw.find(s) for s in _RUPEE_STEMS) if i > 0), 0)   # "పదిహేనువేలరూపాయలు": the rupee word written together with the number
        for a, b in ((0, cut), (cut, len(raw))) if cut else ((0, len(raw)),):
            word = _fold(raw[a:b])
            out.append(_Token(start + a, start + b, word, _look_up(word)))
    return out


def _is_rupee(t: _Token | None) -> bool:
    return t is not None and (t.word in _RUPEE_WORDS or t.word.startswith(_RUPEE_STEMS))


class _Reader:
    """The strict grammar over the items of one run: [below a thousand] thousand [below a thousand] | below a thousand. In hundredths of a rupee."""

    def __init__(self, items: list[Item]) -> None:
        self.items, self.i = items, 0

    def _kind(self) -> str:
        return self.items[self.i][0] if self.i < len(self.items) else ""

    def _small(self) -> int | None:
        """1 to 99 in words, or digits."""
        kind = self._kind()
        if kind == D:
            self.i += 1
            return self.items[self.i - 1][1]
        if kind != U:
            return None
        n = self.items[self.i][1]
        self.i += 1
        if n >= 20 and n % 10 == 0 and self._kind() == U and self.items[self.i][1] < 10:
            n += self.items[self.i][1]
            self.i += 1
        return n * 100

    def _below(self) -> int | None:
        if self._kind() == A:
            self.i += 1
            if self._kind() not in (H, T):
                return None
        first = self._small()
        if self._kind() == H:
            if first is not None and not 0 < first <= 9900:
                return None
            self.i += 1
            total = (first or 100) * 100
            if self._kind() == AND:
                self.i += 1
            rest = self._small()
            if rest is None:
                return total
            return total + rest if rest < 10000 else None
        return first

    def value(self) -> int | None:
        head = self._below()
        if self._kind() == T:
            if head is not None and not 0 < head < 100000:
                return None
            self.i += 1
            total = (head if head is not None else 100) * 1000
            if self._kind() == AND:
                self.i += 1
            if self.i < len(self.items):
                rest = self._below()
                if rest is None or not 0 < rest < 100000:
                    return None
                total += rest
            head = total
        return head if head and self.i == len(self.items) else None


def _value(items: list[Item]) -> int | None:
    return _Reader(items).value()


def _kinds(tokens: list[_Token]) -> set[str]:
    return {k for t in tokens for k, _ in t.items}


def _split_items(tokens: list[_Token]) -> list[Item]:
    return [i for t in tokens for i in t.items]


def _near(tokens: list[_Token], i: int, step: int) -> _Token | None:
    """The next token on one side that is a word or a number, looking past at most three marks (**15** thousand, 15 (thousand))."""
    for _ in range(4):
        i += step
        if not 0 <= i < len(tokens):
            return None
        if tokens[i].word[0].isalnum() or tokens[i].word in _RUPEE_WORDS or ord(tokens[i].word[0]) > 0x8FF:
            return tokens[i]
    return None


def _rupee_side(tokens: list[_Token], i: int, step: int) -> bool:
    """Is a rupee word right beside the run (an abbreviation's full stop, "Rs. 15 thousand", may stand between)?"""
    i += step
    if step < 0 and 0 <= i < len(tokens) and tokens[i].word == ".":
        i += step
    return 0 <= i < len(tokens) and _is_rupee(tokens[i])


def _run_end(tokens: list[_Token], i: int) -> int:
    """The end (exclusive) of the run of number words that starts at i: a comma, a dash or an "and" belongs to it only when a number follows."""
    j = end = i
    while j < len(tokens):
        t = tokens[j]
        if t.items and t.items[0][0] not in (AND, A):
            j += 1
            end = j
        elif t.word in _ONLY_AFTER_A_NUMBER and end == j and j > i:
            j += 1
            end = j
        elif (t.word in _CLEAR or t.items) and j > i:
            j += 1
        else:
            break
    return end


def _as_number(t: _Token) -> _Token:
    """ "thousands", "hazaar", "velu" after a number: the scale itself."""
    if t.word in _ONLY_AFTER_A_NUMBER:
        return _Token(t.start, t.end, t.word, ((H, 0),) if t.word in _HUNDREDS_AFTER else ((T, 0),))
    return t


def _trim_count(run: list[_Token], after: _Token | None) -> list[_Token]:
    """ "two thousand, 2 pieces left": the small number that counts pieces is not a part of the amount."""
    if after is None or not after.word.startswith(_COUNTED) or len(run) < 2:
        return run
    last = run[-1]
    if len(last.items) != 1 or last.items[0][0] not in (U, D) or not (_kinds(run[:-1]) & {H, T}):
        return run
    cut = run[:-1]
    if last.items[0][0] == D and last.items[0][1] >= 10000:
        return run
    while cut and not cut[-1].items:
        cut.pop()
    return cut


def _amounts(run: list[_Token], unit: int) -> list[int]:
    """The amounts of one run in paise: one, or both ends of a range written with a dash ("15-20 thousand", "15k-20k"), or UNKNOWN."""
    parts: list[list[_Token]] = [[]]
    for t in run:
        if t.word in _DASHES:
            parts.append([])
        elif t.items:
            parts[-1].append(t)
    whole = _value(_split_items(run))
    if whole is not None and not (len(parts) == 2 and all(_kinds(p) & {H, T} for p in parts)):   # ("5 hundred - 2 thousand" is a range, not 502 thousand)
        return [whole]
    values = [_value(_split_items(p)) for p in parts]
    if len(parts) != 2 or None in values:
        return [UNKNOWN]
    low, high = values[0] or 0, values[1] or 0
    if not _kinds(parts[0]) & {H, T}:
        low = _low_end(low, high, unit)
    return [low, high]


def _low_end(low: int, high: int, unit: int) -> int:
    """ "15 to 20 thousand": 15 stands for 15 thousand; "500 to 1 thousand": 500 is 500 rupees."""
    return low * unit if low * unit < high else low


def read(text: str, *, price_context: bool = False) -> tuple[list[int], str]:
    """(the amounts said with a hundred or a thousand, in paise, UNKNOWN for one that cannot be read; the text without them). The rest of the text is for the older readers."""
    text = unicodedata.normalize("NFC", text)
    tokens = _tokens(text)
    found: list[int] = []
    gone: list[tuple[int, int]] = []
    i, last_end = 0, 0
    while i < len(tokens):
        t = tokens[i]
        if not t.items or t.items[0][0] in (AND, A):
            if not t.items and len(t.word) > 4 and t.word.endswith(_THOUSAND_TAIL) and t.word[0] not in _DASHES and (price_context or _rupee_side(tokens, i, 1)):
                found.append(UNKNOWN)   # a joined number we do not know
            i += 1
            continue
        end = _run_end(tokens, i)
        run = [_as_number(x) if n else x for n, x in enumerate(tokens[i:end])]
        after = tokens[end] if end < len(tokens) else None
        cut = _trim_count(run, after)
        if len(cut) < len(run):
            end = i + len(cut)
            run, after = cut, None
        kinds = _kinds(run)
        if L in kinds or not (kinds & {H, T}):
            _without_scale(tokens, i, end, run, kinds, found, gone)
            i = end
            continue
        before = i - 1
        rupee = _rupee_side(tokens, i, -1) or _rupee_side(tokens, end - 1, 1)
        first, last = tokens[i], tokens[end - 1]
        start = first.start
        if not rupee and _not_money(tokens, i, end, run, price_context):
            gone.append((start, last.end))
            i = last_end = end
            continue
        if T in kinds or rupee or price_context:
            unit = 1000 if T in kinds else 100
            values = _amounts(run, unit)
            near = _near(tokens, i, -1)
            if run[0].items[0][0] in (H, T) and _lone_is_unsure(run[0], near, tokens, i):
                values = [UNKNOWN]
            if near is not None and (near.word in _HALVES or near.word.endswith(_HALF_TAILS)):
                values = [UNKNOWN]
            if before > last_end and tokens[before].word in _RANGE and tokens[before - 1].items:   # "15 నుంచి 20 వేలు", "fifteen to twenty thousand"
                b = before - 1
                while b > last_end and tokens[b - 1].items and tokens[b - 1].items[0][0] in (U, D):
                    b -= 1
                low = _value(_split_items(tokens[b:before]))
                if not _kinds(tokens[b:before]) & {H, T, L, AND, A} and values[0] != UNKNOWN:
                    values = [UNKNOWN] if low is None else [_low_end(low, values[0], unit), *values]
                    start = tokens[b].start
            found += values
            gone.append((start, last.end))
        i = last_end = end
    return found, _without(text, gone)


def _lone_is_unsure(head: _Token, near: _Token | None, tokens: list[_Token], i: int) -> bool:
    """A run that starts with "thousand" or "hundred" itself: is it surely ONE thousand?"""
    if near is not None and (near.word[0].isdigit() or near.items and near.items[0][0] in (U, D, H, T)):
        return True   # its number stands before it, cut off by a mark: "15 (thousand)", "**15** thousand"
    if head.word in _LONE_NEVER:
        return True
    if head.word in _ALWAYS_ONE or head.items[0][0] == H:
        return False
    previous = tokens[i - 1] if i else None
    return not (previous is None or previous.word in _BEFORE_LONE or _is_rupee(previous) or previous.word in _STOPS or not (previous.word[0].isalpha() or ord(previous.word[0]) > 0x8FF))


def _not_money(tokens: list[_Token], i: int, end: int, run: list[_Token], price_context: bool) -> bool:
    after = tokens[end] if end < len(tokens) else None
    before = tokens[i - 1] if i else None
    if after is not None and after.word.startswith(_NOT_MONEY):
        return True
    if before is not None and before.word in _PERCENT_BEFORE:
        return True
    if any(t.word == "k" for t in run):
        around = [t.word for t in tokens[max(0, i - 6): end + 6]]
        if any(w.startswith(_GOLD) for w in around) and _value(_split_items(run)) in {k * 100000 for k in (9, 10, 14, 18, 20, 21, 22, 23, 24)}:
            return True
        if after is not None and after.word in _SCREEN:
            return True
    if not price_context:
        value = _value(_split_items(run)) or 0
        if 200000 < value <= 203500 and ((before is not None and before.word in _YEAR_BEFORE) or (after is not None and after.word in _YEAR_AFTER)):
            return True
    return False


def _legacy_word(t: _Token) -> bool:
    """Does fact_pack.word_amounts_paise know this word (Telugu and English, not written together)?"""
    from app.telephony.fact_pack import _is_number_word

    return not t.items or _is_number_word(t.word)


def _without_scale(tokens: list[_Token], i: int, end: int, run: list[_Token], kinds: set[str], found: list[int], gone: list[tuple[int, int]]) -> None:
    """A run without a hundred or a thousand, or with a lakh. Lakh and crore are the older readers' (they block what they cannot read whole); only a lakh AND a thousand together in a form they do not know is said here.
    Small numbers in Hindi, Kannada or joined Telugu words count beside a rupee word ("पचास रुपये"), as the Telugu and English ones do there."""
    if L in kinds:
        if kinds & {H, T} and not all(_legacy_word(t) for t in run):
            found.append(UNKNOWN)
        return
    start = i
    while start < end and (not tokens[start].items or tokens[start].items[0][0] == D):
        start += 1
    words = tokens[start:end]
    if not words or all(_legacy_word(t) for t in words) or not (_rupee_side(tokens, start, -1) or _rupee_side(tokens, end - 1, 1)):
        return
    value = _value(_split_items(words))
    found.append(UNKNOWN if value is None else value)
    gone.append((words[0].start, words[-1].end))


def _without(text: str, gone: list[tuple[int, int]]) -> str:
    out: list[str] = []
    at = 0
    for a, b in gone:
        out += [text[at:a], " ; "]
        at = max(at, b)
    return "".join([*out, text[at:]])
