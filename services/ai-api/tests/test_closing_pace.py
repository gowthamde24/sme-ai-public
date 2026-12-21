"""The closing line is spoken a little slower (owner, 21 Dec 2026, sample 4), and only that line."""

from __future__ import annotations

import asyncio
import json

import httpx
import pytest

from app.conversation.chunker import ClauseBuffer
from app.conversation.providers import CartesiaStreamTts, closing_pace
from app.telephony import persona


def sent(text: str, language: str, speed: float = 1.0) -> dict[str, float]:
    seen: list[dict[str, object]] = []

    def answer(request: httpx.Request) -> httpx.Response:
        seen.append(json.loads(request.content))
        return httpx.Response(200, content=b"\x00\x00")

    client = httpx.AsyncClient(transport=httpx.MockTransport(answer))
    tts = CartesiaStreamTts("k", voice_id="v", client=client)
    tts.set_pace(speed)

    async def run() -> None:
        async for _ in tts.stream(text, language):
            pass

    asyncio.run(run())
    config = seen[0].get("generation_config") or {}
    assert isinstance(config, dict)
    return config


@pytest.mark.parametrize("language", sorted(persona.CALL_BYE))
def test_the_closing_line_is_slower_and_goes_out_in_one_piece(language: str) -> None:
    line = persona.CALL_BYE[language]
    assert sent(line, language) == {"speed": 0.95}
    pieces = ClauseBuffer()
    assert [*pieces.feed(line), *pieces.flush()] == [line]


def test_the_rest_of_the_call_keeps_its_speed() -> None:
    for text in ("మీకు ఏ సైజు కావాలి?", "Okay, tomorrow at ten.", "Thank you, which size do you need?"):
        assert closing_pace(text) == 1.0 and sent(text, "en") == {}


def test_a_speed_the_business_chose_stays_and_the_closing_is_slower_than_that() -> None:
    assert sent("Okay, tomorrow at ten.", "en", 1.1) == {"speed": 1.1}
    assert sent(persona.CALL_BYE["en"], "en", 1.1) == {"speed": 1.04}


def test_an_answer_that_begins_politely_is_still_handed_out_at_its_first_comma() -> None:
    pieces = ClauseBuffer()
    assert pieces.feed("ठीक है जी, कल दस बजे आ जाइए।")[0] == "ठीक है जी,"
