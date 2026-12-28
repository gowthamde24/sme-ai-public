"""The second ear on saaras:v4 (25 Dec 2026): it names a language only when it has decided, so it gets quiet until it can, hears the caller's short turns joined together, and only a decided answer counts. Invented words."""

# ruff: noqa: E501

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from types import SimpleNamespace
from typing import Any

import pytest

from app.conversation import providers
from app.conversation.parts import Opens, SttEvent
from app.telephony import language_ear
from app.telephony.language_ear import DECIDE_S, RATE, LanguageEar, says_something
from app.voice.interface import VoiceError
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


# ---- (25 Dec 2026, second review) joined sound says only which language is spoken ----------------------------------------------------------------------


CALL_ME, DO_NOT, FINE = "నాకు కాల్ చేయండి", "నాకు మళ్ళీ కాల్ చేయకండి", "సరే అండి"


class Joins:
    """A detector that writes down the turns it is really given (each turn of the test has its own loudness), all of them, as saaras:v4 does with joined sound."""

    sample_rate = RATE

    def __init__(self, texts: dict[int, SttEvent], heard: list[tuple[int, ...]], sure: tuple[int, ...] = (1, 2, 3)) -> None:
        self.texts, self.heard, self.sure = texts, heard, sure

    async def events(self, frames: AsyncIterator[bytes]) -> AsyncIterator[SttEvent]:
        audio = b""
        async for frame in frames:
            audio += frame
        levels = {abs(v) for v in memoryview(audio[: len(audio) // 2 * 2]).cast("h").tolist()[::50]}
        turns = tuple(n for n in sorted(self.texts) if n * 1000 in levels)
        self.heard.append(turns)
        if not turns:
            return
        last = self.texts[turns[-1]]
        if len(turns) == 1:
            yield last
        else:
            yield SttEvent("final", " ".join(self.texts[n].text for n in turns), "te", SURE if turns[-1] in self.sure else None)   # (`sure`: the turns at which joined sound was enough to decide)


def loud(n: int) -> bytes:
    return (n * 1000).to_bytes(2, "little", signed=True) * 160 + (-n * 1000).to_bytes(2, "little", signed=True) * 160


async def said_in_turn(p: Phone, n: int, own: str) -> None:
    async def frames() -> AsyncIterator[bytes]:
        for _ in range(40):
            yield loud(n)
            await asyncio.sleep(0)

    async for _ in p.ear.over(Own(own)).events(frames()):  # type: ignore[arg-type]
        pass
    if p.ear._now.open:
        await asyncio.wait(set(p.ear._now.open))
    await p.session._follow_language(own)


def joining(texts: dict[int, SttEvent], sure: tuple[int, ...] = (1, 2, 3)) -> tuple[Phone, list[tuple[int, ...]]]:
    p, got = phone(), []  # type: tuple[Phone, list[tuple[int, ...]]]
    p.ear._detector = lambda: Joins(texts, got, sure)
    return p, got


@pytest.mark.parametrize("first", [CALL_ME, "పట్టు చీర"])
@arun
async def test_a_do_not_call_me_is_never_taken_back_by_an_earlier_turn_heard_again(first: str) -> None:
    p, got = joining({1: undecided(first), 2: undecided(DO_NOT), 3: undecided(FINE)}, sure=(3,))
    for n, own in ((1, first), (2, DO_NOT), (3, FINE)):
        await said_in_turn(p, n, own)
        assert not p.session.call_again.changed_their_mind or n == 1
    assert p.session.call_again.refused == 2 and got[-1] == (3,), "what was said before a refusal is not heard again"


@arun
async def test_an_all_right_after_the_question_is_not_a_please_call_said_before() -> None:
    from app.telephony import triggers

    p, _ = joining({1: undecided("కాల్ చేయండి"), 2: undecided("కాల్ వద్దు"), 3: undecided("సరే")}, sure=(3,))
    for n, own in ((1, "కాల్ చేయండి"), (2, "కాల్ వద్దు"), (3, "సరే")):
        await said_in_turn(p, n, own)
    assert "call_ok" not in [triggers.confirm_answer(t) for t in ("సరే", *p.session.also_heard())]


@pytest.mark.parametrize("question", ["మీరు రోబోటా", "నా నంబర్ మీకు ఎవరు ఇచ్చారు"])
@arun
async def test_a_question_that_was_answered_is_not_answered_again(question: str) -> None:
    p, got = joining({1: undecided(question), 2: undecided("పట్టు చీర")})
    await said_in_turn(p, 1, question)
    await said_in_turn(p, 2, "పట్టు చీర")
    assert got == [(1,), (1, 2)] and p.session.also_heard() == () and p.session._heard_text is None


@pytest.mark.parametrize("own", ["నో కాల్స్ ఇట్"])
@pytest.mark.parametrize("sure", [True, False])
@arun
async def test_a_do_not_call_me_that_only_the_detector_heard_is_heard_by_itself(own: str, sure: bool) -> None:
    p, got = joining({1: undecided("Sare."), 2: said("en", "please do not call me again", SURE if sure else None)})
    await said_in_turn(p, 1, "సరే")
    await said_in_turn(p, 2, own)
    assert got == [(1,), (1, 2), (2,)], "the joined words only say that there is one"
    assert p.session.also_heard() == (("please do not call me again",) if sure else ())
    assert await p.at_hang_up() == (None if sure else "unsure"), "sure: this turn's reply acts on it itself"
    assert p.ear._undecided == []


@pytest.mark.parametrize("why", ["refused", "no moment", "slow"])
@arun
async def test_when_it_cannot_be_heard_by_itself_the_refusal_is_asked_about(why: str) -> None:
    texts = {1: undecided("Sare."), 2: said("en", "please do not call me again")}
    p, got = joining(texts)
    await said_in_turn(p, 1, "సరే")
    calls = 0

    class Broken(Joins):
        async def events(self, frames: AsyncIterator[bytes]) -> AsyncIterator[SttEvent]:
            if why == "slow":
                await asyncio.sleep(30)
            raise RuntimeError("no connection")
            yield

    def detector() -> Any:
        nonlocal calls
        calls += 1
        return (Joins if calls == 1 else Broken)(texts, got)

    p.ear._detector = detector
    if why == "no moment":
        opened = [True, False]

        async def may_open() -> bool:
            return opened.pop(0)

        p.ear._may_open = may_open  # type: ignore[method-assign]
    if why == "slow":
        async def frames() -> AsyncIterator[bytes]:
            for _ in range(40):
                yield loud(2)
                await asyncio.sleep(0)

        async for _ in p.ear.over(Own("నో కాల్స్ ఇట్")).events(frames()):  # type: ignore[arg-type]
            pass
        for _ in range(200):
            if p.ear.unread:
                break
            await asyncio.sleep(0.005)
        assert p.session.refusal_open(), "the reply waits for it"
        p.ear._wait_s = 0.02
        await p.session._follow_language("నో కాల్స్ ఇట్")
    else:
        await said_in_turn(p, 2, "నో కాల్స్ ఇట్")
    assert p.session.take_late_refusal() == "unsure"
    await p.ear.close()


@arun
async def test_the_answer_to_shall_we_not_call_you_is_heard_by_itself() -> None:
    p, got = joining({1: undecided("Sare."), 2: undecided("Sare.")})
    await said_in_turn(p, 1, "సరే")
    p.ear.needed = lambda: True
    await said_in_turn(p, 2, "సరే")
    assert got == [(1,), (2,)]


@pytest.mark.parametrize("own", [DO_NOT, CALL_ME, "తెలుగులో మాట్లాడండి"])
@arun
async def test_after_a_wish_about_calls_or_a_language_nothing_before_it_is_heard_again(own: str) -> None:
    p, got = joining({1: undecided("Sare."), 2: undecided("x"), 3: undecided("y")})
    for n, words in ((1, "సరే"), (2, own), (3, "సరే")):
        await said_in_turn(p, n, words)
    assert got[-1] == (3,)


@pytest.mark.parametrize(("first", "joins"), [("please call me", []), ("sari", [1])])
@arun
async def test_a_whole_call_keeps_the_do_not_call_me_whatever_was_heard_joined(first: str, joins: list[int]) -> None:
    """Through run_call: "call me", "do not call me again", "all right". The call's own recogniser wrote nonsense, only the second one understood."""
    import json
    from dataclasses import replace

    from app.conversation.fakes import FakeLlm
    from tests.test_dv_browser_voice import until
    from tests.test_ph_call import Call, parts_for

    lines = [undecided(first), undecided("please do not call me again"), undecided("సరే అండి")]
    asked: list[Any] = []
    turns: list[Any] = []
    joined: list[int] = []

    class Ear(LanguageEar):
        async def _detect(self, piece: Any, turn: Any) -> None:
            asked.append(turn)
            await super()._detect(piece, turn)

        async def verdict(self, current: str, own: str = "") -> Any:
            """(27 Dec 2026: failed once on a busy machine, when the call's recogniser was ahead of this one) the detector has answered, and the turn is weighed, before the call goes on."""
            now = self._now
            await until(lambda: all(piece.heard is not None for piece in now.pieces if piece.spoke.is_set()), 8)
            return await super().verdict(current, own)

    class Hears:
        """Writes down what it is given: this turn, and the earlier ones when the ear put them before it."""

        sample_rate = RATE

        async def events(self, frames: AsyncIterator[bytes]) -> AsyncIterator[SttEvent]:
            again = asked[-1] in turns   # (the same turn once more, by itself)
            if not again:
                turns.append(asked[-1])
            n, before = len(turns) - 1, len(ear._undecided)
            async for _ in frames:
                pass
            if again or turns[n].whole:
                yield lines[n]
            else:
                joined.append(n)
                yield SttEvent("final", " ".join(ev.text for ev in ([lines[0]] * bool(before) + [lines[n]])), "en", SURE if n == 2 else None)

    ear = Ear(lambda: Hears(), ("te", "en"), "te", turns=6, open_after_s=0.0, decides=True)
    call = await Call(replace(parts_for("what time do you open?"), language_ear=lambda home: ear),
                      outcome_llm=FakeLlm((json.dumps({"summary": "They spoke about calls.", "outcome": "negative", "category": "do_not_call"}),)), model="m").start()
    await call.after_opening()
    for n in range(3):
        if call.line.over:
            break
        await call.say()
        await until(lambda n=n: call.line.over or (sum(t["who"] == "caller" for t in call.line.transcript) > n and not call.line.playing()), 8)  # type: ignore[misc]
        await asyncio.sleep(0.4)
    assert len(turns) == 3 and joined == joins, "nothing from before the refusal is heard after it"
    if not call.line.over:
        await call.sim.hang_up()
    result = await call.result()
    assert result.do_not_call or result.do_not_call_unsure   # (27 Dec 2026: what only the detector heard, and undecided, is for the team to check)


# ---- one wait a turn, connections, and what the service did ------------------------------------------------------------------------------------------------


@arun
async def test_a_late_switch_and_an_open_listening_wait_once_in_all() -> None:
    p = phone()
    p.ear._wait_s = 0.2
    await p.turn("నాకు పచ్చ చీర కావాలి", said("kn", KN), delay=0.05)
    await asyncio.sleep(0.1)
    clock = asyncio.get_running_loop().time
    began = clock()
    await p.turn("పట్టు", said("kn", KN), delay=5)
    assert 0.15 < clock() - began < 0.35
    await p.ear.close()


def test_the_ear_leaves_room_for_the_callers_own_connections() -> None:
    now = [100.0]
    opens = Opens(lambda: now[0])
    assert opens.take(0.3, 5) == 0.0
    assert opens.take(0.3, 5) == pytest.approx(0.3)
    now[0] += 0.31
    opens.note()   # a caller's own
    assert opens.take(0.3, 5) == pytest.approx(0.3)
    for _ in range(3):
        now[0] += 1.0
        opens.note()
    now[0] += 1.0
    assert opens.take(0.3, 5) == pytest.approx(100.0 + 60.0 - now[0]), "the oldest of the five has to be a minute old"
    now[0] = 160.1
    assert opens.take(0.3, 5) == 0.0


@arun
async def test_it_waits_for_a_quiet_moment_and_leaves_the_turn_out_when_there_is_none() -> None:
    ear, got = ear_with([said("te", TE), said("te", TE)])
    ear._opens = opens = Opens()
    opens.note()
    began = asyncio.get_running_loop().time()
    await one_turn(ear, TE, 1.0)
    assert len(got) == 1 and asyncio.get_running_loop().time() - began >= 0.29 and len(got[0]) / 2 / RATE == pytest.approx(DECIDE_S, abs=0.02), "nothing of the turn is lost"
    for _ in range(language_ear.OPENS_A_MINUTE):
        opens.note()
    await one_turn(ear, TE, 1.0)
    assert len(got) == 1 and ear.counts["gave_way"] == 1 and ear.counts["failed"] == 0


@arun
async def test_the_calls_own_connections_are_counted_and_the_ears_only_once(monkeypatch: pytest.MonkeyPatch) -> None:
    def connect(url: str, **kw: Any) -> Any:
        raise OSError

    monkeypatch.setattr("websockets.connect", connect)
    monkeypatch.setattr(providers, "STT_OPENS", opens := Opens())

    async def nothing() -> AsyncIterator[bytes]:
        yield b""

    for counted, so_far in ((False, 1), (True, 1), (False, 2)):
        with pytest.raises(VoiceError):
            [ev async for ev in providers.SarvamRealtimeStt("k", counted=counted).events(nothing())]
        assert len(opens._at) == so_far


@arun
async def test_a_connection_that_ends_without_an_answer_is_counted_with_its_close_code() -> None:
    class Ends:
        sample_rate = RATE

        def __init__(self, code: int | None, boom: bool = False) -> None:
            self.close_code, self.boom = code, boom

        async def events(self, frames: AsyncIterator[bytes]) -> AsyncIterator[SttEvent]:
            async for _ in frames:
                pass
            if self.boom:
                raise VoiceError("unreachable")
            nothing: list[SttEvent] = []
            for ev in nothing:
                yield ev

    ear, _ = ear_with([])
    ends = [Ends(1000), Ends(None), Ends(1003, boom=True)]
    ear._detector = lambda: ends.pop(0)
    for _ in range(3):
        await one_turn(ear, TE, 0.5)
    assert (ear.counts["no_answer"], ear.counts["failed"]) == (2, 1) and "closed=1000:1,1003:1 " in ear.summary()


@pytest.mark.parametrize("how", ["closed", "handshake", "told"])
@arun
async def test_the_provider_keeps_the_close_code_as_a_number_only(how: str, monkeypatch: pytest.MonkeyPatch) -> None:
    import json

    import websockets

    class Ws:
        close_code: int | None = None

        async def __aenter__(self) -> Any:
            if how == "handshake":
                err = websockets.WebSocketException("no")
                err.response = SimpleNamespace(status_code=429)  # type: ignore[attr-defined]
                raise err
            return self

        async def __aexit__(self, *exc: Any) -> None: ...

        async def send(self, raw: str) -> None: ...

        async def __aiter__(self) -> AsyncIterator[str]:
            if how == "told":
                yield json.dumps({"event": "error", "code": "x", "status_code": 408})
            self.close_code = 1003
            raise websockets.ConnectionClosedError(None, None)

    async def nothing() -> AsyncIterator[bytes]:
        yield b""

    monkeypatch.setattr("websockets.connect", lambda url, **kw: Ws())
    stt = providers.SarvamRealtimeStt("k", counted=True)
    with pytest.raises(VoiceError):
        [ev async for ev in stt.events(nothing())]
    assert stt.close_code == {"closed": 1003, "handshake": 429, "told": 408}[how]


# ---- (25 Dec 2026, third review) two harmless turns joined are no "do not call me" -------------------------------------------------------------------------------


HARMLESS = [("ఆ చీర వద్దు", "ఫోన్ చేసి చెప్తాను"), ("బ్లౌజ్ వద్దు", "కాల్ ఎప్పుడు చేస్తారు"), ("వద్దు", "ఫోన్ నంబర్ చెప్పండి"), ("వద్దు", "కాల్ చేస్తాను"), ("ಬೇಡ", "ಕಾಲ್ ಮಾಡ್ತೀನಿ"), ("नहीं चाहिए", "मैं कॉल करूँगा"),
            # these make a clear "stop" together
            ("నాకు ఏమీ వద్దు", "ఫోన్ నంబర్ చెప్పండి"), ("కాల్ చేస్తాను", "నాకు ఏమీ వద్దు"), ("कुछ नहीं चाहिए", "फोन नंबर बताइए"), ("never", "call me"), ("నాకు కాల్", "చేయకండి")]


async def second_listening(p: Phone, texts: dict[int, SttEvent], got: list[tuple[int, ...]], how: str, own: str) -> None:
    """Turn 2, whose second listening (by itself) answers, is refused, answers nothing, or is slower than the reply waits."""

    class Broken(Joins):
        async def events(self, frames: AsyncIterator[bytes]) -> AsyncIterator[SttEvent]:
            async for _ in frames:
                pass
            if how == "slow":
                await asyncio.sleep(0.2)
                yield self.texts[2]
            elif how == "refused":
                raise RuntimeError("no connection")

    detectors: list[Any] = [Joins(texts, got, ()), Joins(texts, got, ()) if how == "answers" else Broken(texts, got, ())]
    p.ear._detector = lambda: detectors.pop(0)
    p.ear._wait_s = 0.02

    async def frames() -> AsyncIterator[bytes]:
        for _ in range(40):
            yield loud(2)
            await asyncio.sleep(0)

    async for _ in p.ear.over(Own(own)).events(frames()):  # type: ignore[arg-type]
        pass
    for _ in range(400):
        if got[-1] == (1, 2) and len(detectors) < 1 and (how == "slow" or not p.ear._now.open):
            break
        await asyncio.sleep(0.005)
    await p.session._follow_language(own)


@pytest.mark.parametrize("how", ["answers", "refused", "nothing", "slow"])
@pytest.mark.parametrize(("one", "two"), HARMLESS)
@arun
async def test_two_harmless_turns_joined_are_no_do_not_call_me(one: str, two: str, how: str) -> None:
    from app.telephony import triggers

    assert triggers.refusal_kind(one) is None and triggers.refusal_kind(two) is None and triggers.refusal_kind(f"{one} {two}") is not None
    texts = {1: undecided(one), 2: undecided(two)}
    p, got = joining(texts, sure=())
    await said_in_turn(p, 1, one)
    await second_listening(p, texts, got, how, two)
    assert (1, 2) in got and not p.session.refusal_open() and p.session.take_late_refusal() is None
    assert await p.at_hang_up() is None, "nothing is asked and nothing is recorded"


@pytest.mark.parametrize("how", ["answers", "refused", "nothing", "slow"])
@arun
async def test_a_clear_stop_of_an_earlier_turn_that_only_the_joined_words_show_is_asked_about(how: str) -> None:
    """The detector gave no answer to the turn itself; the call's own recogniser wrote as many words of it, none of them right."""
    texts = {1: SttEvent("final", ""), 2: undecided("చీర ధర ఎంత చెప్పండి")}
    p, got = joining(texts, sure=())
    await said_in_turn(p, 1, "నో కాల్స్ ఇట్ అది")
    texts[1] = undecided(DO_NOT)
    await second_listening(p, texts, got, how, "చీర ధర ఎంత చెప్పండి")
    assert p.session.take_late_refusal() == "unsure" and p.ear._undecided == []
    await p.ear.close()


@arun
async def test_the_newest_turn_by_itself_shows_where_the_earlier_one_ended() -> None:
    texts = {1: SttEvent("final", ""), 2: undecided("చీర ధర ఎంత చెప్పండి")}
    p, got = joining(texts, sure=())
    await said_in_turn(p, 1, "నో కాల్స్ ఇట్")   # (three words, and four were said: counted by them the turn would end inside the refusal)
    texts[1] = undecided(DO_NOT)
    await second_listening(p, texts, got, "answers", "చీర ధర ఎంత చెప్పండి")
    assert p.session.take_late_refusal() == "unsure"


@arun
async def test_an_unclear_refusal_of_this_turn_is_still_asked_about_when_it_is_heard_by_itself() -> None:
    texts = {1: undecided("సరే"), 2: undecided("కాల్ వద్దు")}
    p, got = joining(texts, sure=())
    await said_in_turn(p, 1, "సరే")
    await second_listening(p, texts, got, "answers", "కాల వద్ద")
    assert await p.at_hang_up() == "unsure"


@arun
async def test_a_turn_that_was_left_out_does_not_use_up_the_listening() -> None:
    ear, got = ear_with([said("te", TE)] * 2)
    answers = [True, False, False, True]

    async def may_open() -> bool:
        await asyncio.sleep(0)
        return answers.pop(0)

    ear._may_open = may_open  # type: ignore[method-assign]
    for so_far in (1, 1, 1, 2):
        await one_turn(ear, TE, 0.5)
        assert ear._listened == so_far
    ear, _ = ear_with([])   # left out only after the turn was over
    wait = asyncio.Event()

    async def later() -> bool:
        await wait.wait()
        return False

    ear._may_open = later  # type: ignore[method-assign]

    async def frames() -> AsyncIterator[bytes]:
        yield LOUD

    async for _ in ear.over(Own(TE)).events(frames()):  # type: ignore[arg-type]
        pass
    await asyncio.sleep(0.01)
    await ear.read(TE)
    assert ear._listened == 1
    wait.set()
    await asyncio.sleep(0.01)
    assert ear._listened == 0


# ---- (25 Dec 2026, fourth review) the call's own recogniser wrote a word more than was said ------------------------------------------------------------------------


@pytest.mark.parametrize("how", ["answers", "refused", "nothing", "slow"])
@pytest.mark.parametrize("own", ["నాకు ఏమీ వద్దు అండి", "నా కు ఏమీ వద్దు"])
@arun
async def test_a_word_too_many_in_the_calls_own_words_makes_no_do_not_call_me(own: str, how: str) -> None:
    texts = {1: undecided("నాకు ఏమీ వద్దు"), 2: undecided("ఫోన్ నంబర్ చెప్పండి")}
    p, got = joining(texts, sure=())
    await said_in_turn(p, 1, own)
    await second_listening(p, texts, got, how, "ఫోన్ నంబర్ చెప్పండి")
    assert (1, 2) in got and not p.session.refusal_open() and p.session.take_late_refusal() is None
    assert await p.at_hang_up() is None


@pytest.mark.parametrize("how", ["answers", "refused", "nothing", "slow"])
@arun
async def test_a_real_do_not_call_me_is_kept_with_a_word_too_many_in_the_calls_own_words(how: str) -> None:
    texts = {1: undecided("Naku malli call"), 2: undecided("ఫోన్ నంబర్ చెప్పండి")}   # (by itself it was read badly, with a word too few)
    p, got = joining(texts, sure=())
    await said_in_turn(p, 1, "నో కాల్స్ ఇట్ అది అండి")
    texts[1] = undecided(DO_NOT)
    await second_listening(p, texts, got, how, "ఫోన్ నంబర్ చెప్పండి")
    assert p.session.take_late_refusal() == ("unsure" if how == "answers" else None), "the known price: the detector's own count is a word short AND the second listening gave nothing"
    texts = {1: SttEvent("final", ""), 2: undecided("ఫోన్ నంబర్ చెప్పండి")}   # the detector heard nothing of it: the call's own count is all there is
    p, got = joining(texts, sure=())
    await said_in_turn(p, 1, "నో కాల్స్ ఇట్ అది")
    texts[1] = undecided(DO_NOT)
    await second_listening(p, texts, got, how, "ఫోన్ నంబర్ చెప్పండి")
    assert p.session.take_late_refusal() == "unsure"
    await p.ear.close()


@arun
async def test_a_stop_kept_from_the_count_is_dropped_when_the_turn_by_itself_shows_another_end() -> None:
    """The detector heard nothing of the first turn, and the call's own recogniser wrote a word too many."""
    texts = {1: SttEvent("final", ""), 2: undecided("ఫోన్ నంబర్ చెప్పండి")}
    p, got = joining(texts, sure=())
    await said_in_turn(p, 1, "నాకు ఏమీ వద్దు అండి")
    texts[1] = undecided("నాకు ఏమీ వద్దు")
    await second_listening(p, texts, got, "answers", "ఫోన్ నంబర్ చెప్పండి")
    assert not p.session.refusal_open() and p.session.take_late_refusal() is None and len(p.ear._undecided) == 2


# ---- (25 Dec 2026, first real call) the ear's real delay, not the time of the log line -------------------------------------------------------------------------------


@arun
async def test_the_log_says_how_long_the_detector_really_took(caplog: pytest.LogCaptureFixture) -> None:
    import logging
    import re

    caplog.set_level(logging.INFO, logger="app.telephony.call")
    p = phone()
    await p.turn(TE, said("te", TE), delay=0.1)
    await asyncio.sleep(0.6)   # (the reply is spoken, the caller thinks: the line of the first turn is written only after that)
    await p.turn(TE, said("te", TE))
    p.ear._left = 0
    await p.turn(TE)
    took = [m.group(1) for r in caplog.records if (m := re.search(r"phone_language_turn n=\d .* ear_after_ms=(\S+) open_wait_ms=0$", r.getMessage()))]
    assert len(took) == 3 and 50 <= int(took[0]) < 400 and int(took[1]) < 100 and took[2] == "-", took
    assert p.ear.slowest_ms == int(took[0]) and p.ear.counts["late"] == 1
    p.ear._left = 6
    await p.turn(TE, said("te", TE), delay=30)
    await p.ear.close()
    assert p.ear.slowest_ms == int(took[0]), "one that was broken off at the end of the call says nothing"


@arun
async def test_the_log_says_how_long_it_waited_to_connect_and_whether_there_was_speech(caplog: pytest.LogCaptureFixture) -> None:
    import logging
    import re

    caplog.set_level(logging.INFO, logger="app.telephony.call")

    class Silent:
        sample_rate = RATE

        def __init__(self, *kinds: Any) -> None:
            self.kinds = kinds

        async def events(self, frames: AsyncIterator[bytes]) -> AsyncIterator[SttEvent]:
            async for _ in frames:
                pass
            for kind in self.kinds:
                yield SttEvent(kind)

    ear, _ = ear_with([])
    ear._opens = opens = Opens()
    opens.note()
    detectors = [Silent(), Silent("speech_start", "speech_end")]
    ear._detector = lambda: detectors.pop(0)
    await one_turn(ear, TE, 0.5)
    await one_turn(ear, TE, 0.5)
    assert ear.counts["no_answer"] == 2 and ear.summary().endswith("no_speech=1")
    waited = [int(m.group(1)) for r in caplog.records if (m := re.search(r"open_wait_ms=(\d+)$", r.getMessage()))]
    assert len(waited) == 2 and 200 <= waited[0] <= 600


# ---- (25 Dec 2026) an ear slower than the reply waits, and a recogniser that translates -------------------------------------------------------------------------------


KN3 = "ನನಗೆ ಮದುವೆಗೆ ರೇಷ್ಮೆ ಸೀರೆ ಬೇಕು"
TRANSLATED = ["నాకు పచ్చ చీర కావాలి ధర ఎంత", "రేపు షాప్ తెరిచి ఉంటుందా చెప్పండి", "నాకు పెళ్ళికి పట్టు చీర కావాలి", "మీరు ఎన్ని గంటలకు మూసేస్తారు"]
KN_TWO = "ನಾಳೆ ಅಂಗಡಿ ತೆರೆದಿರುತ್ತದೆಯೇ"


async def slow_ear(*turns: tuple[str, SttEvent], delay: float = 0.1) -> tuple[list[str], Phone]:
    """Every answer comes `delay` after the turn, later than a reply waits (0.02 s), and before the next turn."""
    p, out = phone(), []
    p.ear._wait_s = 0.02
    for own, event in turns:
        out.append(await p.turn(own, event, delay=delay))
        await asyncio.sleep(delay + 0.05)
    return out, p


@arun
async def test_a_kannada_caller_whose_words_are_translated_gets_kannada_at_the_third_reply_with_a_slow_ear() -> None:
    out, _ = await slow_ear(*zip(TRANSLATED[:3], (said("kn", KN), said("kn", KN_TWO), said("kn", KN3)), strict=True))
    assert out == ["te", "te", "kn"]


@arun
async def test_a_name_first_does_not_keep_a_translated_kannada_caller_in_telugu_for_ever_with_a_slow_ear() -> None:
    """Before: every pair of sentences was dropped and forgotten, no Kannada in seven replies. A fast ear needs three replies here."""
    out, _ = await slow_ear((TRANSLATED[3], undecided("ರವಿ")), *zip(TRANSLATED[:3], (said("kn", KN), said("kn", KN_TWO), said("kn", KN3)), strict=True))
    assert out == ["te", "te", "te", "kn"]


@pytest.mark.parametrize("turns", [
    # one sentence of a television, then the caller
    [(TRANSLATED[0], said("kn", KN)), (TE, said("te", TE)), (TE, said("te", TE)), (TE, said("te", TE))],
    # ... again after the caller has spoken Telugu
    [(TE, said("te", TE)), (TRANSLATED[0], said("kn", KN)), (TE, said("te", TE)), (TRANSLATED[1], said("kn", KN_TWO)), (TE, said("te", TE))],
    # ... every other turn
    [(TRANSLATED[0], said("kn", KN)), (TE, said("te", TE)), (TRANSLATED[1], said("kn", KN_TWO)), (TE, said("te", TE)), (TRANSLATED[2], said("kn", KN3)), (TE, said("te", TE))],
    # two televisions
    [(TRANSLATED[0], said("kn", KN)), (TRANSLATED[1], said("hi", HI)), (TE, said("te", TE)), (TE, said("te", TE))],
    # the second one is not decided, or no sentence
    [(TRANSLATED[0], said("kn", KN)), (TRANSLATED[1], undecided(KN_TWO)), (TRANSLATED[2], said("te", TE)), (TE, said("te", TE))],
    [(TRANSLATED[0], said("kn", KN)), (TRANSLATED[1], said("kn", "ಸರಿ, ಥ್ಯಾಂಕ್ ಯು.")), (TRANSLATED[2], said("te", TE)), (TE, said("te", TE))],
    # two sentences, but not in a row
    [(TRANSLATED[0], said("kn", KN)), (TRANSLATED[1], undecided(KN_TWO)), (TRANSLATED[2], said("kn", KN3)), (TRANSLATED[3], said("te", TE))],
    # the caller's own dialect holds the call
    [(TRANSLATED[0], said("kn", KN)), (TRANSLATED[1], said("kn", KN_TWO)), ("ఎర్ర సీరె బేకు మాకి ఎష్టు ఐతాది", said("te", TE)), (TE, said("te", TE))],
])
@arun
async def test_a_television_does_not_move_a_telugu_call_when_the_ear_is_slow(turns: list[tuple[str, SttEvent]]) -> None:
    out, _ = await slow_ear(*turns)
    assert set(out) == {"te"}


@arun
async def test_two_sentences_in_a_row_move_the_call_with_a_slow_ear_only_when_they_do_with_a_fast_one() -> None:
    """The known risk, not made larger: a television over two of the caller's turns in a row, before they were surely heard in Telugu. A fast ear moves the call one turn EARLIER."""
    turns = [(TRANSLATED[0], said("kn", KN)), (TRANSLATED[1], said("kn", KN_TWO)), (TRANSLATED[2], said("te", TE))]
    slow, _ = await slow_ear(*turns)
    fast = phone()
    assert slow == ["te", "te", "kn"] and await fast.turn(*turns[0]) == "kn"
