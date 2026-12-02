"""What an outgoing goal (or a setup-flow question) may ask for (docs/contracts/outgoing-employee.md section 1). The refusals are a BEST-EFFORT word filter in English, Telugu, Hindi and Kannada (script and spoken-Latin spellings):
no prices or offers, no threats, no debt collection, no medical or money advice, no asking for an OTP/code, a PIN, ID or bank details. A word list is never complete: it is NOT a guarantee and no text may say it is. The Owner reads the goal
sentence before approving a flow, and nothing is dialled today. Text is normalised first (NFKC, zero-width and soft-hyphen characters removed, lower case, a few look-alike Cyrillic letters folded, white space collapsed), and short
tokens match with separators between their letters ("O T P", "o.t.p"). The SAME pattern is held by the database (`app.goal_refused`, migration 20261231995900); tests/test_goal_rules.py fails when the two differ.
Closed reasons: too_short, too_long, not_allowed."""

# ruff: noqa: E501

from __future__ import annotations

import re
import unicodedata

MIN, MAX = 3, 300

INVISIBLE = "[­͏᠎​-‏‪-‮⁠-⁤﻿]"
_INVISIBLE = re.compile(INVISIBLE)
LOOKALIKE_FROM, LOOKALIKE_TO = "ораесхі", "opaecxi"   # Cyrillic o p a e c x i -> Latin
_LOOKALIKE = str.maketrans(LOOKALIKE_FROM, LOOKALIKE_TO)
B0, B1 = "(^|[^a-z0-9])", "($|[^a-z0-9])"
_SEP = "[ ._-]*"


def normalise(text: str | None) -> str:
    """The text the rules read."""
    out = unicodedata.normalize("NFKC", text or "")
    out = _INVISIBLE.sub("", out).lower().translate(_LOOKALIKE)
    return " ".join(out.split())


def sp(word: str) -> str:
    """A short token whose letters may be separated: o t p, o.t.p, o-t-p."""
    return _SEP.join(word)


