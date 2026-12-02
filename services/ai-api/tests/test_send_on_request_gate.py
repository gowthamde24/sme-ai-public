"""The gate of send-on-request (contract docs/contracts/send-on-request.md): money always asks the Owner, every switch and fact only narrows, the order of the rules is fixed."""

# ruff: noqa: E501

from __future__ import annotations

from dataclasses import replace

import pytest

from app.send_on_request.gate import (
    KINDS,
    MAX_PHOTOS,
    Decision,
    Facts,
    decide,
    money_needs_the_owner,
)

OK = Facts(kind="photos", text="Kanjivaram maroon photos pampandi", sending_connected=True, switch_on=True, has_permission=True, items_found=6, window_open=True)


def ok(kind: str = "photos", **kw: object) -> Facts:
    base = replace(OK, kind=kind, items_found=1 if kind != "photos" else 6, quote_wholly_from_saved_prices=True)   # type: ignore[arg-type]
    return replace(base, **kw)   # type: ignore[arg-type]


def test_everything_in_order_sends_and_photos_stop_at_four() -> None:
    assert decide(OK) == Decision("sent", None, MAX_PHOTOS)
    assert decide(replace(OK, items_found=2)) == Decision("sent", None, 2)
    for kind in ("catalogue", "booking_details", "quote"):
        assert decide(ok(kind)) == Decision("sent", None, None), kind


@pytest.mark.parametrize("text", ["can I get a discount", "last price cheppandi", "send me the payment link", "UPI number", "advance entha", "I want a refund", "my balance dues", "emi options",
                                  "డిస్కౌంట్ ఇస్తారా", "చెల్లింపు లింక్ పంపండి", "रिफंड चाहिए", "थोड़ा छूट दो", "ಪಾವತಿ ಲಿಂಕ್ ಕಳಿಸಿ", "ರಿಯಾಯಿತಿ ಇದೆಯಾ"])
def test_money_always_asks_the_owner_for_every_type(text: str) -> None:
    assert money_needs_the_owner(text)
    for kind in KINDS:
        assert decide(ok(kind, text=text)) == Decision("asked_you", "money"), (kind, text)


@pytest.mark.parametrize("text", ["send photos of the maroon saree", "what is the price of this", "quote for 3 sarees", "catalogue pampandi", "my booking time", "ఫోటోలు పంపండి", "फोटो भेजिए"])
def test_a_plain_request_is_not_money(text: str) -> None:
    assert not money_needs_the_owner(text)


def test_a_quote_that_is_not_wholly_from_saved_prices_goes_to_the_owner() -> None:
    assert decide(ok("quote", quote_wholly_from_saved_prices=False)) == Decision("asked_you", "quote_needs_you")


def test_each_closed_reason_and_its_order() -> None:
    assert decide(replace(OK, sending_connected=False)) == Decision("not_sent", "not_connected")
    assert decide(replace(OK, switch_on=False)) == Decision("not_sent", "type_off")
    assert decide(replace(OK, employee_may_send_media=False)) == Decision("not_sent", "type_off")
    assert decide(ok("catalogue", employee_may_send_media=False)) == Decision("not_sent", "type_off")
    assert decide(ok("booking_details", employee_may_send_media=False)).outcome == "sent", "the employee's media switch does not touch a booking or a quote"
    assert decide(ok("quote", employee_may_send_media=False)).outcome == "sent"
    assert decide(replace(OK, stopped=True)) == Decision("not_sent", "stopped")
    assert decide(replace(OK, has_permission=False)) == Decision("not_sent", "no_permission")
    assert decide(replace(OK, items_found=0)) == Decision("not_sent", "nothing_to_send")
    assert decide(ok("booking_details", booking_is_theirs=False)) == Decision("not_sent", "not_their_booking")
    assert decide(replace(OK, sent_today_to_them=5)) == Decision("not_sent", "daily_limit")
    assert decide(replace(OK, sent_today_to_them=4)).outcome == "sent"
    assert decide(replace(OK, sent_today_to_them=1, daily_limit=1)) == Decision("not_sent", "daily_limit")
    # the order: connected before switch before STOP before permission before money before nothing-to-send
    assert decide(replace(OK, sending_connected=False, stopped=True, text="discount")).reason == "not_connected"
    assert decide(replace(OK, stopped=True, has_permission=False, text="discount")).reason == "stopped"
    assert decide(replace(OK, has_permission=False, text="discount")).reason == "no_permission"
    assert decide(replace(OK, items_found=0, text="discount")).reason == "money"
    assert decide(replace(OK, items_found=0, sent_today_to_them=9)).reason == "nothing_to_send"


