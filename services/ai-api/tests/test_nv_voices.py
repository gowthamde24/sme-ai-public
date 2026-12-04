"""The per-language voice config and the Cartesia-then-Bulbul-v4-Flash fallback (job natural-voice, owner decision of 28 Oct 2026). Fake engines only: no socket, no key."""

# ruff: noqa: E501

from __future__ import annotations

import asyncio
import copy
import dataclasses
import json
import logging
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import pytest

from app.conversation.fakes import FakeAudioSource, FakeLlm, FakePlayout, FakeStt
from app.conversation.fallback import FallbackTts
from app.conversation.parts import Session
from app.conversation.pipeline import Conversation
from app.conversation.voices import (
    CALL_LANGUAGES,
    DEFAULT_FILE,
    VOICED_LANGUAGES,
    VoiceChoice,
    default_config,
    load_config,
    parse_config,
)
from app.voice.interface import VoiceError


def run(coro: Any) -> Any:
    return asyncio.run(coro)


# ---- the config -------------------------------------------------------------------------------------------------------------------------------------


def test_the_default_config_has_bulbul_v4_first_for_te_hi_kn_and_cartesia_first_elsewhere_with_the_other_behind_it() -> None:
    cfg = default_config()
    assert set(CALL_LANGUAGES) == {"te", "en", "hi", "kn", "ta", "ml", "mr"}
    assert set(cfg.languages) == set(VOICED_LANGUAGES) == set(CALL_LANGUAGES) - {"mr"}, "Marathi is a call language with no voice yet (job M1)"
    for lang in VOICED_LANGUAGES:
        v = cfg.for_language(lang)
        if lang == "kn":   # owner, 21 Nov 2026: "We move to Bulbul v4": the Sarvam voice is the default, a Cartesia voice of the same language and gender is behind it (Telugu went to Bhavani on 1 Dec 2026, Hindi to Meera on 4 Dec 2026)
            assert v.primary.engine == "sarvam_v4" and v.primary.model == "bulbul:v4-flash" and v.primary.voice.endswith(("_conversation", "_conversational", "_customer", "_narration"))
            assert v.fallback.engine == "cartesia" and v.fallback.model == "sonic-3.6"
            continue
        assert v.primary.engine == "cartesia" and v.primary.model == "sonic-3.6"
        assert v.fallback.engine == "sarvam_v4" and v.fallback.model == ("bulbul:v3" if lang == "ml" else "bulbul:v4-flash") and (lang == "ml" or v.fallback.voice.endswith(("_conversation", "_conversational", "_customer", "_narration")))   # Malayalam is not on Bulbul v4 Flash: its fallback is a v3 speaker (20 Nov 2026)
    assert cfg.first_audio_timeout_ms == 800


def test_bulbul_v3_is_not_a_choice_anywhere() -> None:
    raw = json.loads(DEFAULT_FILE.read_text(encoding="utf-8"))
    assert "sarvam_v3" not in json.dumps(raw)
    assert {e["id"] for e in raw["catalogue"] if "bulbul:v3" in json.dumps(e)} == {e["id"] for e in raw["catalogue"] if e.get("language") == "ml"}, "Bulbul v3 only where v4 Flash has no language (Malayalam)"
    bad = copy.deepcopy(raw)
    bad["catalogue"][0]["fallback"]["engine"] = "sarvam_v3"
    with pytest.raises(ValueError, match="engine must be one of"):
        parse_config(bad)


