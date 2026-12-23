"""A caller who speaks another language than the line's (23 Dec 2026: a Kannada caller on the Telugu line was answered in Telugu for seven turns). The call's own recogniser is locked to the line's language, so it writes
every language in Telugu letters; a second one, on "auto", hears which language it is. All words here are invented."""

# ruff: noqa: E501

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator, Awaitable, Callable
from functools import partial, wraps
from types import SimpleNamespace
from typing import Any

import pytest

from app.assistant.language import _counts
from app.conversation import providers
from app.conversation.parts import SttEvent
from app.telephony import language_rule
from app.telephony.call_session import CallVoiceSession
from app.telephony.language_ear import LanguageEar, allowed_languages, points

ALL = ("te", "kn", "hi", "en")
KN_AS_TE = "నమగె హసిరు సీరె బేకు ఎష్టు"   # Kannada as the locked Telugu recogniser writes it
KN = "ನಮಗೆ ಹಸಿರು ಸೀರೆ ಬೇಕು ಎಷ್ಟು"
KN2 = "ನಾಳೆ ಅಂಗಡಿ ತೆರೆದಿರುತ್ತದೆಯೇ ಹೇಳಿ"
HI, HI2 = "मुझे हरी साड़ी की कीमत जाननी है", "क्या कल दुकान खुली रहेगी"
EN, EN2 = "what is the price of the green saree", "do you open the shop tomorrow"
TE, TE2 = "నాకు ఆకుపచ్చ చీర ధర తెలుసుకోవాలి", "రేపు షాప్ తెరిచి ఉంటుందా"


def arun(fn: Callable[..., Awaitable[None]]) -> Callable[..., None]:
    @wraps(fn)
    def run(**kw: Any) -> None:
        async def main() -> None:
            await fn(**kw)

        asyncio.run(main())

    return run


class Stt:
    """Says one line for one listening, after `delay`."""

    sample_rate = 16000

    def __init__(self, event: SttEvent | None, delay: float = 0.0, boom: bool = False) -> None:
        self.event, self.delay, self.boom, self.got = event, delay, boom, 0

    async def events(self, frames: AsyncIterator[bytes]) -> AsyncIterator[SttEvent]:
        if self.boom:
            raise RuntimeError("no connection")
        async for frame in frames:
            self.got += len(frame)
            if self.got >= 3 * 640:
                break
        await asyncio.sleep(self.delay)
        if self.event is not None:
            yield self.event


async def mic() -> AsyncIterator[bytes]:
    for _ in range(3):
        yield b"\0" * 640
    await asyncio.sleep(30)


def heard(language: str | None, text: str, confidence: float | None = 0.95) -> SttEvent:
    return SttEvent("final", text, language, confidence)


class Phone:
    """A phone session with only its language parts, driven one caller turn at a time through the real wrapper."""

    def __init__(self, start: str = "te", allowed: Any = ALL, turns: int = 6, ear: bool = True) -> None:
        self.detected: list[Stt] = []
        self.locked: list[str] = []
        s: Any = CallVoiceSession.__new__(CallVoiceSession)
        self.session = s
        s.language, s._speakable = start, lambda lang: lang
        s.conv = SimpleNamespace(session=SimpleNamespace(language=start, system=""), stt=None)
        self.own = Stt(None)
        self.sounds: list[str] = []
        s.socket = SimpleNamespace(_line=SimpleNamespace(listening_sounds=self.sounds.append, whispers=[]))

        def stt_for(lang: str) -> Any:
            self.locked.append(lang)
            return self.own

        async def send(message: Any) -> None: ...

        s.parts = SimpleNamespace(system_for=lambda lang: f"system {lang}", stt_for=stt_for, pinned_language=lambda: None, language_ear=(lambda home: self.ear) if ear else None)
        s.usage = SimpleNamespace(stt_seconds=0.0)
        s._send = send
        s.conv.stt = stt_for(start)
        self.ear: LanguageEar = LanguageEar(lambda: self.detected.pop(0), allowed, start, turns=turns, open_after_s=0.0, wait_s=0.3)
        s.listen_for_languages()

    async def turn(self, locked_text: str, detected: SttEvent | None = None, delay: float = 0.0, boom: bool = False) -> str:
        """What the own recogniser wrote, what the detector heard -> the call's language when the reply starts."""
        self.detected[:] = [Stt(detected, delay, boom)]
        self.own.event, self.own.got = SttEvent("final", locked_text), 0
        async for ev in self.session.conv.stt.events(mic()):
            if ev.kind == "final":
                assert ev.text == locked_text, "the call's own words are untouched"
                break
        await asyncio.sleep(0.01)
        await self.session._follow_language(locked_text)
        return str(self.session.language)


