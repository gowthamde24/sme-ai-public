"""Every other automatic message to a customer in everyday words (owner, 27 Dec 2026: "not only for this, but for every automated messages"): no bookish word, one polite word, Kannada letters for every
Kannada word, the same blanks as the English text, and the outbox's own word lists hold exactly the messages they held before (money, a delay)."""

# ruff: noqa: E501

from __future__ import annotations

import json
import re

import pytest

from app.autoreply import location
from app.autoreply.drafter import SPOKEN, build_prompt
from app.awayreply import texts as away
from app.connectors import texts as connectors
from app.deliveries import messages as deliveries
from app.dpdp.mail import DATA
from app.education import progress
from app.materials import text as quote
from app.send_on_request import texts as photos
from app.tasks import compose
from tests.test_spoken_visit_words import INDIAN, _held_words

BOOKISH = (
    "ధన్యవాదాలు", "అందుబాటులో", "సంప్రదిస్త", "చెల్లించ", "సామగ్రి", "అందజేయ", "తెలియజేస్త", "త్వరలో సైట్", "స్వీకరించ", "సాధించ", "యొక్క", "దయచేసి", "పాఠశాల", "చెల్లుబాటు", "విస్తీర్ణ", "రవాణా", "చూపబడ", "అభ్యర్థన", "వ్యక్తిగత",
    "धन्यवाद", "संदेश", "उपलब्ध", "कृपया", "संपर्क", "प्राप्त", "मान्य", "क्षेत्रफल", "सामग्री", "परिवहन", "देय", "अनुरोध", "व्यक्तिगत", "संदर्भ", "उत्तर",
    "ಧನ್ಯವಾದ", "ಸಂದೇಶ", "ಲಭ್ಯ", "ಉತ್ತರಿಸ", "ಪಾವತಿ", "ಕರೆ", "ಶೀಘ್ರ", "ಸಂಪರ್ಕ", "ಸಾಮಗ್ರಿ", "ಸ್ವೀಕರಿಸ", "ತಿಳಿಸುತ್ತ", "ಪಡೆಯಿರಿ", "ದಯವಿಟ್ಟು", "ಮಾನ್ಯ", "ವಿಸ್ತೀರ್ಣ", "ಸಾಗಣೆ", "ಪ್ರತ್ಯೇಕ", "ವಿನಂತಿ", "ವೈಯಕ್ತಿಕ", "ಉಲ್ಲೇಖ",
)  # fmt: skip


def tables() -> dict[str, dict[str, str]]:
    """name -> {language: words}, everything that this change wrote and a customer reads."""
    mail = json.loads(DATA.read_text(encoding="utf-8"))["grievance_ack"]
    return {
        "away": away.DEFAULTS, "pay": connectors.PAY_REQUEST, "missed": connectors.MISSED_CALL_REPLY,
        **{f"trip {k}": v for k, v in deliveries.TEMPLATES.items()},
        **{f"school {k}": v for k, v in progress.TEMPLATES.items()},
        **{f"quote {k}": v for k, v in {**quote.WORDS, **quote.UNIT_WORDS}.items()},
        "photos": photos.PHOTOS, "catalogue": photos.CATALOGUE,
        "ask": compose.ASK, "ask plain": compose.ASK_PLAIN, "summary": compose.SUMMARY, "summary plain": compose.SUMMARY_PLAIN,
        **{f"location {k}": {lang: location._WORDS[lang][k] for lang in location._WORDS} for k in location._WORDS["en"]},   # type: ignore[misc]
        "privacy subject": mail["subject"], **{f"privacy {n}": {lang: lines[n] for lang, lines in mail["lines"].items()} for n in (0, 1)},
    }  # fmt: skip


@pytest.mark.parametrize("language", INDIAN)
def test_every_automatic_message_is_in_everyday_words(language: str) -> None:
    for name, words in tables().items():
        said = words[language]
        assert sorted(re.findall(r"\{\w+\}", said)) == sorted(re.findall(r"\{\w+\}", words["en"])), (name, "the same blanks as in English")
        assert not [w for w in BOOKISH if w in said], (name, said)
        assert len(re.findall(r"అండి|అండీ|(?<![ऀ-ॿ])जी(?![ऀ-ॿ])|ರೀ(?![ಀ-೿])", said)) <= 2, (name, said)
        if language == "kn":   # Kannada letters for every word (owner, 14 Dec 2026); "AI assistant" and "UPI" stay: the first is how the database knows that a message says it
            assert not re.findall(r"[A-Za-z]+", re.sub(r"\{\w+\}|AI assistant|UPI", "", said)), (name, said)


def test_the_outbox_holds_the_same_messages_as_before() -> None:
    lists = _held_words()
    held = lambda text: any(p.search(text) for p in lists)  # noqa: E731
    for language in ("en", *INDIAN):
        for kind in ("left", "soon", "delivered"):
            for eta in ("3 pm", None):
                assert not held(deliveries.compose(kind, language, "TS09 AB 1234", eta)), (kind, language)
        assert held(deliveries.compose("delay", language, "TS09 AB 1234", None)), ("a delay waits for a person", language)
        assert held(connectors.PAY_REQUEST[language].format(amount="₹500", order="#7", url="https://pay.example/x")), ("money waits for a person", language)
        assert held(f"{quote.WORDS['total'][language]}: ₹500") and held(quote.WORDS["note"][language]), language
        for text in (away.DEFAULTS[language], connectors.MISSED_CALL_REPLY[language], compose.ask_text(language, "City Dental"), compose.summary_text(language, "City Dental"), *photos.caption("photos", language, "Item")[:1], *photos.caption("catalogue", language, "Item")[:1]):
            assert not held(text), (language, text)


def test_consent_words_are_untouched() -> None:
    for table in (compose.CONSENT_ASK, compose.CONSENT_ASK_PLAIN):
        assert all("OK" in t and "STOP" in t for t in table.values())


@pytest.mark.parametrize("language", ["en", "te", "hi", "kn", "ta", "ml", "mr"])
def test_the_ais_own_replies_have_one_rule_for_every_language_and_business(language: str) -> None:
    system, _ = build_prompt({"business": "City Dental", "text": "hello", "facts": []}, language)  # type: ignore[arg-type]
    assert system.count(SPOKEN) == 1
    assert not re.search(r"saree|silk|shop|clinic|school", SPOKEN)