def test_the_config_is_data_a_voice_swaps_without_touching_code(tmp_path: Path) -> None:
    raw = json.loads(DEFAULT_FILE.read_text(encoding="utf-8"))
    next(e for e in raw["catalogue"] if e["id"] == "te-bhavani")["primary"]["voice"] = "some-other-voice-id"
    next(e for e in raw["catalogue"] if e["id"] == "en-janvi")["fallback"]["voice"] = "ritu_en_latenight"
    raw["first_audio_timeout_ms"] = 600
    path = tmp_path / "voices.json"
    path.write_text(json.dumps(raw), encoding="utf-8")
    cfg = load_config(path)
    assert cfg.for_language("te").primary.voice == "some-other-voice-id" and cfg.for_language("en").fallback.voice == "ritu_en_latenight" and cfg.first_audio_timeout_ms == 600
    assert default_config().for_language("te").primary.voice != "some-other-voice-id"


@pytest.mark.parametrize(
    "mutate, message",
    [
        (lambda r: r.pop("catalogue"), "catalogue"),
        (lambda r: r.update(first_audio_timeout_ms=50), "first_audio_timeout_ms"),
        (lambda r: r["catalogue"][0]["primary"].pop("voice"), "model and voice are required"),
        (lambda r: r["catalogue"][0]["fallback"].update(engine="cartesia"), "different engine"),
        (lambda r: r.update(catalogue=[e for e in r["catalogue"] if not (e.get("language") == "en" and e.get("gender") == "female" and e.get("default")) and not e.get("id", "").startswith("en-janvi_call")]), "language en needs exactly one female default"),
    ],
)
def test_a_broken_config_is_refused_with_a_reason(mutate: Any, message: str) -> None:
    raw = json.loads(DEFAULT_FILE.read_text(encoding="utf-8"))
    mutate(raw)
    with pytest.raises(ValueError, match=message):
        parse_config(raw)


def test_a_language_with_no_voice_is_a_constant_error_not_a_guess() -> None:
    with pytest.raises(VoiceError) as err:
        default_config().for_language("fr")
    assert err.value.code == "unsupported_language"


# ---- the fallback -----------------------------------------------------------------------------------------------------------------------------------


class Engine:
    """A fake voice: `mode` is ok | error | slow | silent | dies_after_first."""

    sample_rate = 24000

    def __init__(self, name: str, mode: str = "ok", delay: float = 0.0) -> None:
        self.name, self.mode, self.delay = name, mode, delay
        self.calls: list[tuple[str, str]] = []
        self.closed = 0
        self.prewarmed = 0

    async def prewarm(self) -> None:
        self.prewarmed += 1

    async def stream(self, text: str, language: str) -> AsyncIterator[bytes]:
        self.calls.append((text, language))
        try:
            if self.mode == "error":
                raise VoiceError("http_500")
            if self.mode == "slow":
                await asyncio.sleep(self.delay or 5)
            if self.mode == "silent":
                return
            yield b"\x00\x01" * 10
            if self.mode == "dies_after_first":
                raise VoiceError("unreachable")
            yield b"\x00\x01" * 10
        finally:
            self.closed += 1


# The tests below are about a Cartesia voice with Bulbul behind it. Since 21 Nov 2026 the DEFAULT voices of te, hi and kn are the Sarvam Bulbul v4 ones (Cartesia behind them), so these tests choose the Cartesia voice
# explicitly (a workspace's saved choice), exactly what an unset workspace spoke before: nothing about the Cartesia path is weakened.
CARTESIA_FIRST = {"te": "te-ramya", "hi": "hi-sanya", "kn": "kn-disha"}


def build(primary: Engine, fallback: Engine, *, timeout_ms: int = 800, clock: Any = None, cooldown_s: float = 30.0) -> FallbackTts:
    cfg = default_config()
    cfg = dataclasses.replace(cfg, first_audio_timeout_ms=timeout_ms, cooldown_s=cooldown_s)
    engines = {"cartesia": primary, "sarvam_v4": fallback}
    return FallbackTts(cfg, lambda choice, language: engines[choice.engine], clock=clock or (lambda: 0.0), chosen=CARTESIA_FIRST)


async def speak(tts: FallbackTts, text: str = "హా అండీ", language: str = "te") -> list[bytes]:
    return [c async for c in tts.stream(text, language)]


