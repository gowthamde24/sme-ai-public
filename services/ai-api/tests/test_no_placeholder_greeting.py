"""26 Dec 2026: a customer's first WhatsApp message said "నమస్కారం Caller గారు!" ("Caller ending 588" is what a caller without a saved name is called on screen). A placeholder never reaches a customer as a name: checked where
every message leaves (app/outbox/service.py), so for every template and every greeting in the open window. The approved words of a template never change."""

# ruff: noqa: E501

from __future__ import annotations

import json
import uuid
from pathlib import Path
from typing import Any

import pytest

from app.autoreply.drafter import build_prompt
from app.display_name import greeted_by_name, greeting_name
from app.outbox import service

TEMPLATES = json.loads((Path(service.__file__).parents[1] / "whatsapp/data/first_templates.json").read_text())["templates"]
BODIES = [(t["name"], language, body) for t in TEMPLATES for language, body in t["body"].items()]
PLACEHOLDERS = ("Caller", "WhatsApp", "Lead", "Enquiry", "New", "Unknown", "Customer", "Contact", "3f2a9b1c-1111-4222-8333-444455556666")


@pytest.mark.parametrize("name,language,body", BODIES)
def test_no_ready_made_message_greets_a_placeholder(name: str, language: str, body: str) -> None:
    for placeholder in PLACEHOLDERS:
        word = greeting_name(placeholder, body)
        text = body.replace("{{1}}", word)
        assert word and placeholder not in text, (name, language)
        assert not any(twice in text for twice in ("అండీ గారు", "जी जी", "ಅವರೇ ಅವರೇ", "ರೇ ಅವರೇ")), (name, language)
        sent = body.replace("{{1}}", placeholder)
        assert greeted_by_name(sent) == text, "the same words in the open window"
    for real in ("Ravi", "గౌతమ్", "रवि", "ರವಿ", "Newton", "Leadbeater"):
        assert greeting_name(real, body) == real and greeted_by_name(body.replace("{{1}}", real)) == body.replace("{{1}}", real)


def test_the_words_of_the_call_of_26_december() -> None:
    body = next(b for n, language, b in BODIES if n == "continue_chat" and language == "te")
    assert body.replace("{{1}}", greeting_name("Caller", body)).startswith("నమస్కారం కస్టమర్ గారు!")
    booked = {language: b for n, language, b in BODIES if n == "visit_booked"}
    assert [b.replace("{{1}}", greeting_name("Caller", b)).split(",")[0] for b in (booked["en"], booked["te"], booked["hi"], booked["kn"])] == ["Hello there", "నమస్తే అండీ", "नमस्ते जी", "ನಮಸ್ತೆ ಗ್ರಾಹಕರೇ"]


@pytest.mark.parametrize("text,sent", [
    ("Dear Caller ending 588, your fee is due.", "Dear customer, your fee is due."), ("Hello WhatsApp 4407, we miss you.", "Hello there, we miss you."), ("నమస్కారం Caller గారు! ఎలా ఉన్నారు?", "నమస్కారం కస్టమర్ గారు! ఎలా ఉన్నారు?"),
    ("Hi WhatsApp customer 84407a, welcome", "Hi there, welcome"), ("Hello Ravi, the caller ending 588 rang.", "Hello Ravi, the caller ending 588 rang."), ("Hello Lead Finder team, see you.", "Hello Lead Finder team, see you."),
    ("Hello New Delhi friends!", "Hello New Delhi friends!"), ("Send it on WhatsApp, please", "Send it on WhatsApp, please"), ("", ""),
])
def test_other_messages_only_lose_a_placeholder_in_the_greeting(text: str, sent: str) -> None:
    assert greeted_by_name(text) == sent


class Repo:
    def __init__(self, item: dict[str, Any]) -> None:
        self.item = item

    def claim_due(self, *_: Any) -> list[dict[str, Any]]:
        return [self.item]

    def mark(self, *_: Any, **__: Any) -> dict[str, Any]:
        return {}


@pytest.mark.parametrize("given,sent", [("Caller", "కస్టమర్"), ("గౌతమ్", "గౌతమ్")])
def test_what_leaves_for_the_customer(given: str, sent: str) -> None:
    body = next(b for n, language, b in BODIES if n == "continue_chat" and language == "te")
    left: list[Any] = []

    class Adapter:
        name = "x"

        def send(self, message: Any) -> Any:
            left.append(message)
            raise RuntimeError("enough")

    item = {"id": str(uuid.uuid4()), "phone": "+00987650001", "body": body.replace("{{1}}", given), "language": "te",
            "wa": {"phone_number_id": "1", "token_ref": "T", "window_open": False, "template": {"name": "continue_chat", "language": "te", "body": body, "variables": [given, "Sri Silks", "sarees"]}}}
    service.dispatch_due(Repo(item), Adapter(), "t", uuid.uuid4(), do_not_contact=lambda *_: "clear")
    template = left[0].wa.template
    assert template.variables == (sent, "Sri Silks", "sarees") and template.body == body, "the approved words stay"
    assert left[0].body == body.replace("{{1}}", sent)


def test_the_reply_writer_is_not_told_a_placeholder() -> None:
    context = {"business": "Sri Silks", "facts": [], "history": [], "text": "hi", "language": "en"}
    assert "first name: Ravi" in build_prompt({**context, "customer_name": "Ravi"}, "en")[1]
    assert "first name" not in build_prompt({**context, "customer_name": "Caller"}, "en")[1]
