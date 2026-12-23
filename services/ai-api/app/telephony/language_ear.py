"""The second ear of a phone call: which language is the caller really speaking? (23 Dec 2026)

The call's own recogniser is locked to the call's language, so Kannada spoken on a Telugu line arrives written in Telugu letters and app/telephony/language_rule.py, which reads the letters, can never see it (a real call
of 23 Dec 2026: seven Kannada turns, all answered in Telugu). The lock stays, because "auto" once let a "hello" turn a Telugu call English (6 Nov 2026) and because Telugu is written best with it.

While the language is still open (the first `turns` caller turns, and as many again after every switch) the SAME audio also goes to a second recogniser set to detect the language. Its answer decides only the language:
  * the call's own recogniser, its words and its timing are untouched; the second one never holds a turn, except up to WAIT_S when the turn before it was already heard in another language;
  * a turn counts when the detector is sure (MIN_CONFIDENCE) and there are words left after greetings, fillers and words of address: a sentence (3+ words) is 2 points, 2 words are 1 point. English counts only as a
    sentence with one of the small words every English sentence has, so product words, names and numbers never do;
  * SWITCH_POINTS in turns one after the other switch the call: two sentences, or a sentence and a short turn. One turn alone never does, unless it asks for a language by name;
  * a turn in the call's own language ends the run.
Off unless TELEPHONY_LANGUAGE_LISTEN_TURNS is above 0. Nothing the caller said is logged."""

# ruff: noqa: E501

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator, Callable, Iterable, Mapping
from contextlib import suppress
from dataclasses import dataclass, field
from typing import Any

from app.conversation.parts import StreamingStt, SttEvent
from app.telephony import language_rule

log = logging.getLogger("app.telephony.call")

PRODUCT_LANGUAGES = ("te", "kn", "hi", "en")   # what an assistant can be set to speak in the app (Settings > AI team); the rule's other languages are still reached by asking for them
MIN_CONFIDENCE = 0.7       # not a measured value: scripts/call_language_check.py prints the real confidences
SWITCH_POINTS = 3
WAIT_S = 0.5               # the longest a reply waits for the detector, and only when the turn before was heard in another language
OPEN_AFTER_S = 0.3         # the second connection opens this long after the first: Sarvam refuses connections opened in a burst, and the call's own must never be the one refused (the audio in between is kept)
FINISH_S = 3.0             # a detector that has said nothing this long after the turn is given up
MAX_FAILURES = 2           # after this many failed connections the call goes on without it
_GREETINGS = frozenset({"namaste", "namaskar", "namaskaram", "namaskara", "నమస్తే", "నమస్కారం", "నమస్కారమండి", "नमस्ते", "नमस्कार", "ನಮಸ್ತೆ", "ನಮಸ್ಕಾರ", "ಹೌದು", "ಹಾ", "ಹಾಂ", "ಸರಿ", "హాయ్", "అవును", "సరే", "अच्छा", "अलो", "alo"})
_ENGLISH = frozenset("the is are am was do does did have has can could will would should what when where which who why how i you your my me we it this that there want need know tell".split())


@dataclass(frozen=True)
class Heard:
    language: str | None      # what the detector heard, as one of our codes; None: another language, or nothing
    confidence: float | None
    text: str


@dataclass
class _Turn:
    results: list[Heard] = field(default_factory=list)
    open: set[asyncio.Future[None]] = field(default_factory=set)   # pieces of this turn still being recognised


@dataclass(frozen=True)
class Verdict:
    switch_to: str | None = None
    why: str = ""             # heard_request | heard_turns
    text: str | None = None   # the turn as the detector wrote it, when it is all in the new language: what the reply answers (the call's own recogniser wrote it in the old language's letters)


def allowed_languages(employee: Mapping[str, Any] | None) -> frozenset[str]:
    """The languages a caller may bring the call to just by speaking them. An AI employee: the languages ticked for it, none when "Switch to the customer's language" is off. The main assistant has no such list in the app
    (its row only repeats its main language), so all four are its languages, as they are today when the caller asks for one."""
    if not employee or employee.get("persona_in") == "my_assistant" or not isinstance(employee.get("languages"), list):
        return frozenset(PRODUCT_LANGUAGES)
    if employee.get("auto_switch_language") is False:
        return frozenset()
    return frozenset(str(lang) for lang in employee["languages"] if lang in PRODUCT_LANGUAGES)


