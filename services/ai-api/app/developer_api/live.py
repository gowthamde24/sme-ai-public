"""The live side of the developer API (docs/developer/sandbox-and-live.md): the body of a live lead, the closed list of data we refuse (health, ID numbers, cards, date of birth, children), and the
keyed hash of the number for the processing log. Pure: no I/O. The database does the rest (migration 20261231997820)."""

# ruff: noqa: E501

from __future__ import annotations

import hashlib
import hmac
import re
import unicodedata
from datetime import datetime
from typing import Annotated, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

Text = Annotated[str, StringConstraints(strip_whitespace=True)]
Language = Literal["en", "te", "hi", "kn", "ta", "ml", "mr"]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class LiveConsentIn(_Strict):
    given: bool
    text: Annotated[Text, StringConstraints(min_length=1, max_length=800)] | None = None
    text_version: Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9._-]{1,40}$")] | None = None
    at: datetime | None = None
    method: Literal["web_form", "app", "phone_call", "whatsapp", "paper", "other"] | None = None
    language: Language | None = None
    notice_url: Annotated[str, StringConstraints(max_length=300, pattern=r"^https://[A-Za-z0-9.-]+(:[0-9]{1,5})?(/[^\s]*)?$")] | None = None
    # what the person agreed to be contacted on: consent covers ONLY these channels; none named = the words are kept as evidence and nothing is granted
    channels: Annotated[list[Literal["phone", "whatsapp"]], Field(max_length=2)] = []

    @field_validator("channels")
    @classmethod
    def _once_each(cls, value: list[str]) -> list[str]:
        if len(set(value)) != len(value):
            raise ValueError("each channel once")
        return value


class LiveLeadIn(_Strict):
    name: Annotated[Text, StringConstraints(min_length=1, max_length=120)]
    phone: Annotated[str, StringConstraints(pattern=r"^\+[1-9][0-9]{7,14}$")] | None = None
    email: Annotated[str, StringConstraints(min_length=3, max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[A-Za-z]{2,}$")] | None = None
    source: Annotated[Text, StringConstraints(min_length=1, max_length=40)] | None = None
    source_ref: Annotated[Text, StringConstraints(min_length=1, max_length=100)] | None = None
    language: Language | None = None
    notes: Annotated[str, StringConstraints(max_length=1000)] | None = None
    enquiry_at: datetime | None = None
    application_at: datetime | None = None
    consent: LiveConsentIn | None = None

    @model_validator(mode="after")
    def _a_way_to_reach_them(self) -> LiveLeadIn:
        if not self.phone and not self.email:
            raise ValueError("phone or email")
        return self


# ---------------------------------------------------------------------------------------------------------------- the closed refusal list
# field NAMES we never accept (any key of the body, at any depth of custom data a caller may try to smuggle in); compared after lower-casing and replacing every non-letter with "_"
SENSITIVE_FIELDS = frozenset({
    "date_of_birth", "dob", "birth_date", "birthday", "age", "child", "children", "minor", "guardian", "student_age",
    "aadhaar", "aadhar", "aadhaar_number", "pan", "pan_number", "passport", "passport_number", "voter_id", "driving_licence", "driving_license", "ssn", "national_id", "id_number",
    "health", "medical", "diagnosis", "disease", "condition", "medication", "prescription", "hiv", "pregnancy", "disability",
    "card", "card_number", "credit_card", "debit_card", "cvv", "cvc", "expiry", "bank_account", "account_number", "ifsc", "upi_pin", "pin", "password", "otp",
    "religion", "caste", "sexual_orientation", "political", "biometric",
})
# words in free text (the notes) that show the same kinds of data
_WORDS = re.compile(
    r"\b(aadhaar|aadhar|passport|voter\s*id|pan\s*(?:card|number|no)|diagnos\w*|prescription|medical\s+history|hiv|cancer|pregnan\w*|date\s+of\s+birth|d\.?o\.?b\.?|cvv|cvc|card\s+number|account\s+number|ifsc|upi\s*pin|otp|password|"
    r"under\s*(?:18|eighteen)|aged?\s*(?:1[0-7]|[0-9])\b|minor|child(?:ren)?\b|religion|caste)\b", re.I)
_PAN = re.compile(r"\b[A-Z]{5}[0-9]{4}[A-Z]\b")
_LONG_DIGITS = re.compile(r"(?<![0-9])(?:[0-9][ -]?){12,19}(?![0-9])")


def _luhn(digits: str) -> bool:
    total, flip = 0, False
    for ch in reversed(digits):
        n = int(ch)
        if flip:
            n = n * 2 - 9 if n * 2 > 9 else n * 2
        total += n
        flip = not flip
    return total % 10 == 0


def _norm(name: str) -> str:
    return re.sub(r"[^a-z]+", "_", unicodedata.normalize("NFKC", name).lower()).strip("_")


def sensitive_fields(body: dict[str, object]) -> list[str]:
    """The names (never the values) of what we refuse in a live lead: a field we never accept (top level or inside any object), or a notes text that shows an ID number, a card, health, a birth date or a child."""
    found: list[str] = []

    def walk(value: object, path: str) -> None:
        if isinstance(value, dict):
            for key, item in value.items():
                here = f"{path}.{key}" if path else str(key)
                if _norm(str(key)) in SENSITIVE_FIELDS:
                    found.append(here)
                else:
                    walk(item, here)

    walk({k: v for k, v in body.items() if k != "consent"}, "")
    notes = body.get("notes")
    if isinstance(notes, str):
        digits_ok = any(_luhn(re.sub(r"[ -]", "", m.group(0))) for m in _LONG_DIGITS.finditer(notes) if 13 <= len(re.sub(r"[ -]", "", m.group(0))) <= 19)
        aadhaar_like = re.search(r"(?<![0-9])[2-9][0-9]{3}\s?[0-9]{4}\s?[0-9]{4}(?![0-9])", notes) is not None
        if _WORDS.search(notes) or _PAN.search(notes) or digits_ok or aadhaar_like:
            found.append("notes")
    return sorted(set(found))[:10]


def number_hash(key: bytes | None, phone: str | None) -> str | None:
    """A keyed SHA-256 of the number for the processing log (never the number). None when no key is set or there is no number."""
    digits = "".join(str(unicodedata.decimal(ch)) for ch in unicodedata.normalize("NFKC", phone or "") if ch.isdecimal())
    if not key or not digits:
        return None
    return hmac.new(key, f"live_number:{digits}".encode(), hashlib.sha256).hexdigest()
