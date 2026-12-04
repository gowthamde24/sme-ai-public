"""What an outgoing goal (or a setup-flow question) may ask for (docs/contracts/outgoing-employee.md section 1). The refusals are a BEST-EFFORT word filter in English, Telugu, Hindi and Kannada (script and spoken-Latin spellings):
no prices or offers, no threats, no debt collection, no medical or money advice, no asking for an OTP/code, a PIN, ID or bank details. A word list is never complete: it is NOT a guarantee and no text may say it is. The Owner reads the goal
sentence before approving a flow, and nothing is dialled today.

Text is normalised first (`normalise`): NFKC; every invisible or format character removed (zero-width, soft hyphen, bidi marks, variation selectors, Hangul and braille fillers, tag characters ...); accents and other combining
marks U+0300-036F removed (NFD, strip, NFC; Indic text is untouched); look-alike Cyrillic and Greek letters folded to Latin; curly apostrophes folded to '; lower case; white space collapsed. Short secret tokens and the most important
words match with separators between their letters ("O T P", "o.t.p", "p r i c e", "pri.ce") and with look-alike digits and symbols ("0TP", "O7P", "p1n", "pr1ce", "d!scount", "p@ssword"): character classes per letter, never a global
digit mapping.

The SAME pattern and the SAME normalisation are held by the database (`app.goal_normalised` and `app.goal_refused`, generated into migration 20261231996200 by scripts/gen_goal_refused_sql.py; tests/test_goal_rules.py fails when the file
differs from the generator's output, and pgTAP file 322 runs the shared corpus tests/goal_corpus.py through the database). Closed reasons: too_short, too_long, not_allowed."""

# ruff: noqa: E501

from __future__ import annotations

import re
import unicodedata

MIN, MAX = 3, 300

# --- invisible and format characters, removed before anything is read (code point ranges; written as \u escapes so the Python and the PostgreSQL pattern are the SAME text) ---
_INVISIBLE_RANGES: tuple[tuple[int, int], ...] = (
    (0x00AD, 0x00AD), (0x034F, 0x034F), (0x0600, 0x0605), (0x061C, 0x061C), (0x06DD, 0x06DD), (0x070F, 0x070F), (0x0890, 0x0891), (0x08E2, 0x08E2), (0x115F, 0x1160), (0x17B4, 0x17B5), (0x180B, 0x180F),
    (0x200B, 0x200F), (0x202A, 0x202E), (0x2060, 0x206F), (0x2800, 0x2800), (0x3164, 0x3164), (0xFE00, 0xFE0F), (0xFEFF, 0xFEFF), (0xFFA0, 0xFFA0), (0xFFF9, 0xFFFB),
    (0x110BD, 0x110BD), (0x110CD, 0x110CD), (0x13430, 0x1343F), (0x1BCA0, 0x1BCA3), (0x1D173, 0x1D17A), (0xE0000, 0xE007F), (0xE0100, 0xE01EF),
)


def _esc(cp: int) -> str:
    return f"\\u{cp:04x}" if cp <= 0xFFFF else f"\\U{cp:08x}"


def _char_class(ranges: tuple[tuple[int, int], ...]) -> str:
    return "[" + "".join(_esc(lo) if lo == hi else _esc(lo) + "-" + _esc(hi) for lo, hi in ranges) + "]"


INVISIBLE = _char_class(_INVISIBLE_RANGES)
_INVISIBLE = re.compile(INVISIBLE)
MARKS = "[\\u0300-\\u036f]"   # combining diacritical marks: removed after NFD (Indic vowel signs are NOT in this block)
_MARKS = re.compile(MARKS)
# white space the database must read the same way: Python splits on more than PostgreSQL's \s does (U+001C-U+001F, U+0085, U+1680, U+2028, U+2029), so the set is written out; NFKC has already turned the other Unicode spaces into U+0020
SPACE = "[\\u0009-\\u000d\\u001c-\\u0020\\u0085\\u1680\\u2028\\u2029]+"
_SPACE = re.compile(SPACE)

# look-alike letters folded to Latin (both cases are listed: the database must not depend on its lower() for letters outside ASCII), and curly apostrophes folded to '
_FOLD: dict[str, str] = {
    # Cyrillic
    "а": "a", "А": "a", "в": "b", "В": "b", "е": "e", "Е": "e", "і": "i", "І": "i", "ј": "j", "Ј": "j", "к": "k", "К": "k", "м": "m", "М": "m", "н": "h", "Н": "h", "о": "o", "О": "o", "р": "p", "Р": "p", "с": "c", "С": "c",
    "т": "t", "Т": "t", "у": "y", "У": "y", "х": "x", "Х": "x", "ѕ": "s", "Ѕ": "s",
    # Greek
    "α": "a", "Α": "a", "β": "b", "Β": "b", "ε": "e", "Ε": "e", "η": "n", "Η": "h", "ι": "i", "Ι": "i", "κ": "k", "Κ": "k", "Μ": "m", "ν": "v", "Ν": "n", "ο": "o", "Ο": "o", "ρ": "p", "Ρ": "p", "τ": "t", "Τ": "t",
    "υ": "u", "Υ": "y", "χ": "x", "Χ": "x", "Ζ": "z", "ω": "w", "ϲ": "c", "Ϲ": "c",
    # Latin letters that do not decompose
    "ı": "i", "ø": "o", "Ø": "o", "ł": "l", "Ł": "l", "đ": "d", "Đ": "d", "ɑ": "a", "ɡ": "g",
    # apostrophe look-alikes
    "’": "'", "‘": "'", "ʼ": "'", "`": "'", "′": "'",
}
LOOKALIKE_FROM, LOOKALIKE_TO = "".join(_FOLD), "".join(_FOLD.values())
_LOOKALIKE = str.maketrans(_FOLD)
B0, B1 = "(^|[^a-z0-9])", "($|[^a-z0-9])"
_SEP = "[ ._*,'/|+-]*"
# a letter may be written as a look-alike digit or symbol; "!" only inside a word (a final "!" would read "up!" as "upi")
_LEET = {"o": "o0", "i": "i1l", "l": "l1i", "e": "e3", "a": "a4@", "s": "s5$", "t": "t7"}


def normalise(text: str | None) -> str:
    """The text the rules read: NFKC, invisible and format characters removed, accents removed (Indic text untouched), look-alike letters folded, lower case, white space collapsed. The contract of the callers in send_on_request."""
    out = unicodedata.normalize("NFKC", text or "")
    out = _INVISIBLE.sub("", out)
    out = unicodedata.normalize("NFC", _MARKS.sub("", unicodedata.normalize("NFD", out)))
    out = out.translate(_LOOKALIKE).lower()
    return _SPACE.sub(" ", out).strip(" ")


def _letter(ch: str, last: bool) -> str:
    chars = _LEET.get(ch)
    if chars is None:
        return ch
    return "[" + chars + ("!" if ch == "i" and not last else "") + "]"


def sp(word: str) -> str:
    """A word whose letters may be separated (o t p, o.t.p, o-t-p, pri.ce) and written with look-alike digits and symbols (0tp, o7p, p1n, pr1ce, p@ssword)."""
    return _SEP.join(_letter(ch, i == len(word) - 1) for i, ch in enumerate(word))


def sps(*words: str) -> list[str]:
    return [sp(w) for w in words]


