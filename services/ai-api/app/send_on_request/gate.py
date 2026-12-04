"""The gate of "send on request" (1 Dec 2026; docs/contracts/send-on-request.md). One pure function: given what was asked, the workspace's switches and the state of the conversation, answer whether it
may be sent now, must wait, must go to the Owner, or is not sent, with ONE closed reason. It sends nothing and reads nothing: the caller gathers the facts and acts on the answer.

The order is fixed, the first rule that applies decides (the strictest first): sending connected, the type's switch, the AI employee's own narrowing, STOP, WhatsApp permission, MONEY (always the Owner),
a quote that is not wholly from saved prices (the Owner), nothing to send, a booking that is not the asker's, the daily limit, the 24-hour window."""

# ruff: noqa: E501

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal

from app.autoreply import rules
from app.outgoing import goal as goal_rules

Kind = Literal["photos", "catalogue", "booking_details", "quote"]
Outcome = Literal["sent", "queued", "waiting_for_window", "asked_you", "not_sent"]
Reason = Literal["money", "no_permission", "window_closed", "stopped", "daily_limit", "nothing_to_send", "not_their_booking", "quote_needs_you", "not_connected", "type_off"]

KINDS: tuple[Kind, ...] = ("photos", "catalogue", "booking_details", "quote")
MEDIA_KINDS: frozenset[str] = frozenset({"photos", "catalogue"})   # an AI employee with may_send_media off cannot send these
MAX_PHOTOS = 4
DEFAULT_DAILY_LIMIT = 5
MIN_DAILY_LIMIT, MAX_DAILY_LIMIT = 1, 20