def _words(text: str) -> list[str]:
    return [w for w in language_rule.content_words(language_rule.without_address(text).replace("ठीक है", " ")) if w not in _GREETINGS]


def points(language: str, text: str) -> int:
    """How much one turn says about the language: 2 a sentence, 1 a couple of words, 0 nothing."""
    words = _words(text)
    if language == "en":
        return 2 if len(words) >= 3 and any(w in _ENGLISH for w in words) else 0
    return 2 if len(words) >= 3 else 1 if len(words) == 2 else 0


class LanguageEar:
    def __init__(self, detector: Callable[[], StreamingStt], allowed: Iterable[str], home: str, *, turns: int, min_confidence: float = MIN_CONFIDENCE, wait_s: float = WAIT_S, open_after_s: float = OPEN_AFTER_S) -> None:
        self._detector, self._allowed, self._turns = detector, frozenset(allowed) | {home}, turns   # the line's own language can always be come back to
        self._min, self._wait_s, self._open_after_s = min_confidence, wait_s, open_after_s
        self._left = turns
        self._failures = 0
        self._now = _Turn()
        self._late: list[_Turn] = []   # an earlier turn whose detector had not finished: read with the next one
        self._run: tuple[str | None, int] = (None, 0)
        self._tasks: set[asyncio.Future[None]] = set()
        self.seconds = 0.0    # the audio the second recogniser was given (it is billed)
        self.usage: Any = None   # the call's own counter (Usage.stt_seconds), for the ledger
        self.counts = {"heard": 0, "unsure": 0, "silent": 0, "failed": 0}

    @property
    def listening(self) -> bool:
        return self._left > 0 and self._failures < MAX_FAILURES and len(self._allowed) > 1

    def over(self, stt: StreamingStt) -> StreamingStt:
        """The call's recogniser with this ear beside it."""
        return _Beside(stt, self)

    # ---- the audio -----------------------------------------------------------------------------------------------------------------------------

    def start(self, silence_ms: int | None) -> tuple[asyncio.Queue[bytes | None], asyncio.Future[None]]:
        """One listening of the call begins: a queue for a copy of its audio (None ends it), and the work, to be cancelled when the call's own recogniser heard nothing in it."""
        queue: asyncio.Queue[bytes | None] = asyncio.Queue()
        turn = self._now
        task = asyncio.ensure_future(self._detect(queue, turn, silence_ms))
        turn.open.add(task)
        self._tasks.add(task)
        task.add_done_callback(turn.open.discard)
        task.add_done_callback(self._tasks.discard)
        return queue, task

    async def _detect(self, queue: asyncio.Queue[bytes | None], turn: _Turn, silence_ms: int | None) -> None:
        ended = asyncio.Event()

        async def frames() -> AsyncIterator[bytes]:
            while (frame := await queue.get()) is not None:
                spent = len(frame) / 2 / getattr(stt, "sample_rate", 16000)
                self.seconds += spent
                if self.usage is not None:
                    self.usage.stt_seconds += spent
                yield frame
            ended.set()

        async def read() -> None:
            await asyncio.sleep(self._open_after_s)
            events = stt.events(frames())
            try:
                async for ev in events:
                    if ev.kind == "final" and ev.text.strip():
                        turn.results.append(Heard(ev.language, ev.confidence, ev.text.strip()))
            finally:
                with suppress(Exception):
                    await events.aclose()  # type: ignore[attr-defined]

        reading: asyncio.Future[Any] | None = None
        ending: asyncio.Future[Any] | None = None
        try:
            stt = self._detector()
            set_silence = getattr(stt, "set_silence_ms", None)
            if silence_ms is not None and callable(set_silence):
                set_silence(silence_ms)
            reading, ending = asyncio.ensure_future(read()), asyncio.ensure_future(ended.wait())
            both: set[asyncio.Future[Any]] = {reading, ending}
            await asyncio.wait(both, return_when=asyncio.FIRST_COMPLETED)
            await asyncio.wait_for(reading, FINISH_S)   # the call's own turn is over: the detector has the same audio and only its last words to say
        except TimeoutError:
            self.counts["silent"] += 1
        except Exception as exc:  # noqa: BLE001 - the call never depends on this
            self.counts["failed"] += 1
            self._failures += 1
            log.warning("phone_language_ear failed=%s", exc.__class__.__name__)
        finally:
            for fut in (reading, ending):
                if fut is not None:
                    fut.cancel()

    # ---- the decision --------------------------------------------------------------------------------------------------------------------------

    async def verdict(self, current: str) -> Verdict:
        """The caller's turn is over: does the call change its language? Called once per turn, before the reply."""
        turn, self._now = self._now, _Turn()
        waiting, self._late = [*self._late, turn], []
        self._left = max(0, self._left - 1)
        for one in waiting:
            if one is turn and one.open and self._run[1] > 0:
                await asyncio.wait(set(one.open), timeout=self._wait_s)
            if one.open and one is turn:
                self._late = [one]   # not finished: this turn is answered as before, and counted with the next one
                break
            found = self._weigh(one, current)
            if found.switch_to is not None:
                log.info("phone_language_heard to=%s why=%s", found.switch_to, found.why)
                return found if one is turn else Verdict(found.switch_to, found.why)   # (an earlier turn's words are not what this reply answers)
        return Verdict()

    def _weigh(self, turn: _Turn, current: str) -> Verdict:
        sure = [h for h in turn.results if h.language is not None and h.confidence is not None and h.confidence >= self._min]
        self.counts["heard"] += len(sure)
        self.counts["unsure"] += len(turn.results) - len(sure)
        if not sure or len(sure) != len(turn.results):
            return Verdict()   # nothing heard, or not sure of all of it: says nothing
        text = " ".join(h.text for h in turn.results)
        asked = language_rule.requested(text)
        if asked is not None:
            self._run = (None, 0)
            return Verdict(asked, "heard_request", text if {h.language for h in sure} == {asked} else None) if asked != current else Verdict()
        languages = {h.language for h in sure}
        language = next(iter(languages)) if len(languages) == 1 else None
        if language is None or language == current or language not in self._allowed:
            if current in languages and _words(text):
                self._run = (None, 0)   # their words were (also) in the call's own language: a run of another language ends
            return Verdict()
        got = points(language, text)
        if got == 0:
            return Verdict()   # a greeting, a filler, a name, product words: says nothing, ends nothing
        total = got + (self._run[1] if self._run[0] == language else 0)
        self._run = (language, total)
        return Verdict(language, "heard_turns", text) if total >= SWITCH_POINTS else Verdict()

    def switched(self) -> None:
        """The call changed its language (by this ear or by the rule): listen again for a while, so the caller can go back."""
        self._run, self._late, self._now, self._left = (None, 0), [], _Turn(), self._turns

    async def close(self) -> None:
        tasks = list(self._tasks)
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)


