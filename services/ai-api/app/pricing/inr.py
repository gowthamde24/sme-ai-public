# ruff: noqa: E501
"""Money as people read it: rupees with the Indian grouping ("₹1,23,456"), paise only when there are some ("₹4.50"). The ledger counts paise (1 credit = ₹1). Fees, GST and invoices are read in rupees (`inr`); what a person USES or HAS in the wallet is read in credits (`credits`), 9 Dec 2026."""

from __future__ import annotations


def group(rupees: int) -> str:
    s = str(abs(rupees))
    if len(s) <= 3:
        out = s
    else:
        head, tail = s[:-3], s[-3:]
        parts: list[str] = []
        while len(head) > 2:
            parts.insert(0, head[-2:])
            head = head[:-2]
        if head:
            parts.insert(0, head)
        out = ",".join(parts) + "," + tail
    return ("-" if rupees < 0 else "") + out


def inr(paise: int) -> str:
    sign = "-" if paise < 0 else ""
    p = abs(int(paise))
    whole, frac = divmod(p, 100)
    body = group(whole) + (f".{frac:02d}" if frac else "")
    return f"{sign}₹{body}"


def minutes_text(minutes: int) -> str:
    return f"about {group(minutes)} call minute" + ("" if minutes == 1 else "s")


def credits(paise: int, *, whole: bool = False, signed: bool = False) -> str:
    """The wallet in the words a person uses for what they USE or HAVE: 1 credit = Rs 1. `whole` rounds DOWN to whole credits (a balance: "123 credits" for Rs 123.45); otherwise paise show as a decimal ("4.5 credits") and `signed` puts a plus before a gain.
    One credit exactly is "1 credit"."""
    value = int(paise)
    sign = "-" if value < 0 else ("+" if signed and value > 0 else "")
    magnitude = abs(value)
    if whole:
        number, plural = group(magnitude // 100), magnitude // 100 != 1
    else:
        rupees, frac = divmod(magnitude, 100)
        number = group(rupees) + (f".{frac:02d}".rstrip("0") if frac else "")
        plural = magnitude != 100
    return f"{sign}{number} credit{'s' if plural else ''}"