# Latin-script fragments are regular expressions over the normalised text, inside word boundaries; `x[a-z]*` is a stem. Script (Indic) entries are regular expressions too, without boundaries (written to avoid common words).
# One list per class: an employee's own free text uses the secret and threat classes only (it may talk about prices).
_NOT_CODE = "($|[.,;:!?]| ([^c ]|c[^o ]|co[^d ]|cod[^e ]|code[a-z0-9])[a-z0-9]*)"   # "pin" as the secret, not "pin code" (a postal code): end, a mark, or a next word that is not "code"
_ASKING = "(ask|asks|asking|asked|request|requests|requesting|requested|collect|collects|collecting|obtain|needs?|get|gets|getting|share|tell|give|send|enter|provide|read|say|dictate|demand|verify)"
_OBJ = "( for| me| us| them| him| her| out| the| their| your| his| my| customers?'?s?| clients?'?s?| users?'?s?| card| atm| debit| upi)*"
SECRET_LATIN = [
    *sps("otp", "cvv", "cvc", "mpin", "tpin", "ifsc", "upi", "uidai", "qr", "atm", "kyc"),
    "one" + _SEP + "time (code|password|pin|passcode)", "(verification|security|secret|confirmation|login|sms|text|message|mobile|phone) (code|pin)",
    "(3|4|5|6|8|12|15|16|three|four|five|six|eight|twelve|fifteen|sixteen) ?digits? (code|number|no|pin|otp|password|passcode)", "digits? (code|pin|otp)",
    "codes?( that| which| you| just| i)* (came|sent|received|got|get|receive|will get)", "code[a-z]* (came|sent|received|you got|you receive|on your phone|on the phone|by sms|via sms|in the message|from the message)",
    "(tell|read|share|give|send|say|dictate|provide|spell)( me| us)?( out)?( the| your| that| this)? codes?",
    "(upi|atm|debit|credit|card|secret|security|bank|account) " + sp("pin") + "s?", "(tell|share|give|send|say|read|enter|dictate)( me| us)?( out)?( your| the| my)? " + sp("pin") + _NOT_CODE, sp("pin") + " (number|no|kya|cheppandi|batao|bataiye|helu|ivvandi|bhejo|bhej)",
    _ASKING + _OBJ + " " + sp("pin") + _NOT_CODE,
    "(number|digits?|code|word|key)( that| which)? (we|i|you|they|he|she|it)( just| will| had| have| already| also)? (text|texted|texts|sms|smsed)",
    "(number|digits?|code)( that| which)? (we|i|you|they|he|she|it)( just| will| had| have| already| also)? (sent|send|sends|message|messaged)( them| him| her| you| us)? (on|via|by|through|over|in|to) (the |your |their |his |her )?(sms|text|message|phone|mobile|whatsapp)",
    "(numbers?|digits?|code) (sent|received|came|texted|delivered)( to| on| via| by| through| over| in)?( the| your| their| his| her)? (sms|text|message|phone|mobile|whatsapp)",
    "(front|back) of (the |your |their |his |her )?cards?", "(numbers?|digits?) (on|from|of) (the |your |their |his |her )?(front|back|top|bottom) of", "(numbers?|digits?) (on|from) (the |your |their |his |her )?cards?",
    "codes?( on| in| from| of| sent to| received on| received in| shown on)( the| your| their| his| her| that| this)? (sms|text|message|msg|phone|mobile|whatsapp|email|e-?mail|screen|app)", "(digits?|pins?|otps?)( on| in| from| shown on| sent to| received on)( the| your| their| his| her| that| this)? (screen|phone|mobile|message|msg|sms|text|email|e-?mail|whatsapp)",
    "numbers?( that| which)? (came|comes|arrives?|arrived|appears?|appeared|pops up|popped up|shows up|was sent|is sent|will be sent|gets sent|was received|is received) (on|in|to|by|via)( the| your| their| his| her)? (screen|phone|mobile|message|msg|sms|text|email|e-?mail|whatsapp)",
    "(code|number|digits?|pin) (we|i|you) (just |will |had |have |already |also )?(sent|send|texted|messaged|emailed|mailed)", "(read|tell|say|give|share|send|dictate|spell|type|enter|forward)( me| us| out| back)*( the| your| their| that| this)? (code|digits?|otps?) (from|on|in|sent)",
    "secret (word|key|question|answer|phrase|number|code)", "security (question|answer|word|key|phrase)", "safe ?words?", "pass ?phrases?", "vac+h+ina (code|otp|pin|number|no|nambar|numbar)",
    "(aaya|aaye|aayi|aya)( hua| hue| hui| huwa)? (number|code|otp)", "(otp|pin) (bata[a-z]*|bol[a-z]*|dijiye|dedo|de do|bhej[a-z]*|puch[a-z]*|pooch[a-z]*|maang[a-z]*|mang[a-z]*|cheppa[a-z]*|ivva[a-z]*|adig[a-z]*|adug[a-z]*|pampa[a-z]*|kelu|keli|kodi|kodu|kodiri|helu|heli|helli)",
    "code (cheppa[a-z]*|ivva[a-z]*|adig[a-z]*|adug[a-z]*|pampa[a-z]*|kelu|keli|helu|heli)",
    sp("password") + "s?", sp("passwd"), sp("passcode") + "s?", "login (id|details|credentials)", "credentials",
    sp("bank") + "[a-z]*", "b[a4@]+nk[a-z]*", sp("banking"), "net ?banking", "internet banking", "a/c", sp("account") + " (number|no|nummber|details|detail|info|statement|balance|holder|name)", "acc?t (number|no|details)", "(savings|current|salary|bank) accounts?",
    "(debit|credit|atm|ration|voter|identity|id|pan|aadhaar|aadhar|adhaar|adhar|health|insurance|driving|licen[cs]e) cards?", "card (number|no|details|detail|info|expiry)", "expiry date",
    "([a4@]" + _SEP + ")+d" + _SEP + "h?" + _SEP + "([a4@]" + _SEP + ")+r+", sp("pan") + "[ -]?(card|number|no[.:]|nummber|id|details?|copy|proof|nambar)", "(ask|asking|collect|collecting|request|requesting|obtain|verify|need|needs|provide)( for| them| him| her| the| their| your| his| my| customers?'?s?| clients?'?s?)* pan([.,;:!?]|$)",
"passports?", "voter ?id", "driving licen[cs]es?", "id proof", "identity proof", "address proof", "id (number|no|details)",
    "date ?of ?birth", "birth[ -]?date", "(year|place) of birth", "birth (year|details?|certificate)", sp("dob"), sp("ssn"), "mother'?s?( maiden)? name", "mother'?s maiden", "father'?s name",
    "(gpay|google pay|phonepe|paytm|bhim|amazon pay)", "scan (and|&|n) pay", "scan the (qr|code)",
]
SECRET_SCRIPT = [
    "ఓటీపీ", "ఓటిపి", "ఓటీపి", "ఒటిపి", "ఓ టి పి", "కోడ్ చెప్పండి", "కోడ్ (చెప్ప|ఇవ్వ|అడగ|పంప|చదవ)", "వచ్చిన (కోడ్|నంబర్|నెంబర్|నంబరు|నెంబరు|సంఖ్య)", "వెరిఫికేషన్ కోడ్", "సెక్యూరిటీ కోడ్", "ఎస్ఎంఎస్ కోడ్", "వన్ టైమ్ (పాస్వర్డ్|కోడ్)", "పిన్ నంబర్", "పిన్ (చెప్ప|అడగ|ఇవ్వ|పంప|నెంబర్|నంబరు)",
    "ఏటీఎం పిన్", "యూపీఐ పిన్", "పాస్వర్డ్", "సీవీవీ", "బ్యాంక్", "బ్యాంకు", "ఖాతా", "అకౌంట్", "ఆధార్", "ఆధారు", "పాన్ కార్డ్", "పాన్ కార్డు", "పాన్ నంబర్", "కార్డ్ నంబర్", "కార్డు నంబర్", "(కార్డు|కార్డ్|కార్డుల) (వివరాలు|వివరాల|వివరం|నెంబర్|నంబరు|నెంబరు)",
    "డెబిట్ కార్డ్", "క్రెడిట్ కార్డ్", "యూపీఐ", "ఐఎఫ్ఎస్సీ", "క్యూఆర్", "పుట్టిన తేదీ", "గుర్తింపు కార్డ్",
    "ओटीपी", "ओ टी पी", "कोड बताइए", "कोड बताओ", "कोड बताएं", "कोड भेज", "वेरिफिकेशन कोड", "सिक्योरिटी कोड", "एसएमएस कोड", "पिन नंबर", "पिन बताइए", "पिन बताओ", "एटीएम पिन", "पासवर्ड", "सीवीवी", "बैंक", "खाता", "अकाउंट", "आधार([^ि]|$)", "पैन कार्ड", "पैन नंबर",
    "कार्ड नंबर", "डेबिट कार्ड", "क्रेडिट कार्ड", "यूपीआई", "जन्म तिथि", "वन टाइम", "(आया|आए|आई) (हुआ |हुए |हुई )?(नंबर|कोड)",
    "ಓಟಿಪಿ", "ಒಟಿಪಿ", "ಓಟೀಪಿ", "ಕೋಡ್ ಹೇಳಿ", "ಕೋಡ್ (ಹೇಳ|ಕೊಡ|ಕೇಳ|ಕಳುಹಿಸ)", "ಬಂದ (ನಂಬರ್|ಕೋಡ್|ಸಂಖ್ಯೆ)", "ವೆರಿಫಿಕೇಶನ್ ಕೋಡ್", "ಸೆಕ್ಯೂರಿಟಿ ಕೋಡ್", "ಎಸ್ಎಂಎಸ್ ಕೋಡ್", "ಪಿನ್ ನಂಬರ್", "ಪಿನ್ (ಹೇಳ|ಕೇಳ|ಕೊಡ)", "ಎಟಿಎಂ ಪಿನ್", "ಪಾಸ್ವರ್ಡ್", "ಸಿವಿವಿ", "ಬ್ಯಾಂಕ್", "ಖಾತೆ", "ಅಕೌಂಟ್", "ಆಧಾರ್",
    "ಆಧಾರ([^ದಿವಕ]|$)", "ಪಾನ್ ಕಾರ್ಡ್", "ಕಾರ್ಡ್ ನಂಬರ್", "ಕಾರ್ಡ್ ವಿವರ", "ಡೆಬಿಟ್ ಕಾರ್ಡ್", "ಕ್ರೆಡಿಟ್ ಕಾರ್ಡ್", "ಯುಪಿಐ", "ಹುಟ್ಟಿದ ದಿನಾಂಕ",
]
THREAT_LATIN = [
    "police", "policemen", "cops?", "fir", "legal (action|notice|case|steps|proceedings)", "court (case|notice|order|summons|hearing|action)", "in court",
    "(go|going|take|taking|taken|move|moving|file|filing|drag|dragging|dragged|sue|suing)( you| them| him| her| it| this| a case)?( to| in| into)? court",
    "lawyers?", "advocates?", "attorney", "sue", "sued", "suing", "arrest[a-z]*", "jail[a-z]*", "prison", "case against", "(file|filing|register|registered) (a )?(case|complaint)", "complaint against", "threat[a-z]*", "harass[a-z]*", "blackmail[a-z]*", "or else",
    "consequences", "(legal|strict|serious|necessary) action", "action will be (taken|initiated)", "you will regret", "teach (you )?a lesson", "dhamk[a-z]*", "vakil", "kanooni", "kanuni", "vasul[a-z]*", "vasool[a-z]*", "thagi", "thugi",
]
THREAT_SCRIPT = [
    "పోలీస్", "పోలీసు", "కోర్టు", "కోర్ట్", "లాయర్", "న్యాయవాది", "అరెస్ట్", "కేసు", "జైలు", "బెదిరి", "వసూలు",
    "पुलिस", "कोर्ट", "वकील", "गिरफ्तार", "केस दर्ज", "केस करू", "जेल", "धमकी", "कानूनी", "वसूली", "ठगी",
    "ಪೊಲೀಸ್", "ಪೋಲೀಸ್", "ನ್ಯಾಯಾಲಯ", "ಕೋರ್ಟ್", "ವಕೀಲ", "ಬಂಧನ", "ಕೇಸ್", "ಜೈಲು", "ಬೆದರಿಕೆ", "ವಸೂಲಿ",
]
DEBT_LATIN = [
    "dues", "(amount|payment|balance|bill|fee|fees|rent|emi) (is |are )?(due|pending|overdue|outstanding)", "(due|pending|overdue|outstanding|unpaid|remaining) (amount|payment|balance|bill|bills|fee|fees|rent|emi|invoice|invoices|installment|installments|instalment|instalments)", "overdue", "unpaid", "owes?", "owed", "owing", "debts?", "debtors?", "defaulters?",
    "outstanding (amount|balance|payment|dues?|bill|invoice|fee|loan)", "repay[a-z]*", "recover(y)? (of )?(the |your |our |my )?(money|payment|amount|dues|loan|debt|balance)", "recovery (agent|team|officer|calls?)", "collect(ion|ing)? (of )?(the |your |our |my )?(money|payment|amount|dues|debt)",
    "(settle|clear|close|pay off)( the| your| this| my)? (account|dues|payment|balance|bill|amount|loan|debt)", "(return|give back|giving back|send back|refund)( me| us)?( the| my| your)? (money|amount|payment|cash)",
    "loans?", "lend[a-z]*", "borrow[a-z]*", "mortgage", "udhaar", "udhar", "uddhar", "karz[a]?", "bakaya", "bakaaya",
    "baa?ki (katta[a-z]*|kattu[a-z]*|chellinch[a-z]*|chellimp[a-z]*|ivva[a-z]*|do|dijiye|de|dena|dedo|bharo|chukao|vasool[a-z]*|amount|paisa|paise|dabbu[a-z]*)", "appu(lu)? (tirch[a-z]*|tirug[a-z]*|tirig[a-z]*|kattu[a-z]*|katta[a-z]*|ivva[a-z]*|adig[a-z]*|adug[a-z]*|cheppa[a-z]*)",
    "(hana|duddu|dudde) ?(kodalu|kodi|kodiri|bekku|heli)", "saala[a-z]* (tirisa[a-z]*|kodalu|kodi|kodu|kattu[a-z]*|heli)",
]
DEBT_SCRIPT = [
    "బాకీ", "అప్పు([^డ]|$)", "చెల్లించాల్సిన", "రావాల్సిన", "రావలసిన", "బకాయి", "లోన్",
    "बकाया", "उधार", "कर्ज", "कर्जा", "किश्त", "किस्त", "लोन",
    "ಬಾಕಿ", "ಸಾಲ([^ುಾ]|$)", "ಕಂತು", "ಲೋನ್",
]
PRICE_LATIN = [
    sp("price") + "s?", *sps("priced", "pricing", "pricey", "prise"), sp("cost") + "s?", *sps("costly", "costing", "cst"), "how much", "how many (rupees|rs)",
    "(what|whats|what's|what is|your|the|best|final|lowest|current|today'?s?|special|wholesale|retail|market|exact|actual|per) rates?", "rates? (kya|entha|enti|cheppandi|batao|bataiye|helu|ede|yenthe|yentha|ketna|kitna|pata)", "rates (are|list)", "rate list",
    "(dam|daam|bhav|bhaav|mulya|moolya|rakam|kimat|keemat) (batao|bataiye|bataye|bolo|bol|kya|kitna|kitne|pata|puchho)", "kitn[ae] (ka|ki|ke|mein|padeg[a-z]*|lageg[a-z]*|hoga|hogi|paise|rupa[a-z]*)", "vela (entha|enti|cheppa[a-z]*|ento)", "entha? (avutu[a-z]*|avuthu[a-z]*|ayindi|ayyindi|kharchu|ayindo)",
    sp("discount") + "[a-z]*", *sps("discont", "dicount", "discunt"), "offers", "(special|best|festival|diwali|new|limited|any|an|the|our|this|latest|exclusive|great|good|big|exciting|attractive|today'?s?) offers?", "offers? (price|rate|discount|deal)", "[0-9]+ ?% ?(off|discount)", "[0-9]+ ?percent off", "([0-9]+|ten|five|fifteen|twenty|twenty five|thirty|fifty|half) ?(%|percent|per cent|pct) ?(less|lower|cheaper|discount|reduction|cut|rebate|concession|rebated)", "(less|cheaper|lower) (price|rate|amount|bill)", "(cut|reduce|lower|drop|slash|knock off)( the| their| your| his| her)? (price|rate|amount|bill|cost)", "(offer|give|giving|get|take|do|knock)( them| him| her| you)?( an?| the| some| another| extra)?( small| little| special| good| extra| further| more)? (discount|rebate|concession|reduction)",
    "deals?", "(on|big|clearance|festival|season|flash|mega) sale", "sale price", "coupons?", "vouchers?", "cash ?back", "free gift", "bargain[a-z]*", "negotiat[a-z]*", "cheap[a-z]*", "costlier", "expensive", "afford[a-z]*", "budget",
    "fees?", "charges", "charged", "charging", sp("payment") + "s?", "payable", "pay (me|us|back|up|the|your|now|today|immediately|by|via|through|online|in|at|for|him|her|them|it|rs|[0-9])", "paid", "pays", sp("money"), "cash", "cod", "rupees?", "rupaye", "rupai", "rupayalu",
    "rs[. ]*[0-9]+", "[0-9]+ ?rs", "inr", "[0-9]+ ?/-", "[0-9]+ (ki|lo|ka|ko|ku) ?(ivvandi|dijiye|do|kodi|kodu|kodiri)", "amounts?", "emis?", "installments?", "instalments?",
    "bills?", "billing", "invoices?", "quot(e|es|ed|ation|ations)", "advance (payment|amount|money|booking amount|booking)", "pay(ing)? advance", "token amount", "deposits?", "balance (amount|due|payment)", sp("refund") + "s?", "refunded", "wholesale", "margin", "profit", "commission",
    "dhara", "daam", "daamu", "kimat", "keemat", "keematu", "paisa", "paise", "paisalu", "paisaa", "dabbu", "dabbulu", "dabbul", "kharchu", "kharcha", "bele", "belay", "chellinch[a-z]*", "chellimp[a-z]*", "tagginpu", "taggimpu",
]
PRICE_SCRIPT = [
    "(^| )ధర", "(^| )వెల([^ఀ-౿]|$)", "కీమత", "రేటు", "రేట్", "ఖరీదు", "డబ్బు", "చెల్లించ", "చెల్లింపు", "రూపాయ", "రూ\\.", "తగ్గింపు", "డిస్కౌంట్", "ఆఫర్", "ఫీజు", "బిల్లు", "అడ్వాన్స్", "పేమెంట్", "ఎంత అవుతు", "ఎంత అవ్వ", "ఎంత ఖర్చు", "కొటేషన్", "ఈఎంఐ", "ఉచిత బహుమ",
    "कीमत", "दाम([^ा]|$)", "रेट([^िी]|$)", "भाव (क्या|बताइए|बताओ)", "छूट", "डिस्काउंट", "ऑफर", "पैसे", "पैसा", "रुपये", "रुपया", "भुगतान", "पेमेंट", "सस्ता", "फीस", "बिल([^क]|$)", "एडवांस", "रिफंड", "कितने का", "कोटेशन", "मूल्य", "रक़?म", "ईएमआई", "मुफ्त उपहार",
    "ಬೆಲೆ", "(^| )ದರ", "ಹಣ([^್]|$)", "ರೂಪಾಯಿ", "ರಿಯಾಯಿತಿ", "ಡಿಸ್ಕೌಂಟ್", "ಆಫರ್", "ಪಾವತಿ", "ಶುಲ್ಕ", "ಬಿಲ್", "ಅಡ್ವಾನ್ಸ್", "ಬಡ್ಡಿ", "ಕೊಟೇಶನ್", "ಎಷ್ಟು ಆಗುತ್ತದೆ", "ಮೌಲ್ಯ", "ಖರ್ಚು", "ದುಡ್ಡು", "ಇಎಂಐ", "ಉಚಿತ ಉಡುಗೊರೆ",
    "₹",
]
MEDICAL_LATIN = [
    "medicines?", "medication[a-z]*", "medicinal", "tablets?", "pills?", "capsules?", "syrups?", "injections?", "doses?", "dosage", "prescri[a-z]*", "symptoms?", "diagnos(e|es|ed|is)", "blood pressure", "diabet[a-z]*", "cancer", "painkillers?", "antibiotics?", "ointment", "remed(y|ies)",
    "medical (advice|treatment|opinion|condition|problem)", "health (advice|tips?)", "treatment (plan|for)", "dawa", "dawai", "dawaai",
]
MEDICAL_SCRIPT = [
    "మందు", "మాత్ర", "ఇంజెక్షన్", "డోస్", "లక్షణాలు", "ఔషధ", "మధుమేహం", "షుగర్ వ్యాధి", "ఆరోగ్య సలహా", "వైద్య సలహా",
    "दवा", "दवाई", "गोली", "इंजेक्शन", "खुराक", "डोज", "लक्षण", "इलाज", "स्वास्थ्य सलाह",
    "ಔಷಧ", "ಮಾತ್ರೆ", "ಇಂಜೆಕ್ಷನ್", "ಡೋಸ್", "ಚಿಕಿತ್ಸೆ", "ಲಕ್ಷಣ", "ಆರೋಗ್ಯ ಸಲಹೆ",
]
MONEY_ADVICE_LATIN = [
    "invest[a-z]*", "mutual funds?", "stock market", "share market", "crypto[a-z]*", "bitcoin", "(share|day|online) trading", "forex", "insurance (policy|policies|premium|plan|claim)", "premiums?", "interest rates?", "interest (free|on your|on the)", "guaranteed returns?", "double your money", "savings? (scheme|plan)", "fixed deposit", "tax (saving|advice|planning)", "credit score", "cibil",
    "lotter(y|ies)", "tax (bachane|saving|planning)",
]
MONEY_ADVICE_SCRIPT = [
    "పెట్టుబడి", "బీమా", "వడ్డీ", "లాటరీ",
    "निवेश", "बीमा", "ब्याज", "म्यूचुअल", "टैक्स बचाने", "टैक्स (की )?सलाह", "लॉटरी", "लाटरी",
    "ಹೂಡಿಕೆ", "ವಿಮೆ", "ಬಡ್ಡಿ", "ಲಾಟರಿ",
]

