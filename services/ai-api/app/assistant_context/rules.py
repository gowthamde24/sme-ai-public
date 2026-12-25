"""The plain rules of the owner's notes (job EB part A): the size, the gentle headings, what a school's notes may not say, how a change is described, and what looks like a list of people. Pure functions."""

from __future__ import annotations

import re

from app.employees import apply

MAX_NOTES = 20_000
USED_BY = ("chats", "calls", "ask", "drafts", "replies")

# the gentle headings the screen offers; the owner fills or ignores them
PROMPTS: tuple[tuple[str, str, str], ...] = (
    ("about", "What we sell", "In a few lines: what the business sells and who buys it."),
    ("prices", "Prices and ranges", "Prices or ranges you are happy for the assistant to know. It still asks you before it quotes one to a customer."),
    ("delivery", "Delivery areas and charges", "Where you deliver, how long it takes, what it costs."),
    ("timings", "Timings", "Opening hours, holidays, the best time to call."),
    ("payment", "Payment terms", "Advance, credit days, UPI, cheque, GST."),
    ("always_say", "What to always say", "Lines the assistant should always include."),
    ("never_say", "What never to say or promise", "Things it must not say, promise or discuss."),
    ("discounts", "Discounts", "When a discount is possible and who decides."),
    ("handover", "When to hand over to me", "Situations where you want to talk to the customer yourself."),
    ("tone", "Tone", "Formal or friendly, how to address people, language mix."),
    ("faq", "Questions customers ask", "A question and your answer, one after another."),
)

# what a school's notes may not make the assistant discuss (the child-data rule): fees, marks and results, dues, and children's details. Words in English, Telugu, Hindi and Kannada.
_SCHOOL = {
    "fees": re.compile(r"\bfees?\b|ఫీజు|फीस|शुल्क|ಶುಲ್ಕ", re.IGNORECASE),
    "marks": re.compile(r"\bmarks?\b|\bgrades?\b|\bresults?\b|\brank(?:s|ing)?\b|\breport cards?\b|మార్కు|ఫలిత|अंक|नतीजे|परिणाम|ಅಂಕ|ಫಲಿತಾಂಶ", re.IGNORECASE),
    "dues": re.compile(r"\bdues?\b|\boutstanding\b|\bpending amount\b|బకాయి|बकाया|ಬಾಕಿ", re.IGNORECASE),
    "children": re.compile(r"\bchild(?:ren)?(?:'s)?\b|\bpupils?\b|\bkids?\b|\bwards?\b|పిల్ల|बच्च|ಮಕ್ಕಳ", re.IGNORECASE),
}
SCHOOL_MESSAGE = "In a school's notes the assistant cannot be told to talk about fees, marks, dues or children's details. Take that part out; the school's own screens keep those."


# ---- from here to `general_fee`: NOT USED yet (app/employees/apply.SCHOOL_TELLS_FEES). With it the general fees may be in the notes ("Class 5 fee is Rs 18,000 a year", "the fee is due by 10 June"), one child's never.
_FEE = r"(?:fees?|amounts?|payments?|balance|money)"
_SCHOOL_WITH_FEES = {
    "marks": re.compile(r"\bmarks?\b|\bgrades\b|\bgrades? (?:card|sheet|report)s?\b|\b(?:his|her|their) grade\b|\bresults?\b|\brank(?:s|ing)?\b|\breport cards?\b|మార్కు|ఫలిత|अंक|नतीजे|परिणाम|ಅಂಕ|ಫಲಿತಾಂಶ", re.IGNORECASE),
    "dues": re.compile(r"\bdues\b|\bdue (?:from|amount|fees?|is|of|till|until|since)\b|\bow(?:e|es|ed|ing)\b|\barrears\b|\boutstanding\b|\bunpaid\b|\bdefaulters?\b"
                       rf"|\bpending {_FEE}\b|\b{_FEE} (?:\w+ )?(?:is |are |still )*(?:pending|overdue)\b|\bbalance {_FEE}\b|\bfee balance\b|\bremaining\b(?! (?:seats?|places?|days?|vacanc))"
                       r"|\b(?:has|have|had)(?: not|n't) (?:yet )?(?:paid|cleared)\b|\bstill (?:has|have|needs?) to pay\b|\b(?:has|needs) to pay\b|\byet to pay\b|(?<!be )(?<!is )(?<!are )\bpaid (?:rs\.? ?|₹ ?)?\d"
                       r"|బకాయి|బాకీ|బాకి|పెండింగ్|మిగతా ఫీ|మిగిలిన ఫీ|ఇంకా [^.\n]{0,20}కట్టాలి|बकाया|पेंडिंग|(?:फीस|फ़ीस|शुल्क|पैसे|रुपये)\s+(?:अभी\s+)?(?:बाकी|बाक़ी)|(?:बाकी|बाक़ी)\s+(?:फीस|फ़ीस|शुल्क|पैसे|रुपये)|ಬಾಕಿ|ಪೆಂಡಿಂಗ್|ಉಳಿದ ಫೀ", re.IGNORECASE),
    "children": re.compile(r"\bchild(?:ren)?(?:'s)?\b|\bpupils?\b|\bkids?\b|\bwards?\b|పిల్ల|बच्च|ಮಕ್ಕಳ", re.IGNORECASE),
}
# said of everybody, not of one child: taken out before the words above are looked for
_EVERYBODY = re.compile(r"\b(?:new|all|every|each|any|per|other|more) (?:child(?:ren)?|kids?|pupils?)\b|\b(?:each|every|a|any|the) (?:new )?(?:student|parent|family|applicant|candidate) (?:has|needs) to pay\b", re.IGNORECASE)

