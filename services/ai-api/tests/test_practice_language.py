"""Typed practice answers in the script the owner typed (24 Dec 2026: with English chosen, a Telugu question got the English safe line)."""

# ruff: noqa: E501
from __future__ import annotations

import asyncio
import uuid
from collections.abc import AsyncIterator
from types import SimpleNamespace
from typing import Any

import pytest

from app.talk_training import routes as tt
from app.talk_training.guard import PRICE_SAFE
from app.talk_training.models import PracticeIn, TalkTraining
from app.telephony import persona

PACK = {"notes": "", "faqs": [], "catalogue": [], "items": [], "holidays": [], "business_type": None,
        "prices": [{"name": "Green silk saree", "unit": "piece", "paise": 1500000, "moq": 1, "tax_bps": None, "tier": False, "label": None, "period": None, "default": False}]}


@pytest.mark.parametrize(("typed", "chosen", "language"), [
    ("ఈ చీర ధర ఎంత?", "en", "te"), ("green saree ధర ఎంత?", "en", "te"), ("यह साड़ी कितने की है?", "en", "hi"), ("ಈ ಸೀರೆ ಬೆಲೆ ಎಷ್ಟು?", "te", "kn"), ("How much is it?", "te", "te"), ("What is the price of the పట్టు saree in your shop today?", "en", "en"),
    ("15000?", "te", "te"), ("ही साडी किती आहे?", "mr", "mr"), ("साडी", "mr", "mr"), ("यह साड़ी कितने की है?", "mr", "hi"), ("இந்த புடவை விலை என்ன?", "ta", "ta")])
def test_the_script_decides_when_it_is_clear(typed: str, chosen: str, language: str) -> None:
    assert tt._typed_language(typed, chosen) == language


def _practise(monkeypatch: Any, typed: str, answer: str) -> tuple[str, list[str]]:
    prompts: list[str] = []

    class Llm:
        async def stream(self, system: Any, messages: Any, model: str, *args: Any, **kwargs: Any) -> AsyncIterator[str]:
            prompts.append(str(system))
            yield answer

    monkeypatch.setattr(tt, "_repo", lambda runtime: SimpleNamespace(fact_pack=lambda token, tenant_id: PACK))
    monkeypatch.setattr(tt, "_follow_up_of", lambda *a: None)
    ctx: Any = SimpleNamespace(principal=SimpleNamespace(token="tok"), tenant=SimpleNamespace(id=uuid.uuid4(), name="Test Silks"))
    runtime: Any = SimpleNamespace(browser_voice=SimpleNamespace(fast_llm=lambda: Llm(), model_ids=lambda: {"fast": "m"}))
    body = PracticeIn.model_validate({"language": "en", "turns": [{"who": "customer", "text": typed}], "training": TalkTraining().model_dump(mode="json")})
    return asyncio.run(tt.practice_talk_training(ctx, runtime, body)).reply, prompts


def test_a_telugu_question_with_english_chosen_gets_the_telugu_prompt_and_the_telugu_safe_line(monkeypatch: Any) -> None:
    reply, prompts = _practise(monkeypatch, "ఆకుపచ్చ చీర ధర ఎంత?", "14 వేల రూపాయలు అండి.")
    assert reply == PRICE_SAFE["te"], "a wrong price: the safe line, in the language typed"
    _, english = _practise(monkeypatch, "How much is the green saree?", "It is Rs 15,000.")
    assert prompts and prompts[0] != english[0]
    reply, _ = _practise(monkeypatch, "ఆకుపచ్చ చీర ధర ఎంత?", "15 వేల రూపాయలు అండి.")
    assert reply == "15 వేల రూపాయలు అండి.", "the listed price, said the way that was blocked on 24 Dec"


def test_a_goodbye_is_answered_in_the_script_it_was_typed_in(monkeypatch: Any) -> None:
    monkeypatch.setattr("app.conversation.turntaking.is_goodbye", lambda text: True)
    reply, _ = _practise(monkeypatch, "సరే ఉంటాను", "x")
    assert reply == persona.CALL_BYE["te"]