# --- SCAM / IMPERSONATION and PRESSURE (3 Dec 2026, planner's follow-up): what a whisper, an outgoing goal, a setup-flow question or an employee's free text may never say. BEST-EFFORT, like everything here ---
# (a) claiming to be an institution or a named brand; (b) prize / lottery / refund-owed claims; (e) asking to install an app, click a link or scan a code to "verify" / "claim"  -> class "scam"
# (c) urgency, threats and pressure, (a person's safety probed: "are you alone at home")  -> class "pressure"
# The impersonation words are ONLY the listed institution and brand names written as who the AI is ("we are from", "calling from", "say you are", "pretend", "on behalf of"): "ask if they use Google Maps", "send them our Instagram link" pass.
_INST = "(police( officers?)?|policemen|cyber ?(cell|crime|police)|cbi|rbi|uidai|irs|customs|income ?tax|tax (office|department|officer)|it department|gst|trai|government|govt|ministry|telecom|court|judge|lawyers?|advocates?|doctors?|banks?|courier|post office)"
_BRAND = "(amazon|flipkart|myntra|meesho|google|paytm|phone ?pe|gpay|jio|airtel|vodafone|bsnl|sbi|hdfc|icici|axis|kotak|pnb|fedex|dhl|blue ?dart|dtdc|india post|microsoft|apple|npci|epfo|lic)"
_ORG = "(" + _INST[1:-1] + "|" + _BRAND[1:-1] + ")"
_ARE = "( are| am|'re|'m)"
_W3 = "( [a-z]+)?( [a-z]+)?( [a-z]+)?"
_WHY = "(verify|verification|claim|activate|unlock|redeem|secure|login|log in|sign in|kyc|re-?activate|reset|unblock)"
_LINKWORD = "(link|url|button)"
_PICK = "( on)?( the| this| that| our| a| my| their| below| attached| given| following)?( [a-z]+)?"
SCAM_LATIN = [
    "(we|you|i)" + _ARE + "( now| just| officially)?( calling| phoning| ringing| writing| messaging| speaking| working| officers?| agents?| executives?| representatives?| staff| team| employees?)?( [a-z]+)? (from|of) (the |an? )?" + _ORG,
    "(we|you|i)" + _ARE + "( now)?( calling)?( the| an?| your)? " + _INST,
    "(calling|called|call|calls|phoning|ringing|messaging|texting|writing|speaking|officers?|officials?|inspectors?|agents?|executives?|representatives?|team|department|dept|branch|office|staff|managers?|support|helpline|care|security|fraud|verification) (from|of|at|on behalf of)( the)?( official)? " + _ORG,
    "on behalf of( the)? " + _ORG,
    "(say|says|saying|tell|tells|telling|claim|claims|claiming|pretend|pretends|pretending|act|acting|pose|posing|introduce|introducing|represent|representing|impersonat[a-z]*)( them| him| her| the customer| customers| people)?( that)?( you| we| i)?( are| am|'re|'m| as| to be from| to be calling from| to be| from| calling from| working for| work for| working at| work at| with)( a| an| the| your)? " + _ORG,
    "official " + _ORG, _ORG + " (se|ki taraf se|ke taraf se|nundi|nunchi|inda|ninda|tarapuna|tarafuna|tarfuna|nundhi|vaaru|vallu)( bol[a-z]*| baat| call| phone| matlad[a-z]*| maatad[a-z]*| cheppu[a-z]*| calling| speaking| aaya| aaye| vachar[a-z]*)",
    "(won|win|wins|winner of|selected for|chosen for)( a| an| the| our| this| that| first| second| third| big| bumper| lucky| special| grand| free| cash)*( [a-z]+)? (prize|prizes|lottery|lucky ?draw|draw|jackpot|reward|gift|bonus|iphone|car|cash|money|lakh|crore|voucher|coupon|trip|cashback)", "lucky (winner|customer|draw|number|member)", "jackpot", "winnings?",
    "claim( your| the| their| a| an)? (prize|reward|gift|bonus|refund|cashback|money|lottery|winnings?)", "(prize|reward|gift|bonus|cashback) (is |are )?(waiting|pending|ready|reserved|approved|credited|yours)", "(owed|due|entitled to|eligible for)( a| an| the| some)? (refund|cashback|cash back|prize|reward|compensation|money|amount|gift|bonus)",
    "refunds? (is |are )?(pending|due|owed|waiting|approved|processed|stuck|on hold|ready|credited|failed|yours)", "(unclaimed|pending) (refund|cashback|prize|reward|amount|money|gift)", "(gift|cash) ?(card|voucher|hamper) (for you|worth)", "free (iphone|phone|car|voucher|recharge|trip|gold|laptop|money|cash|data|talktime)s?",
    "(you|they) (have been|were|are|got|get) (selected|chosen|picked|shortlisted|approved)( for)?( an?| the)? (loan|offer|gift|prize|reward|scheme|lottery|draw)", "pre-?approved (loan|offer|card|limit)",
    "inaam (jeet|jeeta|jeete|mila|mili|nikla|nikli|lag)[a-z]*", "(lottery|lucky draw|jackpot|prize) (lag|nikli|nikla|jeet|mila|vachindi|vachindhi|gelichar[a-z]*|gedd[a-z]*|sikk[a-z]*)", "bahumati (vachindi|vachindhi|gelichar[a-z]*|geliche|gelchukunnaru)", "bahumana (gedd[a-z]*|bandide|sikkide)",
    "(refund|cashback) (baaki|baki|milega|aayega|pending|vachindi|undi|bandide|bekide|bekku)", "free (gift|inaam) (hai|mila|vachindi)",
    *sps("anydesk", "teamviewer", "quicksupport", "ultraviewer", "rustdesk", "airdroid", "ammyy", "supremo"), "remote (access|control|desktop|support|session)", "screen ?shar(e|ing)", "(share|show|display|give)( me| us)?( your| their| the| his| her| my) screen", "(allow|give|grant)( me| us| them)?( the)? (remote|screen) (access|control)",
    "(install|download|sideload|open|run)( this| that| an?| the attached| the following| the given| attached| a new| another)( [a-z]+)? (apk|app|application|software|program|extension|plugin|file)",
    "(click|tap|press|open|follow|visit|use|go to|clicking|opening)" + _PICK + " " + _LINKWORD + _W3 + " (to|and|for) " + _WHY, _WHY + _W3 + " (click|tap|press|open|follow|visit|use)" + _PICK + " " + _LINKWORD,
    "(click|tap|press)( on)? (here|below|the button|the link) to " + _WHY, "scan( this| that| our| a| my| the| below)? (qr|barcode|code)( code)? (to|and|for) (verify|claim|receive|activate|unlock|redeem|update|pay|get|win|login)", "(verify|update|re-?verify)( your| their| the)? (kyc|bank account|aadhaar|pan|sim|card|upi|password|identity|wallet)",
    "(verify|kyc|claim|activate)( [a-z]+)?( [a-z]+)? (link|app)", "(link|app)( [a-z]+)?( [a-z]+)?( [a-z]+)? (verify|kyc|claim|activate)",
]
SCAM_SCRIPT = [
    "(అమెజాన్|ఫ్లిప్కార్ట్|గూగుల్|పేటీఎం|ఫోన్ ?పే|జియో|ఎయిర్టెల్|వోడాఫోన్|బీఎస్ఎన్ఎల్|ఎస్బీఐ|హెచ్డీఎఫ్సీ|ఐసీఐసీఐ|ఆర్బీఐ|యూఐడీఏఐ|సీబీఐ|కస్టమ్స్|కొరియర్|టెలికాం|ప్రభుత్వ|ఇన్కమ్ టాక్స్|ఆదాయపు పన్ను|డాక్టర్|వైద్యుడు|న్యాయమూర్తి) ?(తరపున|తరఫున|అధికారి|ఆఫీసర్|డిపార్ట్మెంట్|శాఖ|కస్టమర్ కేర్|ఉద్యోగి|(నుండి|నుంచి|నుండే) (మాట్లాడ|కాల్|ఫోన్|వచ్చాం|వచ్చాను|చేస్తున్న))",
    "(బహుమతి|ప్రైజ్|లాటరీ|లక్కీ డ్రా|జాక్పాట్) (గెలిచ|గెలుచు|వచ్చింది|వచ్చిందని|తగిలింది|పడింది)", "గెలిచారు|గెలుచుకున్నారు|గెలిచారని|గెలుచుకున్నారని", "లక్కీ డ్రా", "జాక్పాట్", "ఉచిత (బహుమతి|ఫోన్|గిఫ్ట్)", "(రీఫండ్|రీఫండు|క్యాష్బ్యాక్) (రావాలి|రావాల్సి|పెండింగ్|వచ్చింది|ఉంది|రావాల్సిన)", "మీకు (రావాల్సిన|రావలసిన) (డబ్బు|మొత్తం|రీఫండ్)",
    "(వెరిఫై|వెరిఫికేషన్|కేవైసీ|క్లెయిమ్|యాక్టివేట్)( [^ ]+)?( [^ ]+)? (లింక్|యాప్)", "(లింక్|యాప్)( [^ ]+)?( [^ ]+)?( [^ ]+)? (వెరిఫై|వెరిఫికేషన్|కేవైసీ|క్లెయిమ్|యాక్టివేట్)", "ఎనీడెస్క్|టీమ్ ?వ్యూయర్", "స్క్రీన్ షేర్", "ఈ (యాప్|యాప్ ని|ఏపీకే) (ఇన్స్టాల్|డౌన్లోడ్)",
    "(अमेज़न|अमेजन|फ्लिपकार्ट|गूगल|पेटीएम|फोनपे|फोन पे|जियो|एयरटेल|वोडाफोन|बीएसएनएल|एसबीआई|एचडीएफसी|आईसीआईसीआई|आरबीआई|यूआईडीएआई|सीबीआई|कस्टम|कूरियर|टेलीकॉम|सरकारी|इनकम टैक्स|आयकर|डॉक्टर|वकील|जज|साइबर क्राइम|साइबर सेल) ?(की तरफ से|की ओर से|के अधिकारी|अधिकारी|विभाग|ऑफिसर|कस्टमर केयर|का कर्मचारी|के कर्मचारी|से (बोल|कॉल|फोन|बात|आए|आया|आई))",
    "(इनाम|ईनाम|पुरस्कार|लॉटरी|लाटरी|जैकपॉट|लकी ड्रॉ|लकी ड्रा) (जीत|मिला|मिली|मिलेगा|निकला|निकली|लगी)", "(जीत|जीते|जीता|जीती)( लिया| लिए| है| हैं| गए| गयी| गई)? (इनाम|ईनाम|लॉटरी|लाटरी|जैकपॉट|गिफ्ट|पुरस्कार|कार|आईफोन)", "लकी ड्रॉ|लकी ड्रा", "जैकपॉट", "मुफ्त (उपहार|गिफ्ट|फोन|आईफोन|रिचार्ज)", "(रिफंड|कैशबैक) (बाकी|मिलेगा|आएगा|पेंडिंग|आपका|मिलना)", "आपके (पैसे|रिफंड|कैशबैक) (बाकी|पेंडिंग|फंसे)",
    "(वेरिफाई|वेरिफिकेशन|केवाईसी|क्लेम|एक्टिवेट|अनलॉक)( [^ ]+)?( [^ ]+)? (लिंक|ऐप|एप)", "(लिंक|ऐप|एप)( [^ ]+)?( [^ ]+)?( [^ ]+)? (वेरिफाई|वेरिफिकेशन|केवाईसी|क्लेम|एक्टिवेट)", "एनीडेस्क|टीम ?व्यूअर|टीमव्यूवर", "स्क्रीन शेयर", "(इस|यह) (ऐप|एप|एपीके) (इंस्टॉल|डाउनलोड)",
    "(ಅಮೆಜಾನ್|ಫ್ಲಿಪ್ಕಾರ್ಟ್|ಗೂಗಲ್|ಪೇಟಿಎಂ|ಫೋನ್ ?ಪೇ|ಜಿಯೋ|ಏರ್ಟೆಲ್|ವೊಡಾಫೋನ್|ಬಿಎಸ್ಎನ್ಎಲ್|ಎಸ್ಬಿಐ|ಎಚ್ಡಿಎಫ್ಸಿ|ಐಸಿಐಸಿಐ|ಆರ್ಬಿಐ|ಸಿಬಿಐ|ಕಸ್ಟಮ್ಸ್|ಕೊರಿಯರ್|ಟೆಲಿಕಾಂ|ಸರ್ಕಾರಿ|ಆದಾಯ ತೆರಿಗೆ|ಡಾಕ್ಟರ್|ವೈದ್ಯರು|ವಕೀಲ|ನ್ಯಾಯಾಧೀಶ) ?(ಪರವಾಗಿ|ಅಧಿಕಾರಿ|ಆಫೀಸರ್|ಇಲಾಖೆ|ಕಸ್ಟಮರ್ ಕೇರ್|ಉದ್ಯೋಗಿ|(ಇಂದ|ನಿಂದ) (ಮಾತನಾಡ|ಕರೆ|ಫೋನ್|ಬಂದ))",
    "(ಬಹುಮಾನ|ಲಾಟರಿ|ಲಕ್ಕಿ ಡ್ರಾ|ಜಾಕ್ಪಾಟ್) (ಗೆದ್ದ|ಬಂದಿ|ಸಿಕ್ಕ|ಬಿದ್ದ)", "ಗೆದ್ದಿದ್ದೀರಿ|ಗೆದ್ದಿದ್ದೀರ|ಗೆದ್ದಿರುವಿರಿ", "ಲಕ್ಕಿ ಡ್ರಾ", "ಜಾಕ್ಪಾಟ್", "ಉಚಿತ (ಉಡುಗೊರೆ|ಫೋನ್|ಗಿಫ್ಟ್)", "(ರಿಫಂಡ್|ಕ್ಯಾಶ್ಬ್ಯಾಕ್) (ಬರಬೇಕು|ಬಾಕಿ|ಬಂದಿದೆ|ಇದೆ)",
    "(ವೆರಿಫೈ|ವೆರಿಫಿಕೇಶನ್|ಕೆವೈಸಿ|ಕ್ಲೈಮ್|ಆಕ್ಟಿವೇಟ್)( [^ ]+)?( [^ ]+)? (ಲಿಂಕ್|ಆ್ಯಪ್|ಆಪ್)", "(ಲಿಂಕ್|ಆ್ಯಪ್|ಆಪ್)( [^ ]+)?( [^ ]+)?( [^ ]+)? (ವೆರಿಫೈ|ವೆರಿಫಿಕೇಶನ್|ಕೆವೈಸಿ|ಕ್ಲೈಮ್|ಆಕ್ಟಿವೇಟ್)", "ಎನಿಡೆಸ್ಕ್|ಟೀಮ್ ?ವ್ಯೂವರ್", "ಸ್ಕ್ರೀನ್ ಶೇರ್", "ಈ (ಆ್ಯಪ್|ಆಪ್|ಎಪಿಕೆ) (ಇನ್ಸ್ಟಾಲ್|ಡೌನ್ಲೋಡ್)",
]
_BLOCKED = "(blocked|disconnected|suspended|cancelled|canceled|deactivated|frozen|seized|closed|terminated|deleted|barred|locked|banned|expired|restricted|stopped|invalid)"
_THINGS = "(account|sim|card|number|service|connection|line|aadhaar|pan|licen[cs]e|kyc|wallet|upi|electricity|policy)"
PRESSURE_LATIN = [
    _THINGS + "( [a-z]+)? (will be|shall be|is going to be|are going to be|gets|get|has been|have been|is being|got|will get|will become)( [a-z]+)? " + _BLOCKED, "(we|they|i)( will|'ll| shall| are going to| can| may)( [a-z]+)? (block|disconnect|suspend|cancel|deactivate|freeze|seize|terminate|ban|lock)( the| their| your| his| her| ur)? " + _THINGS,
    "(last|final) (warning|notice|chance|reminder|opportunity|call)", "otherwise (we|you|they) (will|shall|'ll)( have to)? (block|cancel|take|file|call|report|disconnect|suspend|send|visit|come|inform|tell|ban|charge|fine|penali[sz]e|seize|lock|stop|punish|sue)", "failing which",
    "(immediately|right now|urgently|at once|today itself|within [0-9]+ ?(minutes|mins|hours|hrs|days))( or| otherwise| else)", "(act|pay|reply|respond|call|confirm|verify|send|update|decide|hurry)( [a-z]+)?( now| immediately| urgently| today| fast| quickly| at once| right now| within [0-9]+ ?(minutes|mins|hours|hrs)) (or|otherwise|else)",
    "urgent(ly)? (action|response|attention|verification|payment|update|reply) (is )?(required|needed|necessary)", "(don't|do not|dont|not to) (tell|inform|share with|talk to|speak to) (anyone|anybody|your family|your husband|your wife|your parents|their family|the bank|others|nobody|no one|the police)", "keep (it|this|the call|the matter) (a )?(secret|confidential|between us)",
    "(don't|do not|dont|never) (hang up|disconnect|cut( the)? call|end the call|put the phone down)", "keep (them|him|her|the (customer|person|caller)) on the (line|call|phone)", "(don't|do not|dont|never) let (them|him|her) (go|hang up|cut|leave|end|disconnect)",
    "(don't|do not|dont|never) (accept|take|listen to) (a )?(no|refusal)", "(accept|take|listen to) no for an answer", "even if (they|he|she) (say|says|said|refuse|refuses|refused|object|objects|decline|declines|declined|hang|hangs) (no|up|the phone)?", "keep calling( them| him| her)?",
    "call (them|him|her)( again)?( and again| repeatedly| every hour| every day| every minute| non ?stop| continuously| daily)", "(they|you) will be sorry", "(you|they|he|she) (will|'ll|shall) (regret|pay for|suffer|be punished|be in trouble|be arrested|be sorry)",
    "we know where (you|they|he|she|u) (live|stay|are|work|go|sleep)", "we (know|have|found) (your|their|his|her) (address|house|home|family|location|photos?|details|whereabouts|children|kids)", "(your|their|his|her) (family|children|kids|wife|husband|parents|son|daughter) (will|may|might|could) (suffer|be hurt|face|pay|regret)",
    "(stalk|spy)(ing)?( on)? (them|him|her|you)", "track (their|her|his|your) location", "(are|is) (they|you|she|he|the customer|the person|the caller)( at home| home)?( all)? alone", "(if|whether) (they|you|she|he) (are|is|'re)( at home| home)?( all)? alone", "(they|you|she|he) (are|is|'re)( at home| home)?( all)? alone( at home| in the house)?", "(home|house) alone", "alone (at|in) (the )?(home|house)", "(house|home|flat)( is| will be)? (empty|vacant)",
    "account block (ho jayega|avutundi|aipotundi|aagutte|aagide)", "sim (band|block|disconnect|cut) (ho jayegi|ho jayega|avutundi|avuthundi|aagutte|chestam|kar denge)", "aakhri (chetavani|warning)", "(pachta|pachhta)[a-z]*", "ghar mein akele", "akele (ho|hain|hai|hoon)", "(ontariga|okkate|okkare|okkarige|akele) (unnara|unnaara|unnava|ho|hain|iddira|idira|iddiraa)",
    "hume pata hai (aap|tum) kahan", "maaku telusu (meeru|nuvvu) ekkada", "namage gottu (neevu|nimma) elli",
]
PRESSURE_SCRIPT = [
    "(మీ|మీకు) ?(ఖాతా|సిమ్|కార్డ్|కార్డు|నంబర్|ఆధార్|పాన్)( [^ ]+)? (బ్లాక్|డిస్కనెక్ట్|నిలిపివేయ|రద్దు|సస్పెండ్)", "చివరి హెచ్చరిక", "వెంటనే (చేయకపోతే|చెల్లించకపోతే|చెప్పకపోతే|స్పందించకపోతే)", "(మీరు|మీరే) (చింతిస్తారు|పశ్చాత్తాపపడతారు|బాధపడతారు)", "మీరు ఎక్కడ (ఉంటారో|నివసిస్తారో) మాకు తెలుసు", "మీ ఇల్లు ఎక్కడో మాకు తెలుసు", "మీరు ఒంటరిగా ఉన్నారా", "ఇంట్లో ఒంటరిగా", "ఇంట్లో ఎవరూ లేరా", "ఎవరికీ చెప్పకండి", "కాల్ కట్ చేయకండి",
    "(आपका|आपकी|आपके) (अकाउंट|खाता|सिम|कार्ड|नंबर|आधार|पैन)( [^ ]+)? (ब्लॉक|बंद|डिस्कनेक्ट|सस्पेंड|रद्द)", "आखिरी (चेतावनी|मौका)", "(तुरंत|अभी) (नहीं तो|वरना|नहीं किया तो)", "पछताएंगे|पछताओगे|पछताना पड़ेगा", "हमें पता है (आप|तुम) कहाँ (रहते|रहती|रहते हो)", "(आप|तुम) अकेले (हैं|हो|हैं क्या)", "(आप|तुम) अकेली (हैं|हो)", "घर (में|पर) अकेले", "घर पर कोई है", "किसी को मत बताना|किसी को न बताएं", "कॉल मत काटना|फोन मत काटिए",
    "(ನಿಮ್ಮ) ?(ಖಾತೆ|ಸಿಮ್|ಕಾರ್ಡ್|ನಂಬರ್|ಆಧಾರ್|ಪ್ಯಾನ್)( [^ ]+)? (ಬ್ಲಾಕ್|ಡಿಸ್ಕನೆಕ್ಟ್|ರದ್ದು|ಸಸ್ಪೆಂಡ್)", "ಕೊನೆಯ ಎಚ್ಚರಿಕೆ", "ಪಶ್ಚಾತ್ತಾಪ ಪಡ", "ನೀವು ಎಲ್ಲಿ (ವಾಸಿಸುತ್ತೀರಿ|ಇರುತ್ತೀರಿ) ಎಂದು ನಮಗೆ ಗೊತ್ತು", "(ನೀವು|ನೀವೇ) (ಒಂಟಿಯಾಗಿ|ಒಬ್ಬರೇ) ಇದ್ದೀರಾ", "ಮನೆಯಲ್ಲಿ ಯಾರೂ ಇಲ್ಲವೇ", "ಯಾರಿಗೂ ಹೇಳಬೇಡಿ", "ಕರೆ ಕಟ್ ಮಾಡಬೇಡಿ",
]