# ---- whose fee is it? The words a school's own fee lines are written with. A capitalised word that is not among them, or a line that begins with another word, may be a child's name (nobody can tell from the letters)
_WORDS = frozenset("""
school schools college academy institute vidyalaya high convent public international trust class classes grade grades std standard section nursery lkg ukg pre primary kg kindergarten montessori playgroup play middle secondary higher senior junior inter
intermediate degree cbse icse ssc igcse state board english telugu hindi kannada medium english maths mathematics science social physics chemistry biology commerce arts mpc bipc cec
admission admissions registration application prospectus tuition term terms first second third fourth annual annually yearly year years month monthly months quarterly quarter half week weekly session instalment installment instalments installments
fee fees fees. రూ రు रु रू ರೂ only just max maximum min minimum least most than between charge charges deposit caution donation fund total amount cost costs price prices rate rates rs inr rupees gst late fine concession discount sibling siblings scholarship
bus van transport route hostel mess food lunch snacks meals boarding day scholar residential lab library computer computers uniform uniforms book books notebook notebooks stationery shoes tie belt diary bag exam exams examination id card activity activities
sports games swimming karate music dance drawing art yoga abacus vedic robotics coding handwriting phonics ncc scouts chess cricket football badminton skating coaching spoken summer camp tour trip picnic function smart digital online special extra development maintenance building
january february march april may june july august september october november december monday tuesday wednesday thursday friday saturday sunday academic
the a an this these that our we us you your it its is are be will for from to of in on at by per and or not no with without including plus only also all any each every new old both one two three four five six seven eight nine ten other others more general
what how much many which when where who why can could do does did should would there here please yes customers ask answer note notes important approx approximately about around up upto starting starts parents parent students student children child kids staff teachers
due before after until till end date depends depending based distance pay paid payable payment payments cash cheque upi card collected collect charged extra free facility facilities details structure separate separately optional compulsory refundable non office timing timings open
మా మన ఈ ఫీజు ఫీజులు ఫీస్ క్లాస్ తరగతి తరగతులు నర్సరీ ఎల్కేజీ యూకేజీ స్కూల్ పాఠశాల అడ్మిషన్ ట్యూషన్ టర్మ్ బస్ బస్సు హాస్టల్ యూనిఫాం పుస్తకాలు పుస్తకాల పరీక్ష సంవత్సరానికి నెలకు సంవత్సరం నెల మొదటి రెండవ మూడవ రెండో మూడో నాలుగో ఐదో ఆరో ఏడో ఎనిమిదో తొమ్మిదో పదో మొత్తం కొత్త ప్రతి ల్యాబ్ వార్షిక రవాణా
हमारे हमारी इस फीस फ़ीस शुल्क कक्षा क्लास नर्सरी एलकेजी यूकेजी स्कूल एडमिशन प्रवेश दाखिला ट्यूशन टर्म बस हॉस्टल यूनिफॉर्म किताबें किताबों परीक्षा सालाना वार्षिक साल महीने मासिक पहली दूसरी तीसरी चौथी पांचवीं पाँचवीं छठी सातवीं आठवीं नौवीं दसवीं कुल नए नई हर लैब
ನಮ್ಮ ಈ ಫೀಸ್ ಶುಲ್ಕ ತರಗತಿ ಕ್ಲಾಸ್ ನರ್ಸರಿ ಎಲ್‌ಕೆಜಿ ಯುಕೆಜಿ ಶಾಲೆ ಶಾಲೆಯ ಸ್ಕೂಲ್ ಅಡ್ಮಿಷನ್ ಪ್ರವೇಶ ಟ್ಯೂಷನ್ ಟರ್ಮ್ ಬಸ್ ಹಾಸ್ಟೆಲ್ ಯೂನಿಫಾರ್ಮ್ ಪುಸ್ತಕ ಪುಸ್ತಕಗಳು ಪರೀಕ್ಷೆ ವಾರ್ಷಿಕ ವರ್ಷಕ್ಕೆ ತಿಂಗಳಿಗೆ ವರ್ಷ ತಿಂಗಳು ಒಂದನೇ ಎರಡನೇ ಮೂರನೇ ನಾಲ್ಕನೇ ಐದನೇ ಆರನೇ ಏಳನೇ ಎಂಟನೇ ಒಂಬತ್ತನೇ ಹತ್ತನೇ ಒಟ್ಟು ಹೊಸ ಪ್ರತಿ ಲ್ಯಾಬ್
""".casefold().split())
_WORD = re.compile(r"(?:(?!\d)[^\W_]|[\u0900-\u0963\u0970-\u0dff\u200c\u200d])+")
# what is written on to a number or a noun, never a name
_SMALL = frozenset("వ వది ో వీ నే ನೇ ನೆ वीं वी वां वा ली री थी ठी की का के को में th st nd rd k".split())
_MAYBE_NAME = re.compile(r"(?:\b(?:of|for)|\d{3,}(?: ?/-)?)[ ,:-]+(?!(?:st|nd|rd|th|k)\b)([A-Za-z]{3,})", re.IGNORECASE)
_BEFORE_AMOUNT = re.compile(r"((?:(?!\d)[^\W_]|[\u0900-\u0963\u0970-\u0dff\u200c\u200d])+)[\s,:(.-]*(?:(?:rs|inr|రూ|रु|रू|ರೂ)\b\.?|₹)?[\s:-]*(?:\d{3}|\d{1,2},\d)", re.IGNORECASE)
_SCHOOL_NAME = re.compile(r"\b(?:[A-Z][\w.']* ){1,4}(?=(?:School|College|Academy|Institute|Vidyalaya|Convent|High)\b)")
_PLACE = re.compile(r"\b(?:to|at|in|near|via|towards) (?:[A-Z]\w+[ ,]*(?:and )?){1,3}")   # "bus to Dharmavaram"
_CLASS_NO = r"(?:(?:class|grade|std\.?|standard) ?(?:\d{1,2}|[ivx]+)\b(?![,\d])|\d{1,2}(?:st|nd|rd|th)? (?:class|grade|std|standard)\b|lkg\b|ukg\b|nursery\b)"
_NAMES_CLASS = re.compile(rf"^\W*((?:[^\W\d_]{{2,}}\.? ){{1,2}})\W*{_CLASS_NO}", re.IGNORECASE | re.MULTILINE)
_NAMES_FEE = re.compile(r"\b([A-Za-z]{3,})['’]s (?:\w+ )?fees?\b(?! structure)|\bfees? (?:of|from) ([A-Z][a-z]{2,})\b")
# a general thing a fee is for; a line that names none of them ("Ravi 5000") tells nobody whose amount it is
_GENERAL = re.compile(r"\b(?:class(?:es)?|grade|std|standard|lkg|ukg|nursery|kindergarten|montessori|playgroup|pre.?primary|admissions?|annual|yearly|quarterly|monthly|(?:per|a|an|every|each) (?:year|month|term|quarter)|terms?|(?:first|second|third|final|1st|2nd|3rd) year|tuition|bus|van|transport|hostel|mess|labs?|library"
                      r"|computers?|exams?|uniforms?|books?|concession|application|registration|prospectus|late|swimming|karate|music|dance|coaching|sports|day scholars?)\b"
                      r"|^\W*(?:the |our |school |total )?fees?\W*(?:is |are )?\W*(?:rs\.? ?|₹ ?|inr ?)?\d"
                      r"|తరగతి|క్లాస్|నర్సరీ|అడ్మిషన్|టర్మ్|ట్యూషన్|బస్|హాస్టల్|ల్యాబ్|సంవత్సర|నెల|कक्षा|क्लास|नर्सरी|एडमिशन|प्रवेश|दाखिल|टर्म|ट्यूशन|बस |हॉस्टल|लैब|साल|महीन|वार्षिक|ತರಗತಿ|ಕ್ಲಾಸ್|ನರ್ಸರಿ|ಅಡ್ಮಿಷನ್|ಪ್ರವೇಶ|ಟರ್ಮ್|ಟ್ಯೂಷನ್|ಬಸ್|ಹಾಸ್ಟೆಲ್|ಲ್ಯಾಬ್|ವರ್ಷ|ತಿಂಗಳ|ವಾರ್ಷಿಕ", re.IGNORECASE)


