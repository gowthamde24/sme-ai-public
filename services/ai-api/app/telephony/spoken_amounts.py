"""Rupee amounts said with a THOUSAND or a HUNDRED: "15 వేలు", "Rs 15K", "15 हजार रुपये", "पंद्रह हजार", "ಹದಿನೈದು ಸಾವಿರ", "పదిహేనువేల రూపాయలు" (24 Dec 2026).

The older readers (fact_pack.amounts_paise, word_amounts_paise) saw "15 వేలు" as Rs 15 and a lone Rs 1,000, so a LISTED Rs 15,000 was blocked, and did not see the Hindi, Kannada or joined Telugu forms at all, so a WRONG
price was spoken. `read(text)` finds these amounts first and takes them out of the text; what is left goes through the older readers as before (plain digits, Telugu and English words, lakh and crore).

The rule: a run of number words is read whole by a strict grammar, or it is UNKNOWN (-1, never a listed amount: the guard blocks it). It is never read as a part of itself. Everything here is a dictionary look-up over
a list of tokens, one pass, so a long hostile sentence costs what a normal one of its length does."""

# ruff: noqa: E501

from __future__ import annotations

import re
import unicodedata
from collections.abc import Collection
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

U, H, T, L, D, A, AND, X = "unit", "hundred", "thousand", "lakh", "digits", "a", "and", "unreadable"
Item = tuple[str, int]   # (kind, value in hundredths of a rupee for digits, plain for words)

_VIRAMA = "\u094d"
_NASAL = re.compile("[\u0919\u091e\u0923\u0928\u092e]" + _VIRAMA + "(?=[\u0915-\u0939])")


def _fold(word: str) -> str:
    """One spelling for the ways a word is typed: composed letters, no nukta dot (हज़ार = हजार), chandrabindu and half nasals as the plain nasal dot (पाँच = पांच, पन्द्रह = पंद्रह), no joiners, small letters."""
    word = unicodedata.normalize("NFC", word).replace("\u200c", "").replace("\u200d", "").replace("\u093c", "").replace("\u0901", "\u0902")
    return _NASAL.sub("\u0902", word).casefold()


def _set(words: str) -> frozenset[str]:
    return frozenset(_fold(w) for w in words.split())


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
    te += [("పాతిక", 25), ("ముప్పాతిక", 75)]   # "లక్షా పాతిక": a lakh and twenty-five (thousand)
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
    for w in (*te_t, "हजार", "थाउजेंड", "थाउजंड", "थाउसेंड", "ಸಾವಿರ", "ಸಾವ್ರ", "ಥೌಸಂಡ್", "ಥೌಸೆಂಡ್", "ಥೌಸೆಂಡ್ಸ್", "thousand"):   # ("K" is a thousand only right after its number: _with_k)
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
# endings glued to a hundred or a thousand ("రెండు వేలకు", "14 వేలుంటుంది", "ಸಾವಿರಕ್ಕೆ", "ಸಾವಿರವಾಗುತ್ತದೆ"): cut off before the look-up. After a number, a word that starts like a thousand and ends in a way not listed here
# is a thousand that cannot be read (UNKNOWN); standing alone it is no number ("వేలాది", "వేలం", "ಸಾವಿರಾರು": thousands of; an auction)
_ENDINGS = tuple(sorted((_fold(e) for e in ("కు", "కి", "లో", "తో", "కే", "కూ", "వరకు", "దాకా", "కన్నా", "కంటే", "ండి", "ండీ", "అండి", "అండీ", "ే", "ా", "ేనండి", "ేనండీ", "ేనా", "ేండి", "ంటుంది", "ంటుందండి", "ంది", "ందండి", "వుతుంది", "వుతుందండి", "వ్వుతుంది", "ైతే", "మాత్రమే",
                                              "ದ", "ಕ್ಕೆ", "ಕ್ಕೇ", "ವರೆಗೆ", "ದವರೆಗೆ", "ವರೆಗೂ", "ವೇ", "ದಲ್ಲಿ", "ಕ್ಕಿಂತ", "ಕೆ", "ವಾಗುತ್ತದೆ", "ವಾಗುತ್ತೆ", "ವಿದೆ", "ಗಳು", "ವಷ್ಟೇ", "ಮಾತ್ರ")), key=len, reverse=True))
_IN_ENDINGS = frozenset(_fold(e) for e in ("లో", "ರಲ್ಲಿ"))   # "ఇరవై ఆరులో", "ಇಪ್ಪತ್ತಾರರಲ್ಲಿ": the number of a year, and "in"
_FROM_ENDINGS = tuple(sorted((*(_fold(e) for e in ("నుంచి", "నుండి", "నించి", "ದಿಂದ", "ರಿಂದ", "ಇಂದ")), *_IN_ENDINGS), key=len, reverse=True))   # "పద్నాలుగునుంచి", "ಸಾವಿರದಿಂದ": the number, and "from" as its own word
_SCALE_STEMS = tuple((_fold(w), k) for w, k in (("వేల", T), ("వేలు", T), ("हजार", T), ("ಸಾವಿರ", T), ("వంద", H), ("ನೂರ", H)))
_NOT_SCALES = tuple(_fold(w) for w in ("వేలం", "వేలిము", "వందన", "हजारों", "हजारी"))
_THOUSAND_TAIL = ("వేలు", "వేల", "हजार", "ಸಾವಿರ")   # a joined word that ends so and cannot be taken apart, beside a rupee word: UNKNOWN
_LAKH_START = tuple(_fold(w) for w in ("లక్షల", "లక్ష", "लाख", "करोड़", "ಲಕ್ಷ", "ಕೋಟಿ", "కోట్ల", "కోటి"))
_NOT_LAKHS = tuple(_fold(w) for w in ("ಲಕ್ಷ್", "ಲಕ್ಷಣ", "ಲಕ್ಷಾಂತರ", "लाखों", "కోటిలింగ", "లక్ష్", "లక్షణ", "లక్షలాది"))   # Lakshmi, a feature, "lakhs of"
_LAKH_LATIN = {"lakh", "lakhs", "lac", "lacs", "crore", "crores"}
_RUPEE_STEMS = tuple(_fold(w) for w in ("రూపాయ", "రుపాయ", "రూపీస్", "रुपीज", "रुपीस", "ರುಪೀಸ್", "रुपय", "रुपए", "रूपय", "रूपए", "रुपैय", "रुपिय", "ರೂಪಾಯ", "ರುಪಾಯ"))
_RUPEE_WORDS = {_fold(w) for w in ("₹", "rs", "inr", "rupee", "rupees", "రూ", "रु", "रू", "ರೂ", "/-")}
_HALVES = {_fold(w) for w in ("half", "साढ़े", "सवा", "पौने", "पौन", "डेढ़", "ढाई", "अढ़ाई", "ఒకటిన్నర", "ಒಂದೂವರೆ", "ಎರಡೂವರೆ", "quarter", "आधा", "अर्ध", "సగం", "అర", "ಅರ್ಧ", "½", "¼", "¾")}
_HALF_TAILS = ("న్నర", "ವರೆ")   # "పదిహేనున్నర వేలు", "ಎರಡೂವರೆ ಸಾವಿರ"
_RANGE = {_fold(w) for w in ("to", "or", "up", "upto", "till", "until", "through", "నుంచి", "నుండి", "నించి", "లేదా", "లేక", "లేకపోతే", "से", "या", "लेकर", "ರಿಂದ", "ದಿಂದ", "ಅಥವಾ", "ಇಂದ", "/", "-", "\u2013", "\u2014", "~")}
_DASHES = {"-", "\u2013", "\u2014", "\u2212", "~"}
_CLEAR = {",", *_DASHES}   # inside a run these do not end it; every other mark does
_STOPS = {".", "!", "?", "।", "॥", "\n", ";"}

# a lone "thousand" is Rs 1,000 only after one of these (or at the start): any other word before it may be a number we cannot read ("fiften thousand"), so the amount is UNKNOWN. వెయ్యి is always one thousand
_BEFORE_LONE = {_fold(w) for w in ("a", "only", "just", "about", "around", "is", "are", "for", "at", "of", "from", "to", "or", "and", "price", "costs", "cost", "the", "by", "under", "above", "over",
                                    "सिर्फ", "केवल", "बस", "मात्र", "करीब", "लगभग", "कीमत", "दाम", "रेट", "है", "का", "की", "के", "से", "में", "तो", "भी", "या", "यह", "ये", "और",
                                    "ಕೇವಲ", "ಬರೀ", "ಸುಮಾರು", "ಬೆಲೆ", "ಇದು", "ಅದು", "ಇದರ", "ಅದರ", "ರಿಂದ", "ಮಾತ್ರ", "ಸೀರೆ", "ಅಥವಾ", "ಮತ್ತು")}
_ALWAYS_ONE = {_fold(w) for w in ("వెయ్యి", "వంద", "నూరు", "ನೂರು", "सौ", "hundred")}
_LOAN_HUNDRED = {_fold(w) for w in ("హండ్రెడ్", "हंड्रेड", "ಹಂಡ್ರೆಡ್")}
_LONE_NEVER = {_fold(w) for w in ("వేలు", "వేల", "వందల", "వందలు")}   # "వేలు" without its number is never one thousand

# what is counted and is not money, whole words only: right after the number, with no mark between, no rupee word, no price word in the sentence and no price just asked. Anything softer hid a wrong price
# ("fourteen thousand customer rate", "14 हजार बारीक जरी")
_NOT_MONEY = _set("people persons customers families members followers visitors steps km kms kilometres kilometers years percent % times weavers women employees workers calls messages designs varieties models "
                  "మంది మందికి మందిని కస్టమర్లు కస్టమర్లకు కుటుంబాలు కుటుంబాలకు సంవత్సరాలు సంవత్సరాల ఏళ్లు ఏళ్ల ఏళ్ళ శాతం కిలోమీటర్లు కిలోమీటర్ల సార్లు ఫాలోవర్లు డిజైన్లు డిజైన్స్ మోడల్స్ వెరైటీలు "
                  "लोग लोगों ग्राहक ग्राहकों कस्टमर परिवार परिवारों साल सालों वर्ष वर्षों प्रतिशत फीसदी परसेंट किलोमीटर बार बुनकर बुनकरों फॉलोअर्स सदस्य डिजाइन डिजाइनें "
                  "thanks thankyou ధన్యవాదాలు धन्यवाद शुक्रिया ಧನ್ಯವಾದಗಳು ಧನ್ಯವಾದ ನೇಕಾರರಿದ್ದಾರೆ నేతన్నలు "
                  "ಜನ ಜನರು ಜನರಿಗೆ ಗ್ರಾಹಕರು ಗ್ರಾಹಕರಿಗೆ ಕಸ್ಟಮರ್ಸ್ ಕಸ್ಟಮರ್‌ಗಳು ಕುಟುಂಬಗಳು ಕುಟುಂಬಗಳಿಗೆ ವರ್ಷ ವರ್ಷಗಳು ವರ್ಷಗಳಿಂದ ಪ್ರತಿಶತ ಪರ್ಸೆಂಟ್ ಕಿಲೋಮೀಟರ್ ಬಾರಿ ನೇಕಾರರು ಸದಸ್ಯರು ಮಂದಿ ಡಿಸೈನ್ ಡಿಸೈನ್‌ಗಳು ಡಿಸೈನ್ಸ್")