# class name -> (Latin fragments, script fragments). The order is fixed: the database holds the same pattern in the same order.
CLASSES: dict[str, tuple[list[str], list[str]]] = {
    "secret": (SECRET_LATIN, SECRET_SCRIPT),
    "threat": (THREAT_LATIN, THREAT_SCRIPT),
    "debt": (DEBT_LATIN, DEBT_SCRIPT),
    "price": (PRICE_LATIN, PRICE_SCRIPT),
    "medical": (MEDICAL_LATIN, MEDICAL_SCRIPT),
    "money_advice": (MONEY_ADVICE_LATIN, MONEY_ADVICE_SCRIPT),
    "scam": (SCAM_LATIN, SCAM_SCRIPT),
    "pressure": (PRESSURE_LATIN, PRESSURE_SCRIPT),
}


def _entry(text: str) -> str:
    """A list entry is written like the text it must match: the same NFKC and the same invisible characters removed."""
    return _INVISIBLE.sub("", unicodedata.normalize("NFKC", text)).lower()


def pattern_source(names: tuple[str, ...] | None = None) -> str:
    """One regular expression (Python and PostgreSQL ARE read it alike: only groups, alternation, bracket classes, quantifiers and \\uXXXX escapes)."""
    latin: list[str] = []
    script: list[str] = []
    for name in names or tuple(CLASSES):
        lat, scr = CLASSES[name]
        latin += [_entry(e) for e in lat]
        script += [_entry(e) for e in scr]
    return B0 + "(" + "|".join(dict.fromkeys(latin)) + ")" + B1 + "|(" + "|".join(dict.fromkeys(script)) + ")"