def _unknown(word: str) -> bool:
    return word.casefold().rstrip(".") not in _WORDS


def _names_somebody(text: str) -> bool:
    """A line that says whose fee it is ("Ravi's fee", "the fee of Ravi", "Ravi Kumar class 5 - 5,000"). Small and capital letters, and only next to a fee or a class with an amount."""
    for m in _NAMES_FEE.finditer(text):
        if _unknown(m.group(1) or m.group(2)):
            return True
    return any(any(_unknown(w) for w in m.group(1).split()) and re.search(r"\d{3}|\d,\d", text[m.end():].split("\n", 1)[0]) is not None for m in _NAMES_CLASS.finditer(_SCHOOL_NAME.sub("", text)))


def general_fee(*texts: str) -> bool:
    """May this line of a school's notes, or a question and its answer together, reach a call WITH its amount? Only when it names a general thing (a class, admission, the bus, a year), breaks no rule above, and holds no word that may be a
    child's name: a word with a capital, or the first word of a sentence, that a school's fee lines do not use. When in doubt it does not: the assistant then says the school will tell."""
    whole = "\n".join(texts)
    if one_childs(whole) is not None or not any(_GENERAL.search(t) for t in texts):
        return False
    for sentence in re.split(r"(?<=[.?!।])\s+|\n", _PLACE.sub(" ", _SCHOOL_NAME.sub("", whole))):
        words = [w for w in _WORD.findall(sentence) if w.casefold() not in _SMALL]
        if words and _unknown(words[0]) or any((w[0].isupper() and len(w) > 2) and _unknown(w) for w in words):
            return False
        # a name in a script without capitals, or typed small, right before the class or the fee: "మా రవి ఫీజు"
        if any(_unknown(w) and re.match(r"(?:fees?|class|lkg|ukg|nursery|ఫీ|తరగతి|క్లాస్|फीस|फ़ीस|की|का|कक्षा|क्लास|ಫೀ|ತರಗತಿ|ಕ್ಲಾಸ್)", words[n + 1], re.IGNORECASE) for n, w in enumerate(words[:-1])):
            return False
        # small letters, after "of" or "for", or beside the amount, in any script: "bus fee of ravi 5000", "class 5 fee 5000 ravi", "class 5 student ravi 5000"
        if any(_unknown(m.group(1)) for m in _MAYBE_NAME.finditer(sentence)) or any(_unknown(m.group(1)) and m.group(1).casefold() not in _SMALL for m in _BEFORE_AMOUNT.finditer(sentence)):
            return False
    return True


