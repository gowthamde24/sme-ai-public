"""An amount of money in words, Indian style (lakh and crore), for the foot of an invoice: 123456 paise is "Rupees One Thousand Two Hundred Thirty-Four and Fifty-Six Paise Only"."""

# ruff: noqa: E501

from __future__ import annotations

_ONES = ("Zero One Two Three Four Five Six Seven Eight Nine Ten Eleven Twelve Thirteen Fourteen Fifteen Sixteen Seventeen Eighteen Nineteen").split()
_TENS = ("", "", "Twenty", "Thirty", "Forty", "Fifty", "Sixty", "Seventy", "Eighty", "Ninety")


def _below_hundred(n: int) -> str:
    if n < 20:
        return _ONES[n]
    return _TENS[n // 10] + (f"-{_ONES[n % 10]}" if n % 10 else "")


def _below_thousand(n: int) -> str:
    head, rest = divmod(n, 100)
    parts = []
    if head:
        parts.append(f"{_ONES[head]} Hundred")
    if rest:
        parts.append(_below_hundred(rest))
    return " ".join(parts)


def number_in_words(n: int) -> str:
    """A whole number from 0 to 99,99,99,999 (ninety-nine crore) in the Indian grouping: crore, lakh, thousand, hundred."""
    if n == 0:
        return "Zero"
    if not 0 < n < 1_000_000_000:
        raise ValueError("amount out of range")
    crore, rest = divmod(n, 10_000_000)
    lakh, rest = divmod(rest, 100_000)
    thousand, rest = divmod(rest, 1_000)
    parts = []
    if crore:
        parts.append(f"{_below_hundred(crore) if crore < 100 else _below_thousand(crore)} Crore")
    if lakh:
        parts.append(f"{_below_hundred(lakh)} Lakh")
    if thousand:
        parts.append(f"{_below_hundred(thousand)} Thousand")
    if rest:
        parts.append(_below_thousand(rest))
    return " ".join(parts)


def rupees_in_words(paise: int) -> str:
    rupees, p = divmod(paise, 100)
    text = f"Rupees {number_in_words(rupees)}"
    if p:
        text += f" and {_below_hundred(p)} Paise"
    return text + " Only"
