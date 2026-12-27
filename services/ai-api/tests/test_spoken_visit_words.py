"""The visit messages in everyday words (owner, 27 Dec 2026): the clock, one polite word, no bookish word, nothing the outbox's own word lists hold, and what a customer may answer to them."""

# ruff: noqa: E501

from __future__ import annotations

import re
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from app.autoreply.booking import BookingFlow
from app.visits import booking_texts, confirm_texts, texts
from tests.test_appointment_chat import T1, FakeBooking, item

INDIAN = ("te", "hi", "kn")
DAY = datetime(2026, 12, 27, 18, 30, tzinfo=UTC)   # Monday 28 December, 00:00 in India


@pytest.mark.parametrize(
    ("hour", "minute", "te", "hi", "kn"),
    [
        (0, 30, "రాత్రి 12:30 కి", "रात 12:30 बजे", "ರಾತ್ರಿ 12:30 ಕ್ಕೆ"),
        (9, 0, "ఉదయం 9 గంటలకి", "सुबह 9 बजे", "ಬೆಳಿಗ್ಗೆ 9 ಗಂಟೆಗೆ"),
        (11, 30, "ఉదయం 11:30 కి", "सुबह 11:30 बजे", "ಬೆಳಿಗ್ಗೆ 11:30 ಕ್ಕೆ"),
        (12, 0, "మధ్యాహ్నం 12 గంటలకి", "दोपहर 12 बजे", "ಮಧ್ಯಾಹ್ನ 12 ಗಂಟೆಗೆ"),
        (13, 0, "మధ్యాహ్నం 1 గంటకి", "दोपहर 1 बजे", "ಮಧ್ಯಾಹ್ನ 1 ಗಂಟೆಗೆ"),
        (16, 5, "సాయంత్రం 4:05 కి", "शाम 4:05 बजे", "ಸಂಜೆ 4:05 ಕ್ಕೆ"),
        (19, 0, "రాత్రి 7 గంటలకి", "शाम 7 बजे", "ಸಂಜೆ 7 ಗಂಟೆಗೆ"),
        (20, 45, "రాత్రి 8:45 కి", "रात 8:45 बजे", "ರಾತ್ರಿ 8:45 ಕ್ಕೆ"),
    ],
)
def test_the_clock_is_said_with_the_part_of_the_day(hour: int, minute: int, te: str, hi: str, kn: str) -> None:
    at = DAY + timedelta(hours=hour, minutes=minute)
    assert texts.when_text("te", at) == f"Monday, 28 December, {te}"
    assert texts.when_text("hi", at) == f"सोमवार, 28 दिसंबर, {hi}"
    assert texts.when_text("kn", at) == f"ಸೋಮವಾರ, 28 ಡಿಸೆಂಬರ್, {kn}"


def every_message(language: str) -> dict[str, str]:
    at, more = T1, [T1, T1 + timedelta(minutes=30)]
    return {
        **{f"visit:{k}": texts.render(k, language, at) for k in ("confirmation", "reminder", "offer")},  # type: ignore[arg-type]
        **{f"chat:{k}": booking_texts.render(k, language, starts_at=at, slots=more) for k in booking_texts.TEMPLATES["en"]},  # type: ignore[arg-type]
        "sent": confirm_texts.render(language, at, business="City Dental"),
        "sent moved": confirm_texts.render(language, at, business="City Dental", moved=True),
    }


BOOKISH = ("సందర్శన", "నిర్ధారి", "సందేశ", "జవాబు", "అభ్యర్థన", "క్షమించండి", "దయచేసి", "తెలియజేయ", "रद्द", "संदेश", "माफ़", "कृपया", "पक्की", "ಭೇಟಿ", "ದೃಢ", "ಸಂದೇಶ", "ಉತ್ತರಿಸಿ", "ಕ್ಷಮಿಸಿ", "ದಯವಿಟ್ಟು", "ರದ್ದು", "ಕೋರಿಕೆ")
ONE_TRADE = ("saree", "sari", "చీర", "साड़ी", "ಸೀರೆ", "shop", "షాపు", "दुकान", "ಅಂಗಡಿ")


@pytest.mark.parametrize("language", INDIAN)
def test_everyday_words_one_polite_word_and_every_business_type(language: str) -> None:
    for kind, said in every_message(language).items():
        assert not [w for w in BOOKISH if w in said], (kind, said)
        assert not [w for w in ONE_TRADE if w in said.casefold()], (kind, said)
        assert len(re.findall(r"(?<![ఀ-౿])అండి", said)) <= 1, (kind, said)
        if language == "kn":   # the owner's rule of 14 Dec 2026: Kannada letters for every word (RESCHEDULE and CANCEL are what the customer types)
            assert not re.findall(r"[A-Za-z]+", re.sub(r"RESCHEDULE|CANCEL|City Dental", "", said)), (kind, said)


def _held_words() -> list[re.Pattern[str]]:
    """The outbox's own word lists (app.outbox_content_flags), read from its migration: a visit message with one of these words would wait for a person."""
    root = Path(__file__).resolve().parents[3] / "supabase" / "migrations" / "20261106090000_at_outbox.sql"
    body = root.read_text(encoding="utf-8").split("function app.outbox_content_flags", 1)[1].split("$$;", 1)[0]
    body = "\n".join(line for line in body.split("\n") if not line.strip().startswith("--"))
    found = ["".join(re.findall(r"'([^']*)'", part)) for part in re.findall(r"if t ~\* (.*?) (?:then|and not)", body, re.DOTALL)]
    return [re.compile(p.replace(r"\m", r"\b").replace(r"\M", r"\b"), re.IGNORECASE) for p in found]