class _Beside:
    """The call's own recogniser, unchanged, with a copy of each frame for the ear."""

    def __init__(self, own: StreamingStt, ear: LanguageEar) -> None:
        self._own, self._ear = own, ear
        self._silence_ms: int | None = None

    def __getattr__(self, name: str) -> Any:
        return getattr(self._own, name)

    def set_silence_ms(self, ms: int) -> None:
        self._silence_ms = int(ms)
        set_own = getattr(self._own, "set_silence_ms", None)
        if callable(set_own):
            set_own(ms)

    async def events(self, frames: AsyncIterator[bytes]) -> AsyncIterator[SttEvent]:
        queue: asyncio.Queue[bytes | None] | None = None
        work: asyncio.Future[None] | None = None
        if self._ear.listening:
            queue, work = self._ear.start(self._silence_ms)

        async def copied() -> AsyncIterator[bytes]:
            async for frame in frames:
                if queue is not None:
                    queue.put_nowait(frame)
                yield frame

        events = self._own.events(copied())
        try:
            async for ev in events:
                if ev.kind == "final" and queue is not None:
                    queue.put_nowait(None)   # at once, not when this connection has closed
                    queue = None
                yield ev
        finally:
            if queue is not None and work is not None:
                work.cancel()   # no words in this listening (a pause that was waited out): nothing to detect
            await events.aclose()  # type: ignore[attr-defined]
