"""The plain rules of the owner's notes (job EB part A): the size, the gentle headings, what a school's notes may not say, how a change is described, and what looks like a list of people. Pure functions."""

from __future__ import annotations

import re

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

# what a school's notes may not make the assistant discuss (the child-data rule): marks and results, one child's dues, and children's details. The GENERAL fees may be there ("Class 5 fee is Rs 18,000 a year", "the fee is due by
# 10 June"; owner, 25 Dec 2026): the assistant tells them when a parent asks. Words in English, Telugu, Hindi and Kannada.
_FEE = r"(?:fees?|amounts?|payments?|balance|money)"
_SCHOOL = {
    "marks": re.compile(r"\bmarks?\b|\bgrades\b|\bgrades? (?:card|sheet|report)s?\b|\b(?:his|her|their) grade\b|\bresults?\b|\brank(?:s|ing)?\b|\breport cards?\b|మార్కు|ఫలిత|अंक|नतीजे|परिणाम|ಅಂಕ|ಫಲಿತಾಂಶ", re.IGNORECASE),
    "dues": re.compile(r"\bdues\b|\bdue (?:from|amount|fees?|is|of)\b|\bow(?:e|es|ed|ing)\b|\barrears\b|\boutstanding\b|\bunpaid\b|\bdefaulters?\b"
                       rf"|\bpending {_FEE}\b|\b{_FEE} (?:\w+ )?(?:is |are |still )*(?:pending|overdue|remaining)\b|\bbalance {_FEE}\b|\bfee balance\b"
                       r"|\b(?:has|have|had)(?: not|n't) (?:yet )?(?:paid|cleared)\b|\bstill (?:has|have) to pay\b|\byet to pay\b"
                       r"|బకాయి|బాకీ|బాకి|పెండింగ్|बकाया|पेंडिंग|(?:फीस|फ़ीस|शुल्क|पैसे|रुपये)\s+(?:अभी\s+)?(?:बाकी|बाक़ी)|(?:बाकी|बाक़ी)\s+(?:फीस|फ़ीस|शुल्क|पैसे|रुपये)|ಬಾಕಿ|ಪೆಂಡಿಂಗ್", re.IGNORECASE),
    "children": re.compile(r"\bchild(?:ren)?(?:'s)?\b|\bpupils?\b|\bkids?\b|\bwards?\b|పిల్ల|बच्च|ಮಕ್ಕಳ", re.IGNORECASE),
}
# "Ravi's fee is 5,000", "the fee of Ravi": one child's fee. A name is known by its capital only, so the words a school writes with a capital are left out
_NOT_A_NAME = r"(?!(?:School|College|Academy|Institute|Class|Grade|Nursery|Kindergarten|LKG|UKG|Pre|Play|Hostel|Bus|Transport|Admission|Tuition|Term|Annual|Year|Today|Month|Trust|Exam|The|This|Each|Every|New|Old|All|Day|Lab|Library|Computer|Uniform|Books?|January|February|March|April|May|June|July|August|September|October|November|December|Saint|St)\b)"
_ONE_CHILDS_FEE = re.compile(rf"\b{_NOT_A_NAME}[A-Z][a-z]{{2,}}['’]s (?:\w+ )?[Ff]ees?\b(?! structure)|\b[Ff]ees? (?:of|from) {_NOT_A_NAME}[A-Z][a-z]{{2,}}\b")
SCHOOL_MESSAGE = "A school's notes may hold its general fees, but not marks, one child's dues or children's details. Take that part out; the school's own screens keep those."
_PHONE = re.compile(r"(?<!\d)(?:\+?91[\s-]?)?[6-9]\d{4}[\s-]?\d{5}(?!\d)")
_EMAIL = re.compile(r"[\w.+-]{1,64}@[\w-]{1,63}(?:\.[\w-]{1,63}){1,4}")   # (bounded: no backtracking blow-up on a long line)
_NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")


def school_problem(text: str) -> str | None:
    """`marks` | `dues` | `children` when a school's notes name such a thing, else None (the general fees are allowed)."""
    for reason, pattern in _SCHOOL.items():
        if pattern.search(text):
            return reason
    return "dues" if _ONE_CHILDS_FEE.search(text) else None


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
