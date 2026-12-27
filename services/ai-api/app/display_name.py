"""How a customer or a lead is NAMED on screen and in messages (owner, 30 Oct 2026): the person's name, else their phone number, else "New enquiry". An internal id is never a name. (27 Dec 2026: `person_title` is the rule of the Outbox, Today, Calls, Conversations and the notifications: the last three digits in place of the whole number.)

The WhatsApp and enquiry ingestion make a generic company for a customer who has not given a name ("WhatsApp customer 84407a", "Enquiry 8a297f": the last six characters of an id), and a WhatsApp contact without a
profile name is "WhatsApp 4407" (the last four digits), and a contact booked from an incoming call without a name is "Caller ending 998" (22 Dec 2026). Those are placeholders, not names: `real_name` says so, and every place that shows a customer uses `lead_title` / `real_name`.
Pure text in, text out; every pattern is bounded."""

# ruff: noqa: E501

from __future__ import annotations

import re

NO_NAME = "New enquiry"
_PLACEHOLDER = re.compile(
    r"^(?:(?:whatsapp\s{1,3}customer|enquiry|inquiry|lead|customer|contact|new\s{1,3}lead)\s{1,3}[0-9a-f]{4,12}|whatsapp\s{1,3}\d{3,4}|(?:caller|customer|number)\s{1,3}ending\s{1,3}\d{3,4}|[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}|[0-9a-f]{12,40})$",
    re.IGNORECASE,
)


# the placeholders that carry the end of the person's number ("Caller ending 998", "WhatsApp 4407")
_ENDING = re.compile(r"(?:(?:caller|customer|number)\s{1,3}ending|whatsapp)\s{1,3}\d{3,4}", re.IGNORECASE)


# The demo and test data carry a marker after the name ("Anitha R (demo)", "Ravi (synthetic)"): it is data for us, never part of the name a person sees (planner, 20 Nov 2026: "Anitha (." must not appear)
_MARKER = re.compile(r"\s*\((?:demo|synthetic|test|sample)\)\s*$", re.IGNORECASE)


def without_marker(name: str) -> str:
    """The name without a trailing demo marker; a name that is only a marker stays as it is."""
    cleaned = _MARKER.sub("", name)
    return cleaned if cleaned.strip() else name


def real_name(value: object) -> str | None:
    """The name when it is one, unchanged (but for a trailing demo marker); None for nothing, a blank, or a placeholder made from an id."""
    if not isinstance(value, str):
        return None
    if not value.strip() or _PLACEHOLDER.fullmatch(" ".join(value.split())):
        return None
    return without_marker(value.strip())   # as written: a name with a line break in it stays one (the quote renderer refuses it; this must not tidy it away)


# a placeholder that carries the end of the person's number, also inside a longer line ("Order 12 for Caller ending 998")
_NUMBER_IN_NAME = re.compile(r"\b(?:(WhatsApp)|(Caller|Number|Customer) ending)\s{1,3}\d{3,4}\b(?![,.]?\d)")


def without_number(text: str) -> str:
    """What a MODEL reads (23 Dec 2026): no part of a caller's number, so "Caller ending 998" is "a caller" and "WhatsApp 4407" is "a WhatsApp customer". A screen keeps the name as it is."""
    return _NUMBER_IN_NAME.sub(lambda m: "a WhatsApp customer" if m.group(1) else "a caller" if m.group(2) == "Caller" else "a customer", text)