# ---- the fault -------------------------------------------------------------------------------------------------------------------------------

@arun
async def test_the_fault_without_the_ear_kannada_in_telugu_letters_never_switches() -> None:
    phone = Phone(ear=False)
    for _ in range(7):
        assert await phone.turn(KN_AS_TE) == "te"
    assert phone.locked == ["te"]


def test_one_line_with_both_scripts_is_not_enough_for_the_letters_rule() -> None:
    """The real call's one mixed line had 24 Telugu and 10 Kannada letters."""
    line = "నమగెహసిరుసీరె బేకుఎష్టుహే ಬೇಕುಹೇಳಿನೀ"
    per, _ = _counts(line)
    assert (per["te"], per["kn"]) == (24, 10)
    assert language_rule.decide("te", line, ("kn", 1)).switch_to is None


@arun
async def test_the_mixed_line_does_switch_when_the_ear_hears_kannada() -> None:
    phone = Phone()
    mixed = "నమగెహసిరుసీరె బేకుఎష్టుహే ಬೇಕುಹೇಳಿನೀ"
    assert await phone.turn(KN_AS_TE, heard("kn", KN)) == "te"
    assert await phone.turn(mixed, heard("kn", KN2)) == "kn"


# ---- the other languages on a Telugu line ----------------------------------------------------------------------------------------------------

@pytest.mark.parametrize(("lang", "one", "two"), [("kn", KN, KN2), ("hi", HI, HI2), ("en", EN, EN2)])
@arun
async def test_a_caller_in_another_language_gets_it_by_the_second_answer(lang: str, one: str, two: str) -> None:
    phone = Phone()
    assert await phone.turn(KN_AS_TE, heard(lang, one)) == "te", "one turn alone never switches"
    assert await phone.turn(KN_AS_TE, heard(lang, two)) == lang
    assert phone.session.language_switches == [{"from": "te", "to": lang, "why": "heard_turns"}]
    assert phone.locked == ["te", lang], "the recogniser is locked again, to the new language"
    assert phone.session._heard_text == two, "the reply answers the words in the caller's own letters"
    assert phone.sounds == [lang], "the listening sounds are made again: none in the old language is left"


@arun
async def test_a_sentence_and_a_short_turn_are_enough_in_either_order_two_short_ones_are_not() -> None:
    short = "ಬೆಲೆ ಎಷ್ಟು"
    for first, second in ((KN, short), (short, KN)):
        phone = Phone()
        assert [await phone.turn(KN_AS_TE, heard("kn", t)) for t in (first, second)] == ["te", "kn"]
    phone = Phone()
    assert [await phone.turn(KN_AS_TE, heard("kn", short)) for _ in range(3)] == ["te", "te", "kn"]


@arun
async def test_a_language_asked_for_by_name_switches_at_once() -> None:
    phone = Phone()
    assert await phone.turn("మాతాడి దయవిట్టు నీవు", heard("kn", "ದಯವಿಟ್ಟು ಕನ್ನಡದಲ್ಲಿ ಮಾತನಾಡಿ")) == "kn"
    assert phone.session.language_switches[0]["why"] == "heard_request"


# ---- a Telugu call stays Telugu --------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("said", ["hello", "ok", "hello hello, can you hear me?", "thank you madam", "Ravi Kumar", "nine eight four zero two", "silk saree green colour price", "WhatsApp photo catalogue delivery", "नमस्ते जी", "ಸರಿ"])
@arun
async def test_hello_ok_names_numbers_and_product_words_never_switch(said: str) -> None:
    phone = Phone()
    lang = "hi" if "न" in said else "kn" if "ಸ" in said else "en"
    for _ in range(5):
        assert await phone.turn("హలో", heard(lang, said)) == "te"