_PERCENT = _set("percent % శాతం प्रतिशत फीसदी परसेंट ಪ್ರತಿಶತ ಪರ್ಸೆಂಟ್")
_PERCENT_BEFORE = _set("ಶೇಕಡ ಶೇಕಡಾ ಶೇ")
_PRICE_WORD = tuple(_fold(w) for w in ("price", "cost", "rate", "mrp", "ధర ", "ధరలు", "రేటు", "రేట్", "ఖరీదు", "ప్రైస్", "कीमत", "दाम", "रेट", "प्राइस", "ಬೆಲೆ", "ರೇಟ್", "ಪ್ರೈಸ್"))   # "ధర " whole: it also begins ధర్మవరం
# things counted after a price ("two thousand, 12 pieces left"): the small number before one of them is not a part of the amount
_COUNTED = _set("piece pieces pcs pc left colour colours color colors metre metres meter meters day days week weeks month months hour hours year saree sarees blouse blouses set sets design shop shops pm am "
                "చీర చీరలు పీస్ పీసులు పీసెస్ రంగులు రోజులు రోజుల రోజుల్లో కలర్స్ మీటర్లు మీటర్ల వారాలు వారాల నెలలు నెలల సెట్లు బ్లౌజులు గంటలు గంటల గంటలకు "
                "साड़ी साड़ियां साड़ियाँ पीस रंग दिन दिनों मीटर हफ्ते महीने कलर सेट ब्लाउज घंटे बजे ಸೀರೆ ಸೀರೆಗಳು ಪೀಸ್ ಬಣ್ಣ ಬಣ್ಣಗಳು ದಿನ ದಿನಗಳು ದಿನದಲ್ಲಿ ಮೀಟರ್ ವಾರ ತಿಂಗಳು ಕಲರ್ ಸೆಟ್ ಬ್ಲೌಸ್ ಗಂಟೆ ಗಂಟೆಗೆ")
# another sum after the price, not a part of it ("14 thousand, 500 less")
_OTHER_SUM = _set("less off discount extra more advance delivery shipping courier తగ్గింపు తక్కువ డిస్కౌంట్ ఎక్కువ అడ్వాన్స్ డెలివరీ कम छूट डिस्काउंट ज्यादा एडवांस डिलीवरी ಕಡಿಮೆ ರಿಯಾಯಿತಿ ಡಿಸ್ಕೌಂಟ್ ಹೆಚ್ಚು ಅಡ್ವಾನ್ಸ್ ಡೆಲಿವರಿ")
_GOLD = _set("gold karat carat kt hallmark బంగారం బంగారు గోల్డ్ క్యారెట్ सोना सोने गोल्ड कैरेट ಚಿನ್ನ ಚಿನ್ನದ ಬಂಗಾರ ಗೋಲ್ಡ್ ಕ್ಯಾರೆಟ್")   # right beside it only: "22K gold" is a purity, "gold zari saree is 14K" is a price
_SCREEN = _set("tv tvs video camera resolution display ultra screen")   # "4K TV"
_YEAR_BEFORE = {_fold(w) for w in ("year", "since", "सन", "साल", "वर्ष", "సంవత్సరం", "ವರ್ಷ", "ಇಸವಿ")}
_YEAR_AFTER = {_fold(w) for w in ("में", "से", "ರಲ್ಲಿ", "ರಿಂದ", "లో", "నుంచి", "నుండి")}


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


def _scale(word: str) -> tuple[Item, ...]:
    """A hundred or a thousand with an ending glued to it, or ()."""
    for ending in _ENDINGS:
        if word.endswith(ending):
            base = _WORDS.get(word[: -len(ending)])
            if base is not None and base[-1][0] in (H, T):   # only a hundred or a thousand carries an ending here
                return base
    return ()


def _stem(word: str) -> str:
    """T or H when the word starts like a thousand or a hundred, whatever its ending; "" otherwise."""
    return "" if word.startswith(_NOT_SCALES) else next((k for stem, k in _SCALE_STEMS if word.startswith(stem)), "")


def _look_up(word: str) -> tuple[Item, ...]:
    got = _WORDS.get(word)
    if got is not None:
        return got
    if word in _LAKH_LATIN or word.startswith(_LAKH_START) and not word.startswith(_NOT_LAKHS):   # (ಲಕ್ಷ್ಮಿ is a name, not a lakh)
        return ((L, 0),)
    got = _scale(word)
    if got:
        return got
    for stem, _ in _SCALE_STEMS:   # "పద్నాలుగువేలుంటుంది": a number, its thousand and an ending in one word
        at = word.find(stem, 1)
        if at > 0:
            head, tail = _WORDS.get(word[:at]), word[at:]
            if head is not None and all(k == U for k, _ in head) and _stem(tail):
                return (*head, *(_WORDS.get(tail) or _scale(tail) or ((_stem(tail), 0), (X, 0))))
    return ()


def _from_ending(word: str) -> int:
    """Where "from" starts in a number word it is glued to ("పద్నాలుగునుంచి", "ಹದಿನಾಲ್ಕರಿಂದ", "ಸಾವಿರದಿಂದ"), 0 when there is none."""
    for ending in _FROM_ENDINGS:
        if word.endswith(ending) and len(word) > len(ending):
            base = word[: -len(ending)]
            items = _WORDS.get(base) or _WORDS.get(base + "ು") if ending in _IN_ENDINGS else _look_up(base) or _WORDS.get(base + "ು")
            if items and (ending not in _IN_ENDINGS or items[-1][0] == U):
                return len(base)
    return 0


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
        cut = next((i for i in (raw.find(s) for s in _RUPEE_STEMS) if i > 0), 0) or (_from_ending(raw) if len(raw) < 60 else 0)   # "పదిహేనువేలరూపాయలు": the rupee word written together with the number
        for a, b in ((0, cut), (cut, len(raw))) if cut else ((0, len(raw)),):
            word = _fold(raw[a:b])
            items = _look_up(word) or (_look_up(word + "ು") if cut and a == 0 else ())
            before = out[-1] if out else None
            numbered = before is not None and bool(before.items) and before.items[-1][0] in (U, D, H)
            if word == "k":
                items = _with_k(text, start, m.end(), before, numbered)
            elif not items and numbered and before is not None:
                if word in _ONLY_AFTER_A_NUMBER and (raw.islower() or word == "thousands"):   # "15 hazaar"; "5 Velu Street" is a name
                    items = ((H if word in _HUNDREDS_AFTER else T, 0),)
                elif _stem(word):
                    items = ((_stem(word), 0), (X, 0))   # a number and a thousand that ends in a way we do not know
            out.append(_Token(start + a, start + b, word, items))
    return out


def _with_k(text: str, start: int, end: int, before: _Token | None, numbered: bool) -> tuple[Item, ...]:
    """K is a thousand only right after its number ("15K", "15 K"): never in "K.R. Road", "S.K. Silks" or "12 K, Gandhi Road"."""
    if not numbered or before is None or text[before.end:start].strip():
        return ()
    rest = text[end:]
    if re.match(r"\.\s?[^\W\d_](?:\.|\s|$)", rest):   # another initial follows
        return ()
    if before.end < start and re.match(r"\s*,?\s*[A-Z]", rest) and not re.match(r"\s*,?\s*(?:Rs|Rupees|INR|Only)\b", rest):   # "12 K Block", "12 K, Gandhi Road"
        return ()
    return ((T, 0),)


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
            rest_said = self.i < len(self.items)
            if rest_said:
                rest = self._below()
                if rest is None or not 0 < rest < 100000:
                    return None
                total += rest
            if rest_said and head is not None and head % 100:   # "1.5 thousand 500" is nobody's price
                return None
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
        elif (t.word in _CLEAR or t.items) and j > i:
            j += 1
        else:
            break
    return end


def _trim_count(run: list[_Token], tokens: list[_Token], end: int) -> tuple[list[_Token], int]:
    """The run without the number that follows the price and is not a part of it: what is counted ("15 thousand, two in stock", "14 thousand, ten percent off"), or another sum ("14 thousand, 500 less"). A small number that
    follows without a mark stays: "fifteen thousand fifty sarees" is fifteen thousand and fifty. Also the place where the reading goes on."""
    last = 1 + max(n for n, t in enumerate(run) if any(k == T for k, _ in t.items))   # right after the last thousand
    tail_at = next((n for n in range(last, len(run)) if run[n].items and run[n].items[0][0] in (U, D, H)), len(run))
    if tail_at == len(run):
        return run, end
    tail = run[tail_at:]
    marked = any(t.word == "," for t in run[last:tail_at])
    value = _value(_split_items(tail))
    if value is None:
        return run, end
    after = tokens[end] if end < len(tokens) else None
    follows = [t.word for t in tokens[end: end + 2]]
    other = any(w in _OTHER_SUM for w in follows)
    counted = after is not None and (after.word in _COUNTED or after.word in _NOT_MONEY)
    joined = last < tail_at
    if value >= 10000:   # a hundred or more: a part of the amount, unless the words after it say it is another sum
        return (run[:last], end - len(run) + tail_at) if other else (run, end)
    if _is_rupee(after):
        return run, end
    if joined and (value < 1000 and (marked or counted) or marked and counted):   # ("15 thousand, two in stock"; nobody says fifteen thousand and two that way)
        return run[:last], end - len(run) + tail_at
    if counted and not joined and tail[0].items[0][0] == D:   # "15 thousand 2 pieces"
        return run[:last], end - len(run) + tail_at
    return run, end


def _segments(run: list[_Token]) -> list[list[_Token]] | None:
    """The run cut into its amounts, each with at most one thousand ("15 thousand, 20 thousand"), or None when it is not clear where one ends and the next begins."""
    out: list[list[_Token]] = []
    at = 0
    places = [n for n, t in enumerate(run) if any(k == T for k, _ in t.items)]
    for here, following in zip(places, places[1:], strict=False):
        gap = run[here + 1: following]   # the rest of this amount, then the number of the next thousand
        if any(k in (U, D, H) for k, _ in run[following].items[:1]):   # the next one is one word ("ఇరవైవేలు"): all of the gap is this amount's
            out.append(run[at: following])
            at = following
            continue
        if len(gap) > 8:
            return None
        ways = [b for b in range(len(gap)) if gap[b].items and gap[b].items[0][0] not in (AND, A) and _under_thousand(gap[b:]) and _under_thousand(gap[:b], empty=True)]
        marked = [b for b in ways if b and (not gap[b - 1].items or gap[b - 1].items[0][0] == AND)]
        chosen = ways if len(ways) == 1 else marked[-1:]
        if not chosen:
            return None
        out.append(run[at: here + 1 + chosen[0]])
        at = here + 1 + chosen[0]
    out.append(run[at:])
    return out


def _under_thousand(tokens: list[_Token], *, empty: bool = False) -> bool:
    items = _split_items(tokens)
    while items and items[-1][0] == AND:
        items.pop()
    while items and items[0][0] == AND:
        items.pop(0)
    if not items:
        return empty
    value = _value(items)
    return value is not None and value < 100000


def _amounts(run: list[_Token], unit: int) -> list[int]:
    """The amounts of a run, in paise. More than one: several thousands, or both ends of a range ("15-20 thousand", "14 and 15 thousand"). UNKNOWN for what cannot be read whole."""
    segments = _segments(run)
    if segments is None:
        return [UNKNOWN]
    return [a for s in segments for a in _amount(s, unit)]


def _amount(run: list[_Token], unit: int) -> list[int]:
    items = _split_items(run)
    while items and items[-1][0] == AND:
        items.pop()
    parts: list[list[_Token]] = [[]]
    for t in run:
        if t.word in _CLEAR or t.items and t.items[0][0] == AND:
            parts.append([])
        elif t.items:
            parts[-1].append(t)
    parts = [p for p in parts if p]
    whole = _value(items)
    dashed = any(t.word in _DASHES for t in run)
    if whole is not None and not (dashed and len(parts) == 2 and all(_kinds(p) & {H, T} for p in parts)):   # ("5 hundred - 2 thousand" is a range, not 502 thousand)
        return [whole]
    values = [_value(_split_items(p)) for p in parts]
    if len(parts) != 2 or None in values or T not in _kinds(parts[1]):
        return [UNKNOWN]
    low, high = values[0] or 0, values[1] or 0
    if not _kinds(parts[0]) & {H, T}:
        low = _low_end(low, high, unit)
    return [low, high]