def test_no_message_is_held_by_the_outbox_word_lists() -> None:
    lists = _held_words()
    assert len(lists) == 4 and any(p.search("advance ధర") for p in lists)
    for language in ("en", *INDIAN):
        said = every_message(language)
        for month in range(1, 13):
            for hour in range(0, 24, 3):
                said[f"{month}/{hour}"] = texts.render("reminder", language, datetime(2026, month, 5, hour, 15, tzinfo=UTC))
        for kind, text in said.items():
            assert not [m.group() for p in lists if (m := p.search(text))], (language, kind, text)
        assert any(p.search(texts.render("confirmation", language, T1, 50_000)) for p in lists), "an advance still waits for a person"


# ---- what a customer answers ----------------------------------------------------------------------------------------------------------------------
VISIT_ID = uuid.uuid4()
HAVE = {"visit_id": str(VISIT_ID), "starts_at": T1.isoformat()}


def ask(text: str, *, have: bool = True, last: str | None = None, who: str = "business") -> tuple[Any, list[str]]:
    repo = FakeBooking(**({"next": HAVE} if have else {}))
    said = {**item(text), "history": [{"who": "customer", "text": "hello"}, {"who": who, "text": last}] if last is not None else []}
    return BookingFlow(repo).handle("t", said), [name for name, _ in repo.calls]


@pytest.mark.parametrize("text", ["time మార్చండి", "Time మార్చాలి", "time change చేయండి", "టైమ్ చేంజ్ చేయండి", "time marchandi", "टाइम बदलना है", "टाइम चेंज कर दीजिए", "ಟೈಮ್ ಬದಲಿಸಿ", "ಟೈಮ್ ಚೇಂಜ್ ಮಾಡಿ", "RESCHEDULE", "reschedule."])
def test_a_spoken_wish_for_another_time_offers_times(text: str) -> None:
    reply, calls = ask(text)
    assert reply is not None and "1) " in reply.text and calls == ["next", "offer"]


@pytest.mark.parametrize("text", ["CANCEL", "cancel చేయండి", "visit cancel చేయండి", "క్యాన్సిల్ చేయండి", "कैंसल कर दीजिए", "ಕ್ಯಾನ್ಸಲ್ ಮಾಡಿ", "visit వద్దు", "నాకు visit వద్దు అండి", "विज़िट नहीं चाहिए", "ವಿಸಿಟ್ ಬೇಡ", "visit vaddu"])
def test_a_clear_cancel_cancels(text: str) -> None:
    reply, calls = ask(text)
    assert reply is not None and calls[-1] == "cancel"


@pytest.mark.parametrize("last", [None, "ఈ design నచ్చిందా?", "మీ visit confirm అయింది"])
@pytest.mark.parametrize("text", ["వద్దు", "వద్దండి", "vaddu", "नहीं", "ಬೇಡ", "no", "no thanks"])
def test_a_bare_no_in_another_conversation_is_an_ordinary_message(text: str, last: str | None) -> None:
    assert ask(text, last=last) == (None, [])


@pytest.mark.parametrize("language", ["en", *INDIAN])
@pytest.mark.parametrize("text", ["వద్దు", "नहीं चाहिए", "ಬೇಡ", "No"])
def test_a_bare_no_to_our_visit_message_cancels_nothing_and_says_how(text: str, language: str) -> None:
    last = confirm_texts.render(language, T1, business="City Dental", address="12 Test Street, Testville", maps_url="https://maps.app.goo.gl/abc")
    reply, calls = ask(text, last=last)
    assert reply is not None and "CANCEL" in reply.text and calls == ["next"], "it hears which visit it is and the word that cancels it"
    assert ask(text, last=last, have=False)[0] is None
    assert ask(text, last=last, who="customer") == (None, [])


@pytest.mark.parametrize("text", ["cancel చేయకండి", "visit cancel చేయొద్దు", "cancel వద్దు", "క్యాన్సిల్ చేయకండి", "రద్దు చేయకండి", "please don't cancel my visit", "do not cancel", "कैंसल मत करना", "ಕ್ಯಾನ್ಸಲ್ ಮಾಡಬೇಡಿ", "cancel my order", "నా ఆర్డర్ క్యాన్సిల్ చేయండి"])
def test_do_not_cancel_and_another_things_cancel_leave_the_visit_alone(text: str) -> None:
    reply, calls = ask(text)
    assert calls == ["next", "note"] and reply is not None and "CANCEL" in reply.text, "which visit they have and the two words; a person reads the message"
    assert ask(text, have=False)[0] is None


@pytest.mark.parametrize("text", ["visit వద్దు", "विज़िट नहीं चाहिए", "ವಿಸಿಟ್ ಬೇಡ"])
def test_no_visit_wanted_and_none_booked_offers_nothing(text: str) -> None:
    repo = FakeBooking(cancel={"status": "no_visit"})
    assert BookingFlow(repo).handle("t", item(text)) is None and [name for name, _ in repo.calls] == ["cancel"]


@pytest.mark.parametrize("language", INDIAN)
@pytest.mark.parametrize("text", ["CANCEL", "RESCHEDULE", "1"])
def test_one_word_or_a_number_is_answered_in_the_language_of_our_message(text: str, language: str) -> None:
    last = confirm_texts.render(language, T1, business="City Dental", address="12 Test Street, Testville", maps_url="https://maps.app.goo.gl/abc")
    reply, _ = ask(text, last=last)
    assert reply is not None and reply.language == language
    english, _ = ask(text, last=confirm_texts.render("en", T1, business="City Dental"))
    assert english is not None and english.language == "en"
