"""What a speaking style does to the voice itself (app/conversation/style_voice.py): the table is inside the providers' documented ranges, friendly sends nothing extra, and each engine puts the style on the wire."""

# ruff: noqa: E501
from __future__ import annotations

import asyncio
import json
from typing import Any

import httpx
import pytest

from app.conversation import style_voice as sv
from app.conversation.providers import CartesiaStreamTts
from app.telephony import tone
from tests.test_dv_browser_voice import arun


def test_every_style_is_in_the_table_and_every_value_inside_its_documented_range() -> None:
    assert list(sv.STYLE_VOICE) == list(tone.CHOICES)
    for style, engines in sv.STYLE_VOICE.items():
        for engine, values in engines.items():
            for name, value in values.items():
                if name != "emotion":
                    low, high = sv.RANGES[name]
                    assert low <= value <= high, (style, engine, name)


def test_friendly_and_unknown_send_nothing_extra_and_values_are_clamped() -> None:
    for style in ("friendly", None, "nonsense"):
        assert sv.settings_for(style, "sarvam") == {} and sv.settings_for(style, "cartesia") == {}
    assert sv.settings_for("calm_caring", "sarvam") == {"pace": 0.88, "pitch": -0.08, "loudness": 0.9, "temperature": 0.55}
    assert sv.clamp("pitch", 9) == 0.5 and sv.clamp("speed", 0.1) == 0.6 and sv.clamp("volume", 9) == 2.0


def test_the_styles_really_differ_from_each_other() -> None:
    seen = {s: (tuple(sorted(sv.settings_for(s, "sarvam").items())), tuple(sorted(sv.settings_for(s, "cartesia").items()))) for s in tone.CHOICES}
    assert len(set(seen.values())) == len(tone.CHOICES), "no two styles share the same voice settings"


class _Captured:
    def __init__(self) -> None:
        self.bodies: list[dict[str, Any]] = []

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.bodies.append(json.loads(request.content))
        return httpx.Response(200, content=b"\x00\x01" * 400)


async def spoken(style: str | None, language: str = "en", speed: float = 1.0) -> dict[str, Any]:
    cap = _Captured()
    tts = CartesiaStreamTts("k", voice_id="v", client=httpx.AsyncClient(transport=httpx.MockTransport(cap.handler)))
    tts.set_pace(speed)
    tts.set_style(sv.settings_for(style, "cartesia"))
    _ = [c async for c in tts.stream("hello", language)]
    return cap.bodies[0]


@arun
async def test_cartesia_gets_speed_volume_and_emotion_only_where_the_style_and_language_allow() -> None:
    assert "generation_config" not in await spoken("friendly"), "friendly (and no style) speaks exactly as before"
    calm = (await spoken("calm_caring"))["generation_config"]
    assert calm == {"speed": 0.88, "volume": 0.9, "emotion": "sympathetic"}
    assert "emotion" not in (await spoken("calm_caring", "te"))["generation_config"], "emotion is documented for English only"
    assert (await spoken("cheerful", speed=1.2))["generation_config"]["speed"] == 1.3, "the style's factor sits on the workspace speed"
    assert (await spoken("quick", speed=1.5))["generation_config"]["speed"] == 1.5, "never past the documented 1.5"


@pytest.mark.parametrize("style", ["respectful", "cheerful", "confident"])
def test_sarvam_config_carries_pitch_loudness_temperature_of_the_style(style: str) -> None:
    from app.conversation.providers import SarvamStreamTts

    tts = SarvamStreamTts("k", speaker="s", language="te")
    plain = tts._pace  # noqa: SLF001
    tts.set_style(sv.settings_for(style, "sarvam"))
    want = sv.settings_for(style, "sarvam")
    assert tts._style == want  # noqa: SLF001
    assert tts._pace != plain or "pace" not in want  # noqa: SLF001
    tts.set_style({})
    assert tts._pace == plain  # noqa: SLF001


def test_the_default_telugu_delivery_is_the_one_the_owner_chose_by_ear_and_other_tones_keep_theirs() -> None:
    """Owner's tone test, 1 Dec 2026 (clip "B"): pace 1.0, pitch -0.05, temperature 0.5 for the friendly delivery. Telugu only; every other speaking style is sent what it was; other languages unchanged."""
    from app.conversation import style_voice as sv
    from app.conversation.providers import SarvamStreamTts

    tts = SarvamStreamTts("k", speaker="s", language="te")
    assert tts.voice_settings("te") == {"temperature": 0.5, "pitch": -0.05, "pace": 1.0}
    tts.set_style(sv.settings_for("friendly", "sarvam"))
    assert tts.voice_settings("te") == {"temperature": 0.5, "pitch": -0.05, "pace": 1.0}, "friendly said by name is the same as no style"
    assert tts.voice_settings("hi") == {"pace": 1.05} and tts.voice_settings("en") == {"pace": 1.05}
    was = {   # what each other style sent before this change
        "respectful": {"temperature": 0.45, "pitch": -0.05, "pace": 0.95},
        "quick": {"temperature": 0.5, "pace": 1.15},
        "professional": {"temperature": 0.35, "pitch": -0.05, "pace": 1.0},
        "calm_caring": {"temperature": 0.55, "pitch": -0.08, "loudness": 0.9, "pace": 0.88},
        "cheerful": {"temperature": 0.8, "pitch": 0.1, "pace": 1.08},
        "confident": {"temperature": 0.5, "pitch": -0.1, "loudness": 1.1, "pace": 1.0},
    }
    assert set(was) | {"friendly"} == set(sv.STYLE_VOICE)
    for style, sent in was.items():
        tts.set_style(sv.settings_for(style, "sarvam"))
        assert tts.voice_settings("te") == sent, style
    tts.set_style({})
    tts.set_pace(1.2)
    assert tts.voice_settings("te")["pace"] == 1.2 and tts.voice_settings("hi")["pace"] == 1.26
    older = SarvamStreamTts("k", speaker="s", language="te", model="bulbul:v3")
    assert "pitch" not in older.voice_settings("te"), "pitch is a v4 control"


def test_hear_it_speaks_through_the_same_engine_and_settings_as_a_call() -> None:
    """"Hear it" must sound like the call: both build the voice the same way, so a friendly Telugu Sarvam voice is configured with the same values."""
    from app.conversation.fallback import FallbackTts
    from app.conversation.preview import CallVoicePreview
    from app.conversation.providers import SarvamStreamTts
    from app.conversation.voices import default_config

    sent: list[dict[str, Any]] = []

    class Spy(SarvamStreamTts):
        async def stream(self, text: str, language: str):  # type: ignore[override,no-untyped-def]
            sent.append(self.voice_settings(language))
            yield b"\x00\x00" * 2400

        async def prewarm(self) -> None:
            return None

    def make(choice: Any, language: str) -> Any:
        return Spy("k", speaker=choice.voice, language=language, model=choice.model)

    config = default_config()

    async def both() -> None:
        await CallVoicePreview(config, make).speak(__import__("uuid").UUID(int=1), "te", "te-kavitha", "నమస్కారం అండీ.")
        call = FallbackTts(config, make, chosen={"te": "te-kavitha"}, strict=True)
        call.begin_turn()
        [chunk async for chunk in call.stream("నమస్కారం అండీ.", "te")]

    asyncio.run(both())
    assert sent == [{"temperature": 0.5, "pitch": -0.05, "pace": 1.0}] * 2
