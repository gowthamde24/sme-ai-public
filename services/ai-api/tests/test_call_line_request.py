"""STT_PHONE_REQUEST (26 Dec 2026): a call over an 8 kHz telephone line may be heard by saaras:v4 with the line's own A-law sound, as one unit with mode codemix and without words. Off by default; the browser never uses it; whatever goes wrong,
the call is heard by today's whole request."""

# ruff: noqa: E501

from __future__ import annotations

import asyncio
import random
import uuid
from types import SimpleNamespace
from typing import Any
from urllib.parse import parse_qs, urlsplit

import pytest

from app.browser_voice.audio import FrameBus
from app.browser_voice.limits import Ledger, Limits
from app.browser_voice.routes import stt_mode_for
from app.browser_voice.runtime import BrowserVoice
from app.config import Settings
from app.conversation import providers
from app.conversation.parts import Opens, TurnTimings
from app.conversation.providers import V3, V4, Fell, SarvamRealtimeStt, line_sound
from app.telephony import inbound_routes, persona
from app.telephony.call_session import run_call
from app.telephony.line import PhoneLine
from app.telephony.pcm import Resampler, tone
from app.telephony.simulator import QueueWire, SimulatedVoicelink
from app.telephony.voicelink import alaw_to_pcm, pcm_to_alaw
from app.telephony.wire import VOICELINK
from tests.test_call_language_ear import arun
from tests.test_call_stt_retry import conversation, talking
from tests.test_call_word_hints import SHOP
from tests.test_call_word_hints_line import SAID, Bad, mic
from tests.test_ph_call import Call, parts_for

TODAY = "/speech-to-text-realtime/ws?language_code=te-IN&model=saaras%3Av3-realtime&stream_type=fast&silence_duration_ms=350&min_speech_duration_ms=150&sample_rate=16000&mode=transcribe&encoding=linear16"


