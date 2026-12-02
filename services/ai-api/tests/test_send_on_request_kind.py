"""Which kind a customer clearly asks for (send-on-request step 1). Strict: a miss is harmless, a false positive would send media."""

# ruff: noqa: E501

from __future__ import annotations

import pytest

from app.send_on_request.request import request_kind

CLEAR = [
    ("Please send photos of the maroon saree", "photos"),
    ("can I see pics of the sofa", "photos"),
    ("photos pampandi", "photos"),
    ("ఆ చీర ఫోటోలు పంపండి", "photos"),
    ("फोटो भेजिए please", "photos"),
    ("ಫೋಟೋ ಕಳಿಸಿ", "photos"),
    ("Send me your catalogue", "catalogue"),
    ("catalogue kavali", "catalogue"),
    ("కేటలాగ్ పంపండి", "catalogue"),
    ("कैटलॉग भेजिए", "catalogue"),
    ("ಕ್ಯಾಟಲಾಗ್ ಕಳಿಸಿ", "catalogue"),
    ("please send my booking details", "booking_details"),
    ("what time is my appointment", "booking_details"),
    ("నా బుకింగ్ వివరాలు పంపండి", "booking_details"),
    ("मेरी बुकिंग कब है", "booking_details"),
    ("ನನ್ನ ಅಪಾಯಿಂಟ್‌ಮೆಂಟ್ ಯಾವಾಗ", "booking_details"),
    ("Can you send a quote for 3 sarees", "quote"),
    ("quotation kavali", "quote"),
    ("కొటేషన్ పంపండి", "quote"),
    ("कोटेशन भेजिए", "quote"),
]
NOT_CLEAR = [
    "what is the price of this saree", "how much for the sofa", "do you have it in blue", "hello", "ok thanks",
    "the photos you sent are blurry", "I saw your photos on Instagram", "photos", "catalogue", "my booking",
    "no need to send photos", "don't send the catalogue", "ఫోటోలు వద్దు", "फोटो नहीं चाहिए", "ಫೋಟೋ ಬೇಡ",
    "send photos and a quote", "send catalogue and photos please",
    "I will send you my photos", "visit our shop", "book a visit for tomorrow", "when do you open", "what is your address",
    "", "   ",
]


@pytest.mark.parametrize("text,kind", CLEAR)
def test_a_clear_request_gives_its_kind(text: str, kind: str) -> None:
    assert request_kind(text) == kind, text


@pytest.mark.parametrize("text", NOT_CLEAR)
def test_anything_unclear_refused_or_double_gives_none(text: str) -> None:
    assert request_kind(text) is None, text


def test_a_long_message_or_none_is_never_a_request() -> None:
    assert request_kind("please send photos " + "x" * 500) is None
    assert request_kind(None) is None   # type: ignore[arg-type]


def test_a_money_word_does_not_change_the_kind_the_gate_handles_money() -> None:
    from app.send_on_request.gate import Facts, decide

    assert request_kind("send photos and best price please") == "photos"
    f = Facts(kind="photos", text="send photos and best price please", sending_connected=True, switch_on=True, has_permission=True, items_found=3, window_open=True)
    assert decide(f).reason == "money", "the detector finds the photos; the gate then sends nothing and asks the Owner"


def test_the_2_dec_review_offers_repeats_and_second_questions_are_not_requests() -> None:
    for text in (
        "I want to send you photos of my old saree", "I will send you photos", "wrong photos, send correct", "send more photos", "send me photos again", "can you send another one",
        "Please send photos of kanjivaram maroon. Also do you deliver to Hyderabad and what are your shop timings?", "send photos and what time do you open",
    ):
        assert request_kind(text) is None, text
    for text in ("Please send photos of the kanjivaram maroon saree", "I want you to send photos of the green saree", "can I see photos of the red saree", "send me a quote for 3 sarees"):
        assert request_kind(text) is not None, text
