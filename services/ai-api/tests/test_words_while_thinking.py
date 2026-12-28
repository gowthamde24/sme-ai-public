"""28 Dec 2026: what the caller adds after their turn, while our reply is still being thought out, was thrown away (a review measured it: 0.1, 0.4 or 0.8 s after the turn, 500 to 1,200 ms long, and 500 ms just as the reply began).
Whole calls against the simulated telephone, in real time: every phrase has a loudness of its own, and the fake recogniser writes a phrase only when it was given nearly all of its sound. No network, no model."""

# ruff: noqa: E501
from __future__ import annotations

import asyncio
import re
import time
import uuid
from collections.abc import AsyncIterator, Sequence
from dataclasses import dataclass, field
from typing import Any

import pytest

from app.browser_voice.limits import Ledger, Limits
from app.browser_voice.session import Parts, VoiceSession
from app.conversation.endpointing import rms
from app.conversation.fakes import FakeTts, silence, tone
from app.conversation.parts import SttEvent
from app.telephony import closing, persona, triggers
from app.telephony.call_session import CallPlan, run_call
from app.telephony.language_ear import LanguageEar
from app.telephony.line import PhoneLine
from app.telephony.outcome import CallOutcome
from app.telephony.phone_llm import PhoneLlm
from app.telephony.simulator import QueueWire, SimulatedExotel
from tests.test_dv_browser_voice import arun, until
from tests.test_ph_call import FakeCallStore

THINKS_S = 1.0   # from the caller's final words to our first sound
REPLY_S = 2.4
NOISE = ""       # a sound in which the recogniser finds no words
FIRST = {"te": "పట్టు చీర ధర ఎంత అండీ?", "hi": "सिल्क साड़ी का दाम कितना है?", "kn": "ರೇಷ್ಮೆ ಸೀರೆ ಬೆಲೆ ಎಷ್ಟು?", "en": "what is the price of the silk one?"}
MORE = {"te": "ఆకుపచ్చ రంగులో కావాలి", "hi": "हरे रंग में चाहिए", "kn": "ಹಸಿರು ಬಣ್ಣದಲ್ಲಿ ಬೇಕು", "en": "I need it in green"}
NEVER = {"te": "మళ్ళీ నాకు కాల్ చేయకండి", "hi": "मुझे फिर कभी कॉल मत कीजिए", "kn": "ಇನ್ನು ಮುಂದೆ ನನಗೆ ಕರೆ ಮಾಡಬೇಡಿ", "en": "never call me again"}


