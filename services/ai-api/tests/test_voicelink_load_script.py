"""scripts/voicelink_load.py: it reaches only this machine or staging, prints no secret, and measures real sockets against the real phone route with pretend providers."""

# ruff: noqa: E501
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import pytest
from websockets.asyncio.server import serve

from app.browser_voice.limits import Limits
from app.telephony import gate
from app.telephony.fake_parts import fake_parts
from app.telephony.inbound_routes import InboundService
from app.telephony.live import LiveCalls
from app.telephony.refused_calls import MissedCalls
from app.telephony.voicelink_routes import VoicelinkConfig, handle
from tests.test_dv_browser_voice import arun
from tests.test_refused_calls import CALLER, LINE, TOKEN, Store

SPEC = importlib.util.spec_from_file_location("voicelink_load", Path(__file__).resolve().parents[3] / "scripts" / "voicelink_load.py")
assert SPEC is not None and SPEC.loader is not None
load: Any = importlib.util.module_from_spec(SPEC)
sys.modules["voicelink_load"] = load
SPEC.loader.exec_module(load)


@pytest.mark.parametrize("url", [
    "https://app.stack19.com", "https://api.stack19.com", "wss://api.stack19.com", "https://stack19.com", "https://ops.stack19.com", "https://API.STACK19.COM.", "https://sme-api-488341211094.asia-south1.run.app",
    "https://sme-api-anything-el.a.run.app", "https://example.test", "https://api.staging.stack19.com.evil.test", "https://api.staging.stack19.com@api.stack19.com", "https://api.staging.stack19.com:8443", "ws://api.staging.stack19.com",
    "https://api.staging.stack19.com/other", "https://api.staging.stack19.com?x=1", "ftp://localhost", "localhost:8001", "",
    # a tagged revision: only of staging's own API service, whole host, encrypted
    "https://load---sme-api-488341211094.asia-south1.run.app", "https://load---sme-api-abcdefghij-el.a.run.app", "https://load---sme-worker-xdnvxjiara-el.a.run.app", "https://load---xsme-api-xdnvxjiara-el.a.run.app",
    "https://load---sme-api-xdnvxjiara-el.a.run.app.evil.test", "https://evil.test---sme-api-xdnvxjiara-el.a.run.app", "https://load.sme-api-xdnvxjiara-el.a.run.app", "https://load--sme-api-xdnvxjiara-el.a.run.app",
    "https://---sme-api-xdnvxjiara-el.a.run.app", "https://a---b---sme-api-xdnvxjiara-el.a.run.app", "https://lo_ad---sme-api-xdnvxjiara-el.a.run.app", "https://load---sme-api-xdnvxjiaraxel.a.run.app",
    "https://load---sme-api-xdnvxjiara-elxa.run.app", "http://load---sme-api-xdnvxjiara-el.a.run.app", "ws://load---sme-api-xdnvxjiara-el.a.run.app", "https://load---sme-api-xdnvxjiara-el.a.run.app:8443",
    "https://load---sme-api-xdnvxjiara-el.a.run.app@api.stack19.com",
])
def test_every_address_but_this_machine_and_staging_is_refused(url: str, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    monkeypatch.setenv("VOICELINK_LOAD_TOKEN", TOKEN)
    monkeypatch.setattr(load.asyncio, "run", lambda *a: pytest.fail("it must not start"))
    assert load.main(["--base-url", url, "--providers-are-fake"]) == 2
    assert TOKEN not in "".join(capsys.readouterr())


def test_the_allowed_addresses_give_the_stream_route() -> None:
    assert load.target("https://api.staging.stack19.com/") == "wss://api.staging.stack19.com/v1/telephony/voicelink/ws/"
    assert load.target("https://load-test1---sme-api-xdnvxjiara-el.a.run.app") == "wss://load-test1---sme-api-xdnvxjiara-el.a.run.app/v1/telephony/voicelink/ws/"
    assert load.target("http://127.0.0.1:8001") == "ws://127.0.0.1:8001/v1/telephony/voicelink/ws/"


def test_it_does_not_start_without_the_word_that_the_providers_are_fake_or_without_the_environment(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    for name in ("VOICELINK_LOAD_TOKEN", "VOICELINK_LOAD_FROM", "VOICELINK_LOAD_TO"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(load.asyncio, "run", lambda *a: pytest.fail("it must not start"))
    assert load.main(["--base-url", "http://localhost:8001"]) == 2 and "TELEPHONY_FAKE_PROVIDERS" in capsys.readouterr().err
    assert load.main(["--base-url", "http://localhost:8001", "--providers-are-fake"]) == 2 and "VOICELINK_LOAD_TOKEN" in capsys.readouterr().err


def test_a_hole_in_the_speech_is_a_gap_and_a_pause_between_turns_is_not() -> None:
    piece = bytes(800)   # 100 ms
    assert load.gaps_of([(0.0, piece), (0.05, piece), (0.15, piece)], [], [], 60) == (0, 0)
    assert load.gaps_of([(0.0, piece), (0.4, piece)], [], [], 60) == (1, 300)
    assert load.gaps_of([(0.0, piece), (2.0, piece)], [(0.1, "turn-1")], [], 60) == (0, 0)
    assert load.gaps_of([(0.0, piece), (2.0, piece)], [], [0.1], 60) == (0, 0)


def test_the_quiet_after_a_cut_reply_and_its_fade_out_is_not_a_gap() -> None:
    """24 Dec 2026: the caller spoke over the greeting: a clear, the fade-out (two pieces, no mark after it), then the caller's own words and the next answer. The first load test counted that quiet once in every call."""
    piece = bytes(800)
    media = [(0.0, piece), (0.1, piece), (0.621, piece), (0.622, piece), (3.24, piece), (3.3, piece)]
    assert load.gaps_of(media, [(0.5, "turn-1"), (3.4, "turn-2")], [0.62], 60) == (0, 0)


def test_a_stall_inside_an_answer_is_a_gap_also_after_a_cut_reply() -> None:
    piece = bytes(800)
    # after the cut the player is empty: what was still waiting in it (here a whole second) must not hide the stall of the next answer
    media = [(0.0, bytes(8000)), (0.1, piece), (0.1, piece), (0.5, piece), (0.9, piece)]
    assert load.gaps_of(media, [(1.0, "turn-2")], [0.05], 60) == (1, 300)


def test_each_gap_says_when_it_was_and_whether_it_lies_inside_an_answer() -> None:
    piece = bytes(800)
    media = [(0.0, piece), (0.4, piece), (2.0, piece)]
    found = load.holes_of(media, [], [], 60, talked=[1.0, 1.02], call=3)
    assert [(g.call, g.from_ms, g.to_ms, g.ms, g.inside_answer) for g in found] == [(3, 100, 400, 300, True), (3, 500, 2000, 1500, False)]
    text = load.show(load.summarise([load.CallResult(connected=True, answered=True, gaps=2, longest_gap_ms=1500, holes=found)]))
    assert "call 3: 100 to 400 ms (300 ms), inside an answer" in text and "call 3: 500 to 2000 ms (1500 ms), the caller spoke in it" in text


@pytest.mark.parametrize("calls", [1, 2, 5, 10, 12, 20])
def test_the_numbers_of_calls_of_the_plan_are_accepted(calls: int, monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("VOICELINK_LOAD_TOKEN", "VOICELINK_LOAD_FROM", "VOICELINK_LOAD_TO"):
        monkeypatch.delenv(name, raising=False)
    assert load.main(["--base-url", "http://localhost:8001", "--providers-are-fake", "--calls", str(calls)]) == 2   # it stops only at the missing environment


class ServerWire:
    def __init__(self, ws: Any) -> None:
        self._ws = ws

    async def send_text(self, data: str) -> None:
        await self._ws.send(data)

    async def receive_text(self) -> str | None:
        try:
            return cast(str, await self._ws.recv())
        except Exception:  # noqa: BLE001 - the caller went away
            return None

    async def close(self) -> None:
        await self._ws.close()


@arun
async def test_calls_over_real_sockets_are_answered_and_the_one_too_many_is_refused() -> None:
    store, live = Store(), LiveCalls()
    svc = InboundService(secret=b"", public_base="https://api.example.test", gate_settings=gate.Settings(mode="sandbox", sandbox_numbers=frozenset({CALLER}), max_concurrent=2, outbound=False), store=cast(Any, store), calls=None,
                         cost_paise_per_minute=0, language="en", business="Test Shop", max_call_s=20, parts_for=fake_parts, voicelink=VoicelinkConfig(ws_token=TOKEN), missed=MissedCalls())

    async def serve_one(ws: Any) -> None:
        await handle(svc, SimpleNamespace(limits=Limits()), live, str(ws.request.path).rsplit("/", 1)[-1], ServerWire(ws))

    async with serve(serve_one, "127.0.0.1", 0) as server:
        port = next(iter(server.sockets)).getsockname()[1]
        url = load.target(f"http://127.0.0.1:{port}")
        report = await load.run(url, TOKEN, CALLER, LINE, calls=3, seconds=4.0, stagger_ms=400, speech=load.tone(220.0, 1000, 8000, amplitude=0.4), gap_ms=150)
        wrong = await load.run(url, "w" * 40, CALLER, LINE, calls=1, seconds=2.0, stagger_ms=0, speech=b"\x00\x00" * 160, gap_ms=150)
    assert (report.calls, report.connected, report.answered, report.refused) == (3, 3, 2, 1), report
    assert report.errors == {} and report.bad_frames == 0 and not report.ok, "a refused call is not OK"
    assert [g for g in report.gap_list if not g.inside_answer] == [], "the caller speaks over the greeting here: the quiet until the answer is not a gap"
    assert report.first_audio_ms["max"] is not None and report.first_audio_ms["max"] < 3000 and report.frames_sent > 300
    svc.missed.stop()   # type: ignore[union-attr]
    assert len(store.missed()) == 1
    assert wrong.refused == 1 and wrong.answered == 0