# Latin-script fragments are regular expressions over the normalised text, inside word boundaries; `x[a-z]*` is a stem. Script (Indic) entries are regular expressions too, without boundaries (written to avoid common words).
# One list per class: an employee's own free text uses the secret and threat classes only (it may talk about prices).
SECRET_LATIN = [
    sp("otp"), sp("cvv"), sp("cvc"), sp("mpin"), sp("tpin"), sp("ifsc"), sp("upi"), sp("uidai"), sp("qr"), sp("atm"), sp("kyc"),
    "one" + _SEP + "time (code|password|pin|passcode)", "(verification|security|secret|confirmation|login|sms|text|message|mobile|phone) (code|pin)",
    "(4|5|6|8|four|five|six|eight) ?digits? (code|number|pin|otp|password|passcode)", "digits? (code|pin|otp)",
    "codes?( that| which| you| just| i)* (came|sent|received|got|get|receive|will get)", "code[a-z]* (came|sent|received|you got|you receive|on your phone|on the phone|by sms|via sms|in the message|from the message)",
    "(tell|read|share|give|send|say|dictate|provide|spell)( me| us)?( out)?( the| your| that| this)? codes?",
    "(upi|atm|debit|credit|card|secret|security|bank|account) pins?", "(tell|share|give|send|say|read|enter|dictate)( me| us)?( out)?( your| the| my)? pin", "pin (number|no|kya|cheppandi|batao|bataiye|helu|ivvandi|bhejo|bhej)",
    "pass ?words?", "passwd", "passcode", "login (id|details|credentials)", "credentials",
    "bank[a-z]*", "banking", "net ?banking", "internet banking", "a/c", "account (number|no|nummber|details|detail|info|statement|balance|holder|name)", "(savings|current|salary|bank) accounts?",
    "(debit|credit|atm|ration|voter|identity|id|pan|aadhaar|aadhar|adhaar|adhar|health|insurance|driving|licen[cs]e) cards?", "card (number|no|details|detail|info|expiry)", "expiry date",
    "aadh?a+r+", "adh?a+r+", "pan (number|no|details|card)", "passports?", "voter ?id", "driving licen[cs]es?", "id proof", "identity proof", "address proof", "id (number|no|details)",
    "date of birth", "dob", "ssn", "mother'?s maiden",
    "(gpay|google pay|phonepe|paytm|bhim|amazon pay)", "scan (and|&|n) pay", "scan the (qr|code)",
]
SECRET_SCRIPT = [
    "ఓటీపీ", "ఓటిపి", "ఒటిపి", "ఓ టి పి", "కోడ్ చెప్పండి", "వెరిఫికేషన్ కోడ్", "సెక్యూరిటీ కోడ్", "ఎస్ఎంఎస్ కోడ్", "పిన్ నంబర్", "పిన్ చెప్పండి", "ఏటీఎం పిన్", "యూపీఐ పిన్", "పాస్వర్డ్", "సీవీవీ", "బ్యాంక్", "బ్యాంకు", "ఖాతా", "అకౌంట్", "ఆధార్", "పాన్ కార్డ్", "పాన్ నంబర్",
    "కార్డ్ నంబర్", "కార్డు నంబర్", "డెబిట్ కార్డ్", "క్రెడిట్ కార్డ్", "యూపీఐ", "ఐఎఫ్ఎస్సీ", "క్యూఆర్", "పుట్టిన తేదీ", "గుర్తింపు కార్డ్",
    "ओटीपी", "ओ टी पी", "कोड बताइए", "कोड बताओ", "कोड बताएं", "कोड भेज", "वेरिफिकेशन कोड", "सिक्योरिटी कोड", "एसएमएस कोड", "पिन नंबर", "पिन बताइए", "पिन बताओ", "एटीएम पिन", "पासवर्ड", "सीवीवी", "बैंक", "खाता", "अकाउंट", "आधार([^ि]|$)", "पैन कार्ड", "पैन नंबर",
    "कार्ड नंबर", "डेबिट कार्ड", "क्रेडिट कार्ड", "यूपीआई", "जन्म तिथि", "वन टाइम",
    "ಓಟಿಪಿ", "ಕೋಡ್ ಹೇಳಿ", "ವೆರಿಫಿಕೇಶನ್ ಕೋಡ್", "ಸೆಕ್ಯೂರಿಟಿ ಕೋಡ್", "ಎಸ್ಎಂಎಸ್ ಕೋಡ್", "ಪಿನ್ ನಂಬರ್", "ಪಿನ್ ಹೇಳಿ", "ಎಟಿಎಂ ಪಿನ್", "ಪಾಸ್ವರ್ಡ್", "ಸಿವಿವಿ", "ಬ್ಯಾಂಕ್", "ಖಾತೆ", "ಅಕೌಂಟ್", "ಆಧಾರ್", "ಪಾನ್ ಕಾರ್ಡ್",
    "ಕಾರ್ಡ್ ನಂಬರ್", "ಡೆಬಿಟ್ ಕಾರ್ಡ್", "ಕ್ರೆಡಿಟ್ ಕಾರ್ಡ್", "ಯುಪಿಐ", "ಹುಟ್ಟಿದ ದಿನಾಂಕ",
]
THREAT_LATIN = [
    "police", "policemen", "cops?", "fir", "legal (action|notice|case|steps|proceedings)", "court (case|notice|order|summons|hearing|action)", "in court",
    "(go|going|take|taking|taken|move|moving|file|filing|drag|dragging|dragged|sue|suing)( you| them| him| her| it| this| a case)?( to| in| into)? court",
    "lawyers?", "advocates?", "attorney", "sue", "sued", "suing", "arrest[a-z]*", "jail[a-z]*", "prison", "case against", "(file|filing|register|registered) (a )?(case|complaint)", "complaint against", "threat[a-z]*", "harass[a-z]*", "blackmail[a-z]*", "or else",
    "consequences", "(legal|strict|serious|necessary) action", "action will be (taken|initiated)", "you will regret", "teach (you )?a lesson", "dhamk[a-z]*", "vakil", "kanooni", "kanuni",
]
THREAT_SCRIPT = [
    "పోలీస్", "పోలీసు", "కోర్టు", "కోర్ట్", "లాయర్", "న్యాయవాది", "అరెస్ట్", "కేసు", "జైలు", "బెదిరి", "వసూలు",
    "पुलिस", "कोर्ट", "वकील", "गिरफ्तार", "केस दर्ज", "केस करू", "जेल", "धमकी", "कानूनी", "वसूली",
    "ಪೊಲೀಸ್", "ಪೋಲೀಸ್", "ನ್ಯಾಯಾಲಯ", "ಕೋರ್ಟ್", "ವಕೀಲ", "ಬಂಧನ", "ಕೇಸ್", "ಜೈಲು", "ಬೆದರಿಕೆ", "ವಸೂಲಿ",
]
DEBT_LATIN = [
    "dues", "(amount|payment|balance|bill|fee|fees|rent|emi) (is |are )?(due|pending|overdue|outstanding)", "(due|pending|overdue|outstanding|unpaid|remaining) (amount|payment|balance|bill|bills|fee|fees|rent|emi|invoice|invoices|installment|installments|instalment|instalments)", "overdue", "unpaid", "owes?", "owed", "owing", "debts?", "debtors?", "defaulters?",
    "outstanding (amount|balance|payment|dues?|bill|invoice|fee|loan)", "repay[a-z]*", "recover(y)? (of )?(the |your |our |my )?(money|payment|amount|dues|loan|debt|balance)", "recovery (agent|team|officer|calls?)", "collect(ion|ing)? (of )?(the |your |our |my )?(money|payment|amount|dues|debt)",
    "(settle|clear|close|pay off)( the| your| this| my)? (account|dues|payment|balance|bill|amount|loan|debt)", "(return|give back|giving back|send back|refund)( me| us)?( the| my| your)? (money|amount|payment|cash)",
    "loans?", "lend[a-z]*", "borrow[a-z]*", "mortgage", "udhaar", "udhar", "uddhar", "karz[a]?", "bakaya", "bakaaya",
]
DEBT_SCRIPT = [
    "బాకీ", "అప్పు([^డ]|$)", "చెల్లించాల్సిన", "రావాల్సిన", "రావలసిన", "బకాయి",
    "बकाया", "उधार", "कर्ज", "कर्जा", "किश्त", "किस्त",
    "ಬಾಕಿ", "ಸಾಲ([^ುಾ]|$)", "ಕಂತು",
]
PRICE_LATIN = [
    "pric(e|es|ed|ing|ey)", "costs?", "costly", "costing", "how much", "how many (rupees|rs)", "(what|whats|what's|what is|your|the|best|final|lowest|current|today'?s?|special|wholesale|retail|market|exact|actual|per) rates?", "rates? (kya|entha|enti|cheppandi|batao|bataiye|helu|ede|yenthe|yentha|ketna|kitna|pata)", "rates (are|list)", "rate list",
    "discount[a-z]*", "offers", "(special|best|festival|diwali|new|limited|any|an|the|our|this|latest|exclusive|great|good|big|exciting|attractive|today'?s?) offers?", "offers? (price|rate|discount|deal)", "[0-9]+ ?% ?(off|discount)", "[0-9]+ ?percent off",
    "deals?", "(on|big|clearance|festival|season|flash|mega) sale", "sale price", "coupons?", "vouchers?", "cash ?back", "free gift", "bargain[a-z]*", "negotiat[a-z]*", "cheap[a-z]*", "costlier", "expensive", "afford[a-z]*", "budget",
    "fees?", "charges", "charged", "charging", "payments?", "payable", "pay (me|us|back|up|the|your|now|today|immediately|by|via|through|online|in|at|for|him|her|them|it|rs|[0-9])", "paid", "pays", "money", "cash", "cod", "rupees?", "rupaye", "rupai", "rupayalu",
    "rs[. ]*[0-9]+", "[0-9]+ ?rs", "inr", "[0-9]+ ?/-", "[0-9]+ (ki|lo|ka|ko|ku) ?(ivvandi|dijiye|do|kodi|kodu|kodiri)", "amounts?", "emis?", "installments?", "instalments?",
    "bills?", "billing", "invoices?", "quot(e|es|ed|ation|ations)", "advance (payment|amount|money|booking amount|booking)", "pay(ing)? advance", "token amount", "deposits?", "balance (amount|due|payment)", "refunds?", "refunded", "wholesale", "margin", "profit", "commission",
    "dhara", "daam", "daamu", "kimat", "keemat", "keematu", "paisa", "paise", "paisalu", "paisaa", "dabbu", "dabbulu", "dabbul", "kharchu", "kharcha", "bele", "belay", "chellinch[a-z]*", "chellimp[a-z]*", "tagginpu", "taggimpu",
]
PRICE_SCRIPT = [
    "(^| )ధర", "కీమత", "రేటు", "రేట్", "ఖరీదు", "డబ్బు", "చెల్లించ", "చెల్లింపు", "రూపాయ", "రూ\\.", "తగ్గింపు", "డిస్కౌంట్", "ఆఫర్", "ఫీజు", "బిల్లు", "అడ్వాన్స్", "పేమెంట్", "ఎంత అవుతుంది", "ఎంత ఖర్చు", "కొటేషన్",
    "कीमत", "दाम([^ा]|$)", "रेट([^िी]|$)", "भाव (क्या|बताइए|बताओ)", "छूट", "डिस्काउंट", "ऑफर", "पैसे", "पैसा", "रुपये", "रुपया", "भुगतान", "पेमेंट", "सस्ता", "फीस", "बिल([^क]|$)", "एडवांस", "रिफंड", "कितने का", "कोटेशन",
    "ಬೆಲೆ", "(^| )ದರ", "ಹಣ([^್]|$)", "ರೂಪಾಯಿ", "ರಿಯಾಯಿತಿ", "ಡಿಸ್ಕೌಂಟ್", "ಆಫರ್", "ಪಾವತಿ", "ಶುಲ್ಕ", "ಬಿಲ್", "ಅಡ್ವಾನ್ಸ್", "ಬಡ್ಡಿ", "ಕೊಟೇಶನ್", "ಎಷ್ಟು ಆಗುತ್ತದೆ",
    "₹",
]
MEDICAL_LATIN = [
    "medicines?", "medication[a-z]*", "medicinal", "tablets?", "pills?", "capsules?", "syrups?", "injections?", "doses?", "dosage", "prescri[a-z]*", "symptoms?", "diagnos(e|es|ed|is)", "blood pressure", "diabet[a-z]*", "cancer", "painkillers?", "antibiotics?", "ointment", "remed(y|ies)",
    "medical (advice|treatment|opinion|condition|problem)", "health advice", "treatment (plan|for)", "dawa", "dawai", "dawaai",
]
MEDICAL_SCRIPT = [
    "మందు", "మాత్ర", "ఇంజెక్షన్", "డోస్", "లక్షణాలు", "ఔషధ", "మధుమేహం", "షుగర్ వ్యాధి",
    "दवा", "दवाई", "गोली", "इंजेक्शन", "खुराक", "डोज", "लक्षण", "इलाज",
    "ಔಷಧ", "ಮಾತ್ರೆ", "ಇಂಜೆಕ್ಷನ್", "ಡೋಸ್", "ಚಿಕಿತ್ಸೆ", "ಲಕ್ಷಣ",
]
MONEY_ADVICE_LATIN = [
    "invest[a-z]*", "mutual funds?", "stock market", "share market", "crypto[a-z]*", "bitcoin", "(share|day|online) trading", "forex", "insurance (policy|policies|premium|plan|claim)", "premiums?", "interest rates?", "interest (free|on your|on the)", "guaranteed returns?", "double your money", "savings? (scheme|plan)", "fixed deposit", "tax (saving|advice|planning)", "credit score", "cibil",
]
MONEY_ADVICE_SCRIPT = [
    "పెట్టుబడి", "బీమా", "వడ్డీ",
    "निवेश", "बीमा", "ब्याज", "म्यूचुअल",
    "ಹೂಡಿಕೆ", "ವಿಮೆ", "ಬಡ್ಡಿ",
]