# ---- a name in a greeting (26 Dec 2026: a customer read "నమస్కారం Caller గారు!") ----
# The database takes the FIRST WORD of the saved name for a message, so of "Caller ending 588" only "Caller" is left: these words alone are nobody's name there. The last three are the database's own words for "no name".
_NO_FIRST_NAMES = frozenset("caller whatsapp lead enquiry inquiry new unknown customer contact number there అండీ जी ಅವರೇ".split())
_LETTERS = (("te", re.compile(r"[\u0c00-\u0c7f]")), ("hi", re.compile(r"[\u0900-\u097f]")), ("kn", re.compile(r"[\u0c80-\u0cff]")))
_POLITE = {"te": "గారు", "hi": "जी", "kn": "ಅವರೇ"}   # the word of respect some sentences already hold behind the name
_NO_NAME_WORD = {"te": ("కస్టమర్", "అండీ"), "hi": ("ग्राहक", "जी"), "kn": ("ಗ್ರಾಹಕ", "ಗ್ರಾಹಕರೇ")}   # (before that word, without it)
_GREETED = re.compile(
    r"^(\s{0,5}(?:Hello|Hi|Dear|నమస్కారం|నమస్తే|नमस्ते|नमस्कार|ನಮಸ್ಕಾರ|ನಮಸ್ತೆ)\s{1,3})"
    r"((?:Caller|Number|Customer(?=\s{1,3}ending))(?:\s{1,3}ending\s{1,3}\d{3,4})?|WhatsApp(?:\s{1,3}(?:customer\s{1,3}[0-9a-f]{4,12}|\d{3,4}))?|(?:New\s{1,3})?(?:Lead|Enquiry|Inquiry)(?:\s{1,3}[0-9a-f]{4,12})?|(?:Customer|Contact)(?:\s{1,3}[0-9a-f]{4,12})?|New|Unknown|[0-9a-f]{8}-[0-9a-f-]{27})"
    r"(?=\s{0,2}[,!.]|\s{1,3}(?:గారు|जी|ಅವರೇ))"
)


def _nobody(before: str, after: str) -> str:
    """The polite word for a customer without a name, fitting the sentence around it."""
    language = next((code for code, letters in _LETTERS if letters.search(before + after)), None)
    if language is None:
        return "customer" if before.strip() == "Dear" else "there"
    respected, alone = _NO_NAME_WORD[language]
    return respected if after.lstrip().startswith(_POLITE[language]) else alone


def first_name_or_none(value: object) -> str | None:
    """The first name the database gives with a message, or None when it is only the first word of a placeholder."""
    named = real_name(value)
    return None if named is None or named.casefold() in _NO_FIRST_NAMES else named


def greeting_name(value: str, template_body: str) -> str:
    """The value of {{1}} (the customer's first name) in an approved template: the name, or a polite word that fits the sentence. The template's own words are not touched."""
    before, _, after = template_body.partition("{{1}}")
    return first_name_or_none(value) or _nobody(before, after)


def greeted_by_name(text: str) -> str:
    """A whole message: a placeholder right behind the greeting ("Hello Caller,") becomes the polite word; every other word stays."""
    return _GREETED.sub(lambda m: m.group(1) + _nobody(m.group(1), text[m.end():]), text, count=1)


def person_title(*names: object, phone: object = None) -> str | None:
    """ONE rule for what a person is called on every screen (owner, 27 Dec 2026): the first real name of `names`, in the order given (the contact's saved name, which also holds the name said on a call and the WhatsApp profile name; then a name only the call
    knows; then the company), else "Customer ending 123" (the last three digits of the number, or of a placeholder that carries them), else None: nothing is known. Never for a log or an event."""
    for name in names:
        named = None if isinstance(name, str) and name.startswith("erased:") else real_name(name)
        if named:
            return named
    for text in (phone, *names):
        carried = text is phone or (isinstance(text, str) and _ENDING.fullmatch(" ".join(text.split())))
        digits = re.sub(r"\D", "", text) if carried and isinstance(text, str) and not text.startswith("erased:") else ""
        if len(digits) >= 3:
            return f"Customer ending {digits[-3:]}"
    return None


def lead_title(name: object, phone: object = None, last4: object = None) -> str:
    """For the lists of leads and tasks, where the number itself is what the shop works with: the name, else the phone number, else (only the last four digits known) "Number ending 4407", else "New enquiry".
    Outbox, Today, Calls, Conversations and the notifications say `person_title` instead."""
    named = real_name(name)
    if named:
        return named
    if isinstance(phone, str) and phone.strip():
        return " ".join(phone.split())
    if isinstance(last4, str) and last4.strip():
        return f"Number ending {last4.strip()}"
    return NO_NAME


def without_display_name(data: object) -> object:
    """`display_name` is worked out from the other fields and only ever leaves the API: a model built again from a dump of itself must not refuse it."""
    if isinstance(data, dict) and "display_name" in data:
        return {k: v for k, v in data.items() if k != "display_name"}
    return data