@arun
async def test_a_telugu_turn_in_between_ends_the_run() -> None:
    phone = Phone()
    assert [await phone.turn(TE, ev) for ev in (heard("hi", HI), heard("te", TE), heard("hi", HI2))] == ["te"] * 3


@arun
async def test_a_detector_that_is_not_sure_or_does_not_say_how_sure_decides_nothing() -> None:
    for confidence in (0.4, None):
        phone = Phone()
        assert [await phone.turn(TE, heard("kn", KN, confidence)) for _ in range(4)] == ["te"] * 4
        assert phone.ear.counts["unsure"] == 4


@arun
async def test_a_telugu_call_never_waits_for_the_detector() -> None:
    phone = Phone()
    clock = asyncio.get_running_loop().time
    for _ in range(3):
        began = clock()
        assert await phone.turn(TE, heard("te", TE), delay=0.2) == "te"
        assert clock() - began < 0.1
    await phone.ear.close()


@arun
async def test_a_late_detector_still_switches_at_the_second_answer() -> None:
    phone = Phone()
    assert await phone.turn(KN_AS_TE, heard("kn", KN), delay=0.05) == "te"
    await asyncio.sleep(0.1)   # (the reply is being spoken)
    assert await phone.turn(KN_AS_TE, heard("kn", KN2), delay=0.05) == "kn"


@arun
async def test_a_detector_that_fails_changes_nothing_and_is_given_up() -> None:
    phone = Phone()
    assert [await phone.turn(TE, boom=True) for _ in range(3)] == ["te"] * 3
    assert not phone.ear.listening and phone.ear.counts["failed"] == 2


@arun
async def test_a_pause_with_no_words_is_dropped_and_is_not_a_failure() -> None:
    phone = Phone()
    phone.detected[:] = [Stt(None, delay=30)]
    phone.own.event, phone.own.got = None, 0
    assert [ev async for ev in phone.session.conv.stt.events(mic())] == []
    await asyncio.sleep(0.01)
    assert not phone.ear._now.open and phone.ear.listening and phone.ear.counts["failed"] == 0


# ---- the shop's languages, and going back ----------------------------------------------------------------------------------------------------

def test_which_languages_are_the_shops() -> None:
    assert allowed_languages(None) == set(ALL)
    assert allowed_languages({"persona_in": "my_assistant", "languages": ["te"]}) == set(ALL), "the main assistant's row only repeats its main language"
    assert allowed_languages({"persona_in": "employee", "languages": ["te", "kn"], "auto_switch_language": True}) == {"te", "kn"}
    assert allowed_languages({"persona_in": "employee", "languages": ["te", "kn"], "auto_switch_language": False}) == set()


@arun
async def test_a_language_that_is_not_switched_on_is_not_switched_to_unless_asked_for() -> None:
    phone = Phone(allowed=("te", "kn"))
    assert [await phone.turn(KN_AS_TE, heard("hi", HI)) for _ in range(4)] == ["te"] * 4
    assert await phone.turn("హిందీలో మాట్లాడండి") == "hi", "asking for it by name works as before"


@arun
async def test_with_no_other_language_the_second_recogniser_is_never_opened() -> None:
    phone = Phone(allowed=())
    await phone.turn(TE, heard("kn", KN))
    assert len(phone.detected) == 1 and phone.ear.seconds == 0


@arun
async def test_the_caller_can_switch_back() -> None:
    phone = Phone(turns=3)
    for ev in (heard("te", TE), heard("kn", KN), heard("kn", KN2)):
        await phone.turn(KN_AS_TE, ev)
    assert phone.session.language == "kn"
    assert await phone.turn("ನಾಕು ಚೀರ ಧರ ಕಾವಾಲಿ", heard("te", TE)) == "kn"
    assert await phone.turn("ರೇಪು ಷಾಪ್ ಉಂಟುಂದಾ", heard("te", TE2)) == "te"
    assert phone.sounds == ["kn", "te"]


@arun
async def test_it_listens_for_the_first_turns_only_and_counts_the_seconds() -> None:
    phone = Phone(turns=2)
    for _ in range(4):
        await phone.turn(TE, heard("te", TE))
    assert phone.ear.seconds == pytest.approx(2 * 3 * 0.02) == phone.session.usage.stt_seconds, "counted for the ledger with the call's own seconds"


