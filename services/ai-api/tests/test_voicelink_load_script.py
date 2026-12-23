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
    assert report.first_audio_ms["max"] is not None and report.first_audio_ms["max"] < 3000 and report.frames_sent > 300
    svc.missed.stop()   # type: ignore[union-attr]
    assert len(store.missed()) == 1
    assert wrong.refused == 1 and wrong.answered == 0
