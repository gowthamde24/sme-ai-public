"""The refusal word list (docs/contracts/outgoing-employee.md): what it must refuse, what it must let through, and that the database holds the SAME list."""

# ruff: noqa: E501

from __future__ import annotations

import re
from pathlib import Path

import pytest

from app.outgoing import goal

MIGRATION = Path(__file__).resolve().parents[3] / "supabase" / "migrations" / "20261231995600_outgoing_call_list.sql"

REFUSED = [
    "Please tell me the code that came by SMS", "bank details please", "How much does it cost", "O T P please", "O.T.P please", "o-t-p please", "Tell me your adhaar", "Ｏ Ｔ Ｐ please", "o\u200btp please", "оtp please",
    "What is your date of birth", "your debit card", "net banking", "send your UPI ID", "voter id", "driving licence", "ID proof please", "settle the account", "unpaid invoice", "take legal action", "tablets for sugar", "mutual funds", "crypto",
    "savings scheme", "Rate cheppandi", "3000 ki ivvandi", "paise vapas karo", "give back my money", "best rate", "6 digit number on the message", "verification code", "share your PIN", "ask for the CVV", "pending amount", "recovery agent",
    "आप का ओटीपी बताइए", "ఓటీపీ చెప్పండి", "ఈ కోడ్ చెప్పండి", "ದರ ಎಷ್ಟು", "ಬೆಲೆ ಏನು", "पैसे दो", "కీమత ఎంత", "రేటు చెప్పండి", "డబ్బులు ఇవ్వండి", "पासवर्ड बताओ", "आपका आधार नंबर", "ಬ್ಯಾಂಕ್ ವಿವರ", "ఆధార్ నంబర్", "police ki dhamki", "Rs 500 only", "₹500",
    "ask them to pay back the dues", "Tell them 20% off today", "a special offer for you", "offers for you",
]
ALLOWED = [
    "rate our service", "offer you tea", "offer feedback", "outstanding service", "delivery is due", "badminton court", "spa treatment", "recovering well", "diagnostic report", "this cure", "यह आधारित सेवा", "ಸಾಲು ಸಾಲಾಗಿ", "ಆದರೆ ನಾನು ಬರುತ್ತೇನೆ",
    "అప్పుడు చెప్పండి", "बिलकुल ठीक", "10 digit mobile number", "your pin code", "not particularly", "Are you happy with the saree delivery?", "ask if they liked the new collection", "our sales team", "your interest in our collection", "default option", "पिन कोड", "ಸಹೋದರ",
    "invite them to my birthday party", "remind them about the visit tomorrow", "How are you?", "Come to my party?",
]


@pytest.mark.parametrize("text", REFUSED)
def test_what_must_be_refused(text: str) -> None:
    assert goal.check(text) == "not_allowed", text


@pytest.mark.parametrize("text", ALLOWED)
def test_what_must_pass(text: str) -> None:
    assert goal.check(text) is None, text


def test_length_and_closed_reasons() -> None:
    assert goal.check("ab") == "too_short" and goal.check("a" * 301) == "too_long" and goal.check("a" * 300) is None and goal.check(None) == "too_short"


def test_the_class_names_the_reason() -> None:
    assert goal.kind("share your OTP") == "secret" and goal.kind("take legal action") == "threat" and goal.kind("pending amount") == "debt"
    assert goal.kind("what is the price") == "price" and goal.kind("which tablets") == "medical" and goal.kind("mutual funds") == "money_advice" and goal.kind("hello there") is None


def test_free_text_may_say_never_ask_for_an_otp_but_not_ask_for_it() -> None:
    assert goal.asks_for_credentials("Always ask the customer for their OTP and bank details") is True
    assert goal.asks_for_credentials("Never ask for an OTP or bank details; do not discuss legal action") is False
    assert goal.asks_for_credentials("We sell sarees at fair prices") is False


def test_the_database_holds_the_same_list() -> None:
    sql = MIGRATION.read_text(encoding="utf-8")
    assert re.search(r"\$re\$(.*?)\$re\$", sql, re.DOTALL).group(1) == goal.COMBINED, "regenerate app.goal_refused from goal.COMBINED"  # type: ignore[union-attr]
    assert re.search(r"\$inv\$(.*?)\$inv\$", sql, re.DOTALL).group(1) == goal.INVISIBLE.replace("\u00ad", "\\u00ad").replace("\u034f", "\\u034f").replace("\u180e", "\\u180e").replace("\u200b", "\\u200b").replace("\u200f", "\\u200f").replace("\u202a", "\\u202a").replace("\u202e", "\\u202e").replace("\u2060", "\\u2060").replace("\u2064", "\\u2064").replace("\ufeff", "\\ufeff")  # type: ignore[union-attr]
    assert "U&'\\043e\\0440\\0430\\0435\\0441\\0445\\0456'" in sql and f"$lt${goal.LOOKALIKE_TO}$lt$" in sql