def test_the_primary_speaks_when_it_works_and_the_fallback_is_never_touched() -> None:
    primary, fallback = Engine("c"), Engine("s")
    tts = build(primary, fallback)
    tts.begin_turn()
    assert len(run(speak(tts))) == 2 and tts.served_engine == "cartesia" and tts.fallback_reason == "" and not fallback.calls


@pytest.mark.parametrize("mode, reason", [("error", "error"), ("silent", "error")])
def test_an_error_or_an_empty_answer_from_the_primary_goes_to_the_fallback(mode: str, reason: str) -> None:
    primary, fallback = Engine("c", mode), Engine("s")
    tts = build(primary, fallback)
    tts.begin_turn()
    assert len(run(speak(tts))) == 2 and tts.served_engine == "sarvam_v4" and tts.fallback_reason == reason and fallback.calls == [("హా అండీ", "te")]


def test_no_audio_within_the_timeout_goes_to_the_fallback_and_the_slow_primary_is_stopped() -> None:
    primary, fallback = Engine("c", "slow", delay=2.0), Engine("s")
    tts = build(primary, fallback, timeout_ms=200)
    tts.begin_turn()
    chunks = run(speak(tts))
    assert len(chunks) == 2 and tts.served_engine == "sarvam_v4" and tts.fallback_reason == "timeout" and primary.closed >= 1


def test_audio_that_arrives_in_time_is_not_a_fallback_even_if_the_rest_is_slow() -> None:
    primary, fallback = Engine("c"), Engine("s")
    tts = build(primary, fallback, timeout_ms=300)
    tts.begin_turn()
    run(speak(tts))
    assert tts.fallback_reason == "" and tts.first_audio_ms is not None and tts.first_audio_ms < 300


def test_once_the_fallback_speaks_in_a_turn_the_rest_of_the_turn_stays_on_it() -> None:
    primary, fallback = Engine("c", "error"), Engine("s")
    tts = build(primary, fallback)
    tts.begin_turn()
    run(speak(tts, "one"))
    primary.mode = "ok"  # the primary recovers in the middle of the turn: the voice must not change back
    run(speak(tts, "two"))
    assert [t for t, _ in fallback.calls] == ["one", "two"] and len(primary.calls) == 1


def test_after_a_failure_the_rest_of_the_call_speaks_with_the_fallback_and_the_next_call_tries_the_primary() -> None:
    """Owner, 6 Nov 2026: "if Cartesia fails for any reason ... switch automatically to Sarvam Bulbul for that call". No going back within the call, even long after the failure."""
    now = [100.0]
    primary, fallback = Engine("c", "error"), Engine("s")
    tts = build(primary, fallback, clock=lambda: now[0], cooldown_s=30)
    tts.begin_turn()
    run(speak(tts, "a"))
    primary.mode = "ok"
    for later in (0, 31, 600):
        now[0] = 100.0 + later
        tts.begin_turn()
        run(speak(tts, "b"))
        assert tts.served_engine == "sarvam_v4" and tts.fallback_reason == "for_call" and len(primary.calls) == 1, f"{later} s after the failure, still the fallback"
    assert tts.primary_off == "error"
    next_call = build(primary, fallback, clock=lambda: now[0])
    next_call.begin_turn()
    run(speak(next_call, "c"))
    assert next_call.served_engine == "cartesia" and len(primary.calls) == 2, "the next call tries the primary again"


def test_a_slow_primary_also_switches_the_call() -> None:
    primary, fallback = Engine("c", "slow", delay=2.0), Engine("s")
    tts = build(primary, fallback, timeout_ms=100)
    tts.begin_turn()
    run(speak(tts, "a"))
    primary.mode = "ok"
    tts.begin_turn()
    run(speak(tts, "b"))
    assert tts.primary_off == "timeout" and [t for t, _ in fallback.calls] == ["a", "b"] and len(primary.calls) == 1