def _low_end(low: int, high: int, unit: int) -> int:
    """ "15 to 20 thousand": 15 stands for 15 thousand; "500 to 1 thousand": 500 is 500 rupees."""
    return low * unit if low * unit < high else low


# ---- halves and quarters before a hundred, a thousand or a lakh: "डेढ़ हजार" is 1,500, "साढ़े पंद्रह हजार" 15,500, "రెండున్నర వేలు" 2,500, "లక్షన్నర" 1,50,000, "ಒಂದೂವರೆ ಸಾವಿರ" 1,500, "one and a half thousand" 1,500
# (24 Dec 2026). Each is written out as a decimal before the reading starts, so "1.5 हजार" and "1.5 लाख" are read by the same rules as digits. A half before anything else stays as it is: a time, a length, or not clear.
_HALF_ALONE = {_fold(w): v for w, v in (("डेढ़", 150), ("डेड़", 150), ("ढाई", 250), ("ढाइ", 250), ("अढ़ाई", 250), ("सवा", 125), ("पौन", 75), ("पौना", 75), ("आधा", 50), ("आधे", 50), ("అర", 50), ("ಅರ್ಧ", 50), ("half", 50), ("quarter", 25), ("పావు", 25), ("ముప్పావు", 75), ("ముప్పాతిక", 75), ("ಕಾಲು", 25), ("ಮುಕ್ಕಾಲು", 75))}
_AFTER_ITS_NUMBER = {_fold(w): v for w, v in (("half", 50), ("quarter", 25), ("పావు", 25), ("ముప్పావు", 75), ("ಕಾಲು", 25), ("ಮುಕ್ಕಾಲು", 75))}   # "one and a quarter lakh", "ಒಂದು ಕಾಲು ಲಕ್ಷ"
_HALF_AND = {_fold(w): v for w, v in (("साढ़े", 50), ("साड़े", 50), ("सवा", 25), ("पौने", -25))}   # with the number after it
_FRACTIONS = {"½": 50, "¼": 25, "¾": 75}
_HALF_MARK = re.compile("half|quarter|[½¼¾]|న్నర|అర|పావు|పాతిక|ವರೆ|ಅರ್ಧ|ಕಾಲು|डे[ढड]|ढा[ईइ]|सा[ढड]|सवा|पौन|आध", re.IGNORECASE)


def _small_number(tokens: list[_Token], i: int) -> tuple[int, int]:
    """(1 to 99 in words or digits, in hundredths, how many tokens it takes), or (0, 0)."""
    if i >= len(tokens) or len(tokens[i].items) != 1 or tokens[i].items[0][0] not in (U, D):
        return 0, 0
    kind, n = tokens[i].items[0]
    if kind == D:
        return (n, 1) if n < 10000 and n % 100 == 0 else (0, 0)
    if n >= 20 and n % 10 == 0 and i + 1 < len(tokens) and len(tokens[i + 1].items) == 1 and tokens[i + 1].items[0][0] == U and tokens[i + 1].items[0][1] < 10:
        return (n + tokens[i + 1].items[0][1]) * 100, 2
    return n * 100, 1


def _half_word(word: str) -> int:
    """ "రెండున్నర", "ಒಂದೂವರೆ": the number and a half in one word, in hundredths, or 0."""
    if word.endswith("న్నర"):
        got = _WORDS.get(word.removesuffix("న్నర"))
    elif word.endswith("ವರೆ"):
        stem = word.removesuffix("ವರೆ")
        got = _WORDS.get(stem.rstrip("ೂು") + "ು")
    else:
        return 0
    return got[0][1] * 100 + 50 if got is not None and len(got) == 1 and got[0][0] == U else 0


def _of_a(tokens: list[_Token], i: int) -> int:
    """The place after "of a", "of one", "a" in "three quarters of a lakh", "half a lakh"."""
    if i < len(tokens) and tokens[i].word == "of":
        i += 1
        return i + 1 if i < len(tokens) and tokens[i].word in ("a", "an", "one") else i
    return i + 1 if i < len(tokens) and tokens[i].word in ("a", "an") else i


# "లక్షలో సగం", "एक लाख का आधा", "ಲಕ್ಷದ ಅರ್ಧ": a part of ONE lakh, the lakh said first
_PART_OF_A_LAKH = re.compile(r"(?:(లక్ష)లో|(लाख)\s{1,3}(?:का|के)|(ಲಕ್ಷ)ದ(?:ಲ್ಲಿ)?)\s{1,3}(సగం|పావు|ముప్పావు|ముప్పాతిక|आधा|आधे|चौथाई|ಅರ್ಧ|ಕಾಲು|ಮುಕ್ಕಾಲು)(?![\u0900-\u0dff])")
_PARTS = {"సగం": "0.50", "పావు": "0.25", "ముప్పావు": "0.75", "ముప్పాతిక": "0.75", "आधा": "0.50", "आधे": "0.50", "चौथाई": "0.25", "ಅರ್ಧ": "0.50", "ಕಾಲು": "0.25", "ಮುಕ್ಕಾಲು": "0.75"}


def _parts_of_a_lakh(text: str) -> str:
    out: list[str] = []
    at = 0
    for m in _PART_OF_A_LAKH.finditer(text):
        before = text[max(at, m.start() - 40): m.start()].split()
        first = _fold(before[-1]) if before else ""
        if first not in _ONE and (_WORDS.get(first) or first[:1].isdigit()):   # "दो लाख का आधा": only a part of ONE lakh is read here
            continue
        start = text.rindex(before[-1], 0, m.start()) if first in _ONE else m.start()
        out += [text[at:start], f" {_PARTS[m.group(4)]} {m.group(1) or m.group(2) or m.group(3)}"]
        at = m.end()
    return "".join([*out, text[at:]])


_ONE = _set("ఒక ఒక్క ఒకటి एक ಒಂದು")


def _half_at(tokens: list[_Token], i: int) -> tuple[int, int]:
    """(the value of the half that starts at i, in hundredths, the place after it), or (0, i)."""
    word = tokens[i].word
    glued = _half_word(word)
    if glued:
        return glued, i + 1
    if word in _HALF_AND:
        n, took = _small_number(tokens, i + 1)
        if n:
            return n + _HALF_AND[word], i + 1 + took
    if word in _HALF_ALONE:
        after = i + 1
        if word in ("half", "quarter"):
            after = _of_a(tokens, after)
        return _HALF_ALONE[word], after
    if word in _FRACTIONS:
        return _FRACTIONS[word], i + 1
    n, took = _small_number(tokens, i)
    if n:
        j = i + took
        if j < len(tokens) and tokens[j].word in _FRACTIONS:
            return n + _FRACTIONS[tokens[j].word], j + 1
        j += 1 if j < len(tokens) and tokens[j].word in ("and", "&") else 0
        j += 1 if j < len(tokens) and tokens[j].word == "a" else 0
        if j < len(tokens) and tokens[j].word in _AFTER_ITS_NUMBER:
            if n == 100 and j == i + took and j + 1 < len(tokens) and tokens[j + 1].word == "of":   # "one half of a lakh"
                return _AFTER_ITS_NUMBER[tokens[j].word], _of_a(tokens, j + 1)
            return n + _AFTER_ITS_NUMBER[tokens[j].word], j + 1
        if n == 300 and j < len(tokens) and tokens[j].word == "quarters":
            return 75, _of_a(tokens, j + 1)
    return 0, i


def _halves_written_out(text: str) -> str:
    text = _parts_of_a_lakh(text)
    if not _HALF_MARK.search(text):
        return text
    # "రెండున్నరవేలు", "ఒకటిన్నరలక్ష", "ಒಂದೂವರೆಸಾವಿರ": the scale written together with the half; "లక్షన్నర", "వెయ్యిన్నర": the half after ONE lakh, thousand or hundred
    text = _GLUED_SCALE.sub(lambda m: f"{m.group(1)} ", text)
    text = _HALF_AFTER_ONE.sub(lambda m: f"1.5 {m.group(1)}", text)
    text = _QUARTER_AFTER_ONE.sub(lambda m: f"1.25 {m.group(1)}", text)   # "లక్షంపావు"
    tokens = _tokens(text)
    out: list[str] = []
    at = i = 0
    while i < len(tokens):
        value, end = _half_at(tokens, i)
        if value and _scale_follows(tokens, end) and not (i and tokens[i - 1].items and tokens[i - 1].items[0][0] in (U, D)):   # ("दो ढाई हजार" is about two or two and a half: left as it is, so not read)
            whole, part = divmod(value, 100)
            out += [text[at: tokens[i].start], f"{whole}.{part:02d} "]
            at = tokens[end].start
            i = end
        else:
            i += 1
    return "".join([*out, text[at:]])


_GLUED_SCALE = re.compile("(న్నర|ವರೆ)(?=వేల|వంద|లక్ష|కోట|ಸಾವಿರ|ನೂರ|ಲಕ್ಷ)")
_HALF_AFTER_ONE = re.compile(r"(?<![\d\u0c00-\u0c7f])(?<!\d\s)(లక్ష|వెయ్యి|వంద)న్నర")
_QUARTER_AFTER_ONE = re.compile(r"(?<![\d\u0c00-\u0c7f])(?<!\d\s)(లక్ష|వెయ్యి)(?:ం|మ్)పావు")


def _scale_follows(tokens: list[_Token], i: int) -> bool:
    """Is a hundred, a thousand or a lakh next, or the high end of a range that has one ("डेढ़ से दो हजार")?"""
    if i < len(tokens) and tokens[i].word in _RANGE:
        i += 1
        i += 1 if i < len(tokens) and tokens[i].word in _RANGE else 0
        if i >= len(tokens):
            return False
        value, end = _half_at(tokens, i)
        i = end if value else i + _small_number(tokens, i)[1]
    return i < len(tokens) and (bool(tokens[i].items) and tokens[i].items[0][0] in (H, T, L) or bool(_stem(tokens[i].word)))


def read(text: str, *, price_context: bool = False) -> tuple[list[int], str]:
    """(the amounts said with a hundred or a thousand, in paise, UNKNOWN for one that cannot be read; the text without them). The rest of the text is for the older readers."""
    text = _halves_written_out(_latin_written_out(unicodedata.normalize("NFC", text)))
    tokens = _tokens(text)
    spelled = _spelled_digits(tokens)
    if spelled:
        text = _without(text, spelled)
        tokens = _tokens(text)
    priced = price_context or any((t.word + " ").startswith(_PRICE_WORD) for t in tokens)
    found: list[int] = [UNKNOWN] * len(spelled)
    gone: list[tuple[int, int]] = []
    i, last_end = 0, 0
    while i < len(tokens):
        t = tokens[i]
        if not t.items or t.items[0][0] in (AND, A):
            if not t.items and len(t.word) > 4 and t.word.endswith(_THOUSAND_TAIL) and (price_context or _rupee_side(tokens, i, 1)):
                found.append(UNKNOWN)   # a joined number we do not know
            i += 1
            continue
        end = _run_end(tokens, i)
        run = tokens[i:end]
        kinds = _kinds(run)
        if L in kinds or not (kinds & {H, T}):
            _without_scale(tokens, i, end, run, kinds, found, gone, price_context)
            i = end
            continue
        goes_on = end
        if T in kinds:
            run, goes_on = _trim_count(run, tokens, end)
            end = i + len(run)
        rupee = _rupee_side(tokens, i, -1) or _rupee_side(tokens, end - 1, 1)
        start, stop = tokens[i].start, tokens[end - 1].end
        if not rupee and _not_money(tokens, i, end, run, price_context, priced):
            gone.append((start, stop))
        elif T in kinds or rupee or price_context or _hundreds_as_a_price(tokens, i, end, run) or _per_unit(tokens, i, end, _value(_split_items(run)) or 0):
            unit = 1000 if T in kinds else 100
            values = _amounts(run, unit)
            near = _near(tokens, i, -1)
            if run[0].items[0][0] in (H, T) and _lone_is_unsure(run[0], near, tokens, i) or near is not None and (near.word in _HALVES or near.word.endswith(_HALF_TAILS)):
                values = [UNKNOWN]
            low = _low_before(tokens, i, last_end)
            if low is not None and values[0] != UNKNOWN:   # "15 నుంచి 20 వేలు", "from 14 up to 15 thousand", "14 / 15 thousand"
                n = _value(_split_items(tokens[low[0]: low[1]]))
                values = [UNKNOWN] if n is None else [_low_end(n, values[0], unit), *values]
                start = tokens[low[0]].start
            found += values
            gone.append((start, stop))
        last_end = end
        i = goes_on
    return found, _without(text, gone)