def test_the_window_decides_between_now_a_template_and_waiting() -> None:
    closed = replace(OK, window_open=False)
    assert decide(closed) == Decision("waiting_for_window", "window_closed", MAX_PHOTOS)
    assert decide(replace(closed, template_approved=True)) == Decision("queued", None, MAX_PHOTOS)
    assert decide(replace(closed, stopped=True, template_approved=True)).reason == "stopped", "an approved template never gets round STOP"


def test_the_default_facts_send_nothing() -> None:
    for kind in KINDS:
        assert decide(Facts(kind=kind)).outcome == "not_sent", kind   # type: ignore[arg-type]


def test_the_daily_limit_is_kept_inside_one_to_twenty() -> None:
    assert decide(replace(OK, daily_limit=0, sent_today_to_them=1)) == Decision("not_sent", "daily_limit")
    assert decide(replace(OK, daily_limit=500, sent_today_to_them=19)).outcome == "sent"
    assert decide(replace(OK, daily_limit=500, sent_today_to_them=20)).reason == "daily_limit"


# ---- the independent review of 2 Dec: real phrasings in every language, normalised text, the draft rules ORed in ----
@pytest.mark.parametrize("text", [
    "give back my money", "best rate", "my budget is 3000", "bank details", "account number", "QR", "rate entha", "3000 ki ivvandi", "paise vapas karo", "can you give 10% off?", "price negotiable?", "discounted", "refunded", "रिफ़ंड", "पैसे वापिस कर दो",
    "paymentచేయండి", "డబ్బులు తిరిగి ఇవ్వండి", "ಹಣ ಕೊಡಿ", "you cheated me", "khata", "instalments", "3000 కి ఇవ్వండి", "tagginchandi", "ph​onepe", "ＵＰＩ number", "Rs.500", "reimburse me", "cash on delivery", "NEFT", "netbanking", "Razorpay link",
    "మీ బెస్ట్ రేట్ చెప్పండి", "తగ్గిస్తారా", "गूगल पे नंबर", "आखिरी रेट", "ಕೊನೆಯ ಬೆಲೆ", "ಪಾವತಿ ಹೇಗೆ", "udhari mein", "bakaya kitna", "wholesale rate",
])
def test_these_money_phrasings_go_to_the_owner(text: str) -> None:
    assert money_needs_the_owner(text) or decide(Facts(kind="photos", text=text, sending_connected=True, switch_on=True, has_permission=True, items_found=1, window_open=True)).reason == "money", text


def test_photos_with_a_price_question_are_the_owners_but_a_quote_request_is_not_money() -> None:
    f = Facts(kind="photos", text="send photos of kanjivaram maroon and what is the price", sending_connected=True, switch_on=True, has_permission=True, items_found=1, window_open=True)
    assert decide(f).reason == "money"
    q = Facts(kind="quote", text="send me a quote for 3 sarees", sending_connected=True, switch_on=True, has_permission=True, items_found=1, window_open=True)
    assert decide(q).reason != "money"


@pytest.mark.parametrize("text", ["send photos of kanjivaram maroon", "please send the catalogue", "hello madam please send photos", "show me the new arrivals"])
def test_plain_requests_are_not_money(text: str) -> None:
    assert money_needs_the_owner(text) is False