def test_points() -> None:
    assert (points("kn", KN), points("kn", "ಬೆಲೆ ಎಷ್ಟು"), points("kn", "ಬೆಲೆ"), points("en", "green saree price"), points("en", EN)) == (2, 1, 0, 0, 2)
    assert points("hi", "ठीक है जी") == 0


# ---- the provider and the settings -----------------------------------------------------------------------------------------------------------

@arun
async def test_the_provider_reads_the_detected_language_and_its_confidence(monkeypatch: pytest.MonkeyPatch) -> None:
    sent: list[str] = []
    final = {"event": "transcript.final", "text": KN, "language": "kn-IN", "language_confidence": "0.91"}

    class Ws:
        async def __aenter__(self) -> Any:
            return self

        async def __aexit__(self, *exc: Any) -> None: ...

        async def send(self, raw: str) -> None: ...

        async def __aiter__(self) -> AsyncIterator[str]:
            yield json.dumps(final)

    def connect(url: str, **kw: Any) -> Any:
        sent.append(url)
        return Ws()

    monkeypatch.setattr("websockets.connect", connect)
    out = [ev async for ev in providers.SarvamRealtimeStt("k", language="auto").events(mic())]
    assert out == [SttEvent("final", KN, "kn", 0.91)] and "language_code=auto" in sent[0]
    del final["language"], final["language_confidence"]
    assert [ev async for ev in providers.SarvamRealtimeStt("k", language="te").events(mic())] == [SttEvent("final", KN)]


def test_it_is_off_by_default_and_the_calls_own_recogniser_stays_locked() -> None:
    from app.config import Settings
    from app.telephony.inbound_routes import phone_parts
    from tests.test_outbound_frame import voice

    assert Settings.model_fields["telephony_language_listen_turns"].default == 0
    off, _ = phone_parts(voice(), "Padma Silks", "te", "haiku")
    assert off.language_ear is None
    on, _ = phone_parts(voice(), "Padma Silks", "te", "haiku", listen_turns=6, languages=frozenset(ALL))
    assert on.language_ear is not None and on.stt_for("te")._language == "te"  # type: ignore[attr-defined]
    ear = on.language_ear("te")
    assert ear.listening and ear._detector()._language == "auto"


# ---- a whole call ----------------------------------------------------------------------------------------------------------------------------

@arun
async def test_a_whole_call_a_kannada_caller_on_the_telugu_line_gets_kannada_at_the_second_answer() -> None:
    import uuid
    from dataclasses import replace

    from app.conversation.fakes import FakeStt
    from app.telephony.call_session import CallPlan
    from tests.test_dv_browser_voice import until
    from tests.test_ph_call import TENANT, Call, parts_for

    class Hears(FakeStt):
        async def events(self, frames: AsyncIterator[bytes]) -> AsyncIterator[SttEvent]:
            async for ev in super().events(frames):
                yield heard("kn", KN) if ev.kind == "final" else ev

    asked: list[tuple[str, str]] = []

    class Model:
        async def stream(self, system: str, messages: list[dict[str, str]], model: str) -> AsyncIterator[str]:
            asked.append((system, messages[-1]["content"]))
            yield "ಸರಿ. " if system == "kn" else "సరే అండి. "

    parts = replace(parts_for(llm=Model()), stt_for=lambda lang: FakeStt(KN_AS_TE if lang == "te" else KN), system_for=lambda lang: lang,
                    language_ear=lambda home: LanguageEar(lambda: Hears(), ALL, home, turns=6, open_after_s=0.05))
    call = await Call(parts, CallPlan(call_id=uuid.uuid4(), tenant_id=TENANT, direction="inbound", language="te", business="Sri Textiles", max_call_s=60)).start()
    await call.after_opening()

    def answered(n: int) -> bool:
        return len(asked) >= n and not call.line.playing()

    for n in (1, 2, 3):
        await call.say()
        await until(partial(answered, n), 8)
        await asyncio.sleep(0.4)
    await call.sim.hang_up()
    await call.result()
    assert [system for system, _ in asked] == ["te", "kn", "kn"]
    assert [KN in said for _, said in asked] == [False, True, True], "the model reads the switching turn in the caller's own letters"
    assert call.line.languages == {"start": "te", "end": "kn", "switches": [{"from": "te", "to": "kn", "why": "heard_turns"}]}  # type: ignore[attr-defined]
