"""The second ear on saaras:v4 (25 Dec 2026): it names a language only when it has decided, so it gets quiet until it can, hears the caller's short turns joined together, and only a decided answer counts. Invented words."""

# ruff: noqa: E501

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from types import SimpleNamespace
from typing import Any

import pytest

from app.conversation.parts import SttEvent
from app.telephony import language_ear
from app.telephony.language_ear import DECIDE_S, RATE, LanguageEar, says_something
from tests.test_call_language_ear import ALL, EN, HI, KN, TE, Phone, arun

LOUD = (b"\x00\x20\x00\xe0" * 160)   # 20 ms of sound
SURE = 1.0


def said(language: str, text: str, confidence: float | None = SURE) -> SttEvent:
    return SttEvent("final", text, language, confidence)


def undecided(text: str) -> SttEvent:
    """What saaras:v4 answers when it had too little sound: "English" in Latin letters, and no confidence."""
    return SttEvent("final", text, "en", None)


def phone(**kw: Any) -> Phone:
    p = Phone(**kw)
    p.ear.decides = True
    return p


@pytest.mark.parametrize(("language", "text", "own"), [
    ("kn", KN, "నాకు పచ్చ చీర కావాలి ధర ఎంత"),   # the locked recogniser TRANSLATED it into clear Telugu (a real call: "own_words", no switch)
    ("kn", "ನಾಳೆ ಅಂಗಡಿ ತೆರೆದಿರುತ್ತದೆಯೇ", "రేపు షాప్ తెరిచి ఉంటుందా"),
    ("hi", HI, "నాకు పచ్చ చీర ధర తెలుసుకోవాలి"),
    ("en", EN, "గ్రీన్ శారీ ప్రైస్ ఏంటి"),
])
@arun
async def test_one_clear_sentence_moves_the_call_and_is_answered_as_it_was_heard(language: str, text: str, own: str) -> None:
    p = phone()
    assert await p.turn(own, said(language, text)) == language
    assert p.session._heard_text == text and p.locked[-1] == language and p.sounds == [language], "recogniser, listening sounds and the words answered move together"
    assert p.session.conv.session.language == language and p.session.conv.session.system == f"system {language}"


@pytest.mark.parametrize(("own", "event"), [
    ("హలో", said("en", "Hello.")),
    ("ఓకే", undecided("Okay.")),
    ("సరే థాంక్యూ", said("kn", "ಸರಿ, ಥ್ಯಾಂಕ್ ಯು.", 0.97)),          # measured: a Telugu "sare, thank you"
    ("సరే థాంక్యూ థాంక్యూ", said("kn", "ಸರಿ, ಥ್ಯಾಂಕ್ ಯು, ಥ್ಯಾಂಕ್ ಯು.", 0.97)),
    ("రవి కుమార్", said("en", "Ravi Kumar.")),
    ("సిల్క్ శారీ గ్రీన్ కలర్", said("en", "Silk saree green colour.")),
    ("నైన్ ఎయిట్ సెవెన్ సిక్స్", said("en", "9 8 7 6")),
    ("వాట్సాప్ ఫోటో పంపండి", undecided("WhatsApp photo pampandi.")),
    ("రేపు వస్తాను అండీ", undecided("Repu vastanu andi.")),
    ("ఐ వాంట్ దిస్ శారీ", said("en", "I want this saree.")),           # one short English sentence: not alone
    (TE, said("te", TE)),
    ("ఎర్ర సీరె బేకు మాకి ఎష్టు ఐతాది", said("kn", "ಎರ್ರ ಸೀರೆ ಬೇಕು ಎಷ್ಟು")),   # dialect Telugu holds the call
])
@arun
async def test_a_telugu_call_never_moves(own: str, event: SttEvent) -> None:
    p = phone()
    for _ in range(4):
        assert await p.turn(own, event) == "te" or event.text == "I want this saree."
        if event.text == "I want this saree.":
            break
    assert p.session._heard_text is None


@arun
async def test_an_answer_without_a_confidence_never_counts_however_long() -> None:
    p = phone()
    for _ in range(5):
        assert await p.turn("నాకు చీర", undecided("I want to know the price of the green saree please")) == "te"


@arun
async def test_after_the_caller_spoke_telugu_another_language_needs_two_turns() -> None:
    p = phone()
    assert await p.turn(TE, said("te", TE)) == "te"
    assert await p.turn("నాకు పచ్చ చీర కావాలి", said("kn", KN)) == "te", "a television, another person"
    assert await p.turn("రేపు షాప్ తెరిచి ఉంటుందా", said("kn", "ನಾಳೆ ಅಂಗಡಿ ತೆರೆದಿರುತ್ತದೆಯೇ")) == "kn"