# MONEY always asks the Owner: a discount or a changed / negotiated price, a payment or a payment link, a refund, dues or credit. A plain "what is the price" is NOT here: it is the `quote` type's own request,
# answered only from saved prices. English, Telugu, Hindi and Kannada, in script and in Latin spellings. The text is normalised first (NFKC, zero-width characters and the Hindi nukta removed, lower case) and Latin words
# match inside ASCII word edges (so "paymentచేయండి" is read). It is a BEST-EFFORT list: a miss errs toward sending PHOTOS only; the request is also held when the draft's own rules say money, complaint or a person
# (app/autoreply/rules.py, run BEFORE anything is sent), and a quote is only ever from saved prices (the quote engine, not this list, guards the figures).
_B0, _B1 = "(^|[^a-z0-9])", "($|[^a-z0-9])"
_LATIN = (
    r"discount\w*|discounted|bargain\w*|negotiat\w*|reduc\w*|lower (the )?(price|rate)|less (price|rate)|cheap\w*|last (price|rate)|(best|final|lowest|special|wholesale|bulk|cheapest|reduced|exact) (price|rate|deal|offer)|rates?( (kya|entha|enti|ketna|kitna|batao|bataiye|cheppandi|helu|ede|pata))?"
    r"|offers?|deals?|[0-9]+ ?%|[0-9]+ percent|[0-9]{3,} ?(ki|ku|ke|lo|ka|ko)|tagg\w*|kam kar\w*|concession|price (cut|drop|off|down|reduction)|come down|bit less|a little less|budget|can you do it for|do it for [0-9]+|(for|at|within|under|upto|up to|around|about|approx\w*|below|above|max|maximum|over|budget of|limit of) [0-9]{3,}|[0-9][0-9,.]*k|[0-9]{1,3},[0-9]{3}|pricing|mrp|worth|affordable|bucks|rupees?|[0-9]+ ?(rs|rupees?|inr|/-|only)|(rs|inr)[. ]*[0-9]+"
    r"|pay\w*|upi|gpay|google ?pay|phone ?-?pe|paytm|bhim|neft|rtgs|imps|net ?banking|bank( details?| account| transfer)?|account (number|no|details?)|a/c|ifsc|qr( code)?|razorpay|cashfree|link to pay|payment link|cash on delivery|cod|cash|transfer\w*|invoice|booking amount|half now|advance|deposit\w*|token amount|cheque|wallet|money|amount"
    r"|refund\w*|money back|give back (my )?(money|amount|payment)|return (my )?(money|amount|payment)|(money|amount|payment) (returned|back|return)|cash ?back|chargeback|reimburs\w*|compensat\w*|(paise|paisa|dabbulu|dabbu|paisalu) (vapas|wapas|vapis|wapis|thirigi|lauta\w*)|(vapas|wapas) (karo|do|chahiye|ivvandi)"
    r"|dues?|balance|credit|pending( amount)?|outstanding|owe\w*|installments?|instalments?|emi|on credit|udhar\w*|udhaar|udhari|khata|ledger|loan|loans|bakaya|baaki|baki|appu|vayida\w*|kist|kisht|paise|paisa|paisalu|dabbulu|dabbu|daam|kimat|keemat|dhara"
)
_SCRIPT = (
    "తక్కువ|తగ్గ|బేరం|చివరి ధర|ఫైనల్ రేటు|బెస్ట్ రేట్|రేటు|రేట్|ధర ఎంత|ఆఫర్|డిస్కౌంట్|ఎలా చెల్లించాలి|చెల్లించ|చెల్లింపు|పేమెంట్|యూపీఐ|గూగుల్ పే|ఫోన్ పే|అకౌంట్|బ్యాంక్|డబ్బు|రీఫండ్|రీఫండు|వాపసు|అడ్వాన్స్|వాయిదా|ఈఎంఐ|బ్యాలెన్స్|బాకీ|అప్పు([^డ]|$)|క్రెడిట్|[0-9]+ ?(కి|కే) ?ఇవ్వండి"
    "|छूट|डिस्काउंट|कम कर|कम में|मोलभाव|आखिरी|बेस्ट रेट|रेट([^िी]|$)|पेमेंट|भुगतान|एडवांस|रिफंड|रिफण्ड|पैसे|पैसा|लौटा|यूपीआई|गूगल पे|फोन पे|पेटीएम|बैंक|खाता|अकाउंट|उधार|बकाया|बाकी कितना|किस्त|किश्त|ईएमआई|बैलेंस|क्रेडिट|ऑफर"
    "|ರಿಯಾಯಿತಿ|ಡಿಸ್ಕೌಂಟ್|ಕಡಿಮೆ|ಚೌಕಾಸಿ|ಕೊನೆಯ ಬೆಲೆ|ಬೆಸ್ಟ್ ರೇಟ್|(^| )ದರ|ಆಫರ್|ಪಾವತಿ|ಪೇಮೆಂಟ್|ಹಣ([^\u0ccd]|$)|ದುಡ್ಡು|ಅಕೌಂಟ್|ಬ್ಯಾಂಕ್|ಯುಪಿಐ|ಗೂಗಲ್ ಪೇ|ಫೋನ್ ಪೇ|ಅಡ್ವಾನ್ಸ್|ರಿಫಂಡ್|ವಾಪಸ್|ಬಾಕಿ|ಉದ್ರಿ|ಸಾಲ([^\u0cc1\u0cbe]|$)|ಇಎಂಐ|ಬ್ಯಾಲೆನ್ಸ್|ಕಂತು"
    "|₹"
)
_MONEY = re.compile(_B0 + "(" + _LATIN + ")" + _B1 + "|(" + _SCRIPT + ")")


def _plain(text: str) -> str:
    return goal_rules.normalise(text).replace("\u093c", "")   # NFKC, zero-width removed, lower case, look-alike letters folded; the Hindi nukta dropped (रिफ़ंड = रिफंड)


def money_needs_the_owner(text: str) -> bool:
    plain = _plain(text)
    return bool(_MONEY.search(plain)) or rules.is_a_complaint(text or "") or rules.is_a_complaint(plain)


def asks_a_price(text: str) -> bool:
    """The draft rules' own price/money words (app/autoreply/rules.py). A plain price question is the quote type's request, so the gate adds this for every OTHER kind: photos that come with a price question are the Owner's."""
    return rules.asks_about_money(text or "") or rules.asks_about_money(_plain(text))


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
    if money_needs_the_owner(f.text) or (f.kind != "quote" and asks_a_price(f.text)):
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