def test_a_failure_after_the_first_audio_is_spoken_again_by_the_fallback_never_left_silent() -> None:
    primary, fallback = Engine("c", "dies_after_first"), Engine("s")
    tts = build(primary, fallback)
    tts.begin_turn()
    chunks = run(speak(tts, "first"))
    assert len(chunks) == 1 + 2 and tts.fallback_reason == "mid_stream" and fallback.calls == [("first", "te")], "the fallback speaks the whole sentence again"
    tts.begin_turn()
    assert len(run(speak(tts, "second"))) == 2 and fallback.calls[-1] == ("second", "te") and len(primary.calls) == 1


def test_cartesia_out_of_credits_switches_the_call_to_sarvam_bulbul_at_once() -> None:
    """The real Cartesia adapter, answered "402 Payment Required" (no credits): the same sentence is spoken by Sarvam Bulbul without waiting for the first-audio timeout, and Cartesia is not asked again in this call."""
    import time

    import httpx

    from app.conversation.providers import CartesiaStreamTts

    asked: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        asked.append(request.url.path)
        return httpx.Response(402, json={"error": "insufficient credits"})

    cartesia = CartesiaStreamTts("test-key", voice_id="v", client=httpx.AsyncClient(transport=httpx.MockTransport(handler)))
    fallback = Engine("s")
    cfg = dataclasses.replace(default_config(), first_audio_timeout_ms=800)
    tts = FallbackTts(cfg, lambda choice, language: cartesia if choice.engine == "cartesia" else fallback, chosen=CARTESIA_FIRST)
    tts.begin_turn()
    began = time.perf_counter()
    first = run(speak(tts, "నమస్కారం"))
    took = time.perf_counter() - began
    assert first and tts.served_engine == "sarvam_v4" and tts.primary_off == "error" and asked == ["/tts/bytes"]
    assert took < 0.5, "no credits is answered at once: the caller does not wait for the 800 ms timeout"
    for text in ("ఒకటి", "రెండు", "మూడు"):
        tts.begin_turn()
        assert run(speak(tts, text)), "every later sentence is spoken (never silent)"
    assert asked == ["/tts/bytes"] and [t for t, _ in fallback.calls][-3:] == ["ఒకటి", "రెండు", "మూడు"], "Cartesia is not asked again in this call"


def test_both_engines_failing_is_a_constant_error() -> None:
    tts = build(Engine("c", "error"), Engine("s", "error"))
    tts.begin_turn()
    with pytest.raises(VoiceError) as err:
        run(speak(tts))
    assert err.value.code == "tts_unavailable"


def test_each_language_gets_its_own_voice_from_the_config_and_the_engine_is_built_once() -> None:
    built: list[tuple[str, str, str]] = []

    def factory(choice: VoiceChoice, language: str) -> Engine:
        built.append((language, choice.engine, choice.voice))
        return Engine(choice.voice)

    tts = FallbackTts(default_config(), factory)
    for lang in ("te", "hi", "kn", "en", "te"):
        tts.begin_turn()
        run(speak(tts, "x", lang))
    assert [b[0] for b in built] == ["te", "hi", "kn", "en"] and len({b[2] for b in built}) == 4  # each language's own default voice


def test_prewarm_warms_only_the_primary() -> None:
    primary, fallback = Engine("c"), Engine("s")
    run(build(primary, fallback).prewarm())
    assert primary.prewarmed == 1 and fallback.prewarmed == 0


# ---- the loop records which engine served the turn ----------------------------------------------------------------------------------------------------


