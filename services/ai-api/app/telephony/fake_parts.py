# ruff: noqa: E501
"""TELEPHONY_FAKE_PROVIDERS (23 Dec 2026; off by default): the phone answers with a pretend recogniser, voice and model, so a load test (scripts/voicelink_load.py) can hold many calls at once without a request to, or a
rupee for, any speech or model provider. Everything else of a call is real: the socket, the admission, the row, the call session. Never in live mode (the wiring refuses to start). The delays are ordinary ones."""

from __future__ import annotations

from typing import Any

from app.browser_voice.session import Parts
from app.conversation.fakes import FakeLlm, FakeStt, FakeTts
from app.telephony import persona


def fake_parts(bv: Any, business: str, language: str, llm_choice: str) -> tuple[Parts, str]:
    return Parts(
        stt_for=lambda lang: FakeStt("what time do you open?", final_delay=0.15, silence_ms=500),
        tts=FakeTts(first_audio_delay=0.2, chunks=10, chunk_ms=100),
        llm=FakeLlm(("We open at nine. ", "Come any time."), first_token_delay=0.4, gap=0.05),
        system_for=lambda lang: "load test",
        greeting_for=lambda lang: persona.opening_line(lang, business=business, assistant=None, customer=None, inbound=True),
        models={"fast": "fake", "strong": "fake"},
    ), "fake"
