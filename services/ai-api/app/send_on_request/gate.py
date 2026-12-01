"""The gate of "send on request" (1 Dec 2026; docs/contracts/send-on-request.md). One pure function: given what was asked, the workspace's switches and the state of the conversation, answer whether it
may be sent now, must wait, must go to the Owner, or is not sent, with ONE closed reason. It sends nothing and reads nothing: the caller gathers the facts and acts on the answer.

The order is fixed, the first rule that applies decides (the strictest first): sending connected, the type's switch, the AI employee's own narrowing, STOP, WhatsApp permission, MONEY (always the Owner),
a quote that is not wholly from saved prices (the Owner), nothing to send, a booking that is not the asker's, the daily limit, the 24-hour window."""

# ruff: noqa: E501

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal

Kind = Literal["photos", "catalogue", "booking_details", "quote"]
Outcome = Literal["sent", "queued", "waiting_for_window", "asked_you", "not_sent"]
Reason = Literal["money", "no_permission", "window_closed", "stopped", "daily_limit", "nothing_to_send", "not_their_booking", "quote_needs_you", "not_connected", "type_off"]

KINDS: tuple[Kind, ...] = ("photos", "catalogue", "booking_details", "quote")
MEDIA_KINDS: frozenset[str] = frozenset({"photos", "catalogue"})   # an AI employee with may_send_media off cannot send these
MAX_PHOTOS = 4
DEFAULT_DAILY_LIMIT = 5
MIN_DAILY_LIMIT, MAX_DAILY_LIMIT = 1, 20

# MONEY always asks the Owner: a discount or a changed / negotiated price, a payment or a payment link, a refund, dues or credit. A plain "what is the price" is NOT here: it is the `quote` type's own request,
# answered only from saved prices. Words of English, Telugu, Hindi and Kannada; a miss errs toward sending a plain price, so the quote engine (not this list) is the guard of the figures.
_MONEY = re.compile(
    r"(\b(discounts?|bargain\w*|negotiat\w*|reduce\w*|lower the price|less price|cheaper|last price|best price|final price|special price|offers?|concession|"
    r"pay|payments?|paid|upi|gpay|google pay|phonepe|paytm|link to pay|advance|deposit|token amount|refunds?|money back|return my money|"
    r"dues?|balance|credit|pending amount|outstanding|installments?|emi|on credit|udhar)\b|"
    r"డిస్కౌంట్|తగ్గించ|తగ్గింపు|బేరం|చివరి ధర|చెల్లింపు|పేమెంట్|అడ్వాన్స్|రీఫండ్|డబ్బులు వాపస్|బాకీ|అప్పు|క్రెడిట్|"
    r"छूट|डिस्काउंट|कम कर|मोलभाव|आखिरी रेट|आखिरी कीमत|पेमेंट|भुगतान|एडवांस|रिफंड|पैसे वापस|बकाया|उधार|"
    r"ರಿಯಾಯಿತಿ|ಡಿಸ್ಕೌಂಟ್|ಕಡಿಮೆ ಮಾಡಿ|ಚೌಕಾಸಿ|ಕೊನೆಯ ಬೆಲೆ|ಪಾವತಿ|ಪೇಮೆಂಟ್|ಅಡ್ವಾನ್ಸ್|ರಿಫಂಡ್|ಬಾಕಿ|ಉದ್ರಿ)",
    re.IGNORECASE,
)


def money_needs_the_owner(text: str) -> bool:
    return bool(_MONEY.search(text or ""))


@dataclass(frozen=True)
class Facts:
    """Everything the gate looks at, gathered by the caller. A fact that could not be read is passed as the NOT-allowed value (the gate never guesses toward sending)."""

    kind: Kind
    text: str = ""
    sending_connected: bool = False
    switch_on: bool = False
    employee_may_send_media: bool = True
    stopped: bool = False
    has_permission: bool = False
    items_found: int = 0   # photos / catalogue items / the booking / the quote's lines that exist for what was asked
    booking_is_theirs: bool = True
    quote_wholly_from_saved_prices: bool = False   # every line has a current saved price, nothing changed, no custom line, no discount: as checked by the quote engine and the database
    sent_today_to_them: int = 0
    daily_limit: int = DEFAULT_DAILY_LIMIT
    window_open: bool = False
    template_approved: bool = False


@dataclass(frozen=True)
class Decision:
    outcome: Outcome
    reason: Reason | None = None
    take: int | None = None   # photos: how many to send (at most MAX_PHOTOS)


def decide(f: Facts) -> Decision:
    if not f.sending_connected:
        return Decision("not_sent", "not_connected")
    if not f.switch_on or (f.kind in MEDIA_KINDS and not f.employee_may_send_media):
        return Decision("not_sent", "type_off")
    if f.stopped:
        return Decision("not_sent", "stopped")
    if not f.has_permission:
        return Decision("not_sent", "no_permission")
    if money_needs_the_owner(f.text):
        return Decision("asked_you", "money")
    if f.kind == "quote" and not f.quote_wholly_from_saved_prices:
        return Decision("asked_you", "quote_needs_you")
    if f.items_found <= 0:
        return Decision("not_sent", "nothing_to_send")
    if f.kind == "booking_details" and not f.booking_is_theirs:
        return Decision("not_sent", "not_their_booking")
    if f.sent_today_to_them >= max(MIN_DAILY_LIMIT, min(f.daily_limit, MAX_DAILY_LIMIT)):
        return Decision("not_sent", "daily_limit")
    take = min(f.items_found, MAX_PHOTOS) if f.kind == "photos" else None
    if f.window_open:
        return Decision("sent", None, take)
    if f.template_approved:
        return Decision("queued", None, take)   # goes as the approved template now
    return Decision("waiting_for_window", "window_closed", take)   # held until the customer writes again