def parts(text: str, longest: int) -> list[str | None]:
    """A long text in parts of at most `longest` characters, cut after a sentence, else at a space; None for a stretch without either (no words: it cannot be read)."""
    out: list[str | None] = []
    at = 0
    while len(text) - at > longest:
        piece = text[at: at + longest]
        cut = max(piece.rfind(mark) for mark in (". ", "\n", "।", "? ", "! ")) + 1 or piece.rfind(" ") + 1
        if not cut:
            out.append(None)
            following = re.search(r"\s", text[at + longest:])
            at = at + longest + following.end() if following else len(text)
            continue
        out.append(piece[:cut])
        at += cut
    return [*out, text[at:]] if at < len(text) else out


def _low_before(tokens: list[_Token], i: int, floor: int) -> tuple[int, int] | None:
    """The bare number that is the low end of the range whose high end starts at i, as (first, end) places."""
    end = i
    while end > floor and i - end < 3 and tokens[end - 1].word in _RANGE:
        end -= 1
    if end == i:
        return None
    first = end
    while first > floor and tokens[first - 1].items and all(k in (U, D) for k, _ in tokens[first - 1].items):
        first -= 1
    return (first, end) if first < end else None


def _lone_is_unsure(head: _Token, near: _Token | None, tokens: list[_Token], i: int) -> bool:
    """A run that starts with "thousand" or "hundred" itself: is it surely ONE thousand?"""
    if near is not None and (near.word[0].isdigit() or near.items and near.items[0][0] in (U, D, H, T)):
        return True   # its number stands before it, cut off by a mark: "15 (thousand)", "**15** thousand"
    if head.word in _LONE_NEVER:
        return True
    previous = tokens[i - 1] if i else None
    if head.word in _LOAN_HUNDRED:   # "ఫిఫ్టీన్ హండ్రెడ్": an English number we do not know may stand before it
        return previous is not None and _is_word(previous) and previous.word not in _BEFORE_LONE and not _is_rupee(previous)
    if head.word in _ALWAYS_ONE or head.items[0][0] == H:
        return False
    return not (previous is None or previous.word in _BEFORE_LONE or _is_rupee(previous) or previous.word in _STOPS or not (previous.word[0].isalpha() or ord(previous.word[0]) > 0x8FF))


_THANKS = _set("thanks ధన్యవాదాలు धन्यवाद ಧನ್ಯವಾದಗಳು ಧನ್ಯವಾದ")
_WHOLLY = [_fold("ನೂರಕ್ಕೆ"), _fold("ನೂರು")]   # "a hundred out of a hundred"
_HUNDREDS_OF = _fold("ನೂರಾರು")   # also how 106 is written: a count when something is counted


def _not_money(tokens: list[_Token], i: int, end: int, run: list[_Token], price_context: bool, priced: bool) -> bool:
    after = tokens[end] if end < len(tokens) else None
    before = tokens[i - 1] if i else None
    value = _value(_split_items(run)) or 0
    if after is not None and after.word in _THANKS or [t.word for t in run] == _WHOLLY:
        return True
    if value == 10000 and (after is not None and after.word in _PERCENT or before is not None and before.word in _PERCENT_BEFORE):
        return True   # a hundred percent
    if run[-1].word == "k":
        if (after is not None and after.word in _GOLD or before is not None and before.word in _GOLD) and value in {k * 100000 for k in ((18, 22, 24) if priced else (9, 10, 14, 18, 20, 21, 22, 23, 24))}:
            return True
        if after is not None and after.word in _SCREEN and value in (400000, 800000):
            return True
    named = any((t.word + " ").startswith(_PRICE_WORD) for t in tokens) if priced else False
    if named:
        return False
    year = 190000 < value <= 203500 and value % 5000 and value % 10000 != 9900 and (before is not None and before.word in _YEAR_BEFORE or after is not None and after.word in _YEAR_AFTER)
    if price_context:   # right after a price question a thousand is money whatever follows, but a year such as 1987 and a counted hundred ("five hundred metres away") are not
        return bool(year) and value % 500 != 0 or not (_kinds(run) & {T}) and _is_counted(tokens, end, value, run)
    return bool(year) or _is_counted(tokens, end, value, run)


# sold by it, so "fifteen hundred metre" may be a price: only a count when the sentence is about a distance, a length or a weight
_PER_UNIT = tuple(_fold(w) for w in ("piece", "pcs", "pc", "set", "pair", "metre", "meter", "mtr", "m", "kg", "kilo", "yard", "పీస్", "పీసు", "మీటర్", "కిలో", "కేజీ", "पीस", "सेट", "मीटर", "किलो", "ಪೀಸ್", "ಸೆಟ್", "ಮೀಟರ್", "ಕಿಲೋ", "ಕೆಜಿ"))
_KILOMETRE = tuple(_fold(w) for w in ("కిలోమీ", "किलोमी", "ಕಿಲೋಮೀ"))
_MEASURED = tuple(_fold(w) for w in ("away", "distance", "from", "long", "length", "weigh", "wide", "దూర", "నుంచి", "నుండి", "పొడవ", "బరువు", "दूर", "लंब", "वजन", "ದೂರ", "ದಿಂದ", "ಉದ್ದ", "ತೂಕ"))
_HI_COUNTED = _set("ग्राम फीट फुट एकड़ गज लीटर घंटे घंटा मिनट दिन दिनों हफ्ते हफ्तों महीने महीनों साड़ियां साड़ियों डिजाइन डिजाइनें डिजाइनों रंग रंगों तरह मॉडल ऑर्डर धागे धागों कदम बुनकरों दुकानें दुकानों करघे करघों")   # whole words: "रंगीन" (colourful) is not a count
_MORE = _set("से ज्यादा अधिक ऊपर भी కంటే కన్నా ఎక్కువ పైగా ಕ್ಕಿಂತ ಗಿಂತ ಹೆಚ್ಚು ಅಧಿಕ plus and more than over happy loyal other different new fine small హ్యాపీ")
_ONE_MADE = _set("saree చీర साड़ी ಸೀರೆ")
_MADE = tuple(_fold(w) for w in ("weav", "wove", "నేస", "నేయ", "बुन", "ನೇಯ"))


def _is_counted(tokens: list[_Token], end: int, value: int, run: list[_Token]) -> bool:
    """Is it a count of something ("రెండు వేల చీరలు", "ಎರಡು ಸಾವಿರ ಸೀರೆಗಳಿವೆ", "आठ सौ ग्राम", "ten thousand happy customers"), never an amount? Only a round number: "fourteen thousand one piece" is a price and a count."""
    if value % 1000 and run[-1].items[-1][0] != D and run[-1].word != _HUNDREDS_OF:
        return False
    i = end
    while i < len(tokens) and i < end + 3 and tokens[i].word in _MORE:
        i += 1
    if i >= len(tokens):
        return False
    word = tokens[i].word
    if word in _NOT_MONEY:
        return True
    if word.startswith(_KILOMETRE):
        return True
    if word.startswith(_PER_UNIT):
        return any(t.word.startswith(_MEASURED) or t.word.endswith(_MEASURED) for t in tokens)
    if word in _ONE_MADE and i + 1 < len(tokens) and tokens[i + 1].word.startswith(_MADE):
        return True
    return word in _HI_COUNTED if "\u0900" <= word[0] <= "\u097f" else _counted(tokens[i])


# a round number that is no price: what stands right before it
_HAVE = _set("have has had having made make sold wove weave got did shipped delivered completed there దగ్గర पास ನಮ್ಮಲ್ಲಿ ಹತ್ತಿರ")
_OBLIQUE = _set("వందల నూట ನೂರ")   # "ఐదు వందల ...": more words follow


_FOR_IT = tuple(_fold(w) for w in ("ಕ್ಕೆ", "కు", "కి", "కే"))   # "ಒಂಬೈನೂರಕ್ಕೆ ಸಿಗುತ್ತದೆ", "తొమ్మిది వందలకు ఇస్తాం"


# ---- a price BY THE METRE, the kilo or the piece: "475 a metre", "475 मीटर के लगेंगे", "మీటరు 475 అండి", "ಮೀಟರ್‌ಗೆ 475 ಆಗುತ್ತೆ" (24 Dec 2026): always a price, whatever was asked, also in words. Never a length: "200 metres away", "100 मीटर आगे"
_BY_LENGTH = _set("metre meter mtr kg kilo yard మీటర్ మీటరు మీటరుకు మీటరుకి మీటర్‌కు మీటర్‌కి కిలో కిలోకు కిలోకి కేజీ కేజీకి मीटर किलो गज ಮೀಟರ್ ಮೀಟರ್‌ಗೆ ಮೀಟರಿಗೆ ಕಿಲೋ ಕಿಲೋಗೆ ಕೆಜಿ ಕೆಜಿಗೆ")
_BY_PIECE = _set("piece pc set pair saree sari blouse పీస్ పీసు పీస్‌కు పీస్‌కి పీసుకు పీసుకి పీస్ పీసుకి సెట్ సెట్‌కు సెట్‌కి पीस सेट ಪೀಸ್ ಪೀಸ್‌ಗೆ ಪೀಸಿಗೆ ಸೆಟ್ ಸೆಟ್‌ಗೆ")
_FOR_ONE = _set("మీటరుకు మీటరుకి మీటర్‌కు మీటర్‌కి కిలోకు కిలోకి కేజీకి పీస్‌కు పీస్‌కి పీసుకు పీసుకి సెట్‌కు సెట్‌కి ಮೀಟರ್‌ಗೆ ಮೀಟರಿಗೆ ಕಿಲೋಗೆ ಕೆಜಿಗೆ ಪೀಸ್‌ಗೆ ಪೀಸಿಗೆ ಸೆಟ್‌ಗೆ")
_EACH = _set("a an per each every one / ఒక ఒక్క ప్రతి एक प्रति हर ಒಂದು ಪ್ರತಿ")
_LINK = _set("is are at costs cost for it its s comes to will be just only about around from starts price rate : - = ధర రేటు సుమారు కేవలం का के की को में दाम रेट करीब सिर्फ ಬೆಲೆ ರೇಟ್ ಸುಮಾರು ಕೇವಲ")
_COSTS = tuple(_fold(w) for w in ("लग", "पड़", "मिल", "है", "होग", "दे", "అవు", "పడు", "ఉంటు", "ఉంది", "ಆಗ", "ಬೀಳ", "ಬರು", "ಇದೆ", "ಇರು"))