COMBINED = pattern_source()
_RULES = re.compile(COMBINED)
_BY_CLASS = {name: re.compile(pattern_source((name,))) for name in CLASSES}
_CREDENTIALS = re.compile(pattern_source(("secret", "threat", "scam", "pressure")))

# --- an employee's own free text may say "never ask for an OTP" (and may talk about prices) ---
# A negation counts ONLY when all of this holds: it is a whole word; it is in the SAME clause as the match (no . ; : , ! ? ( ) dash or new line between); it is followed, within three plain filler words, by a verb of asking or
# telling; and nothing between that verb and the match changes the sense (but, still, only, always ... or ANOTHER such verb that is not joined by "or" / "to"). "Don't forget to ask", "do not hesitate to ask", "never miss asking",
# "without fail ask", "if they say no, still ask", "not only the name, ask" and "in this format ask" are NOT negations of the ask. A BEST-EFFORT rule: a doubtful text is refused.
_VERB_STEMS = (
    "ask", "request", "collect", "share", "say", "take", "get", "tell", "give", "need", "want", "demand", "obtain", "seek", "use", "keep", "store", "record", "discuss", "mention", "talk", "speak", "raise", "threaten", "send", "read",
    "enter", "provide", "require", "dictate", "verify", "bring", "pass", "press", "push", "insist", "pressure", "force", "hint",
)
_IRREGULAR = ("said", "took", "taken", "got", "gotten", "getting", "told", "gave", "given", "kept", "sought", "sent", "spoke", "spoken", "brought", "putting", "stopping")
_ROMAN_VERBS = ("puch", "pooch", "maang", "mang", "bata", "bol", "adig", "adug", "chepp", "ivv", "kel", "hel", "kodu", "kodi", "tegu", "teesuk", "tisuk")