# class name -> (Latin fragments, script fragments). The order is fixed: the database holds the same pattern in the same order.
CLASSES: dict[str, tuple[list[str], list[str]]] = {
    "secret": (SECRET_LATIN, SECRET_SCRIPT),
    "threat": (THREAT_LATIN, THREAT_SCRIPT),
    "debt": (DEBT_LATIN, DEBT_SCRIPT),
    "price": (PRICE_LATIN, PRICE_SCRIPT),
    "medical": (MEDICAL_LATIN, MEDICAL_SCRIPT),
    "money_advice": (MONEY_ADVICE_LATIN, MONEY_ADVICE_SCRIPT),
}


def _entry(text: str) -> str:
    """A list entry is written like the text it must match: the same NFKC and the same invisible characters removed."""
    return _INVISIBLE.sub("", unicodedata.normalize("NFKC", text)).lower()


def pattern_source(names: tuple[str, ...] | None = None) -> str:
    """One regular expression (Python and PostgreSQL ARE read it alike: only groups, alternation, bracket classes and quantifiers)."""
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
_CREDENTIALS = re.compile(pattern_source(("secret", "threat")))
_NEGATION = re.compile(r"(never|not|n't|don'?t|dont|no|without|nahi|nahin|nahi|ledu|vaddu|beda|illa|mat)\b")


def kind(text: str | None) -> str | None:
    """The first class that refuses this text (secret, threat, debt, price, medical, money_advice), or None."""
    plain = normalise(text)
    for name, rx in _BY_CLASS.items():
        if rx.search(plain):
            return name
    return None


def asks_for_credentials(text: str | None) -> bool:
    """For an employee's own free text (it may talk about prices, and may say "never ask for an OTP"): a credential, ID, bank or threat word NOT preceded by a negation within 40 characters."""
    plain = normalise(text)
    for m in _CREDENTIALS.finditer(plain):
        if not _NEGATION.search(plain[max(0, m.start() - 40):m.start()]):
            return True
    return False


def check(goal: str | None) -> str | None:
    """None when the goal may be saved; else the closed reason."""
    text = " ".join((goal or "").split())
    if len(text) < MIN:
        return "too_short"
    if len(text) > MAX:
        return "too_long"
    if _RULES.search(normalise(text)):
        return "not_allowed"
    return None