def _per_unit(tokens: list[_Token], i: int, end: int, value: int) -> bool:
    """Is the number tokens[i:end], worth `value` paise, the price of ONE metre, kilo or piece?"""
    def unit(n: int) -> bool:
        return 0 <= n < len(tokens) and (tokens[n].word in _BY_LENGTH and value >= 1000 or tokens[n].word in _BY_PIECE and value >= 10000)

    def word(n: int) -> str:
        return tokens[n].word if 0 <= n < len(tokens) else ""

    if not 1000 <= value <= 999_999_900:
        return False
    # after the number: "475 a metre", "475 for one metre", "475/metre", "475 का मीटर"
    n = end + 1 if word(end) in ("for", "का", "की", "में") else end
    if word(n) in _EACH and unit(n + 1) or n > end and word(end) != "for" and unit(n):
        return True
    if not unit(end) and not any(unit(n) for n in range(i - 5, i)):
        return False
    if any(t.word.startswith(_MEASURED) for t in tokens if t.word != "from") or any(t.word in _HOW_FAR for t in tokens):
        return False
    if unit(end):   # "475 మీటరుకి", "475 మీటరు అండి", "475 मीटर के लगेंगे"
        following = tokens[end + 1] if end + 1 < len(tokens) else None
        if word(end) in _FOR_ONE:
            return True
        if "\u0900" <= word(end)[0] <= "\u097f":
            return word(end + 1) in ("के", "का", "की") and word(end + 2).startswith(_COSTS[:3])
        return "\u0c00" <= word(end)[0] <= "\u0c7f" and following is not None and (following.word in _STOPS or following.word in ("అండి", "అండీ"))
    # before it: "one metre is 475", "మీటరు 475 అండి", "मीटर का 475 है"
    n = i - 1
    while n >= max(0, i - 4) and tokens[n].word in _LINK:
        n -= 1
    if not unit(n) or tokens[n].word[0].isascii() and n > 0 and word(n - 1) not in _EACH and tokens[n - 1].word not in _STOPS:
        return False
    after = tokens[end] if end < len(tokens) else None
    return after is None or not _is_word(after) or _ends_a_price(after) or after.word.startswith(_COSTS)


_HOW_FAR = _set("ahead behind आगे पीछे ముందు వెనక ಮುಂದೆ ಹಿಂದೆ")


# ---- digits said one by one beside a rupee word: "one four zero zero zero rupees", "ఒకటి నాలుగు సున్నా సున్నా సున్నా రూపాయలు" (24 Dec 2026). No amount is read out of them: it is not clear, so it is not said
_ZERO = _set("zero zeros zeroes సున్నా సున్న జీరో शून्य जीरो सिफर ಸೊನ್ನೆ ಶೂನ್ಯ ಝೀರೋ ಜೀರೋ 0")
_TIMES = _set("double triple డబుల్ ట్రిపుల్ डबल ट्रिपल ಡಬಲ್ ಟ್ರಿಪಲ್")


def _spelled_digits(tokens: list[_Token]) -> list[tuple[int, int]]:
    """Where in the text an amount is spelled digit by digit."""
    gone: list[tuple[int, int]] = []
    i = 0
    while i < len(tokens):
        j, members, zeros, single, marked = i, 0, 0, True, False
        while j < len(tokens):
            t = tokens[j]
            zero = t.word in _ZERO
            if zero or t.word in _TIMES or t.items and all(k in (U, D) for k, _ in t.items):
                members += 1
                zeros += zero
                single = single and (zero or t.word in _TIMES or len(t.items) == 1 and (t.items[0][0] == U and t.items[0][1] < 10 or len(t.word) == 1))
            elif t.word in _CLEAR and members and j + 1 < len(tokens) and (tokens[j + 1].items or tokens[j + 1].word in _ZERO):
                marked = marked or t.word == ","
            else:
                break
            j += 1
        if members and (single and members >= 3 or zeros and members >= 2 and not marked) and (_rupee_side(tokens, i, -1) or _rupee_side(tokens, j - 1, 1)):
            gone.append((tokens[i].start, tokens[j - 1].end))
        i = max(j, i + 1)
    return gone


def _hundreds_as_a_price(tokens: list[_Token], i: int, end: int, run: list[_Token]) -> bool:
    """ "తొమ్మిది వందలు అవుతుంది.", "नौ सौ में मिलेगी।", "nine hundred only", "five hundred off": hundreds without a rupee word, standing where a price stands."""
    if run[0].word in _LOAN_HUNDRED and _lone_is_unsure(run[0], None, tokens, i):
        return True   # "ఫిఫ్టీన్ హండ్రెడ్ ఫిఫ్టీ": not clear
    value = _value(_split_items(run))
    if value is None or value <= 10000 or any(t.word in _HAVE for t in tokens[max(0, i - 3): i]):
        return False
    after = tokens[end] if end < len(tokens) else None
    if after is None:
        return False   # the piece ends inside the sentence: what follows is not known
    if after.word in _OTHER_SUM:
        return True
    if run[-1].word in _OBLIQUE:
        return False
    if after.word in _STOPS or after.word == ",":
        return True
    if not _ends_a_price(after) and not (run[-1].word.endswith(_FOR_IT) and not _counted(after)):
        return False
    return not any(_counted(t) or t.word.startswith(_LIMIT_AFTER) for t in tokens[end + 1: end + 4])


def _is_word(t: _Token) -> bool:
    return t.word[0].isalnum() or t.word not in _STOPS and ord(t.word[0]) > 0x8FF


def _legacy_word(t: _Token) -> bool:
    """Does fact_pack.word_amounts_paise know this word (Telugu and English, not written together)?"""
    from app.telephony.fact_pack import _is_number_word

    return not t.items or _is_number_word(t.word)


def _with_a_lakh(run: list[_Token]) -> int | None:
    """ "एक लाख पचास हजार", "లక్షా యాభై వేలు", "one lakh and fifty thousand", in paise: one lakh word, a number before it or none (one lakh), and what is below a lakh after it. None when it is anything else."""
    places = [n for n, t in enumerate(run) if any(k == L for k, _ in t.items)]
    if len(places) != 1 or any(not t.items for t in run) or run[places[0]].word.startswith(_CRORE):
        return None
    head, tail = _split_items(run[: places[0]]), _split_items(run[places[0] + 1:])
    if tail and tail[0][0] == AND:
        tail = tail[1:]
    before = 100 if not head or [k for k, _ in head] == [A] else _value(head)
    after = _value(tail)
    if before is None or after is None or not 0 < before < 10000 or before % 100 or not 0 < after < 10_000_000:
        return None
    return before * 100_000 + after


def _lakh_and_tens(run: list[_Token]) -> int | None:
    """ "లక్షా పాతిక", "एक लाख पच्चीस": one lakh and twenty-five THOUSAND, in paise (nobody says 1,00,025 that way). None when it is anything else."""
    places = [n for n, t in enumerate(run) if any(k == L for k, _ in t.items)]
    if len(places) != 1 or any(not t.items for t in run) or run[places[0]].word.startswith(_CRORE):
        return None
    head, tail = _split_items(run[: places[0]]), _split_items(run[places[0] + 1:])
    before = 100 if not head or [k for k, _ in head] == [A] else _value(head)
    after = _value(tail) if tail else None
    if before is None or after is None or not 0 < before < 10000 or before % 100 or not 1000 <= after < 10000 or after % 100:
        return None
    return before * 100_000 + after * 1000


_CRORE = tuple(_fold(w) for w in ("crore", "करोड़", "ಕೋಟಿ", "కోట్ల", "కోటి"))


def _without_scale(tokens: list[_Token], i: int, end: int, run: list[_Token], kinds: set[str], found: list[int], gone: list[tuple[int, int]], price_context: bool) -> None:
    """A run without a hundred or a thousand, or with a lakh. Lakh and crore are the older readers' (they block what they cannot read whole); only a lakh AND a thousand together in a form they do not know is said here.
    Small numbers in Hindi, Kannada or joined Telugu words count beside a rupee word ("पचास रुपये"), as the Telugu and English ones do there."""
    if L in kinds:
        rupee = _rupee_side(tokens, i, -1) or _rupee_side(tokens, end - 1, 1)
        if not rupee and not price_context and end < len(tokens) and (tokens[end].word in _NOT_MONEY or tokens[end].word in _HI_COUNTED) and not any((t.word + " ").startswith(_PRICE_WORD) for t in tokens):
            gone.append((run[0].start, run[-1].end))   # "one lakh customers"
        elif kinds & {H, T}:
            value = _with_a_lakh(run)
            if value is not None:
                found.append(value)
                gone.append((run[0].start, run[-1].end))
            elif not all(_legacy_word(t) for t in run):
                found.append(UNKNOWN)
        else:
            value = _lakh_and_tens(run)
            if value is not None and not (end < len(tokens) and (_counted(tokens[end]) or tokens[end].word in _COUNTED)):
                found.append(UNKNOWN if rupee else value)   # "one lakh twenty five rupees": 1,25,000 or 1,00,025
                gone.append((run[0].start, run[-1].end))
        return
    start = i
    while start < end and (not tokens[start].items or tokens[start].items[0][0] in (D, AND, A)):
        start += 1
    words = tokens[start:end]
    if not words:
        return
    value = _value(_split_items(words))
    rupee = _rupee_side(tokens, start, -1) or _rupee_side(tokens, end - 1, 1)
    if not (_per_unit(tokens, start, end, value or 0) if not rupee else not all(_legacy_word(t) for t in words)):
        return
    found.append(UNKNOWN if value is None else value)
    gone.append((words[0].start, words[-1].end))


def _without(text: str, gone: list[tuple[int, int]]) -> str:
    out: list[str] = []
    at = 0
    for a, b in gone:
        out += [text[at:a], " ; "]
        at = max(at, b)
    return "".join([*out, text[at:]])


# ---- a BARE number that is a price: "The saree is 14,000", "14000 అండి" (24 Dec 2026). No rupee word and no thousand word stands beside it, so it is an amount only when something else says so.
# Two ways in. A CUE (the caller just asked a price, or the sentence holds a price word or the name of one of the shop's own items): any plain number from 100 up. No cue: only a number written with a comma, and only where a
# price stands (at the end, or before a word like "for", "అండి", "है"). Then everything that has another meaning is taken out: a unit or a counted thing after it, "design", "pin", "call" or "size" before it, years, times,
# phone groups, "under 14,000". A number the owner's own notes, answers, hours or address hold is not checked: the assistant did not make it up.
# right before the number
_LABEL = _set("no # num nr number code design model item order bill invoice receipt room flat plot door shop road street size count page id lot batch sku denier year since until till "
                   "నంబర్ నెంబర్ నెం కోడ్ డిజైన్ మోడల్ ఆర్డర్ బిల్ సైజ్ సైజు రూమ్ ఫ్లాట్ డోర్ నంబరు नंबर नम्बर कोड डिजाइन मॉडल ऑर्डर बिल साइज रूम सन साल वर्ष ನಂಬರ್ ನಂ ಕೋಡ್ ಡಿಸೈನ್ ಮಾಡೆಲ್ ಆರ್ಡರ್ ಬಿಲ್ ಸೈಜ್ ರೂಮ್ ವರ್ಷ ಇಸವಿ")
_NUMBER_WORD = _set("number code token batch bus train ticket gate stall platform complaint counter survey highway nh sh password నంబర్ నెంబర్ కోడ్ టోకెన్ బ్యాచ్ బస్సు బస్ ట్రైన్ రైలు స్టాల్ గేట్ సర్వే नंबर नम्बर कोड टोकन बैच बस ट्रेन स्टॉल गेट सर्वे ನಂಬರ್ ಕೋಡ್ ಟೋಕನ್ ಬ್ಯಾಚ್ ಬಸ್ ರೈಲು ಸ್ಟಾಲ್ ಗೇಟ್ ಸರ್ವೆ")   # "your order number is 10452"
_MONTH = tuple(_fold(w) for w in ("january", "february", "march", "april", "june", "july", "august", "september", "october", "november", "december", "జనవరి", "ఫిబ్రవరి", "మార్చి", "ఏప్రిల్", "మే", "జూన్", "జులై", "జూలై", "ఆగస్ట", "సెప్టెంబర్", "అక్టోబర్", "నవంబర్", "డిసెంబర్",
                                  "जनवरी", "फरवरी", "मार्च", "अप्रैल", "मई", "जून", "जुलाई", "अगस्त", "सितंबर", "अक्टूबर", "नवंबर", "दिसंबर", "ಜನವರಿ", "ಫೆಬ್ರವರಿ", "ಮಾರ್ಚ್", "ಏಪ್ರಿಲ್", "ಮೇ", "ಜೂನ್", "ಜುಲೈ", "ಆಗಸ್ಟ್", "ಸೆಪ್ಟೆಂಬರ್", "ಅಕ್ಟೋಬರ್", "ನವೆಂಬರ್", "ಡಿಸೆಂಬರ್"))   # beside a year