@arun
async def test_back_to_telugu_by_a_clear_sentence_not_by_a_word() -> None:
    p = phone()
    assert await p.turn("x y z", said("kn", KN)) == "kn"
    assert await p.turn("ಸರಿ", said("te", "సరే అండి.")) == "kn"
    assert await p.turn("ಫೀ ಎಂತ", said("te", "ఫీ ఎంత?", 0.91)) == "kn"
    assert await p.turn("ನಾಕು ಆಕುಪಚ್ಚ", said("te", TE)) == "te"


@arun
async def test_turns_that_decide_nothing_do_not_use_up_the_listening() -> None:
    p = phone(turns=2)
    for _ in range(6):
        await p.turn("ఓకే", undecided("Okay."))
    assert p.ear.listening
    assert await p.turn("నాకు పచ్చ చీర కావాలి", said("kn", KN)) == "kn"
    q = phone(turns=2)
    for _ in range(2):
        await q.turn(TE, said("te", TE))
    assert not q.ear.listening, "two turns surely Telugu: the second recogniser is not paid for any longer"


@arun
async def test_a_languages_the_shop_has_off_stays_off() -> None:
    p = phone(allowed=("te", "hi"))
    for _ in range(3):
        assert await p.turn("నాకు పచ్చ చీర కావాలి", said("kn", KN)) == "te"


@arun
async def test_the_late_answer_is_not_dropped_for_translated_words() -> None:
    p = phone()
    await p.turn("నాకు పచ్చ చీర కావాలి", said("kn", KN), delay=0.05)
    assert p.session.language == "te", "the reply did not wait"
    await asyncio.sleep(0.1)
    assert await p.turn("రేపు షాప్ తెరిచి ఉంటుందా", said("kn", "ನಾಳೆ ಅಂಗಡಿ ತೆರೆದಿರುತ್ತದೆಯೇ")) == "kn"


@arun
async def test_the_late_answer_of_a_television_is_dropped_when_the_caller_speaks_telugu() -> None:
    p = phone()
    await p.turn("నాకు పచ్చ చీర కావాలి", said("kn", KN), delay=0.05)
    await asyncio.sleep(0.1)
    assert await p.turn(TE, said("te", TE)) == "te"


# ---- the sound it is given ------------------------------------------------------------------------------------------------------------------------


class Detector:
    """Takes everything it is given, like the real one after `end`."""

    def __init__(self, answers: list[SttEvent], got: list[bytes]) -> None:
        self.answers, self.got = answers, got

    async def events(self, frames: AsyncIterator[bytes]) -> AsyncIterator[SttEvent]:
        audio = b""
        async for frame in frames:
            assert len(frame) <= 16000, "at most half a second in one message"
            audio += frame
        self.got.append(audio)
        yield self.answers.pop(0)


class Own:
    """The call's own recogniser: speech starts, stops, and a little later the words are there."""

    def __init__(self, text: str, before_final: Any = None) -> None:
        self.text, self.before_final = text, before_final

    async def events(self, frames: AsyncIterator[bytes]) -> AsyncIterator[SttEvent]:
        yield SttEvent("speech_start")
        async for _ in frames:
            pass
        yield SttEvent("speech_end")
        if self.before_final is not None:
            await self.before_final()
        yield SttEvent("final", self.text)


async def one_turn(ear: LanguageEar, own: str, seconds: float) -> None:
    async def frames() -> AsyncIterator[bytes]:
        for _ in range(int(seconds / 0.02)):
            yield LOUD
            await asyncio.sleep(0)

    async for _ in ear.over(Own(own)).events(frames()):  # type: ignore[arg-type]
        pass
    if ear._now.open:
        await asyncio.wait(set(ear._now.open))
    await ear.verdict("te", own)


def ear_with(answers: list[SttEvent], decides: bool = True) -> tuple[LanguageEar, list[bytes]]:
    got: list[bytes] = []
    ear = LanguageEar(lambda: Detector(answers, got), ALL, "te", turns=6, open_after_s=0.0, decides=decides)  # type: ignore[arg-type,return-value]
    ear.usage = SimpleNamespace(stt_seconds=0.0)
    return ear, got


