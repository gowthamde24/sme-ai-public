"""What an outgoing goal may ask for (docs/contracts/outgoing-employee.md section 1). The refusals are words, in English, Telugu, Hindi and Kannada; a miss errs toward letting a harmless goal through, so the call itself still follows the
product's own honesty and calling rules (no prices to strangers, no asking for OTP or ID, the person can always say no). Closed reasons: too_short, too_long, not_allowed."""

# ruff: noqa: E501

from __future__ import annotations

import re

MIN, MAX = 3, 300
_NOT_ALLOWED = re.compile(
    r"(\b(price|prices|pricing|rate|rates|discount\w*|offers?|cheaper|cheap|free gift|cashback|rupees?|rs\.?\s?\d|emi|"
    r"police|legal action|court|lawyer|case against|arrest|threat\w*|or else|"
    r"dues?|outstanding|overdue|owes?|owed|pay (me|us|back)|repay\w*|recover\w*|collect (the )?(money|payment)|loan|"
    r"medicine|medicines|dose|dosage|treatment|diagnos\w*|cure|prescription|"
    r"invest\w*|returns|insurance policy|interest rate|"
    r"otp|aadhaa?r|pan card|passport|bank account|account number|ifsc|card number|cvv|upi pin|pin number|password)\b|₹|"
    r"ధర|డిస్కౌంట్|ఆఫర్|బాకీ|అప్పు|పోలీస్|ఓటీపీ|ఆధార్|"
    r"कीमत|दाम|छूट|डिस्काउंट|ऑफर|उधार|बकाया|पुलिस|ओटीपी|आधार|"
    r"ಬೆಲೆ|ಆಫರ್|ರಿಯಾಯಿತಿ|ಬಾಕಿ|ಸಾಲ|ಪೊಲೀಸ್|ಓಟಿಪಿ|ಆಧಾರ್)",
    re.IGNORECASE,
)


def check(goal: str | None) -> str | None:
    """None when the goal may be saved; else the closed reason."""
    text = " ".join((goal or "").split())
    if len(text) < MIN:
        return "too_short"
    if len(text) > MAX:
        return "too_long"
    if _NOT_ALLOWED.search(text):
        return "not_allowed"
    return None