# anywhere in the four words before it
_REACH = _set("pin pincode zip call dial phone whatsapp mobile contact gst gstin hsn licence license registration helpline extension otp పిన్ పిన్‌కోడ్ ఫోన్ కాల్ వాట్సాప్ మొబైల్ पिन पिनकोड फोन कॉल व्हाट्सएप मोबाइल ಪಿನ್ ಪಿನ್‌ಕೋಡ್ ಫೋನ್ ಕರೆ ಕಾಲ್ ವಾಟ್ಸಾಪ್ ಮೊಬೈಲ್")
# a limit, not a price ("sarees under 14,000"): before it in English, after it in the Indian languages
_LIMIT_BEFORE = _set("under below within above over upto beyond budget than")
_LIMIT_AFTER = tuple(_fold(w) for w in ("లోపు", "లోపల", "పైన", "దాటి", "కంటే", "కన్నా", "అంతకన్నా", "లోపే", "के अंदर", "अंदर", "ऊपर", "नीचे", "ಒಳಗೆ", "ಮೇಲೆ", "ಕ್ಕಿಂತ"))
_YEAR_NEXT = _set("లో నుంచి నుండి నాటి సంవత్సరం में से तक का ರಲ್ಲಿ ರಿಂದ ನೇ")
_YEAR_PREV = _set("in since from year by till until before after సన్ सन साल वर्ष ವರ್ಷ ಇಸವಿ")
# after the number: a unit or something that is counted. One saree is not a count ("a 14,000 saree"), several are ("12,000 sarees")
_UNIT_WORDS = _set("g gm gms gram grams kg kgs m mtr mtrs cm mm inch inches ft feet foot sft sqft acre acres cent cents yard yards ml l litre litres watt watts w v volt volts gb mb tb mah rpm hp cc bhk am pm hrs hr hour hours min mins minute minutes second seconds "
                        "day days week weeks month months pieces pcs pc sets pairs sarees saris blouses colours colors designs models varieties types kinds threads weaves motifs butis stitches buttons looms items products orders shops branches stores rooms seats beds flats plots plants bags boxes tonnes tons "
                        "reviews ratings stars likes views subscribers families guests thread weight denier tc gsm nd rd th st percent points")
_UNIT_STARTS = tuple(_fold(w) for w in ("గ్రా", "కిలో", "కేజీ", "మీటర్", "సెంటీ", "అడుగు", "ఎకర", "సెంట్", "గజా", "గజం", "చదరపు", "లీటర్", "గంట", "నిమిష", "రోజు", "వారా", "నెల", "పీస్", "పీసు", "చీరలు", "చీరల", "డిజైన్", "రంగు", "రకా", "మోడల్", "వెరైటీ", "మగ్గా", "పోగు", "దారా", "ఆర్డర్", "షాపు", "బ్రాంచ్", "సీట్", "రూమ్",
                                         "ग्राम", "किलो", "मीटर", "सेंटी", "फीट", "फुट", "एकड़", "गज", "वर्ग", "लीटर", "घंट", "बजे", "मिनट", "दिन", "हफ्त", "महीन", "पीस", "साड़ियां", "साड़ियों", "डिजाइन", "रंग", "तरह", "मॉडल", "वैरायटी", "करघ", "धाग", "ऑर्डर", "दुकान", "शाखा", "सीट", "कमर",
                                         "ಗ್ರಾಂ", "ಕೆಜಿ", "ಕಿಲೋ", "ಮೀಟರ್", "ಅಡಿ", "ಎಕರೆ", "ಚದರ", "ಲೀಟರ್", "ಗಂಟೆ", "ನಿಮಿಷ", "ದಿನ", "ವಾರ", "ತಿಂಗಳ", "ಪೀಸ್", "ಸೀರೆಗಳ", "ಸೀರೆಗಳು", "ಡಿಸೈನ್", "ಬಣ್ಣ", "ಬಗೆ", "ಮಾಡೆಲ್", "ಮಗ್ಗ", "ದಾರ", "ಆರ್ಡರ್", "ಅಂಗಡಿ", "ಶಾಖೆ", "ಸೀಟ್"))
# after a price that stands alone; without a cue the number must be followed by one of these, by a mark, or by nothing
_PRICE_NEXT = _set("ka ki ke hai mein andi only for per each and but plus with including inclusive to or ji now today is flat net అండి అండీ మాత్రమే మాత్రం కి కు కే పడుతుంది అవుతుంది ఉంటుంది ఉంది దాకా వరకు నుంచి నుండి మరియు है हैं में का की के होगा होगी रहेगी रहेगा जी मात्र सिर्फ और से लगेगा लगेंगे पड़ेगी पड़ेगा "
                        "ಮಾತ್ರ ಅಷ್ಟೇ ಆಗುತ್ತದೆ ಆಗುತ್ತೆ ಇದೆ ಗೆ ಕ್ಕೆ ಮತ್ತು ರಿಂದ ಬರುತ್ತದೆ ಬೀಳುತ್ತದೆ")
_COMMA_NUMBER = re.compile(r"\d{1,2}(?:,\d{2})*,\d{3}|\d{1,3}(?:,\d{3})+")


def numbers_in(text: str) -> frozenset[int]:
    """Every whole number from 100 up in a text, as a number (the owner's own: notes, answers, hours, address)."""
    return frozenset(n for n in (int(m.group(0).replace(",", "")[:12] or 0) for m in re.finditer(r"\d[\d,]*", text)) if n >= 100)


def bare_paise(text: str, *, price_context: bool = False, names: frozenset[str] = frozenset(), known: frozenset[int] = frozenset()) -> list[int]:
    """The bare numbers of a sentence that are said as a price, in paise. `names`: the shop's own items, casefolded; `known`: numbers the owner wrote."""
    if not any(c.isdigit() for c in text):
        return []
    if len(text) > 2000:
        return [a for part in parts(text, 2000) if part is not None for a in bare_paise(part, price_context=price_context, names=names, known=known)]
    _, text = read(text, price_context=price_context)
    low = " ".join(text.split())
    beside = False
    for name in sorted((n for n in names if len(n) >= 4 and n in low.casefold()), key=len, reverse=True):
        beside = True
        if any(c.isdigit() for c in name):   # "Design 1204 saree": the number is the item's own
            low = re.sub(re.escape(name), " ; ", low, flags=re.IGNORECASE)
    tokens = _tokens(low)
    cue = price_context or beside or any((t.word + " ").startswith(_PRICE_WORD) for t in tokens)
    found: list[int] = []
    for i, t in enumerate(tokens):
        if not t.items or t.items[0][0] != D:
            continue
        paise = t.items[0][1]
        if (i == 0 or not tokens[i - 1].items) and _per_unit(tokens, i, i + 1, paise):
            found += [] if paise // 100 in known else [paise]
            low_end = tokens[i - 2].items if i > 1 and tokens[i - 1].word in _RANGE else ()
            if low_end and low_end[0][0] == D and 1000 <= low_end[0][1] < paise and low_end[0][1] // 100 not in known:   # "450 to 475 a metre"
                found.append(low_end[0][1])
            continue
        if "." in t.word:
            continue
        comma = "," in t.word
        if comma and not _COMMA_NUMBER.fullmatch(t.word):
            continue
        value = int(t.word.replace(",", "")[:12])
        if value < 100 or value > 9_999_999 or value in known:
            continue
        if not comma and not cue and (value < 1000 or value % 50 or 1900 <= value <= 2099 or _named_or_had(tokens, i)):
            continue   # nothing says it is a price: only a round number that stands where a price stands (24 Dec 2026)
        if _is_price(low, tokens, i, value, comma, cue, price_context):
            found.append(value * 100)
    return found


# without a price question these name a number or say how many there are ("your booking is 10450", "we have 14000")
_NAMES_IT = _set("booking reference ref count order token account house ward roll serial thread member బుకింగ్ రిఫరెన్స్ రెఫరెన్స్ ఆర్డర్ ఇంటి అకౌంట్ కౌంట్ मकान बुकिंग रेफरेंस रेफरन्स ऑर्डर अकाउंट काउंट खाता ಬುಕಿಂಗ್ ರೆಫರೆನ್ಸ್ ಆರ್ಡರ್ ಮನೆ ಅಕೌಂಟ್ ಕೌಂಟ್")


# ---- a call whose AI employee may not state a price (25 Dec 2026): every number that can be one counts, also a small one ("Tea is 20.") and one beside a fee word. Read only then: with prices on nothing here is asked
FEE_WORDS = re.compile(r"\bfees?\b|\bemis?\b|\bcharges?\b|ఫీజు|ఫీజ్|ఫీస్|ఛార్జ|చార్జ|फ़ीस|फीस|फ़ीस|शुल्क|चार्ज|ಫೀಸ್|ಫೀಸು|ಫೀಜು|ಶುಲ್ಕ|ಚಾರ್ಜ್", re.IGNORECASE)
# with prices off a number is a price UNLESS it is one of the known kinds below (review, 25 Dec 2026: "It starts from 400 onwards", "You pay 400 when you come" got out while only some next words made a price)
_NAMED_BY = _set("class classes grade grades standard std nursery lkg ukg room floor door house flat plot shop no number phone mobile order booking token batch section route bus platform gate lane street road blocks block sector page step part level age ages aged "
                 "counter extension version size capacity strength quantity minimum rating score code pin pincode "
                 "తరగతి తరగతులు క్లాస్ క్లాసులు రూమ్ ఫ్లోర్ నంబర్ ఆర్డర్ బ్యాచ్ కక్ష్య సైజు సైజ్ कक्षा कक्षाएं कक्षाएँ क्लास रूम कमरा नंबर ऑर्डर बैच मंजिल साइज ತರಗತಿ ತರಗತಿಗಳು ಕ್ಲಾಸ್ ರೂಮ್ ನಂಬರ್ ಆರ್ಡರ್ ಬ್ಯಾಚ್ ಮಹಡಿ ಸೈಜ್")
_IS = _set("is are was : = of about around upto up హై है हैं")   # "batch size is 30", "ages: 5"
_JOINS = _set("to and - – — or till until నుంచి నుండి వరకు మరియు లేదా से और या तक ರಿಂದ ಇಂದ ಮತ್ತು ವರೆಗೆ")   # "10 to 6", "5 to 7 days": both numbers are of one kind
_BEFORE_A_YEAR = _set("in since from year established founded batch session until till by of sinc")
_THINGS = _set("km kms kilometre kilometres kilometer kilometers part parts instalment instalments installment installments person people patient patients doctor doctors staff minutes min mins feet mg "
               "భాగాలు కాపీలు ఫోటోలు డాక్టర్లు టీచర్లు పిల్లలు विद्यार्थी डॉक्टर टीचर किस्तों किस्त कॉपी फोटो ಡಾಕ್ಟರ್ ಟೀಚರ್ ಕಂತು ಕಂತುಗಳು ಫೋಟೋ ವಿದ್ಯಾರ್ಥಿಗಳು")
_NO_PLURAL = _set("rupees bucks onwards towards upwards always plus less this thus as is was has does depends includes covers starts begins goes comes gets costs applies means works makes needs takes becomes stays remains varies besides perhaps "
                  "yes ours yours its his hers theirs unless across discounts charges fees taxes extras paise")
_OPENING = re.compile(r"\bopen|\bclos|\btimings?\b|\bhours?\b|\blunch\b|\bbreak\b|\bcome\b|\bbetween\b|\bmorning|\bevening|\bvisit|day\b|days\b|\bweekend|తెరి|ఓపెన్|టైమ్|గంట|వారం|खुल|बंद|समय|बजे|वार\b|ತೆರೆ|ಓಪನ್|ಸಮಯ|ಗಂಟೆ|ವಾರ", re.IGNORECASE)