def test_every_turn_says_which_engine_served_it_in_its_timings_and_in_the_log(caplog: pytest.LogCaptureFixture) -> None:
    async def turn(primary: Engine, fallback: Engine) -> Any:
        conv = Conversation(stt=FakeStt(), llm=FakeLlm(), tts=build(primary, fallback), playout=FakePlayout(), session=Session(system="s", language="te"), models={"fast": "a", "strong": "b"})
        return await conv.run_turn(FakeAudioSource())

    with caplog.at_level(logging.INFO, logger="app.conversation"):
        ok = run(turn(Engine("c"), Engine("s")))
        failed = run(turn(Engine("c", "error"), Engine("s")))
    assert (ok.tts_engine, ok.tts_fallback) == ("cartesia", "") and (failed.tts_engine, failed.tts_fallback) == ("sarvam_v4", "error")
    lines = [r.getMessage() for r in caplog.records if r.getMessage().startswith("conversation_turn")]
    assert any("tts_engine=cartesia tts_fallback=-" in line for line in lines) and any("tts_engine=sarvam_v4 tts_fallback=error" in line for line in lines)
    assert all("ఈ saree" not in line and "హా" not in line for line in lines)  # no words of the call, ever


def test_a_clause_of_only_punctuation_is_skipped_and_never_switches_the_call() -> None:
    """Owner's call, 15 Nov 2026 19:25Z: Cartesia answered 400 "transcript is empty or contains only punctuation" for a clause such as "…", the call was switched to Sarvam for good and that turn failed (tts_unavailable)."""
    primary, fallback = Engine("c"), Engine("s")
    tts = build(primary, fallback)
    tts.begin_turn()
    for text in ("…", ".", ",", "  ", "...", "—"):
        assert run(speak(tts, text)) == [], text
    assert primary.calls == [] and fallback.calls == [] and not tts.primary_off, "nothing was sent to either engine and the call stays on the primary"
    assert run(speak(tts, "సరే అండీ")) and tts.served_engine == "cartesia"


def test_a_400_for_one_text_is_spoken_by_the_fallback_but_the_call_stays_on_the_primary() -> None:
    import httpx

    from app.conversation.providers import CartesiaStreamTts

    asked: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        asked.append(json.loads(request.content)["transcript"])
        if asked[-1] == "bad":
            return httpx.Response(400, json={"error": "Invalid transcript: Your transcript is empty or contains only punctuation."})
        return httpx.Response(200, content=b"\x00\x01" * 100)

    cartesia = CartesiaStreamTts("test-key", voice_id="v", client=httpx.AsyncClient(transport=httpx.MockTransport(handler)))
    fallback = Engine("s")
    tts = FallbackTts(default_config(), lambda choice, language: cartesia if choice.engine == "cartesia" else fallback, chosen=CARTESIA_FIRST)
    tts.begin_turn()
    assert run(speak(tts, "bad")) and tts.served_engine == "sarvam_v4" and tts.fallback_reason == "bad_text" and not tts.primary_off
    tts.begin_turn()
    assert run(speak(tts, "good")) and tts.served_engine == "cartesia", "the next sentence is Cartesia again: it was one text, not an outage"
    assert asked == ["bad", "good"]


def test_a_cartesia_refusal_is_logged_with_its_reason_and_the_shape_of_the_text_never_the_text(caplog: pytest.LogCaptureFixture) -> None:
    import httpx

    from app.conversation.providers import CartesiaStreamTts

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(400, json={"error": "Invalid transcript: Your transcript is empty or contains only punctuation."})

    cartesia = CartesiaStreamTts("test-key", voice_id="v", client=httpx.AsyncClient(transport=httpx.MockTransport(handler)))

    async def go() -> None:
        with pytest.raises(Exception) as err:
            async for _ in cartesia.stream("రహస్యం 123", "te"):
                pass
        assert getattr(err.value, "code", "") == "http_400"

    with caplog.at_level(logging.WARNING, logger="app.conversation.providers"):
        run(go())
    line = next(r.getMessage() for r in caplog.records if "cartesia_refused" in r.getMessage())
    assert "status=400" in line and "empty or contains only punctuation" in line and "telugu=6" in line and "digits=3" in line
    assert "రహస్యం" not in line and "123" not in line