@dataclass
class Caller:
    """Their sound, in 20 ms frames at the pace of a telephone, and what the recogniser makes of it."""

    phrases: list[tuple[str, int]] = field(default_factory=list)   # (words, ms)
    frames: list[bytes] = field(default_factory=list)              # still to be sent
    line_noise: int = 0
    connections: int = 0

    def say(self, words: str, ms: int, after_ms: int = 0) -> None:
        self.phrases.append((words, ms))
        loud = tone(20, amplitude=3000 + 400 * len(self.phrases))
        self.frames += [self._quiet()] * (after_ms // 20) + [loud] * (ms // 20)

    def _quiet(self) -> bytes:
        return tone(20, amplitude=self.line_noise) if self.line_noise else silence(20)

    async def send(self, sim: SimulatedExotel) -> None:
        due = time.perf_counter()
        while True:
            await sim.say(self.frames.pop(0) if self.frames else self._quiet())
            due += 0.02
            await asyncio.sleep(max(0.0, due - time.perf_counter()))

    def words(self, heard: dict[int, int]) -> str:
        """Only what was heard nearly whole: a phrase whose beginning was thrown away is not understood."""
        return " ".join(words for n, (words, ms) in enumerate(self.phrases, 1) if words and heard.get(n, 0) * 20 >= 0.9 * ms)


class Recogniser:
    sample_rate = 16000

    def __init__(self, caller: Caller, badly: dict[str, str] | None = None, second: str | None = None) -> None:
        self.caller, self.badly, self.second = caller, badly or {}, second

    async def events(self, frames: AsyncIterator[bytes]) -> AsyncIterator[SttEvent]:
        self.caller.connections += self.second is None
        heard: dict[int, int] = {}
        buf, quiet, started = b"", 0, False
        async for piece in frames:
            buf += piece
            while len(buf) >= 640:
                level, buf = rms(buf[:640]), buf[640:]
                if level >= 2000:
                    n = round((level - 3000) / 400)
                    heard[n], quiet = heard.get(n, 0) + 1, 0
                    if not started and sum(heard.values()) >= 5:
                        started = True
                        yield SttEvent("speech_start")
                elif started:
                    quiet += 1
                    if quiet == 15:   # 300 ms
                        yield SttEvent("speech_end")
                        await asyncio.sleep(0.15)
                        if words := self.caller.words(heard):
                            yield SttEvent("final", self.badly.get(words, words), self.second, 0.99 if self.second else None)
                            return
                        heard, quiet, started = {}, 0, False


class Model:
    def __init__(self, *replies: str) -> None:
        self.replies = replies
        self.asked: list[list[dict[str, str]]] = []
        self.asked_at: list[float] = []

    async def stream(self, system: str, messages: list[dict[str, str]], model: str) -> AsyncIterator[str]:
        self.asked.append([dict(m) for m in messages])
        self.asked_at.append(time.perf_counter())
        await asyncio.sleep(THINKS_S * 0.6)
        yield self.replies[min(len(self.asked), len(self.replies)) - 1]


@dataclass
class Result:
    out: CallOutcome
    asked: list[list[dict[str, str]]]
    first_sound_s: float      # from the final words of the first turn
    connections: int
    replies: list[str]
    waited: list[float] = field(default_factory=list)   # from each request to the model to the first sound of ours after it

    @property
    def users(self) -> list[str]:
        """The caller's words as the model was given them, request by request (the last message)."""
        return [m[-1]["content"] for m in self.asked]

    @property
    def not_answered(self) -> list[str]:
        """Their lines in the transcript that no request to the model ended on."""
        return [t["text"] for t in self.out.transcript if t["who"] == "caller" and not any(t["text"] in words for words in self.users)]

    def heard(self, words: str) -> bool:
        return any(words in t["text"] for t in self.out.transcript if t["who"] == "caller")


async def a_call(language: str, *added: tuple[str, int, int], from_reply: bool = False, line_noise: int = 0, reply: str | tuple[str, ...] = "Two thousand rupees.", first: str | None = None, first_ms: int = 900, after_s: float = 3.0,
                 direction: str = "inbound", badly: dict[str, str] | None = None, hang_up_wait_s: float = 2.0, close_pause_s: float = 0.1) -> Result:
    """`added`: (words, ms, how many ms after the end of the turn, or, with `from_reply`, after our first sound). `badly`: what the call's own recogniser makes of it; a second one then
    hears it rightly."""
    ours, theirs = QueueWire.pair()
    sim, line, caller, model = SimulatedExotel(theirs, pace=0), PhoneLine(ours, hang_up_wait_s=hang_up_wait_s, close_pause_s=close_pause_s), Caller(line_noise=line_noise), Model(*((reply,) if isinstance(reply, str) else reply))
    await sim.connect()
    assert await line.open(2.0) is not None
    tts = FakeTts(first_audio_delay=THINKS_S * 0.4, chunks=int(REPLY_S * 10), chunk_ms=150)   # (its 16 kHz sound is played at 24 kHz: 100 ms a piece)
    parts = Parts(stt_for=lambda _: Recogniser(caller, badly), tts=tts, llm=model, system_for=lambda _: "system", greeting_for=lambda _: "Hello.", models={"fast": "m", "strong": "m"}, greeting_audio=lambda *_: silence(200, 24000))
    if badly:
        parts.language_ear = lambda home: LanguageEar(lambda: Recogniser(caller, second=language), ("te", "en"), home, turns=6, open_after_s=0.0)
    plan = CallPlan(call_id=uuid.uuid4(), tenant_id=uuid.uuid4(), direction=direction, language=language, business="Shop", max_call_s=60)
    call = asyncio.ensure_future(run_call(plan, line, parts, FakeCallStore(), ledger=Ledger(Limits())))
    sending = asyncio.ensure_future(caller.send(sim))

    def turns() -> int:
        return sum(1 for t in line.transcript if t["who"] == "caller")

    try:
        await asyncio.sleep(1.4)   # the greeting, and the line's quiet level
        caller.say(first or FIRST[language], first_ms)
        await until(lambda: turns() == 1, 5)
        final_at, sent = time.perf_counter(), line.chunks_out
        first_sound = asyncio.ensure_future(until(lambda: line.chunks_out > sent, 15))
        if from_reply:
            await first_sound
        for words, ms, after_ms in added:
            caller.say(words, ms, after_ms)
        await first_sound
        first_sound_at = time.perf_counter()
        first_s = first_sound_at - final_at
        last, quiet_since = 0, time.perf_counter()
        waited, chunks = [first_sound_at - at for at in model.asked_at], line.chunks_out
        while not call.done() and time.perf_counter() - quiet_since < after_s:   # until nothing more comes from either side
            if line.playing() or caller.frames or len(model.asked) + turns() != last:
                last, quiet_since = len(model.asked) + turns(), time.perf_counter()
            if line.chunks_out > chunks:
                waited += [time.perf_counter() - at for at in model.asked_at[len(waited) :]]
            chunks = line.chunks_out
            await asyncio.sleep(0.05)
        await sim.hang_up()
        out = await asyncio.wait_for(call, 10)
        return Result(out, model.asked, first_s, caller.connections, [t["text"] for t in out.transcript if t["who"] == "assistant" and t["text"] not in persona.CALL_CHECK_IN.values()][1:], waited)
    finally:
        sending.cancel()
        await sim.close()


async def calls(*many: Any) -> Sequence[Result]:
    """Several calls beside each other: they wait for the clock, not for the processor."""
    results: list[Result] = await asyncio.gather(*many)
    return results


@pytest.mark.serial   # real time
@arun
async def test_what_they_add_while_we_think_is_one_turn_with_what_they_said_and_is_answered_once() -> None:
    cases = [(language, after, ms) for language in ("te", "hi", "kn", "en") for after in (100, 400) for ms in (500, 1200)]
    for (language, after, ms), r in zip(cases, await calls(*(a_call(language, (MORE[language], ms, after)) for language, after, ms in cases)), strict=True):
        assert r.heard(MORE[language]), (language, after, ms)
        assert r.users[-1] == f"{FIRST[language]} {MORE[language]}" and [m["role"] for m in r.asked[-1]] == ["user"], (language, after, ms, r.asked)
        assert len(r.asked) == 2 and len(r.replies) == 1, "one reply, to all of it"


@pytest.mark.serial   # real time
@arun
async def test_nothing_is_lost_at_any_moment_before_or_into_our_reply() -> None:
    before = [(after, ms) for after in (100, 400, 700, 800, 900) for ms in (500, 800, 1200)]
    for case, r in zip(before, await calls(*(a_call("en", (MORE["en"], ms, after)) for after, ms in before)), strict=True):
        assert r.heard(MORE["en"]) and MORE["en"] in r.users[-1] and len(r.replies) in (1, 2), case
    into = [(after, ms) for after in (0, 100, 200, 400, 1000, 2000) for ms in (500, 1200)]
    for case, r in zip(into, await calls(*(a_call("te", (MORE["te"], ms, after), from_reply=True) for after, ms in into)), strict=True):
        assert r.heard(MORE["te"]) and MORE["te"] in r.users[-1], case
        assert r.users.count(r.users[-1]) == 1 and sum(MORE["te"] in t["text"] for t in r.out.transcript) == 1, "heard once, not twice"


@pytest.mark.serial   # real time
@arun
async def test_a_noise_a_breath_a_hmm_and_our_own_echo_are_no_turn_and_the_reply_is_spoken() -> None:
    noise, breath, hmm, sare, echo, long_noise = await calls(
        a_call("te", (NOISE, 500, 200)), a_call("te", (NOISE, 240, 200)), a_call("en", ("hmm", 500, 200)), a_call("te", ("సరే", 400, 300)),
        a_call("en", ("two thousand", 600, 40), from_reply=True), a_call("en", (NOISE, 1800, 200)),
    )
    for r in (noise, breath, hmm, sare, echo, long_noise):
        assert len(r.asked) == 1 and r.replies == ["Two thousand rupees."], r
    assert breath.first_sound_s < THINKS_S + 0.4 and breath.connections == 2, "a breath is not even listened to"
    assert max(noise.first_sound_s, hmm.first_sound_s, sare.first_sound_s) < 2.6 and long_noise.first_sound_s < 3.6


@pytest.mark.serial   # real time
@arun
async def test_a_call_in_which_nobody_adds_anything_is_as_before() -> None:
    await a_call("te", after_s=0.1)   # (the first reply of a process loads the word lists)
    quiet, humming = await calls(a_call("te"), a_call("te", line_noise=250))
    for r in (quiet, humming):
        assert len(r.asked) == 1 and len(r.replies) == 1 and r.connections == 2, "one request, one recogniser connection a turn"
        assert THINKS_S - 0.1 < r.first_sound_s < THINKS_S + 0.35


@pytest.mark.serial   # real time
@arun
async def test_with_a_humming_line_and_on_our_own_calls_too() -> None:
    for r in await calls(a_call("te", (MORE["te"], 700, 300), line_noise=250), a_call("hi", (MORE["hi"], 700, 300), direction="outbound"), a_call("kn", (MORE["kn"], 600, 0), line_noise=250, from_reply=True, direction="outbound")):
        assert len(r.out.transcript) >= 3 and any(m in r.users[-1] for m in MORE.values())


@pytest.mark.serial   # real time
@arun
async def test_never_call_me_again_said_in_that_gap_is_a_do_not_call() -> None:
    cases = [(language, after, from_reply, direction) for language in NEVER for after, from_reply in ((300, False), (900, False), (0, True)) for direction in ("inbound", "outbound")]
    results = await calls(*(a_call(language, (NEVER[language], 900, after), from_reply=from_reply, direction=direction) for language, after, from_reply, direction in cases))
    for case, r in zip(cases, results, strict=True):
        assert triggers.refusal_kind(NEVER[case[0]]) is not None
        assert r.heard(NEVER[case[0]]) and (r.out.do_not_call or persona.DNC_CONFIRM[case[0]] in r.replies), (case, r.out.transcript)


@pytest.mark.serial   # real time
@arun
async def test_and_when_only_the_second_recogniser_understood_it() -> None:
    badly = {NEVER["te"]: "మల్లి నా కాలు చెయ్యి"}
    assert triggers.refusal_kind(badly[NEVER["te"]]) is None
    for r in await calls(a_call("te", (NEVER["te"], 900, 300), badly=badly), a_call("te", (NEVER["te"], 900, 0), badly=badly, from_reply=True)):
        assert r.out.do_not_call or persona.DNC_CONFIRM["te"] in r.replies, r.out.transcript


@pytest.mark.serial   # real time
@arun
async def test_a_wish_for_a_call_and_then_never_is_not_read_as_one_sentence() -> None:
    first, never = "ನಾಳೆ ನನಗೆ ಕರೆ ಮಾಡಿ ಅಂತ ಹೇಳಿದ್ದೆ", "ಬೇಡ, ಮತ್ತೆ ಕರೆ ಮಾಡಬೇಡಿ"
    assert PhoneLine.answered_alone(first, never)
    r = await a_call("kn", (never, 900, 300), first=first)
    assert persona.DNC_CONFIRM["kn"] in r.replies or r.out.do_not_call
    assert not any(first in words and never in words for words in r.users)


MINISTER = {"te": "మంత్రి గారు చెప్పారు", "hi": "मंत्री जी ने बताया", "kn": "ಮಂತ್ರಿಗಳು ಹೇಳಿದರು"}
THANKS_BYE = {"te": "సరే అండి, thank you. [END]", "hi": "ठीक है जी, thank you. [END]", "kn": "ಸರಿ, thank you. [END]"}


def beside_a_tv(language: str, ms: int, every: int, *then: tuple[str, int, int], reply: tuple[str, ...] = ()) -> Any:
    news = [(MINISTER[language], ms, 950 if n == 0 else every - ms) for n in range(1 if then else 30000 // every)]
    return a_call(language, *news, *then, first=NO_MORE[language], reply=reply or THANKS_BYE[language], after_s=6.0, hang_up_wait_s=10.0, close_pause_s=0.6)


@pytest.mark.serial   # real time
@arun
async def test_a_television_does_not_keep_the_call_open_after_the_goodbye() -> None:
    """Review of 28 Dec: every sentence of it cancelled the hang-up, up to the call limit."""
    cases = [(language, ms, every) for language in MINISTER for ms in (500, 700, 900) for every in (2000, 3200, 5700)]
    for case, r in zip(cases, await calls(*(beside_a_tv(*case) for case in cases)), strict=True):
        assert r.out.end_reason == "goodbye" and len(r.asked) <= 5 and r.out.transcript[-1]["t"] < 25, (case, r.out.end_reason, r.out.transcript)


@pytest.mark.serial   # real time
@arun
async def test_a_real_question_after_the_televisions_sentence_is_still_answered() -> None:
    for ms, after in ((600, 1500), (1200, 1500), (600, 3300), (1200, 3300)):
        many = await calls(*(beside_a_tv(language, 700, 0, (COTTON[language], ms, after), reply=(THANKS_BYE[language], THANKS_BYE[language], "Yes, we have it.")) for language in MINISTER))
        for language, r in zip(MINISTER, many, strict=True):
            assert any(COTTON[language] in words for words in r.users) and r.out.end_reason != "goodbye", (language, ms, after, r.users, r.out.transcript)


NOT_UNDERSTOOD = {"te": "క్షమించండి, అర్థం కాలేదు. మళ్ళీ చెప్పండి.", "hi": "माफ़ कीजिए, समझ नहीं आया। फिर से बताइए।", "kn": "ಕ್ಷಮಿಸಿ, ಅರ್ಥ ಆಗಲಿಲ್ಲ. ಮತ್ತೆ ಹೇಳಿ.", "en": "Sorry, I did not understand. Could you say that again?"}


@pytest.mark.serial   # real time
@arun
async def test_a_question_over_the_third_goodbye_is_answered_once_more() -> None:
    def third(language: str) -> Any:
        bye = THANKS_BYE[language]
        return a_call(language, (MINISTER[language], 1300, 950), (MINISTER[language], 1300, 2300), (COTTON[language], 700, 2300), first=NO_MORE[language], reply=(bye, bye, bye, "Yes, we have it."), after_s=6.0, hang_up_wait_s=10.0, close_pause_s=0.6)

    for language, r in zip(MINISTER, await calls(*(third(language) for language in MINISTER)), strict=True):
        assert "Yes, we have it." in r.replies, (language, r.users, r.out.transcript)


NO_WISH = ("i have to go", "मुझे जाना है", "ಹೋಗಬೇಕು", "me too", "आपको भी", "ప్రభుత్వం చర్యలు తీసుకోవాలి", "the match was cancelled")


@pytest.mark.serial   # real time
@arun
async def test_leaving_words_and_news_lines_do_not_hold_the_call_open() -> None:
    def said_again_and_again(words: str) -> Any:
        language = "te" if "ప" in words else "hi" if "म" in words or "आ" in words else "kn" if "ಹ" in words else "en"
        return a_call(language, *[(words, 700, 950 if n == 0 else 2500) for n in range(9)], first="no thanks, nothing else" if language == "en" else NO_MORE[language], reply=THANKS_BYE.get(language, "Okay, thank you. [END]"), after_s=6.0, hang_up_wait_s=10.0, close_pause_s=0.6)

    for words, r in zip(NO_WISH, await calls(*(said_again_and_again(words) for words in NO_WISH)), strict=True):
        assert not closing.is_request(words) and r.out.end_reason == "goodbye" and len(r.asked) <= 3, (words, r.out.end_reason, r.out.transcript)


BOOKINGS = (
    ("te", "అపాయింట్‌మెంట్ మార్చండి", "సోమవారం"), ("te", "రేపు వస్తాను", "పది గంటలకి"), ("te", "ఆర్డర్ పెట్టుకోండి", "రెండు చీరలు"), ("hi", "कल का अपॉइंटमेंट लगा दो", "दस बजे"), ("hi", "कल आऊँगा मैं", "सुबह दस बजे"),
    ("kn", "ನಾಳೆ ಬರ್ತೀನಿ", "ಹತ್ತು ಗಂಟೆಗೆ"), ("en", "actually book me for tomorrow", "ten in the morning"), ("en", "put me down for Monday", "ten in the morning"),
    ("te", "అపాయింట్‌మెంట్", "మా అమ్మకి", "లక్ష్మి", "అరవై", "రేపు", "పది", "తొమ్మిది ఎనిమిది నాలుగు ఎనిమిది"), ("hi", "अपॉइंटमेंट", "मेरी माँ के लिए", "लक्ष्मी", "साठ", "कल", "दस", "नौ आठ चार आठ"),
    ("en", "an appointment", "for my mother", "Lakshmi", "sixty", "tomorrow", "ten", "nine eight four eight"),
)
ASKS_THEM = {"te": "ఏ రోజు కావాలి?", "hi": "किस दिन?", "kn": "ಯಾವ ದಿನ?", "en": "Which day suits you?"}
TELLS_THEM = {"te": "సరే, రాసుకున్నాను.", "hi": "ठीक है, लिख लिया।", "kn": "ಸರಿ, ಬರೆದುಕೊಂಡೆ.", "en": "Okay, that is noted."}


async def after_a_kept_goodbye(language: str, turns: Sequence[str], replies: Sequence[str], made_twice: bool = False) -> list[str]:
    """What the call did at each turn ("end" or nothing); the first one was said over our goodbye. `made_twice`: every reply is given up once and made again."""
    events: list[str] = []
    kept, out = 1, []
    llm = PhoneLlm(Model(*(r for r in replies for _ in range(2 if made_twice else 1))), "Shop", lambda: language, on_event=events.append)
    llm.goodbyes_kept = lambda: kept
    history = [{"role": "user", "content": NO_MORE[language]}, {"role": "assistant", "content": persona.CALL_BYE[language]}]
    for words in turns:
        for _ in range(2 if made_twice else 1):
            before = len(events)
            said = "".join([p async for p in llm.stream("system", [*history, {"role": "user", "content": words}], "m")])
        out.append(" ".join(events[before:]))
        history += [{"role": "user", "content": words}, {"role": "assistant", "content": said}]
    return out


@arun
async def test_a_booking_after_a_kept_goodbye_is_never_cut() -> None:
    cases = []
    for language, *turns in BOOKINGS:
        ask, tell, again, more = (lines[language] for lines in (ASKS_THEM, TELLS_THEM, NOT_UNDERSTOOD, persona.ANYTHING_ELSE))
        cases += [(language, turns, replies, twice) for replies in ((more,), (f"{tell} {more}",), (ask,), (tell,), (again,), (again, ask), (more, ask), (ask, again), (tell, again, ask, again, tell, again, ask)) for twice in (False, True)]
    for case, events in zip(cases, await asyncio.gather(*(after_a_kept_goodbye(*case) for case in cases)), strict=True):
        assert "end" not in " ".join(events), (case, events)


def test_what_is_something_new_after_anything_else() -> None:
    earlier = ["మంత్రి గారు చెప్పారు", "Monday"]
    for words in ("సోమవారం", "పది గంటలకి", "రెండు చీరలు", "లక్ష్మి", "నీలం రంగు", "मेरी माँ के लिए", "ಹತ್ತು ಗಂಟೆಗೆ", "Tuesday", "blue", "two", "please put it down for my mother on Friday", "we will all come over there at ten in the morning", COTTON["te"], COTTON["en"]):
        assert closing.says_something_new(words, earlier), words
    for words in (*NO_MORE.values(), "that's all", "thank you", "okay", "bye", "", MINISTER["te"], "Monday", "heavy rain is expected across the whole state", "రాష్ట్రంలో భారీ వర్షాలు పడుతున్నాయని అధికారులు తెలిపారు"):
        assert not closing.says_something_new(words, earlier), words


@arun
async def test_anything_else_twice_still_ends_the_call_after_a_no_and_beside_a_television() -> None:
    cases = [(language, words, (persona.ANYTHING_ELSE[language],)) for language in NO_MORE for words in
             (["Monday", "that's all" if language == "en" else NO_MORE[language]], ["Monday", "thank you"], ["Monday", "okay"], [MINISTER.get(language, "the minister spoke")] * 2)]
    for case, events in zip(cases, await asyncio.gather(*(after_a_kept_goodbye(*case) for case in cases)), strict=True):
        assert events == ["invited", "end"], case


FAREWELLS = ("నమస్తే, నమస్కారం, మంచిది, మంచిదండి, సరే మంచిది, చాలా థాంక్స్, సరే వస్తాను, పెట్టేస్తున్నాను, గుడ్ నైట్, नमस्ते, नमस्कार, शुक्रिया, बहुत बहुत धन्यवाद, चलिए ठीक है, चलो ठीक है, ठीक है फिर, राम राम, शुभ रात्रि, मिलते हैं, "
             "ಧನ್ಯವಾದಗಳು, ಥ್ಯಾಂಕ್ ಯು, ತುಂಬಾ ಥ್ಯಾಂಕ್ಸ್, ನಮಸ್ಕಾರ, ಒಳ್ಳೆಯದು, ಹಾಂ ಸರಿ, ಬರ್ತೀನಿ, ಶುಭ ರಾತ್ರಿ, good night, you too, same to you, take care, have a nice day, yes thank you, thanks a lot, great thanks, no problem, welcome").split(", ")


def test_a_farewell_ends_the_call_only_as_a_whole_and_only_at_the_end() -> None:
    for words in FAREWELLS:
        assert closing.is_closing_signal(words, asked_more=True) and closing.is_closing_signal(f"{words}.", asked_more=True), words
        assert not closing.is_closing_signal(words, asked_more=False), f"{words}: at the start of a call"
    for words in ("నమస్తే, కాటన్ చీరలు ఉన్నాయా?", "नमस्ते, साड़ी का दाम क्या है?", "ನಮಸ್ಕಾರ, ಸೀರೆ ಇದೆಯಾ?", "good night dress do you have", "welcome kit price", "yes", "wait", "take care of my order", *MINISTER.values(), *COTTON.values(), *NEVER.values()):
        assert not closing.is_closing_signal(words, asked_more=True), words


@pytest.mark.serial   # real time
@arun
async def test_a_farewell_over_the_goodbye_ends_the_call() -> None:
    said = [("te", "నమస్తే"), ("te", "సరే మంచిది"), ("hi", "चलिए ठीक है"), ("hi", "शुभ रात्रि"), ("kn", "ಧನ್ಯವಾದಗಳು"), ("kn", "ಬರ್ತೀನಿ"), ("en", "good night"), ("en", "same to you")]
    cases = [(*one, ms, 600) for one in said for ms in (500, 1000)]
    for case, r in zip(cases, await calls(*(over_goodbye(*case) for case in cases)), strict=True):
        assert r.out.end_reason == "goodbye" and len(r.asked) == 1, (case, r.out.transcript)


def test_how_often_a_goodbye_is_kept() -> None:
    def kept(line: PhoneLine, words: str) -> bool:
        line._closing_wait, line._hang_up_cancel = True, False   # noqa: SLF001
        line.words_over_goodbye(words)
        if yes := line._hang_up_cancel:   # noqa: SLF001
            line._cancel_closing()   # noqa: SLF001
        return yes

    def a_line() -> PhoneLine:
        return PhoneLine(QueueWire.pair()[0])

    line = a_line()
    assert [kept(line, w) for w in (MINISTER["te"], MINISTER["te"], COTTON["te"], COTTON["te"], COTTON["te"], NEVER["te"], NEVER["te"])] == [True, False, True, True, False, True, False]
    line = a_line()
    line._closing_wait = True   # noqa: SLF001
    loud = tone(1000)
    for final in (False, False, True):
        line._hang_up_cancel, line._closing_talk_ms = False, 0   # noqa: SLF001
        line._hear_over_closing(loud)   # noqa: SLF001
        assert line._hang_up_cancel is not final   # noqa: SLF001
        if not final:
            line._cancel_closing()   # noqa: SLF001


# a sentence after which the recogniser's side waits for more
UNFINISHED = {
    "te": ("photos పంపండి", "రేపు కాల్ చేయండి", "నా పేరు"),
    "hi": ("फोटो भेज दीजिए", "कल कॉल कीजिए", "और मेरा नाम"),
    "kn": ("ಫೋಟೋ ಕಳಿಸಿ", "ನಾಳೆ ಕರೆ ಮಾಡಿ", "ಮತ್ತು ನನ್ನ ಹೆಸರು"),
    "en": ("send me photos of the green banarasi", "book it for tomorrow", "can you send the price list", "call me back at", "and my name is"),
}


@pytest.mark.serial   # real time
@arun
async def test_added_words_after_which_more_may_come_are_answered() -> None:
    """Review of 28 Dec: they were in the transcript, and the listening was given up while it still waited for more."""
    cases = [(language, words, after) for language, many in UNFINISHED.items() for words in many for after in (100, 400)]
    for case, r in zip(cases, await calls(*(a_call(language, (words, 900, after)) for language, words, after in cases)), strict=True):
        assert r.heard(case[1]) and r.not_answered == [], (case, r.asked, r.replies)
    into = [(language, many[-1]) for language, many in UNFINISHED.items()]
    for late, r in zip(into, await calls(*(a_call(language, (words, 900, 0), from_reply=True) for language, words in into)), strict=True):
        assert r.heard(late[1]) and r.not_answered == [], (late, r.asked)


@pytest.mark.serial   # real time
@arun
async def test_three_phrases_in_a_row_are_each_answered_and_none_is_doubled() -> None:
    second, third = "I need it in green", "and send me photos"
    for r in await calls(*(a_call("en", (second, 700, a), (third, 700, b)) for a, b in ((200, 400), (200, 700), (100, 1000), (400, 1500), (900, 600)))):
        lines = [t["text"] for t in r.out.transcript if t["who"] == "caller"]
        assert " ".join(lines).count(second) == 1 and " ".join(lines).count(third) == 1, lines
        assert r.not_answered == [] and all(words.count(w) <= 1 for words in r.users for w in (FIRST["en"], second, third)), r.users


@arun
async def test_the_callers_own_turn_is_not_what_they_added_to_it() -> None:
    """The final words were noted when their caption arrived, which can be after "thinking": then the turn before it counted."""
    ours, theirs = QueueWire.pair()
    line = PhoneLine(ours)
    for state, pcm in (("listening", silence(1000)), ("listening", tone(600) + silence(300))):
        line._session_state(state)  # noqa: SLF001
        for at in range(0, len(pcm), 640):
            line.bytes_in += 640
            line._hear_added(pcm[at : at + 640], False)  # noqa: SLF001
        line.turn_heard()
        line._session_state("thinking")  # noqa: SLF001
    assert line._q.empty(), "nothing was added"  # noqa: SLF001


@pytest.mark.serial   # real time
@arun
async def test_a_television_in_bursts_does_not_keep_us_from_answering() -> None:
    r = await a_call("en", *((f"the news at nine part {n}", 700, 900) for n in range(12)))
    assert len(r.replies) >= 2 and r.not_answered == [], r
    given_up = len(r.asked) - len(r.replies)
    assert given_up <= VoiceSession.GIVE_UP_MAX, (len(r.asked), r.replies)


TV_OPEN, TV_WHOLE = "the minister {} said that the", "the news at nine part {}"


@pytest.mark.serial   # real time
@arun
async def test_no_sound_beside_the_caller_keeps_our_reply_back_for_long() -> None:
    """Review of 28 Dec: 7 to 16 s of silence with a television on. At most 3.5 s after the end of the turn, and nothing that was heard is lost or doubled."""
    def tv(words: str, gap: int) -> list[tuple[str, int, int]]:
        return [(words.format(n), 900, gap if n else 300) for n in range(5)]

    cases = [tv(TV_OPEN, 700), tv(TV_OPEN, 1200), tv(TV_OPEN, 2000), tv(TV_WHOLE, 700), [("the news of today is long", 9000, 300)], [("call me back at", 900, 300), (NOISE, 6000, 500)],
             [("call me back at", 900, 300), (NOISE, 3000, 2000)], [(NOISE, 6000, 300)]]
    for added, r in zip(cases, await calls(*(a_call("en", *added, after_s=5.0) for added in cases)), strict=True):
        said = [t["text"] for t in r.out.transcript if t["who"] == "caller"]
        assert r.first_sound_s < 3.65, (added, r.first_sound_s)   # (3.5, and a little for a busy machine)
        assert r.not_answered == [], (added, r.users)
        for words in {w for w, _, _ in added if w}:
            assert r.heard(words) and " ".join(said).count(words) == 1 and sum(words in u for u in r.users) == 1 and all(u.count(words) <= 1 for u in r.users), (words, said, r.users)


@pytest.mark.serial   # real time
@arun
async def test_words_finished_in_time_go_into_the_reply_and_the_rest_is_the_next_turn() -> None:
    r = await a_call("en", ("call me back at", 500, 100), ("and also my", 400, 400), ("the news of today is long", 5000, 500), after_s=5.0)
    assert r.users[1] == f"{FIRST['en']} call me back at and also my" and r.users[2:] == ["the news of today is long"], r.users


@pytest.mark.serial   # real time
@arun
async def test_a_short_pause_in_the_middle_of_their_sentence_does_not_cut_it_in_two() -> None:
    cases = [(gap, ms) for gap in (600, 800, 1000) for ms in (500, 900)]
    for case, r in zip(cases, await calls(*(a_call("en", ("call me back at", 900, 300), ("five o'clock", ms, gap)) for gap, ms in cases)), strict=True):
        assert any("call me back at five o'clock" in words for words in r.users) and r.first_sound_s < 4.3, (case, r.users, r.first_sound_s)
        assert sum("five o'clock" in words for words in r.users) == 1 and sum("call me back" in words for words in r.users) == 1, (case, r.users)


@pytest.mark.serial   # real time
@arun
async def test_after_two_quiet_turns_the_wait_is_the_ordinary_one_again() -> None:
    r = await a_call("en", (NOISE, 3000, 300), ("do you have it in cotton?", 900, 4500), ("do you have it in blue?", 900, 5000), ("do you have it in red?", 900, 5000), (NOISE, 4000, 800), after_s=5.0)
    assert len(r.asked) == 4 and max(r.waited[1:3]) < 1.4 and 2.0 < r.waited[3] < 2.8, r.waited


# ---- over the goodbye: CI, 28 Dec 2026 ---------------------------------------------------------------------------------------------------------------
NO_MORE = {"te": "లేదు అంతే", "hi": "नहीं बस", "kn": "ಇಲ್ಲ ಅಷ್ಟೇ", "en": "no"}
COTTON = {"te": "కాటన్ చీరలు ఉన్నాయా?", "hi": "कॉटन साड़ी है क्या?", "kn": "ಕಾಟನ್ ಸೀರೆ ಇದೆಯಾ?", "en": "do you have cotton"}


def over_goodbye(language: str, words: str, ms: int, after_ms: int, tv: bool = False) -> Any:
    beside = [(TV_OPEN.format(1), 900, 600), (NOISE, 2000, 300)] if tv else []
    return a_call(language, (words, ms, after_ms), *beside, from_reply=True, first=NO_MORE[language], reply=(f"{persona.CALL_BYE[language]} {persona.END_MARK}", "Yes, we have it."), after_s=5.0, hang_up_wait_s=10.0, close_pause_s=0.6)


@pytest.mark.serial   # real time
@pytest.mark.parametrize("language", ["te", "hi", "kn", "en"])
def test_what_they_say_over_the_goodbye_is_the_next_turn_and_the_call_goes_on(language: str) -> None:
    @arun
    async def all_of_them() -> None:
        cases = [(ms, after, tv) for ms in (500, 1300) for after in (200, 600, 1200) for tv in (False, True)]
        for case, r in zip(cases, await calls(*(over_goodbye(language, COTTON[language], *case) for case in cases)), strict=True):
            assert sum(COTTON[language] in words for words in r.users) == 1 and "Yes, we have it." in r.replies and r.out.end_reason != "goodbye", (case, r.users, r.out.transcript)

    all_of_them()


@pytest.mark.serial   # real time
@arun
async def test_wait_alone_keeps_the_call_and_a_word_of_listening_or_a_bye_does_not() -> None:
    for r in await calls(*(over_goodbye("en", "wait", ms, after) for ms in (400, 900) for after in (200, 600, 1200))):
        assert r.heard("wait") and r.out.end_reason != "goodbye" and len(r.asked) == 2, r.out.transcript
    for r in await calls(over_goodbye("en", "okay", 400, 600), over_goodbye("en", "okay bye", 500, 600), over_goodbye("te", "సరే", 400, 1200), over_goodbye("en", NOISE, 500, 600)):
        assert r.out.end_reason == "goodbye" and len(r.asked) == 1, r.out.transcript


@pytest.mark.serial   # real time
@arun
async def test_a_refusal_over_the_goodbye_is_a_do_not_call() -> None:
    cases = [(language, ms, after, tv) for language in NEVER for ms in (600, 1200) for after, tv in ((200, False), (1200, True))]
    for case, r in zip(cases, await calls(*(over_goodbye(language, NEVER[language], ms, after, tv) for language, ms, after, tv in cases)), strict=True):
        assert r.out.do_not_call or persona.DNC_CONFIRM[case[0]] in r.replies, (case, r.out.transcript)


@pytest.mark.serial   # real time
@arun
async def test_an_unfinished_sentence_in_quiet_keeps_its_ordinary_wait() -> None:
    r = await a_call("en", ("call me back at", 900, 300), ("six in the evening", 700, 1600))
    assert "call me back at six in the evening" in r.users[-1], r.users


@pytest.mark.serial   # real time
@arun
async def test_after_one_such_wait_the_replies_of_the_call_wait_less() -> None:
    r = await a_call("en", (NOISE, 3000, 300), ("do you have it in cotton?", 900, 3500), (NOISE, 4000, 800), after_s=5.0)
    assert len(r.asked) == 2 and "cotton" in r.users[1], r.users
    assert 2.2 < r.waited[0] < 2.8 and r.waited[1] < 1.8, r.waited


@pytest.mark.serial   # real time
@arun
async def test_never_call_me_again_beside_a_television_is_still_a_do_not_call() -> None:
    tv = TV_OPEN.format(1)
    for r in await calls(a_call("en", (NEVER["en"], 900, 300), (NOISE, 5000, 500)), a_call("en", (tv, 700, 200), (NEVER["en"], 700, 300), (NOISE, 5000, 300)), a_call("te", (NEVER["te"], 900, 300), (NOISE, 5000, 100), direction="outbound")):
        assert (r.out.do_not_call or any(c in r.replies for c in persona.DNC_CONFIRM.values())) and r.first_sound_s < 3.65, (r.out.transcript, r.first_sound_s)


@pytest.mark.serial   # real time
@arun
async def test_a_reply_is_given_up_once_in_a_turn_and_what_comes_after_that_is_the_next_turn() -> None:
    r = await a_call("en", (MORE["en"], 600, 200), ("and a small one for my daughter", 700, 900))
    assert r.heard("and a small one for my daughter") and len(r.asked) <= 3
    assert len(r.replies) <= 2 and "daughter" in r.users[-1]
    assert re.search("green", " ".join(m["content"] for m in r.asked[-1]))


@pytest.mark.serial   # real time
@arun
async def test_our_fixed_promise_not_to_call_is_always_heard() -> None:
    r = await a_call("en", ("do you hear me", 600, 200), first=NEVER["en"])
    assert r.out.do_not_call and persona.STOP_ACK["en"] in r.replies


@pytest.mark.serial   # real time
def test_a_noisy_line_does_not_make_every_reply_wait(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(VoiceSession, "NOISY_AFTER", 0)   # as after two sounds without words
    results: list[Result] = []

    @arun
    async def both() -> None:
        results.extend(await calls(a_call("en", (NOISE, 500, 300)), a_call("en", (MORE["en"], 900, 300))))

    both()
    noise, words = results
    assert noise.first_sound_s < THINKS_S + 0.35 and len(noise.asked) == 1
    assert words.heard(MORE["en"]) and MORE["en"] in words.users[-1], "what they add is the next turn"


def test_an_unheard_reply_has_asked_nothing() -> None:
    from app.talk_training.guard import GuardedTts

    voice = GuardedTts(FakeTts(), [], goal_tone="friendly")
    voice.note_caller("the price?")
    question = "Which day will you come to the shop?"
    assert voice._without_repeats(question) == question  # noqa: SLF001
    voice.unheard()
    voice.note_caller("the price? in green")
    assert voice._without_repeats(question) == question, "nobody has heard it: it is asked"  # noqa: SLF001
    assert voice._without_repeats(question) != question  # noqa: SLF001