# "2 chicken biryani, 1 chocolate cake": so many of a thing. A recogniser that writes counts as digits (26 Dec 2026) must not make them prices
_COUNTED_THING = tuple(_fold(w) for w in (
    "biryani", "biriyani", "cake", "cupcake", "plate", "parcel", "meal", "thali", "idli", "dosa", "roti", "naan", "pizza", "burger", "tikka", "saree", "sari", "blouse", "lehenga", "kurti", "dress", "shirt", "piece", "packet", "box", "bottle", "ticket",
    "బిర్యానీ", "బిరియాని", "కేక్", "ప్లేట్", "పార్సెల్", "పార్సల్", "మీల్స్", "ఇడ్లీ", "దోశ", "రోటీ", "టిక్కా", "చీర", "సారీ", "శారీ", "బ్లౌజ్", "పీస్", "ప్యాకెట్", "బాక్స్", "బాటిల్",
    "बिरयानी", "बिरियानी", "केक", "प्लेट", "पार्सल", "थाली", "इडली", "डोसा", "रोटी", "टिक्का", "साड़ी", "साड़िय", "ब्लाउज", "पीस", "पैकेट", "डिब्ब", "बोतल",
    "ಬಿರಿಯಾನಿ", "ಬಿರ್ಯಾನಿ", "ಕೇಕ್", "ಪ್ಲೇಟ್", "ಪಾರ್ಸೆಲ್", "ಊಟ", "ಇಡ್ಲಿ", "ದೋಸೆ", "ರೊಟ್ಟಿ", "ಟಿಕ್ಕಾ", "ಸೀರೆ", "ಸಾರೀ", "ಬ್ಲೌಸ್", "ಪೀಸ್", "ಪ್ಯಾಕೆಟ್", "ಬಾಕ್ಸ್", "ಬಾಟಲ್"))
# what may stand before a count: the beginning, "and", who wants it. After anything else ("tea 20", "for 90", "is 15") the number stays a price
_BEFORE_A_COUNT = _set("and plus also with want need give send order ordered noted note book me us have oka one then ok okay yes so your my the మరియు నాకు మాకు మీకు ఇంకా అండి అండీ సరే మీ और मुझे हमें आपको मुझको जी हाँ आपके ಮತ್ತು ನನಗೆ ನಮಗೆ ನಿಮಗೆ ಸರಿ ನಿಮ್ಮ")


def _so_many_of(text: str, tokens: list[_Token], i: int, end: int, names: Collection[str]) -> bool:
    """A number up to twelve in digits, right before an item of the shop (`names`, casefolded) or a thing that is counted, with at most two describing words between ("1 red velvet cake")."""
    if end != i + 1 or not tokens[i].word.isdigit() or not 0 < int(tokens[i].word) <= 12 or end == len(tokens):
        return False
    before = tokens[i - 1] if i else None
    if before is not None and before.word == ",":
        if i >= 2 and tokens[i - 2].items:
            return False   # "tea 10, 20 biryani": a list of prices
    elif before is not None and before.word not in _STOPS and before.word not in _BEFORE_A_COUNT:
        return False
    if any(rest.startswith(name) and not rest[len(name):][:1].isalnum() for rest in [" ".join(text[tokens[end].start:].split()).casefold()] for name in names if len(name) >= 3 and not name[0].isdigit()):
        return True
    for t in tokens[end:end + 3]:
        if t.word.startswith(_COUNTED_THING):
            return True
        if t.items or not t.word[0].isalpha() or len(t.word) < 3 or t.word in _PRICE_NEXT or t.word in _NOT_MONEY or t.word in _BEFORE_A_COUNT or (t.word + " ").startswith(_PRICE_WORD) or t.word in ("rupees", "rupee", "off", "less"):
            return False
    return False


def possible_prices(text: str, *, asked: bool, counts: bool = False, names: Collection[str] = ()) -> list[int]:
    """The numbers of a sentence (its clock times taken out) that may be a price, in paise: every number that is not a phone number, a date, a year, a time, a count with its unit, a class, a room, an order or a percentage. `asked`: a price
    was asked, or a note is cleaned; without that only in a sentence with a price or fee word.
    `counts`: "2 chicken biryani" is so many of a thing (a text that is cleaned; never what a call says, where a caller may just have asked for the price: "10 plate" is one then)."""
    if len(text) > 2000:
        return [a for part in parts(text, 2000) if part is not None for a in possible_prices(part, asked=asked, counts=counts, names=names)]
    text = " ".join(text.split())
    tokens = _tokens(text)
    cue = FEE_WORDS.search(text) is not None or any((t.word + " ").startswith(_PRICE_WORD) for t in tokens)
    if not cue and not asked:
        return []
    found: list[tuple[int, int, bool, int]] = []   # (first token, the one after the last, of a known kind?, paise)
    i = 0
    while i < len(tokens):
        if not tokens[i].items or tokens[i].items[0][0] in (AND, A):
            i += 1
            continue
        end = i + 1
        while end < len(tokens) and tokens[end].items and tokens[end].items[0][0] not in (AND, A):
            end += 1
        value = _value(_split_items(tokens[i:end]))   # (in paise)
        if any(c.isdigit() for c in text_of(tokens[i:end])) or value is None or value >= 1000:   # (not "this one", "both the two")
            found.append((i, end, _known_kind(text, tokens, i, end, value), UNKNOWN if value is None else value))
        i = end
    known = [k for _, _, k, _ in found]
    for n in range(1, len(found)):   # "5 to 7 days", "10 to 6 on Monday", "14-2-120"
        (first, stop, _, one), (then, _, _, two) = found[n - 1], found[n]
        if then - stop == 1 and tokens[stop].word in _JOINS:
            hours = max(one, two) <= 1200 and min(one, two) > 0 and not cue and _OPENING.search(text) is not None
            if known[n - 1] and (tokens[stop].word == "-" or not cue or first and tokens[first - 1].word in _NAMED_BY) or known[n] or hours:
                known[n - 1] = known[n] = True
    # (a count says nothing about the number beside it: "The cake is 99 and 2 biryani")
    return [value for (first, stop, _, value), k in zip(found, known, strict=True) if not k and not (counts and not cue and _so_many_of(text, tokens, first, stop, names))]


def _known_kind(text: str, tokens: list[_Token], i: int, end: int, value: int | None) -> bool:
    digits = text_of(tokens[i:end])
    before, after = tokens[i - 1] if i else None, tokens[end] if end < len(tokens) else None
    if sum(c.isdigit() for c in digits) >= 7 and "," not in digits:
        return True   # a phone number
    if tokens[i].start and text[tokens[i].start - 1].isalpha() and tokens[i].word.isascii() or after is not None and after.start == tokens[end - 1].end and after.word.isascii() and after.word.isalpha() and len(after.word) > 2 and any(c.isdigit() for c in digits):
        return True   # a part of a code: "37ABCDE1234F1Z5"
    j = i - 1
    while j >= 0 and j >= i - 2 and tokens[j].word in _IS:
        j -= 1
    if j >= 0 and tokens[j].word in _NAMED_BY and (j == i - 1 or tokens[j].word in _SIZES):
        return True   # "class 5", "room 204", "batch size is 30"
    if i >= 2 and tokens[i - 1].word in _JOINS and tokens[i - 2].word in _NAMED_BY:
        return True   # "nursery to 10"
    if before is not None and before.word.startswith(_MONTH) or after is not None and (after.word.startswith(_MONTH) or after.word in _PERCENT or after.word in _THINGS or _counted(after)):
        return True   # "15 June", "50 percent", "40 seats", "the 10th"
    if after is not None and after.start > tokens[end - 1].end and after.word.isascii() and after.word.isalpha() and len(after.word) > 3 and after.word.endswith("s") and after.word not in _NO_PLURAL:
        return True   # "2 photos", "10 classes"
    return value is not None and 190000 <= value <= 209900 and before is not None and before.word in _BEFORE_A_YEAR and "," not in digits and "." not in digits   # "since 1998"


_SIZES = _set("size capacity strength quantity minimum order rating score ages age classes code సైజు సైజ్ साइज ಸೈಜ್")


def text_of(run: list[_Token]) -> str:
    return " ".join(t.word for t in run)


def _named_or_had(tokens: list[_Token], i: int) -> bool:
    return any(t.word in _NAMES_IT for t in tokens[max(0, i - 3): i]) or any(t.word in _HAVE for t in tokens[max(0, i - 1): i])


def _ends_a_price(t: _Token) -> bool:
    """A word that follows a price and says nothing about it; a title is one too ("14000 only", "14000" and a title)."""
    from app.agents.register.address import gendered_words

    return t.word in _PRICE_NEXT or bool(gendered_words(t.word))


def _counted(t: _Token) -> bool:
    return t.word in _UNIT_WORDS or t.word in _NOT_MONEY or t.word.startswith(_UNIT_STARTS)


def _is_price(text: str, tokens: list[_Token], i: int, value: int, comma: bool, cue: bool, asked: bool) -> bool:
    t = tokens[i]
    left, right = text[: t.start][-2:], text[t.end:][:2]
    if left[-1:] and (left[-1].isalpha() and left[-1].isascii() or left[-1] in "#+_" or left[-1] in "-/:." and left[:1].strip() and len(left) == 2 and (left[0].isalnum() and not (comma and left[0].isdigit()))):
        return False   # KS1204, A-1204, 12/1204, 10:300, +91...
    if right[:1] and (right[0].isalpha() and right[0].isascii() or right[0] in "%_" or right[0] in "/:-." and right[1:2].isdigit() and not (comma and right[0] == "-")):
        return False   # 500gm, 100%, 2024-12, 98480-00000
    words = [x for x in tokens[max(0, i - 6): i] if x.word not in _CLEAR and x.word not in (":", ".", "=")]
    before = words[-1] if words else None
    after = tokens[i + 1] if i + 1 < len(tokens) else None
    if (before is not None and before.items and before.items[0][0] == D and tokens[i - 1] is before) or (after is not None and after.items and after.items[0][0] in (D, L, H, T)):
        return False   # groups of a phone number, or a lakh the older reader has
    if _is_rupee(after) or _is_rupee(before) and tokens[i - 1].word in (before.word if before else "", "."):
        return False   # already an amount
    after_next = tokens[i + 2] if i + 2 < len(tokens) else None
    for x in tokens[i + 1: i + 5]:   # "25,000 customers", "25,000 happy customers", "1000 fine silk threads"
        if _counted(x):
            return False
        if _ends_a_price(x) or not _is_word(x):
            break
    if after is not None and (after.word.startswith(_LIMIT_AFTER) or after.word == "के" and after_next is not None and after_next.word.startswith(_LIMIT_AFTER)) or any(x.word in _LIMIT_BEFORE for x in words[-2:]):
        return False
    if not comma:
        if after is not None and text[after.start].isupper() and not _ends_a_price(after):   # "at 1204 MG Road"
            return False
        if 1900 <= value <= 2099 and any(x is not None and x.word.startswith(_MONTH) for x in (*words[-2:], after)):
            return False
        says_no = before is not None and before.word == "no" and (len(words) < 2 or tokens[i - 1].word == "," or i > 1 and tokens[i - 2].word in _STOPS)   # "No, 14000." is an answer, "door no 1204" a label
        if before is not None and before.word in _LABEL and not says_no or any(x.word in _REACH for x in words[-4:]) or any(x.word in _NUMBER_WORD for x in words[-3:]):
            return False
        if value >= 100_000 and (value % 100 or not asked):
            return False   # a pin code, a number of an office
        if 1900 <= value <= 2099 and (not asked or (after is not None and after.word in _YEAR_NEXT) or (before is not None and before.word in _YEAR_PREV)):
            return False
    if cue and (comma or value >= 1000):
        return True
    return after is None or not _is_word(after) or _ends_a_price(after)   # the weaker forms: only where a price stands