SCHOOL_MESSAGE_WITH_FEES = "A school's notes may hold its general fees, but not marks, one child's dues or children's details. Take that part out; the school's own screens keep those."
_PHONE = re.compile(r"(?<!\d)(?:\+?91[\s-]?)?[6-9]\d{4}[\s-]?\d{5}(?!\d)")
_EMAIL = re.compile(r"[\w.+-]{1,64}@[\w-]{1,63}(?:\.[\w-]{1,63}){1,4}")   # (bounded: no backtracking blow-up on a long line)
_NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")


def school_message() -> str:
    return SCHOOL_MESSAGE_WITH_FEES if apply.SCHOOL_TELLS_FEES else SCHOOL_MESSAGE


def school_problem(text: str) -> str | None:
    """`fees` | `marks` | `dues` | `children` when a school's notes name such a thing, else None."""
    if apply.SCHOOL_TELLS_FEES:
        return one_childs(text)
    for reason, pattern in _SCHOOL.items():
        if pattern.search(text):
            return reason
    return None


def one_childs(text: str) -> str | None:
    """`marks` | `dues` | `children`: the rule that lets the general fees through (not used yet)."""
    said = _EVERYBODY.sub(" ", text)
    for reason, pattern in _SCHOOL_WITH_FEES.items():
        if pattern.search(said):
            return reason
    return "dues" if _names_somebody(text) else None


def looks_like_personal_data(text: str) -> bool:
    """Five or more phone numbers or e-mail addresses: a list of people, which is not context (it belongs in the lead import)."""
    return len(_PHONE.findall(text)) + len(_EMAIL.findall(text)) >= 5


def change_label(old: str, new: str, restored_from: int | None = None) -> str:
    """A short, machine-made description of a change (never a summary of the words): 'added 3 lines', 'removed 1 line', 'edited', 'restored version 2'."""
    if restored_from is not None:
        return f"restored version {restored_from}"
    a = [line for line in old.splitlines() if line.strip()]
    b = [line for line in new.splitlines() if line.strip()]
    if not old.strip():
        return f"added {len(b)} line{'s' if len(b) != 1 else ''}"
    if not new.strip():
        return "cleared"
    if len(b) > len(a) and b[: len(a)] == a:
        n = len(b) - len(a)
        return f"added {n} line{'s' if n != 1 else ''}"
    if len(b) < len(a) and a[: len(b)] == b:
        n = len(a) - len(b)
        return f"removed {n} line{'s' if n != 1 else ''}"
    return "edited"


def numbers_in(text: str) -> set[str]:
    """Every number written in a text, without thousands separators ('1,200' -> '1200')."""
    return {n.replace(",", "") for n in _NUMBER.findall(text)}