@pytest.fixture(autouse=True)
def alone(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(providers, "SARVAM_WS", providers.SARVAM_WS)   # (put back after each test)
    monkeypatch.setattr(providers, "STT_OPENS", Opens())


def line_stt(fell: Fell | None = None, *, language: str = "te", model: str = V4, **more: Any) -> SarvamRealtimeStt:
    return SarvamRealtimeStt("k", **{"language": language, "mode": "codemix", "model": model, "line": True, "fell": fell, "spare": V3, "spare_mode": stt_mode_for(language, None), **more})


def asked(path: str) -> dict[str, str]:
    return {k: v[0] for k, v in parse_qs(urlsplit(path).query).items()}


# ---- the sound -----------------------------------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("packet", [80, 160, 320, 1000])
def test_the_service_gets_the_bytes_the_line_sent(packet: int) -> None:
    pick = random.Random(7)   # noqa: S311 - a test's noise
    sent = bytes(pick.randrange(256) for _ in range(16000))
    up, got = Resampler(8000, 16000), b""
    for at in range(0, len(sent), packet):
        got += line_sound(up.process(alaw_to_pcm(sent[at : at + packet])))   # (what app/telephony/line.py does with each packet)
    assert len(got) == len(sent) - 1 and sent.startswith(got), "one sample waits for the next packet"


# ---- the request ---------------------------------------------------------------------------------------------------------------------------------


@arun
async def test_what_is_asked() -> None:
    async with Bad("ok") as service:
        assert [ev async for ev in line_stt().events(mic())][-1].text == SAID
        q = asked(service.heads[0])
        assert (q["model"], q["encoding"], q["sample_rate"], q["mode"], q["language_code"]) == (V4, "alaw", "8000", "codemix", "te-IN")
        assert not {"prompt", "keyterms"} & set(q)
        assert len(service.sound[0]) % 160 == 0 and service.sound[0].startswith(line_sound(bytes([0, 40]) * 320))
        assert service.kinds == [True]


@arun
async def test_without_a_spare_it_is_still_the_same_request() -> None:
    async with Bad("ok") as service:
        assert [ev async for ev in line_stt(spare=None).events(mic())][-1].text == SAID
        assert asked(service.heads[0])["encoding"] == "alaw"


# ---- it never costs the call ---------------------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize(("how", "model"), [("silent", V4), ("deaf", V4), ("busy", V4), ("clean", V4), ("end", V4), ("busy", V3)])   # (V3: only the sound and the mode differ)
@arun
async def test_the_spare_is_todays_whole_request(how: str, model: str) -> None:
    async with Bad(how) as service:
        bus, fell = FrameBus(), Fell()
        stt = line_stt(fell, model=model)
        speaking = asyncio.ensure_future(talking(bus, 60))
        assert await asyncio.wait_for(conversation(stt).listen(bus, TurnTimings()), 6) == SAID
        await speaking
        assert service.kinds == [True, False] and service.heads[1] == TODAY and fell.yes
        assert service.sound[1].startswith(bytes(640) + b"\x01" * 640), "16 kHz as it came, from the caller's first sound on"


def test_a_difference_in_the_sound_alone_has_a_spare() -> None:
    assert line_stt(model=V3, mode="transcribe")._spare == V3 and SarvamRealtimeStt("k", model=V3, spare=V3)._spare is None


@arun
async def test_a_difference_in_the_mode_alone_has_a_spare() -> None:
    async with Bad("ok") as service:
        stt = line_stt(Fell(yes=True), model=V3, line=False)
        assert stt._spare == V3 and [ev async for ev in stt.events(mic())][-1].text == SAID
        assert service.heads == [TODAY]


@pytest.mark.parametrize(("language", "mode"), [("te", "transcribe"), ("kn", "transcribe"), ("hi", "verbatim")])
@arun
async def test_the_spare_keeps_the_languages_own_mode(language: str, mode: str) -> None:
    async with Bad("ok") as service:
        assert [ev async for ev in line_stt(Fell(yes=True), language=language).events(mic())][-1].text == SAID
        q = asked(service.heads[0])
        assert q == {"language_code": f"{language}-IN", "model": V3, "stream_type": "fast", "silence_duration_ms": "350", "min_speech_duration_ms": "150", "sample_rate": "16000", "mode": mode, "encoding": "linear16"}


class LineCall(Call):
    """A call as VoiceLink brings it: 8 kHz A-law."""

    async def start(self) -> Call:
        ours, theirs = QueueWire.pair()
        self.sim = SimulatedVoicelink(theirs, pace=0)   # type: ignore[assignment]
        self.line = PhoneLine(ours, hang_up_wait_s=2.0, proto=VOICELINK)
        await self.sim.connect()
        assert await self.line.open(2.0) is not None
        self.task = asyncio.ensure_future(run_call(self.plan, self.line, self.parts, self.store, ledger=Ledger(Limits()), on_do_not_call=None, on_handover=None))
        return self


@pytest.mark.parametrize("how", ["ok", "silent", "end", "busy"])
@arun
async def test_a_whole_call(how: str) -> None:
    async with Bad(how) as service:
        parts, fell = parts_for(), Fell()
        parts.stt_for = lambda lang: SarvamRealtimeStt("k", language=lang, spare=V3)
        parts.line_stt_for = lambda lang: line_stt(fell)
        call = await LineCall(parts).start()
        assert call.line.rate == 8000
        await call.after_opening()
        await call.say(800)
        out = await call.result(25)
        said = [t["text"] for t in out.transcript]
        assert {SAID, "We open at nine. Come any time."} == set(said[1:3]) and said.index(persona.CALL_CHECK_IN["en"]) > 2
        assert all(service.kinds) if how == "ok" else service.kinds[0] and not any(service.kinds[1:])
        if how == "ok":
            spoken = pcm_to_alaw(tone(220.0, 800, 8000, amplitude=0.4))
            assert spoken[:-1] in service.sound[0], "byte for byte what the line sent"


@arun
async def test_a_line_of_sixteen_kilohertz_is_heard_as_today() -> None:
    async with Bad("ok") as service:
        parts = parts_for()
        parts.stt_for = lambda lang: SarvamRealtimeStt("k", language=lang, spare=V3)
        parts.line_stt_for = lambda lang: line_stt()
        call = await Call(parts).start()
        assert call.line.rate == 16000
        await call.after_opening()
        await call.say(800)
        await call.sim.hang_up()
        await call.result(10)
        assert service.kinds and not any(service.kinds)


# ---- the setting ---------------------------------------------------------------------------------------------------------------------------------


def parts_of(phone: str | None, *, hints: bool = False, outbound: Any = None) -> Any:
    from app.conversation.sound import Stored
    from app.conversation.voices import default_config

    bv = SimpleNamespace(sarvam_key="k", anthropic_key="a", client=None, fast_model="m", stt_model=V3, stt_word_hints=hints, stt_modes={}, config=default_config(), factory=lambda *a, **k: None, fillers=None)
    if phone is not None:
        bv.stt_phone_request = phone
    inputs = inbound_routes.CallInputs(training=None, slots=[], corrections=[], stored=Stored(), pack_raw=SHOP, monitored=False, assistant="Bhavani", employee=None)
    service = SimpleNamespace(llm_choice="haiku", first_token_s=1.0, recording_notice=False, listen_turns=6)
    return inbound_routes.build_call_parts(service, bv, "Sri Lakshmi Silks", "te", inputs, outbound)[0]  # type: ignore[arg-type]


@pytest.mark.parametrize("value", ["", "  ", "today"])
def test_off_by_default_and_when_empty(monkeypatch: pytest.MonkeyPatch, value: str) -> None:
    assert Settings.model_fields["stt_phone_request"].default == "today" == BrowserVoice.__dataclass_fields__["stt_phone_request"].default
    monkeypatch.setenv("STT_PHONE_REQUEST", value)
    assert Settings().stt_phone_request == "today"
    assert parts_of(None).line_stt_for is None and parts_of("today", hints=True).line_stt_for is None


@pytest.mark.parametrize("value", ["v4-line", "v4-line-words", "on"])
def test_only_the_whole_unit_can_be_chosen(monkeypatch: pytest.MonkeyPatch, value: str) -> None:
    monkeypatch.setenv("STT_PHONE_REQUEST", value)
    with pytest.raises(ValueError):
        Settings()


@pytest.mark.parametrize("hints", [False, True])
def test_the_setting_is_one_unit_and_changes_nothing_else(hints: bool) -> None:
    before, parts = parts_of("today", hints=hints), parts_of("v4-line-codemix", hints=hints)
    for lang, own in (("te", "transcribe"), ("hi", "verbatim"), ("kn", "transcribe")):
        stt = parts.line_stt_for(lang)
        assert (stt._model, stt._line, stt._mode, stt._hints, stt._spare, stt._spare_mode) == (V4, True, "codemix", (), V3, own)
        for one, other in ((parts.stt_for(lang), before.stt_for(lang)), (parts.language_ear(lang)._detector(), before.language_ear(lang)._detector())):
            assert {k: v for k, v in vars(one).items() if k != "fell"} == {k: v for k, v in vars(other).items() if k != "fell"}, "talk in the browser and the second listener stay as they are"
        assert stt.fell is parts.line_stt_for("ta").fell and stt.fell is not parts.language_ear(lang)._detector().fell


def test_a_call_we_place_is_heard_the_same_way() -> None:
    goal = inbound_routes.OutboundCall(row_id=uuid.uuid4(), language="te", purpose="p", goal="remind them")
    stt = parts_of("v4-line-codemix", outbound=goal).line_stt_for("te")
    assert (stt._hints, stt._line, stt._model, stt._mode) == ((), True, V4, "codemix")