# ---- several plain numbers with ONE rupee word: "14000 to 20000 rupees", "15,000, 18,500 and 22,000 rupees", "15,000/20,000 rupees" (24 Dec 2026). Each of them is an amount; the older readers see the one beside the word.
_JOIN = {*_RANGE, ",", "&", *(_fold(w) for w in ("and", "మరియు", "और", "ಮತ್ತు"))}


def joined_paise(text: str) -> list[int]:
    tokens = _tokens(text)
    places = [i for i, t in enumerate(tokens) if t.items and t.items[0][0] == D]
    chains: list[list[int]] = []
    for i in places:
        last = chains[-1][-1] if chains else -9
        between = tokens[last + 1: i] if last >= 0 else []
        if 0 < len(between) <= 3 and all(t.word in _JOIN or _is_rupee(t) or t.word == "." and _is_rupee(tokens[last + 1 + n - 1]) for n, t in enumerate(between)) and any(t.word in _JOIN for t in between):
            chains[-1].append(i)
        else:
            chains.append([i])
    found: list[int] = []
    for chain in chains:
        if len(chain) < 2 or not any(_rupee_side(tokens, i, -1) or _rupee_side(tokens, i, 1) for i in chain):
            continue
        for i in chain:
            if not _rupee_side(tokens, i, -1) and not _rupee_side(tokens, i, 1) and _in_a_list_of_prices(tokens, i, i == chain[0]):
                found.append(tokens[i].items[0][1])
    return found


def _in_a_list_of_prices(tokens: list[_Token], i: int, first: bool) -> bool:
    t = tokens[i]
    after = tokens[i + 1] if i + 1 < len(tokens) else None
    if after is not None and (after.items and after.items[0][0] in (D, H, T, L) or _counted(after) or after.word in _COUNTED):
        return False
    ranged = after is not None and after.word in _RANGE or i > 0 and tokens[i - 1].word in _RANGE
    value = t.items[0][1]
    if value < (1000 if ranged else 10000):
        return False
    if not first:
        return True
    words = [x for x in tokens[max(0, i - 3): i] if _is_word(x)]
    if any(x.word in _LABEL or x.word in _NUMBER_WORD or x.word in _REACH or x.word in _NAMES_IT for x in words) and "," not in t.word:
        return False
    return not (190000 <= value <= 209900 and words and "," not in t.word and (words[-1].word in _YEAR_PREV or words[-1].word.startswith(_MONTH)))


# ---- a half that no hundred, thousand or lakh follows: "डेढ़ बजे" and "half of our sarees" are no money; beside a rupee word, or as a price asked for ("साढ़े चौदह", "పద్నాలుగున్నర"), it is not clear
_HALF_STEM = re.compile("(న్నర|ವರೆ)")
# a clock word, or opening and closing. A part of the day alone ("రాత్రి పదిన్నర") is not enough where something points to money: that answer to "how much?" may be ten and a half thousand (decision of 24 Dec 2026)
_CLOCK = tuple(_fold(w) for w in ("am", "pm", "oclock", "o'clock", "open", "close", "తెర", "తెరు", "మూస్", "మూసే", "గంట", "ఓపెన్", "క్లోజ్", "बजे", "खुल", "खोल", "बंद", "घंट", "ಗಂಟೆ", "ತೆರ", "ತೆಗೀ", "ಮುಚ್ಚ"))
_HALF_PRICED = (*_PRICE_WORD, *(_fold(w) for w in ("charge", "ధర.", "కాస్ట్", "ఛార్జ్", "भाव ", "कॉस्ट", "चार्ज", "ದರ ", "ಕಾಸ್ಟ್", "ಚಾರ್ಜ್")))


_PART_OF_DAY = tuple(_fold(w) for w in ("morning", "evening", "afternoon", "noon", "night", "tonight", "ఉదయ", "పొద్దున", "సాయంత్ర", "సాయంకాల", "రాత్రి", "మధ్యాహ్న", "सुबह", "सवेरे", "शाम", "रात", "दोपहर", "ಬೆಳಿ", "ಬೆಳಗ", "ಸಂಜೆ", "ರಾತ್ರಿ", "ಮಧ್ಯಾಹ್ನ"))
_IN = _fold("में")   # "डेढ़ में": for that price
_LIVE_HALF = re.compile("న్నర|डेढ|ढाई")


def _halves(tokens: list[_Token]) -> list[tuple[int, int, int]]:
    """(value in hundredths, place, place after it) of every half above one that nothing counts ("ఐదున్నర మీటర్లు") and no clock word follows."""
    out = []
    for i, t in enumerate(tokens):
        value, end = _half_at(tokens, i)
        if not value and _HALF_STEM.search(t.word):
            value, end = _half_word(_HALF_STEM.split(t.word)[0] + _HALF_STEM.findall(t.word)[0]), i + 1
        after = tokens[end] if end < len(tokens) else None
        by_clock = after is not None and after.word.startswith(_CLOCK_BESIDE) and not after.word.endswith(("లు", "ಗಳು"))   # ("two and a half hours" is counted)
        if value > 100 and (after is None or (value > _LAST_HOUR if by_clock else not (_counted(after) or after.word in _COUNTED or after.word.startswith(_PER_UNIT)))):
            out.append((value, i, end))
    return out


_LAST_HOUR = 1250   # half past twelve: "పద్నాలుగున్నర" is no hour
_CLOCK_BESIDE = tuple(_fold(w) for w in ("oclock", "గంట", "बजे", "ಗಂಟೆ"))


def half_left(text: str, *, pointed: bool, gives: bool = False) -> bool:
    """A half that is left when the sure times are gone. Something points to money: unclear in every language. Nothing does: as the live rule had it, "పదిన్నర", "डेढ़", "ढाई" and "ten and a half" are unclear and
    "साढ़े दस", "ಹತ್ತೂವರೆ" are not; only beside a part of the day ("రాత్రి పదిన్నర అండీ") it is a time (decision of 24 Dec 2026), unless something is given, sold or
    started in the sentence (`gives`)."""
    if not _HALF_MARK.search(text):
        return False
    tokens = _tokens(text)
    pointed = pointed or any((t.word + " ").startswith(_HALF_PRICED) for t in tokens)
    for value, i, end in _halves(tokens):
        if pointed:
            return True
        live = _LIVE_HALF.search(tokens[i].word) or tokens[end - 1].word == "half"
        by_day = any(t.word.startswith(_PART_OF_DAY) for t in tokens[max(0, i - 2): end + 4]) and not (end < len(tokens) and tokens[end].word == _IN)
        if live and (gives or value > _LAST_HOUR or not by_day):
            return True
    return False


def half_is_unclear(text: str, *, price_context: bool = False) -> bool:
    if not _HALF_MARK.search(text):
        return False
    tokens = _tokens(text)
    clock = any(t.word.startswith(_CLOCK) for t in tokens)
    priced = price_context or any((t.word + " ").startswith(_HALF_PRICED) for t in tokens)
    for i, t in enumerate(tokens):
        value, end = _half_at(tokens, i)
        if not value and _HALF_STEM.search(t.word):   # with an ending: "పద్నాలుగున్నరకు"
            value, end = _half_word(_HALF_STEM.split(t.word)[0] + _HALF_STEM.findall(t.word)[0]), i + 1
        if not value:
            continue
        if _rupee_side(tokens, end - 1, 1) or _rupee_side(tokens, i, -1):
            return True
        half_said = tokens[end - 1].word == "half" and not any(t.word.startswith(_PART_OF_DAY) for t in tokens)   # "It is ten and a half": in English no clock says it that way
        if (priced or half_said) and value > 100 and not (clock and value < 1300):
            after = tokens[end] if end < len(tokens) else None
            if after is None or not (_counted(after) or after.word in _COUNTED or after.word.startswith(_PER_UNIT)):
                return True
    return False


# ---- Latin letters: "chaudah hazaar rupaye", "padnalugu vela", "hadinalku savira" (the model writes them now and then), "14 grand", "14000 bucks"
def _latin_key(word: str) -> str:
    word = word.casefold().replace("aa", "a").replace("ee", "i").replace("oo", "u")
    return re.sub(r"(.)\1", r"\1", word)


_LATIN: dict[str, int] = {}
for _n, _cell in enumerate("""ek okati ondu|do rendu eradu|teen tin moodu mudu mooru muru|char chaar nalugu naalugu nalku naalku|paanch panch aidu ayidu|chhah chhe chhe cheh aaru aru|saat sat edu yedu elu yelu|aath aath aat enimidi entu|nau tommidi thommidi ombattu|das padi hattu
|gyarah gyaarah padakondu hannondu|barah baarah pannendu hanneradu|terah tehrah padamudu hadimuru hadimooru|chaudah choudah chowdah padnalugu padhnalugu padnaalugu hadinalku hadinaalku|pandrah pandhrah padihenu padhihenu padihaenu hadinaidu|solah padaharu padahaaru hadinaru hadinaaru
|satrah padihedu padhihedu hadinelu|atharah athaarah paddenimidi padhenimidi hadinentu|unnis unnees pandommidi panthommidi hattombattu|bees bis iravai iruvai ippattu""".replace("\n", "").split("|"), 1):
    for _w in _cell.split():
        _LATIN[_latin_key(_w)] = _n
for _n, _cell in {25: "pachees pachchees", 30: "tees tis muppai muppayi muvattu", 35: "paintees paintis", 40: "chaalis chalis nalabhai nalabai nalavattu", 45: "paintaalis paintalis", 50: "pachaas pachas yabhai yabai aivattu", 60: "saath sath aravai aruvai aravattu", 70: "sattar debbai eppattu", 75: "pachattar pachhattar",
                  80: "assi enabhai enabai embattu", 90: "nabbe tombhai thombhai tombattu"}.items():
    for _w in _cell.split():
        _LATIN[_latin_key(_w)] = _n
_LATIN_SCALE = {**dict.fromkeys(("hazar", "hajar", "velu", "vela", "veylu", "savira", "sawira", "savra"), "thousand"), **dict.fromkeys(("sau", "vandalu", "vandala", "nuru"), "hundred")}
_LATIN_ANY = re.compile(r"\b(?:ha[zj]aa?r|ve(?:lu|la|ylu)|saa?[vw]i?ra|sau|vandal[ua]|nooru|nuru|grand|bucks|rup(?:aye|aiya|ayalu|ayi|iya))\b")
_LATIN_NUMBERS = re.compile(r"\b(?:([a-zA-Z]+)\s+)?([a-zA-Z]+)\s+(ha[zj]aa?r|ve(?:lu|la|ylu)|saa?[vw]i?ra|sau|vandal[ua]|nooru|nuru)\b")
_GRAND = re.compile(r"\b(\d+(?:\.\d+)?|[a-z]+teen|ten|twelve|eleven|twenty|one|two|three|four|five|six|seven|eight|nine)\s+grand\b(?=\s*(?:[.,!?;]|$|only\b|for\b|each\b))", re.IGNORECASE)


def _latin_written_out(text: str) -> str:
    if not _LATIN_ANY.search(text):
        return text

    def number(m: re.Match[str]) -> str:
        first, second, scale = m.group(1) or "", m.group(2), _LATIN_SCALE[_latin_key(m.group(3))]
        n = _LATIN.get(_latin_key(second), 0)
        tens = _LATIN.get(_latin_key(first), 0) if first else 0
        if n and n < 10 and tens in (20, 30, 40, 50, 60, 70, 80, 90):
            return f"{tens + n} {scale}"
        if n:
            return f"{first + ' ' if first else ''}{n} {scale}"
        if scale == "thousand" and m.group(3)[0] in "hs" and second.islower():   # a word we do not know before "hazaar": not clear, so it is not said
            return f"{first + ' ' if first else ''}{second} thousand"
        return m.group(0)

    text = _LATIN_NUMBERS.sub(number, text)
    text = _GRAND.sub(lambda m: f"{m.group(1)} thousand", text)
    return re.sub(r"\b(?:bucks|rup(?:aye|aiya|ayalu|ayi|iya))\b", "rupees", text)
