"""The opening kept from an earlier call is played only in the voice that spoke it (1 Dec 2026: the key was the words and the language, so a call in a newly chosen voice would greet in the old one)."""

# ruff: noqa: E501
from __future__ import annotations

from app.browser_voice.audio import OUT_RATE
from app.telephony.greeting_audio import GreetingAudio


def test_one_voices_saved_opening_is_never_played_by_another() -> None:
    cache = GreetingAudio()
    assert cache.keep("te", "నమస్కారం.", b"\x01\x00" * 100, rate=OUT_RATE, engine="cartesia", voice="te-bhavani")
    assert cache.get("te", "నమస్కారం.", voice="te-bhavani") == b"\x01\x00" * 100
    assert cache.get("te", "నమస్కారం.", voice="te-kavitha") is None
    assert cache.get("te", "నమస్కారం.") is None
    assert cache.get("hi", "నమస్కారం.", voice="te-bhavani") is None
