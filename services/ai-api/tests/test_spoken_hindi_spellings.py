"""8 Dec 2026 (fault sweep of release 8). Hindi is typed and transcribed with or without the dot
under a letter (फ़ोन / फोन) and the word lists knew only one spelling: "फ़ोन मत करो" on a call was not
heard as "do not call me", a promised call-back opened no to-do, and the app's own Hindi button text
was read as a question. "WhatsApp" in English letters inside a Telugu, Hindi or Kannada order was
read as a question too."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from app.telephony import promises, triggers
from app.turns.intent import classify

NUKTA = "़"


@pytest.mark.parametrize("said", [
    "फ़ोन मत करो",
    "मुझे फ़ोन मत करना",
    "दोबारा फ़ोन मत करना",
    "आगे से फ़ोन मत कीजिए",
    "कॉल मत कीजिए",
    "कॉल मत करें",
    "हमें कॉल मत करिए",
    "phone mat karna",
    "call mat kijiye",
])
def test_do_not_call_is_heard_in_both_spellings_and_politely(said: str) -> None:
    assert triggers.refusal_kind(said) == "stop"
    assert triggers.confirm_answer(said) == "stop"


def test_a_polite_not_now_is_asked_about_never_taken_as_never() -> None:
    assert triggers.refusal_kind("अभी कॉल मत करें") == "unsure"
    assert triggers.refusal_kind("अभी फ़ोन मत कीजिए, शाम को करिए") is None  # call later


@pytest.mark.parametrize("said", ["फ़ोन कीजिए", "कल फ़ोन करिए", "मुझे फ़ोन पर बताइए", "phone karna"])
def test_asking_to_be_called_is_not_a_refusal(said: str) -> None:
    assert triggers.refusal_kind(said) is None


def test_our_own_promise_of_no_more_calls_is_recorded_in_both_spellings() -> None:
    assert triggers.says_wont_call("ठीक है, हम आपको फ़ोन नहीं करेंगे")
    assert triggers.says_wont_call("ठीक है, हम आपको फोन नहीं करेंगे")


def test_a_promised_call_back_is_seen_in_both_spellings() -> None:
    for line in ("हमारी टीम आपको फ़ोन करेगी", "हमारी टीम आपको फोन करेगी"):
        assert promises.follow_up_promised([line])
    assert not promises.follow_up_promised(["हमारी टीम आपको फ़ोन नहीं करेगी"])


@pytest.mark.parametrize("order", [
    "रवि को फ़ोन करो",
    "रवि को फ़ोन करें",
    "रवि को WhatsApp करें",
    "रवि को WhatsApp पर भेज दो",
    "రవికి WhatsApp చేయండి",
    "ರವಿಗೆ WhatsApp ಮಾಡಿ",
])
def test_an_order_with_these_spellings_is_an_order(order: str) -> None:
    assert classify(order).kind == "action", order


@pytest.mark.parametrize("other", [
    "मेरा WhatsApp कनेक्ट करें",
    "నా WhatsApp కనెక్ట్ చేయండి",
    "ನನ್ನ WhatsApp ಕನೆಕ್ಟ್ ಮಾಡಿ",
    "किसको WhatsApp करें?",
    "ఎవరికి WhatsApp చేయాలి",
    "आज कितने फ़ोन आए?",
    "रवि का WhatsApp चैट दिखाइए",
])
def test_a_question_or_a_setting_is_not_an_order(other: str) -> None:
    assert classify(other).kind != "action", other


def _strings() -> dict[str, dict[str, Any]]:
    found: dict[str, dict[str, Any]] = {}

    def walk(node: Any, key: str = "") -> None:
        if not isinstance(node, dict):
            return
        if isinstance(node.get("en"), str):
            found[key] = node
            return
        for name, value in node.items():
            walk(value, name)

    store = Path(__file__).resolve().parents[3] / "apps/web/i18n/strings/app.json"
    walk(json.loads(store.read_text(encoding="utf-8")))
    return found


# the example orders and the order-starting buttons of Today's command bar
@pytest.mark.parametrize("key", ["tv6.ph.1", "tv6.ph.2", "tv6.chip.call.fill", "tv6.chip.wa.fill"])
@pytest.mark.parametrize("language", ["en", "te", "hi", "kn"])
def test_the_apps_own_example_orders_are_orders(key: str, language: str) -> None:
    text = _strings()[key][language]
    if key.endswith(".fill"):
        text = f"{text.rstrip(':')}: silk sarees"   # what the person types after the button
    assert classify(text).kind == "action", (key, language, text)


# drafts in four more languages: no native reader, so each is asked about once, never final
@pytest.mark.parametrize("said", [
    "కాల్ చేయొద్దండి", "కాల్ చెయ్యద్దు", "ఫోను చేయకండి", "నాకు ఫోన్ చేయకు",
    "ಕರೆ ಮಾಡಬೇಡಿ", "ದಯವಿಟ್ಟು ಕರೆ ಮಾಡಬೇಡಿ", "ಫೋನು ಮಾಡಬೇಡಿ",
    "கால் பண்ணாதீர்கள்", "கால் செய்யாதீங்க", "கூப்பிடாதீங்க", "போன் பண்ணாதிங்க",
    "கூப்பிட வேண்டாம்",
    "మీరు ఫోన్ చేయకూడదు", "ಕಾಲ್ ಮಾಡಬಾರದು", "கால் பண்ணக்கூடாது", "വിളിക്കാൻ പാടില്ല",
    "ഇനി വിളിക്കണ്ട", "വിളിക്കേണ്ട", "കോൾ ചെയ്യരുത്", "ഫോൺ ചെയ്യണ്ട", "വിളിക്കരുതേ",
])
def test_more_ways_of_saying_do_not_call_are_asked_about(said: str) -> None:
    assert triggers.refusal_kind(said) == "unsure", said
    assert triggers.confirm_answer(said) != "call_ok"


def test_the_older_malayalam_spelling_is_the_same_word() -> None:
    assert triggers.refusal_kind("ഫോണ്‍ ചെയ്യരുത്") == "stop"
    assert triggers.refusal_kind("കോള്‍ ചെയ്യരുത്") == "unsure"


@pytest.mark.parametrize("said", [
    "కాల్ చేయండి", "కాల్ చేయకుండా రాకండి", "కాల్ చేయకపోతే ఎలా",
    "ಕರೆ ಮಾಡಿ", "ಕರೆ ಮಾಡಬೇಕು", "ಸಕ್ಕರೆ ಬೇಡ",
    "கால் பண்ணுங்க", "கால் பண்ணாத ஆள்", "கூப்பிடுங்க",
    "വിളിക്കൂ", "വിളിക്കണം", "വിളിക്കണ്ടേ", "എപ്പോൾ വിളിക്കേണ്ടത്",
])
def test_ordinary_talk_in_those_languages_is_not_a_refusal(said: str) -> None:
    assert triggers.refusal_kind(said) is None, said


def test_a_telugu_order_with_the_longer_word_for_phone_is_an_order() -> None:
    assert classify("రవికి ఫోను చేయండి").kind == "action"


@pytest.mark.parametrize("said", [
    "ఇప్పుడు కాల్ చేయొద్దండి, తర్వాత చేయండి", "ಈಗ ಕರೆ ಮಾಡಬೇಡಿ, ನಾಳೆ ಮಾಡಿ",
    "இப்போ கூப்பிடாதீங்க, அப்புறம் கூப்பிடுங்க", "ഇപ്പോൾ വിളിക്കണ്ട, പിന്നെ വിളിക്കൂ",
])
def test_not_now_in_those_languages_is_not_never(said: str) -> None:
    assert triggers.refusal_kind(said) is None, said


@pytest.mark.parametrize("reply", [
    "ನಾವು ನಿಮಗೆ ಕರೆ ಮಾಡುವುದಿಲ್ಲ", "మేము మీకు ఫోను చేయము", "நாங்க இனி கால் செய்ய மாட்டோம்",
    "ഇനി ഫോൺ ചെയ്യില്ല", "ഇനി കോൾ ചെയ്യില്ല",
])
def test_our_promise_of_no_more_calls_is_recorded_in_these_languages(reply: str) -> None:
    assert triggers.says_wont_call(reply), reply


@pytest.mark.parametrize("reply", [
    "ನಾಳೆ ಕರೆ ಮಾಡುತ್ತೇವೆ", "ಸಕ್ಕರೆ ಮಾಡಲ್ಲ", "நாளைக்கு கால் செய்வோம்", "നാളെ കോൾ ചെയ്യും",
])
def test_a_promise_to_call_is_not_a_promise_not_to(reply: str) -> None:
    assert not triggers.says_wont_call(reply), reply