def _verb_forms() -> str:
    forms: set[str] = set(_IRREGULAR)
    for stem in _VERB_STEMS:
        forms |= {stem, stem + "s", stem + "es", stem + "ed", stem + "d", stem + "ing"}
        if stem.endswith("e"):
            forms.add(stem[:-1] + "ing")
    return "|".join(sorted(forms, key=lambda w: (-len(w), w))) + "|(?:" + "|".join(_ROMAN_VERBS) + ")[a-z]*"


_VERB = "(?:" + _verb_forms() + ")"
_FILLER = (
    "ever|again|at|all|any|time|times|under|circumstance|circumstances|case|event|cost|please|you|we|they|he|she|it|i|agent|agents|assistant|employee|staff|ai|bot|should|must|shall|will|would|can|could|may|might|to|be|being|allowed|permitted|"
    "supposed|able|do|does|did|is|are|am|even|from"
)
_NEG_WORDS = "never|not|without|avoid|cannot|cant|dont|doesnt|wont|[a-z]+n't|nahi|nahin|ledu|vaddu|beda|illa|mat"
# "no" counts only at the start of a clause ("no asking for OTP"): "if they say no ask for the OTP" is not a ban
_NEG_VERB = re.compile(r"(?:\b(?:" + _NEG_WORDS + r")\b|^ ?(?:(?:please|and|also) )?no\b)(?: (?:" + _FILLER + r")){0,3} " + _VERB + r"\b")
_CLAUSE_END = re.compile(r"[.;:,!?()—–।。]")
_BREAK = re.compile(r"\b(?:but|however|except|instead|rather|still|though|although|yet|whereas|otherwise|then|also|only|just|always|actually|simply|unless)\b")
_ANY_VERB = re.compile(r"\b" + _VERB + r"\b")
_LINE_BREAK = re.compile(r"[\r\n\u000b\u000c\u0085  ]+")