@arun
async def test_a_short_turn_gets_quiet_until_the_detector_can_decide() -> None:
    ear, got = ear_with([said("te", TE), said("te", TE)])
    await one_turn(ear, TE, 1.0)
    assert len(got[0]) / 2 / RATE == pytest.approx(DECIDE_S, abs=0.02) and got[0].endswith(b"\0" * 32000)
    await one_turn(ear, TE, 5.0)
    assert len(got[1]) / 2 / RATE == pytest.approx(5.4, abs=0.02), "a long one only a little"
    assert ear.seconds == pytest.approx(DECIDE_S + 5.4, abs=0.05) and ear.usage.stt_seconds == pytest.approx(ear.seconds), "the quiet is billed too, so it is counted"


@arun
async def test_the_detector_is_told_when_the_caller_stops_not_when_the_words_are_written() -> None:
    ear, got = ear_with([said("te", TE)])

    async def heard_already() -> None:
        for _ in range(200):
            if got:
                return
            await asyncio.sleep(0.005)
        raise AssertionError("the detector waited for the call's own words")

    async def frames() -> AsyncIterator[bytes]:
        for _ in range(20):
            yield LOUD
            await asyncio.sleep(0)

    async for _ in ear.over(Own(TE, heard_already)).events(frames()):  # type: ignore[arg-type]
        pass


@arun
async def test_short_turns_that_decided_nothing_are_heard_together_with_the_next_words() -> None:
    joined = "ಸರಿ ಫೀಸ್ ಎಷ್ಟು ನಾಳೆ ತೆರೆದಿರುತ್ತಾ"
    assert says_something("kn", joined) >= 3
    ear, got = ear_with([undecided("Sari."), undecided("Fees eshtu?"), said("kn", joined)])
    await one_turn(ear, "సరి", 0.6)
    await one_turn(ear, "ఫీజ్", 0.8)

    async def frames() -> AsyncIterator[bytes]:
        for _ in range(50):
            yield LOUD
            await asyncio.sleep(0)

    async for _ in ear.over(Own("నాళె")).events(frames()):  # type: ignore[arg-type]
        pass
    await asyncio.wait(set(ear._now.open) or {asyncio.ensure_future(asyncio.sleep(0))})
    verdict = await ear.verdict("te", "నాళె")
    assert [round(len(a.rstrip(b"\0")) / 2 / RATE, 1) for a in got] == [0.6, 1.5, 2.6]
    assert verdict.switch_to == "kn" and verdict.text is None, "the words of earlier turns, already answered, are not answered again"


@arun
async def test_a_decided_turn_ends_the_joining_and_so_does_a_do_not_call_me() -> None:
    ear, got = ear_with([undecided("Sare."), said("te", TE), undecided("x"), undecided("y")])
    await one_turn(ear, "సరే", 0.6)
    await one_turn(ear, TE, 1.0)
    await one_turn(ear, "నాకు మళ్ళీ కాల్ చేయకండి", 0.6)
    await one_turn(ear, "సరే", 0.6)
    assert [round(len(a.rstrip(b"\0")) / 2 / RATE, 1) for a in got] == [0.6, 1.7, 0.6, 0.6]


@arun
async def test_what_it_may_cost_in_one_call_is_bounded() -> None:
    ear, _ = ear_with([])
    assert ear.listening
    ear.seconds = language_ear.MAX_LISTEN_S
    assert not ear.listening


@arun
async def test_a_detector_that_does_not_say_whether_it_decided_is_used_as_before() -> None:
    ear, got = ear_with([undecided("Sare."), undecided("Sare.")], decides=False)
    await one_turn(ear, "సరే", 0.6)
    await one_turn(ear, "సరే", 0.6)
    assert [round(len(a) / 2 / RATE, 1) for a in got] == [0.6, 0.6]


def test_the_real_wiring_listens_on_v4_beside_the_locked_recogniser_and_is_off_by_default() -> None:
    from app.telephony.inbound_routes import phone_parts
    from tests.test_outbound_frame import voice

    off, _ = phone_parts(voice(), "Padma Silks", "te", "haiku")
    assert off.language_ear is None
    on, _ = phone_parts(voice(), "Padma Silks", "te", "haiku", listen_turns=6, languages=frozenset(ALL))
    assert on.language_ear is not None
    ear = on.language_ear("te")
    detector: Any = ear._detector()
    assert ear.decides and (detector._model, detector._language, detector._end) == ("saaras:v4", "auto", True)
    own: Any = on.stt_for("te")
    before: Any = off.stt_for("te")
    assert own._language == "te" and own._model == before._model, "the call's own recogniser is untouched"