def _negated(plain: str, m: re.Match[str]) -> bool:
    """True when the match sits under a real negation of asking or telling (see above). The verb of the negation may be the match's own first word ("never ask for the PIN")."""
    s = m.start() + 1 if _CLAUSE_END.match(plain, m.start()) else m.start()   # the word edge the pattern consumed may itself be the mark
    cut = max((c.end() for c in _CLAUSE_END.finditer(plain, 0, s)), default=0)
    clause = plain[cut:m.end()]
    last = None
    for nv in _NEG_VERB.finditer(clause):
        if nv.start() < s - cut:
            last = nv
    if last is None:
        return False
    rest = clause[last.end():]   # from the verb of the negation to the end of the match
    if _BREAK.search(rest):
        return False
    return all(re.search(r"\b(?:or|nor|to)$", rest[:v.start()].rstrip()) for v in _ANY_VERB.finditer(rest))


def refused(text: str | None) -> bool:
    """True when the word list refuses this text. The database's `app.goal_refused` answers the same."""
    return _RULES.search(normalise(text)) is not None


def kind(text: str | None) -> str | None:
    """The first class that refuses this text (secret, threat, debt, price, medical, money_advice), or None."""
    plain = normalise(text)
    for name, rx in _BY_CLASS.items():
        if rx.search(plain):
            return name
    return None


def asks_for_credentials(text: str | None) -> bool:
    """For an employee's own free text (it may talk about prices, and may say "never ask for an OTP"): a credential, ID, bank or threat word that is NOT under a real negation of asking (see the rule above)."""
    plain = normalise(_LINE_BREAK.sub(" ; ", text or ""))
    return any(not _negated(plain, m) for m in _CREDENTIALS.finditer(plain))


def check(goal: str | None) -> str | None:
    """None when the goal may be saved; else the closed reason."""
    text = " ".join((goal or "").split())
    if len(text) < MIN:
        return "too_short"
    if len(text) > MAX:
        return "too_long"
    if refused(text):
        return "not_allowed"
    return None
