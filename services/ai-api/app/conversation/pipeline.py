"""The streaming conversation loop (job natural-voice): streamed speech recognition -> streamed language model -> the first clause to the voice at once -> streamed voice audio to the line. Nothing waits for the
whole of anything: the caller hears the start of the answer while the model is still writing its end.

    caller audio --> StreamingStt --(final transcript)--> route --> StreamingLlm --(deltas)--> ClauseBuffer
                                                                                       (first clause) --> StreamingTts --(pcm)--> Playout

  * Every step stamps a `TurnTimings` (the numbers of the latency report and of the CI eval).
  * Barge-in: `interrupt()` stops the line FIRST (a counter makes every later write of the old reply a no-op), then cancels the model and the voice. `watch_for_interrupt()` listens to the caller's frames while we
    speak and calls it at the first sound of speech.
  * A filler ("హా…") from the pre-rendered bank plays when no reply audio is ready after `filler_after_ms`.
  * The loop knows no provider: it takes the five interfaces of types.py (real ones in providers.py, fakes in fakes.py)."""

# ruff: noqa: E501

from __future__ import annotations

import asyncio
import logging
import random
import re
import time
import unicodedata
from collections import deque
from collections.abc import AsyncIterator, Callable
from contextlib import suppress
from typing import Any

from app import speakable
from app.assistant.language import reply_matches
from app.conversation.chunker import ClauseBuffer
from app.conversation.endpointing import EnergyEndpointer, endpoint_ms
from app.conversation.fillers import FILLER_AFTER_MS, FillerBank, situation
from app.conversation.parts import (
    AudioSource,
    Playout,
    Session,
    StreamingLlm,
    StreamingStt,
    StreamingTts,
    SttEvent,
    TurnTimings,
)
from app.conversation.router import Tier, route
from app.conversation.turntaking import (
    MAX_HOLD_PARTS,
    AudioTurnModel,
    PauseModel,
    blend,
    completeness,
    hold_ms,
    is_command,
    spoken_prefix,
)
from app.telephony import apology
from app.voice.interface import VoiceError

log = logging.getLogger("app.conversation")
wlog = logging.getLogger("app.telephony.whisper")   # (the app logs app.telephony.* at INFO; app.conversation lines of INFO do not reach the log: the third call showed no check line)

BARGE_IN_MIN_SPEECH_MS = 100  # sound this long while we speak counts as the caller talking (shorter would trigger on a cough)


def _record_audio(tm: TurnTimings, job: asyncio.Future[tuple[float | None, float]]) -> None:
    if not job.cancelled() and job.exception() is None:
        tm.audio_p, run_ms = job.result()
        tm.audio_run_ms = round(run_ms)


def _same_words(a: str, b: str) -> bool:
    """Are these the same words, whatever the punctuation and the case (the recogniser's partial and its final differ in the marks)?"""
    def norm(t: str) -> str:
        # letters AND their vowel signs (1 Dec 2026: `isalnum` dropped the signs of Telugu and Hindi, so "అండీ" and "అండి", or two different words that differ in a sign, read as the same)
        return " ".join("".join(ch for ch in t.casefold() if unicodedata.category(ch)[0] in "LMN" or ch.isspace()).split())

    return norm(a) == norm(b)



REPLY_LOOK = 3   # how many of a reply's first pieces are read for its script ("ಹಲೋ ಮೇಡಂ, green silk saree ಇದೆ." alone says too little)


def voice_language(piece: str, session_language: str) -> str:
    """The language a clause is SPOKEN in: the session's, unless the clause is written in another Indian script (owner's Telugu test, 15 Nov: the answer came in Telugu but the session still stood on English, so the English
    voice read Telugu letters). Script decides, never a guess: a clause of English words in a Telugu session stays on the Telugu voice, as before."""
    if reply_matches(piece, session_language):  # type: ignore[arg-type]
        return session_language
    for language in ("te", "kn", "ta", "ml", "hi"):
        if language != session_language and reply_matches(piece, language):
            return language
    return session_language

class Conversation:
    def __init__(
        self,
        *,
        stt: StreamingStt,
        llm: StreamingLlm,
        tts: StreamingTts,
        playout: Playout,
        session: Session,
        models: dict[Tier, str],
        fillers: FillerBank | None = None,
        voice: str | Callable[[str], str] = "",
        filler_after_ms: int = FILLER_AFTER_MS,
        tools_available: bool = False,
        clock: Callable[[], float] = time.perf_counter,
        on_stt: Callable[[SttEvent], None] | None = None,
        router: Callable[[str, bool, int], Tier] | None = None,
        semantic_turns: bool = False,
        pause_model: PauseModel | None = None,
        can_speculate: Callable[[str], bool] | None = None,
        filler_on_casual: bool = True,
        audio_turn: AudioTurnModel | None = None,
        audio_turn_mode: str = "off",
        audio_tail: Callable[[], bytes] | None = None,
        command_hold_ms: int = 0,
    ) -> None:
        self.stt, self.llm, self.tts, self.playout = stt, llm, tts, playout
        self.session, self.models, self.fillers, self.voice = session, models, fillers, voice
        self.filler_after_ms, self.tools_available, self.clock = filler_after_ms, tools_available, clock
        # filler policy (owner, 31 Oct 2026: fillers only when the wait is real): none on casual turns (the fast tier) unless asked for, one at most per turn, and never one that was
        # overtaken by the answer (the bank itself never repeats the line it said last)
        self.filler_on_casual = filler_on_casual
        self._last_filler_turn = -10
        # a call's own rules (30 Nov 2026, set by the call session): never on two turns in a row, never for some of the caller's words, and only some of the lines
        self.filler_never_twice = False
        self.filler_wanted: Callable[[str], bool] | None = None
        self.filler_line_ok: Callable[[str], bool] | None = None
        # the live talk's own rule (14 Dec 2026): the line is chosen by the situation (a request, a question, or neither), read from what the owner said. Off for the phone, which keeps its neutral lines.
        self.filler_by_situation = False
        # called right before each reply is requested from the model (2 Dec 2026: the owner's whisper typed during a reply must be in the very next reply, not wait for the caller's next turn)
        self.whisper_notes: list[str] = []   # the notes of the reply being requested (set by before_reply): its FIRST sentence is checked against them, and said again once if it does not do them
        self.before_reply: Callable[[], str | None] | None = None   # runs right before the model is asked; a text it returns is added to the LAST user message of THIS request only (3 Dec 2026: the phone's whisper)
        self.reply_has_note = False   # the reply in progress carries the owner's note (given once): it is not started again
        self._said_to_us = ""
        # (24 Dec 2026) the phone call is told each reply's text so far, piece by piece before it is spoken, until it names the reply's ONE script (at most REPLY_LOOK pieces): a reply in
        # another script than the call's may move the call there (app/telephony/call_session.py), and the reply's script-less pieces (digits) are spoken in that script's voice. Never waits
        self.on_reply_text: Callable[[str], str | None] | None = None
        self.router = router or (lambda text, tools, turn: route(text, tools_available=tools, turn_number=turn))   # the browser session routes by the conversational assistant's intent (job EA)
        self.on_stt = on_stt  # the browser session shows the caller's words as they come (partials and the final); the phone loop leaves it None
        self._epoch = 0
        self.voice_down: str | None = None   # (26 Nov 2026, no fallback voices) the closed code when the chosen voice could not speak a piece of the latest turn (tts_unavailable | tts_budget); None when it spoke
        self.voice_down_turns = 0   # how many turns in a row the chosen voice could not speak: the phone ends the call after MAX_SILENT_TURNS, the screen keeps showing the words
        self._reply_spec: Any = None
        self._reply_task: asyncio.Future[None] | None = None
        self._current: TurnTimings | None = None
        self._write_lock = asyncio.Lock()
        # owner standard 31 Oct 2026 (live conversation A1/A2): hold the end of a turn while the thought is unfinished, and let the speaker's own pause set how long the quiet must be
        self.semantic_turns = semantic_turns
        # A3 (speculative start): the model starts on a stable partial that looks finished, before the final transcript; `can_speculate(text)` says whether this words go to a tier that may (the session's pure check)
        self.can_speculate = can_speculate
        self._spec: Any = None
        self._last_partial = ""
        self._finals: list[str] = []   # what the recogniser has written since `recogniser_free`, piece by piece, and the piece it is still writing
        self._unfinished = ""
        self._spec_timer: asyncio.TimerHandle | None = None
        self.speculations = {"started": 0, "used": 0, "dropped": 0}
        self.pauses = pause_model if pause_model is not None else PauseModel()
        self.command_hold_ms = command_hold_ms   # a finished-looking command waits this long for more (0: off)
        # the audio turn model (Indic Smart Turn): "shadow" records what it says on the turn's timings and changes nothing; "on" lets it move the text reading of "is this finished" by one step; "off" (or no model: it did not load) is
        # the text rules alone. It judges the last seconds of audio from the moment the recogniser says the caller stopped, so its answer is ready by the time the final transcript arrives.
        self.audio_turn = audio_turn if audio_turn_mode in ("shadow", "on") else None
        self.audio_turn_mode, self.audio_tail = audio_turn_mode, audio_tail
        self._command_turn = False
        self._audio_job: asyncio.Future[tuple[float | None, float]] | None = None
        self._stt_closing: asyncio.Future[Any] | None = None   # the last recogniser connection, still closing behind the reply
        self._stt_closes: set[asyncio.Future[Any]] = set()     # held until each has finished
        self._audio_p: float | None = None
        # B2/B3: the line can be paused for a possible interruption and picked up again; what was actually heard is what the history keeps
        self._gate = asyncio.Event()
        self._gate.set()
        self._tail = bytearray()   # the last seconds of audio written to the line, so a pause can send again what the caller did not hear
        self._resume_pcm = b""
        self._clauses: list[list[Any]] = []   # [text, seconds of audio] of the reply being spoken
        self._changed_by_voice = False   # the voice's guard said other words than the model wrote in this reply
        self._code_piece = ""   # the opening-hours answer the code put in front of this reply
        self.turns = 0
        self.last_interrupt_ms: float | None = None

    # ---- the whole turn --------------------------------------------------------------------------------------------------------------------------

    async def run_turn(self, source: AudioSource) -> TurnTimings:
        """Listen to one caller turn, then answer it. Returns the timings (also when the caller interrupted or said nothing)."""
        tm = TurnTimings()
        text = await self._listen(source, tm)
        tm.end_of_speech_at = source.speech_ended_at
        if text:
            await self.respond(text, tm)
        return tm

    async def listen(self, source: AudioSource, tm: TurnTimings, *, interrupt: bool = True, hold: bool = True, enough: Callable[[str], bool] | None = None) -> str | None:
        """Listen to one caller turn and return what was said (None when nothing was); the answer is a separate `respond()`, so a caller that must act between the two (the browser session) can.
        `interrupt=False`: the first sound does not stop our own reply (the session is only judging a possible interruption); `hold=False`: the end of the turn is not held back for an unfinished thought."""
        self._finals, self._unfinished = [], ""
        return await self._listen(source, tm, interrupt=interrupt, hold=hold, enough=enough)   # (`enough`: these words need no more, whatever they look like)

    def _shadow(self, at_stop: str | None, final: str) -> str:
        """What an early start of the model (the proposal in reports/reply-delay-1dec.md, SHADOW only: nothing is started) would have met: no words at the stop, too few, not a finished thought, the same words as the final, or other words."""
        if not at_stop:
            return "-"
        if len(at_stop.split()) < 3:
            return "short"
        if completeness(at_stop, self.session.language) != "complete":
            return "unfinished"
        return "same" if _same_words(at_stop, final) else "differs"

    CARRY_GRACE_S = 0.7   # after an interruption, how long the rest of the sentence is waited for even when the first words already look finished

    async def finish_turn(self, source: AudioSource, tm: TurnTimings, heard: str) -> str:
        """The caller spoke over us and `heard` is the first piece the recogniser gave while that sound was judged: the rest of what they are saying is listened for and joined to it."""
        self._finals, self._unfinished = [], ""
        return await self._listen(source, tm, heard=heard) or heard

    async def _listen(self, source: AudioSource, tm: TurnTimings, *, interrupt: bool = True, hold: bool = True, heard: str | None = None, enough: Callable[[str], bool] | None = None) -> str | None:
        """One caller turn. With semantic turns on, a thought that is not finished ("2000 sq ft ki...") is not answered: the line is listened to for a little longer and what comes next is joined to it."""
        set_silence = getattr(self.stt, "set_silence_ms", None)
        if self.semantic_turns and set_silence is not None:
            tm.quiet_set_ms = self.pauses.silence_ms(endpoint_ms(self.session.language))
            set_silence(tm.quiet_set_ms)   # the speaker's own pause, learned in this session
        parts: list[str] = [heard] if heard else []
        gap_from: float | None = None
        self._command_turn = False
        while True:
            wait_s = None if not parts else self._hold_s(" ".join(parts))
            if heard and len(parts) == 1:
                wait_s = max(wait_s or 0.0, self.CARRY_GRACE_S)
            try:
                text = await self._listen_once(source, tm, wait_s, interrupt)
            except VoiceError as err:
                if not parts or not self.stt_retry_s:
                    raise
                log.warning("conversation_stt_rest_not_heard tries=%d code=%s", err.tries, err.code)
                break   # (25 Dec 2026, review) their first words were understood, only the rest of the thought was not: they are answered, not lost
            if text is None:
                break
            if gap_from is not None:
                self.pauses.observe_gap(int((self.clock() - gap_from) * 1000))
            parts.append(text)
            merged = " ".join(parts)
            if not hold or not self.semantic_turns or len(parts) >= MAX_HOLD_PARTS or self._hold_s(merged) <= 0 or (enough is not None and enough(merged)):
                break
            gap_from = tm.eot_at if tm.eot_at is not None else self.clock()
        merged = " ".join(parts).strip()
        if merged and self.semantic_turns:
            self.pauses.note_turn(len(parts) > 1)   # the learned quiet falls back toward the base after two quick turns (PauseModel)
        tm.command_turn = self._command_turn
        return merged or None

    def _hold_s(self, text: str) -> float:
        if not self.semantic_turns:
            return 0.0
        state = completeness(text, self.session.language)
        if self.audio_turn_mode == "on":
            state = blend(state, self._audio_p)
        ms = hold_ms(state, self.pauses)
        if state == "complete" and self.command_hold_ms and is_command(text, self.session.language):
            ms = self.command_hold_ms   # (owner, 31 Oct 2026) a command waits a little for its quantity or its name
            self._command_turn = True
        return ms / 1000.0

    # (25 Dec 2026, set by the phone call) how long to wait before each new try when the recogniser's connection is refused or breaks: Sarvam refuses connections opened in a burst, so trying again at once is refused again.
    # Empty: no new try here, the error goes to the session as before
    stt_retry_s: tuple[float, ...] = ()
    stt_retry_more_s: Callable[[], float] = staticmethod(lambda: random.uniform(0.0, 0.2))   # noqa: S311 - added to each wait: calls refused in the same moment must not all come back in the same moment
    STT_KEEP_S = 8.0   # the most of the caller's sound that is sent again after a new try

    async def _listen_once(self, source: AudioSource, tm: TurnTimings, first_within_s: float | None = None, interrupt: bool = True) -> str | None:
        """One recogniser turn, with `stt_retry_s` new tries: what the caller said in the meantime, and what the broken connection was given, is sent to the next one. The last error says how many tries it stands for."""
        if not self.stt_retry_s:
            return await self._listen_try(source, source.frames(), tm, first_within_s, interrupt)
        kept: deque[bytes] = deque()
        for tries, wait_s in enumerate((*self.stt_retry_s, None), 1):
            try:
                return await self._listen_try(source, self._kept_frames(source, kept), tm, first_within_s, interrupt)
            except VoiceError as err:
                if wait_s is None:
                    err.tries = tries
                    raise
                log.warning("conversation_stt_retry n=%d code=%s", tries, err.code)
                self._drop_spec()   # (started on words of the broken connection: they come again)
                self._last_partial = ""
                self._drop_audio_job()
                await asyncio.sleep(wait_s + self.stt_retry_more_s())
        return None

    async def _kept_frames(self, source: AudioSource, kept: deque[bytes]) -> AsyncIterator[bytes]:
        """What the tries before this one were given (a tenth of a second at a time, as fast as it is taken), then the live sound; all of it is remembered for the next try."""
        most = int(self.STT_KEEP_S * self.stt.sample_rate) * 2
        before = b"".join(kept)
        for at in range(0, len(before), 3200):
            yield before[at : at + 3200]
        size = len(before)
        async for frame in source.frames():
            kept.append(frame)
            size += len(frame)
            while size - len(kept[0]) >= most:
                size -= len(kept.popleft())
            yield frame

    async def _listen_try(self, source: AudioSource, frames: AsyncIterator[bytes], tm: TurnTimings, first_within_s: float | None, interrupt: bool) -> str | None:
        """One connection. `first_within_s`: give up (None) when the caller does not start talking again within that time."""
        await self._last_stt_closed()   # never two connections reading the caller's audio at once
        events = self.stt.events(frames)
        handed_over = False
        try:
            first = True
            while True:
                try:
                    if first and first_within_s is not None:
                        ev = await asyncio.wait_for(events.__anext__(), timeout=first_within_s)
                    else:
                        ev = await events.__anext__()
                except StopAsyncIteration:
                    return None
                except TimeoutError:
                    tm.held_ms += int((first_within_s or 0) * 1000)   # waited for the rest of a thought that did not come
                    return None
                first = False
                now = self.clock()
                if self.on_stt is not None:
                    self.on_stt(ev)
                if ev.kind == "final" and ev.text.strip():
                    self._finals.append(ev.text.strip())
                if ev.kind in ("partial", "final"):
                    self._unfinished = ev.text.strip() if ev.kind == "partial" else ""
                if ev.kind == "partial":
                    self._note_partial(ev.text)
                elif ev.kind == "speech_start":
                    self._drop_spec()
                    self._last_partial = ""
                    self._audio_p = None
                    self._drop_audio_job()
                if ev.kind == "speech_start":
                    tm.speech_start_at = tm.speech_start_at if tm.speech_start_at is not None else now
                    if interrupt:
                        await self.interrupt()
                elif ev.kind == "speech_end":
                    tm.eot_at = now
                    tm.last_voice_at = getattr(source, "last_voice_at", None)
                    tm.stop_words = self._last_partial or None   # shadow measurement only
                    self._start_audio_job()
                    if self.can_speculate and self._last_partial:
                        self._cancel_timer()
                        self._speculate(self._last_partial)   # the recogniser says the caller stopped: the words so far are almost surely the final ones, and the final transcript is still on its way
                elif ev.kind == "final":
                    tm.final_at = now
                    tm.shadow = self._shadow(tm.stop_words, ev.text)   # shadow measurement only: nothing is started, nothing is spoken early
                    if tm.eot_at is None:
                        tm.eot_at = now
                        tm.last_voice_at = getattr(source, "last_voice_at", None)
                    self._cancel_timer()
                    if self._spec is not None and _same_words(self._spec.text, ev.text) is False:
                        self._drop_spec()   # what was confirmed is not what the model was started on
                    await self._finish_audio_job(tm)
                    handed_over = True
                    return ev.text.strip() or None
        finally:
            self._cancel_timer()
            aclose = getattr(events, "aclose", None)
            if aclose is not None:
                if handed_over:
                    self._close_behind(aclose())   # closing is a round trip to the recogniser: the reply must not wait for it (1 Dec 2026)
                else:
                    await aclose()

    STT_CLOSE_WAIT_S = 1.0   # the next listening waits at most this long for the last close: a connection that will not close must not leave the assistant deaf

    def _close_behind(self, closing: Any) -> None:
        task = asyncio.ensure_future(closing)
        self._stt_closing = task
        self._stt_closes.add(task)
        task.add_done_callback(self._stt_close_done)

    def _stt_close_done(self, task: asyncio.Future[Any]) -> None:
        self._stt_closes.discard(task)
        if not task.cancelled() and task.exception() is not None:   # the final words were already in hand: nothing is lost
            log.warning("conversation_stt_close_failed error=%s", type(task.exception()).__name__)

    async def _last_stt_closed(self) -> None:
        task, self._stt_closing = self._stt_closing, None
        if task is not None and not task.done():
            await asyncio.wait({task}, timeout=self.STT_CLOSE_WAIT_S)

    async def respond(self, user_text: str, tm: TurnTimings | None = None) -> TurnTimings:
        tm = tm or TurnTimings()
        spec, self._spec = self._spec, None
        if spec is not None and not _same_words(spec.text, user_text):
            self._schedule_cancel(spec)
            spec = None
        self._reply_spec = spec
        self._current = tm
        self.turns += 1
        self._reply_task = asyncio.ensure_future(self._reply(user_text, tm))
        try:
            await self._reply_task
        except asyncio.CancelledError:
            if not tm.interrupted:
                raise
        finally:
            self._reply_task = None
            tm.done_at = self.clock()
        return tm

    # ---- A1: what the voice sounds like ------------------------------------------------------------------------------------------------------------

    AUDIO_WAIT_S = 0.25   # at most this long for the audio model once the final transcript is in (it normally finished while the recogniser was still working)

    def _start_audio_job(self) -> None:
        if self.audio_turn is None or self.audio_tail is None or self._audio_job is not None:
            return
        pcm = self.audio_tail()
        if not pcm:
            return
        model = self.audio_turn

        def run() -> tuple[float | None, float]:
            began = time.perf_counter()
            p = model.probability_complete(pcm)
            return p, (time.perf_counter() - began) * 1000   # the inference alone, on the machine the call runs on

        self._audio_job = asyncio.get_running_loop().run_in_executor(None, run)

    def _drop_audio_job(self) -> None:
        job, self._audio_job = self._audio_job, None
        if job is not None:
            job.cancel()

    async def _finish_audio_job(self, tm: TurnTimings) -> None:
        """The model's answer for this stop, if there is one: kept on the timings always; moves the hold only in "on" mode. A late or failed answer is simply no opinion."""
        if self.audio_turn is None:
            return
        if self._audio_job is None:
            self._start_audio_job()   # the recogniser gave no end of speech before the final
        job, self._audio_job = self._audio_job, None
        if job is None:
            return
        started = self.clock()
        try:
            p = await asyncio.wait_for(asyncio.shield(job), timeout=self.AUDIO_WAIT_S if self.audio_turn_mode == "on" else 0.0)
        except TimeoutError:
            job.add_done_callback(lambda f: _record_audio(tm, f))   # shadow, or too slow: the answer is still written to the timings when it comes
            return
        except Exception:   # noqa: BLE001 - the model failing is not the turn failing
            return
        value, run_ms = p
        tm.audio_turn_ms = int((self.clock() - started) * 1000)
        tm.audio_run_ms = round(run_ms)
        tm.audio_p = value
        self._audio_p = value

    # ---- A3: speculative start ---------------------------------------------------------------------------------------------------------------------

    STABLE_S = 0.15   # the words have not changed for this long

    def _note_partial(self, text: str) -> None:
        self._last_partial = text
        if not self.can_speculate or self.llm is None:
            return
        self._cancel_timer()
        if self._spec is not None and not _same_words(self._spec.text, text):
            self._drop_spec()   # they went on
        if self._spec is None:
            self._spec_timer = asyncio.get_running_loop().call_later(self.STABLE_S, self._speculate, text)

    def _speculate(self, text: str) -> None:
        self._spec_timer = None
        if self._spec is not None or self.speaking or not self.can_speculate or len(text.split()) < 3:
            return
        if completeness(text, self.session.language) != "complete" or not self.can_speculate(text):
            return
        starter = getattr(self.llm, "speculate", None)
        if starter is None:
            return
        messages = [*self.session.history, {"role": "user", "content": text.strip()}]
        spec = starter(self.session.system, messages, self.models["fast"])
        if spec is not None:
            self._spec = spec
            self.speculations["started"] += 1

    def _cancel_timer(self) -> None:
        if self._spec_timer is not None:
            self._spec_timer.cancel()
            self._spec_timer = None

    def _drop_spec(self) -> None:
        self._cancel_timer()
        spec, self._spec = self._spec, None
        if spec is not None:
            self.speculations["dropped"] += 1
            self._schedule_cancel(spec)

    @staticmethod
    def _schedule_cancel(spec: Any) -> None:
        asyncio.ensure_future(spec.cancel())

    # ---- barge-in --------------------------------------------------------------------------------------------------------------------------------

    async def interrupt(self) -> float | None:
        """The caller started talking: stop the line NOW, then the model and the voice. Returns the milliseconds it took (None when we were not speaking)."""
        task = self._reply_task
        if (task is None or task.done()) and not self.playout.active:
            return None
        t0 = self.clock()
        self._epoch += 1  # from here on every write of the old reply is dropped, whatever is still in flight
        if self._current is not None:
            self._current.interrupted = True
            self._current.spoken_text = self._heard()   # B3: the history keeps what the caller heard, not what was written
        self._gate.set()   # (a paused reply that is now cancelled must not wait for ever)
        self._resume_pcm = b""
        await self.playout.stop()
        self.last_interrupt_ms = (self.clock() - t0) * 1000.0
        if task is not None and not task.done():
            task.cancel()
        return self.last_interrupt_ms

    def _heard(self) -> str:
        """What of the reply the caller has actually heard so far: the clauses that were played, and the words of the one that was cut (B3)."""
        unplayed = float(getattr(self.playout, "unplayed_seconds", lambda: 0.0)())
        written = sum(float(c[1]) for c in self._clauses)
        return spoken_prefix([(str(c[0]), float(c[1])) for c in self._clauses], max(0.0, written - unplayed))

    @property
    def speaking(self) -> bool:
        task = self._reply_task
        return (task is not None and not task.done()) or self.playout.active

    async def pause(self) -> float | None:
        """B1/B2: something made a sound while we speak. Stop the line NOW (the caller hears silence within the browser's flush) but keep the reply alive and remember what was cut off, so it can be picked up again
        if the sound turns out to be a cough, a "hmm" or a TV. Returns the milliseconds it took, or None when we were not speaking."""
        if not self.speaking or not self._gate.is_set():
            return None
        t0 = self.clock()
        rate = int(getattr(self.tts, "sample_rate", 24000) or 24000)
        unplayed = float(getattr(self.playout, "unplayed_seconds", lambda: 0.0)())
        self._gate.clear()
        keep = min(len(self._tail), int(unplayed * rate) * 2)
        self._resume_pcm = bytes(self._tail[len(self._tail) - keep :]) if keep else b""
        await self.playout.stop()
        if self._current is not None:
            self._current.paused += 1
        return (self.clock() - t0) * 1000.0

    # ---- the caller goes on speaking before our reply has begun (28 Dec 2026) ----------------------------------------------------------------------

    @property
    def nothing_heard(self) -> bool:
        """A reply is on its way and not a sound of it (nor a "one moment") has gone out."""
        task, tm = self._reply_task, self._current
        return task is not None and not task.done() and tm is not None and not tm.filler_played and not any(c[1] for c in self._clauses)

    def hold(self) -> bool:
        """Keep the reply's first sound back; the model and the voice go on working behind it. False: there is no reply that nobody has heard yet."""
        if not self.nothing_heard or not self._gate.is_set():
            return False
        self._gate.clear()
        return True

    def let_go(self) -> None:
        self._gate.set()

    def take_back(self, user_text: str) -> None:
        """The turn that was not answered leaves the history: its words come again, joined to what the caller added."""
        history = self.session.history
        if history and history[-1] == {"role": "user", "content": user_text}:
            history.pop()

    async def recogniser_free(self) -> None:
        """The last recogniser connection has let go of the caller's audio."""
        await self._last_stt_closed()
        self._finals, self._unfinished = [], ""

    @property
    def final_words(self) -> tuple[str, ...]:
        """The pieces the recogniser has finished since `recogniser_free`, also those that `listen` still holds because more may follow."""
        return tuple(self._finals)

    def words_after(self, pieces: int) -> str:
        """All of it but the first `pieces` finished pieces, with the piece it is still writing."""
        return " ".join(w for w in (*self._finals[pieces:], self._unfinished) if w)

    @property
    def is_paused(self) -> bool:
        return not self._gate.is_set()

    async def resume(self) -> bool:
        """B2: it was not an interruption. Say again what was cut off and go on with the rest of the reply."""
        if self._gate.is_set():
            return False
        pcm, self._resume_pcm = self._resume_pcm, b""
        if pcm:
            async with self._write_lock:
                await self.playout.write(pcm)
        self._gate.set()
        return True

    async def watch_for_interrupt(self, frames: AsyncIterator[bytes]) -> float | None:
        """Listen to the caller's frames while we speak; at the first sound of speech call interrupt(). Returns its milliseconds, or None when the frames ended without speech."""
        endpointer = EnergyEndpointer(silence_ms=endpoint_ms(self.session.language), min_speech_ms=BARGE_IN_MIN_SPEECH_MS)
        async for frame in frames:
            if "speech_start" in endpointer.feed(frame):
                return await self.interrupt()
        return None

    # ---- the reply -------------------------------------------------------------------------------------------------------------------------------

    async def _reply(self, user_text: str, tm: TurnTimings) -> None:
        epoch = self._epoch
        self._clauses = []
        self._tail = bytearray()
        self._said_to_us = user_text
        tier = self.router(user_text, self.tools_available, self.turns)
        tm.model_tier = tier
        messages = [*self.session.history, {"role": "user", "content": user_text}]
        queue: asyncio.Queue[str | None] = asyncio.Queue()
        begin = getattr(self.tts, "begin_turn", None)
        if begin is not None:
            begin()
        self.voice_down = None
        background = [asyncio.ensure_future(self.tts.prewarm()), asyncio.ensure_future(self._filler(tm, epoch, tier))]
        spec, self._reply_spec = self._reply_spec, None
        if spec is not None and tier != "fast":
            self._schedule_cancel(spec)
            spec = None
        if spec is not None:
            self.speculations["used"] += 1
            tm.speculative = True
        self._changed_by_voice, self._code_piece = False, ""
        producer = asyncio.ensure_future(self._produce(messages, self.models[tier], tm, queue, spec))
        try:
            await self._consume(queue, tm, epoch)
            await producer
        finally:
            for task in (producer, *background):
                if not task.done():
                    task.cancel()
            for task in (producer, *background):
                with suppress(asyncio.CancelledError, Exception):
                    await task
            self.voice_down_turns = self.voice_down_turns + 1 if self.voice_down else 0
            tm.tts_engine = str(getattr(self.tts, "served_engine", "") or "")
            tm.tts_fallback = str(getattr(self.tts, "fallback_reason", "") or "")
            log.info("conversation_turn language=%s model_tier=%s tts_engine=%s tts_fallback=%s clauses=%s interrupted=%s filler=%s first_audio_ms=%s", self.session.language, tm.model_tier, tm.tts_engine or "-", tm.tts_fallback or "-", tm.clauses, tm.interrupted, tm.filler_played, None if tm.after_final_ms is None else round(tm.after_final_ms))
            if not tm.interrupted:
                tm.spoken_text = " ".join(str(c[0]) for c in self._clauses if c[0]) if self._changed_by_voice else tm.reply_text
            said = tm.spoken_text   # B3: an honest context: only what the caller heard
            self.session.history += [{"role": "user", "content": user_text}] + ([{"role": "assistant", "content": said}] if said else [])
            self._clauses = []

    async def _produce(self, messages: list[dict[str, str]], model: str, tm: TurnTimings, queue: asyncio.Queue[str | None], spec: Any = None) -> None:
        buf = ClauseBuffer(hold=getattr(self.tts, "holds_piece", None))   # (a phone call's voice guard: a wrong opening time in the first words waits for its sentence)
        parts: list[str] = []
        try:
            tm.llm_request_at = self.clock()
            raw = 0   # what the model wrote before its labels were taken out
            extra = self.before_reply() if self.before_reply is not None else None
            self.reply_has_note = bool(extra)
            notes, self.whisper_notes = list(self.whisper_notes), []
            if extra and messages and messages[-1].get("role") == "user":
                # 3 Dec 2026 (the owner's whisper 'ask how he is' was in the system prompt of the reply and the model did not do it): an instruction for ONE reply sits where the model reads it last, in the request's last user message
                messages = [*messages[:-1], {**messages[-1], "content": f"{messages[-1]['content']}\n\n{extra}"}]
                if spec is not None:
                    self._schedule_cancel(spec)   # a speculative reply was started before the instruction existed
                    spec = None

            async def counted(source: AsyncIterator[str]) -> AsyncIterator[str]:
                nonlocal raw
                async for text in source:
                    raw += len(text.strip())
                    yield text

            # 2 Dec 2026: a {tag} the model puts in front of a line ({ask_visit}) is never spoken, shown or kept (app/speakable.py), whatever it is called
            source = spec.stream() if spec is not None else self.llm.stream(self.session.system, messages, model)
            if notes and extra:
                source = self._whispered_source(source, notes, messages, model)   # ONLY a reply that carries a note: no extra model call and no wait on any other reply
            async for delta in speakable.filtered(counted(source), channel="voice"):
                if tm.first_token_at is None:
                    tm.first_token_at = self.clock()
                if not parts and delta.strip() and callable(ready := getattr(self.tts, "ready_answer", None)) and isinstance(ours := ready(self.session.language), str) and ours and voice_language(self._said_to_us, self.session.language) == self.session.language:
                    self._changed_by_voice = True   # the history, the transcript and the summary keep the spoken clauses, this one first
                    buf.already_started()   # 24 Dec 2026: a clear question about the opening hours is answered by code, as soon as the model begins; its own words about them are left out by the voice guard
                    self._code_piece = speakable.clean(ours, channel="voice")   # (the code's words, in the call's language: they say nothing about the language of the model's reply)
                    await queue.put(ours)
                parts.append(delta)
                tm.reply_text = "".join(parts)
                for piece in buf.feed(delta):
                    await queue.put(piece)
            for piece in buf.flush():
                await queue.put(piece)
            if raw and not "".join(parts).strip():   # nothing but labels came back: the usual "say that again" line, never silence
                line = apology.lines_of(self.session.language)[0]
                parts[:] = [line]
                tm.reply_text = line
                log.warning("speakable: the reply was only labels; the safe line is said")
                await queue.put(line)
        finally:
            tm.reply_text = "".join(parts)
            await queue.put(None)

    WHISPER_SENTENCE_END = re.compile(r"[.?!।\n]")
    WHISPER_CHECK_S = 2.5   # the check never holds a reply longer than this: a check that is late is taken as passed
    WHISPER_CHECK_SYSTEM = (
        "You check ONE sentence of a phone assistant against an instruction its owner gave for this reply. Answer with exactly one word: YES or NO. "
        "YES when the sentence does what the instruction asks (it asks that question, says that thing, or the instruction is only about how to talk and the sentence does not break it). "
        "NO when the sentence does not do it, even if it is polite and on the subject, and NO when it talks ABOUT a third person (the girl, the boy, she, he) instead of speaking TO the person on the phone. Judge the meaning, in any language."
    )

    async def _read_first_sentence(self, it: AsyncIterator[str]) -> tuple[list[str], bool]:
        """The pieces of a stream up to the end of its first sentence (labels do not count as text), and whether the stream ended."""
        pieces: list[str] = []
        while True:
            try:
                piece = await it.__anext__()
            except StopAsyncIteration:
                return pieces, True
            pieces.append(piece)
            if self.WHISPER_SENTENCE_END.search(speakable.without_labels("".join(pieces), channel="voice")):
                return pieces, False

    async def _first_sentence_ok(self, first: str, notes: list[str]) -> bool:
        """A cheap model check of the first spoken sentence against the notes (fast model, a one-word answer). Late, failed or unclear: passed (the reply is never held for a check)."""
        if not first.strip():
            return True
        prompt = "Owner's instruction(s) for this reply:\n" + "\n".join(f"- {n}" for n in notes) + f"\n\nThe reply's first sentence:\n{first}\n\nDoes the sentence do what the instruction asks? Answer YES or NO."

        async def ask() -> str:
            text = ""
            async for delta in getattr(self.llm, "raw", self.llm).stream(self.WHISPER_CHECK_SYSTEM, [{"role": "user", "content": prompt}], self.models["fast"]):   # (the bare model: never the phone's own triggers)
                text += delta
            return text

        try:
            answer = await asyncio.wait_for(ask(), self.WHISPER_CHECK_S)
        except (TimeoutError, Exception):  # noqa: BLE001 - a check that cannot be made must never silence a reply
            wlog.info("phone_whisper_check unavailable")
            return True
        return not answer.strip().upper().startswith("NO")

    async def _whispered_source(self, first_source: AsyncIterator[str], notes: list[str], messages: list[dict[str, str]], model: str) -> AsyncIterator[str]:
        """3 Dec 2026 (the owner's whisper must be done, not only asked): the first sentence of a reply that carries a note is held until it is finished, checked once, and if it does not do the note the reply is asked for
        AGAIN once with a harder instruction; the second try is spoken whatever it says (logged as phone_whisper_followed / phone_whisper_retry / whisper_not_followed: closed words, never the note)."""
        it = first_source.__aiter__()
        pieces, ended = await self._read_first_sentence(it)
        first = speakable.without_labels("".join(pieces), channel="voice").strip()
        if getattr(self.llm, "fixed_reply", False):   # a fixed line of the phone (a refusal, the honest answer, a hand-over): nothing to check, nothing to ask again
            wlog.info("phone_whisper_check result=skipped_fixed_line")
        elif await self._first_sentence_ok(first, notes):
            wlog.info("phone_whisper_check result=followed try=1")
        else:
            wlog.info("phone_whisper_check result=retry try=1")
            aclose = getattr(it, "aclose", None)
            if aclose is not None:
                with suppress(Exception):
                    await aclose()
            hard = ("\n\n[RETRY: the first draft of this reply did NOT do the owner's instruction. The FIRST sentence of your reply MUST do exactly this, in the call's language, before anything else: "
                    + " ".join(notes) + ". Write that sentence first, then continue as before.]")
            retry_messages = [*messages[:-1], {**messages[-1], "content": messages[-1]["content"] + hard}] if messages and messages[-1].get("role") == "user" else messages
            it = self.llm.stream(self.session.system, retry_messages, model).__aiter__()
            pieces, ended = await self._read_first_sentence(it)
            again = speakable.without_labels("".join(pieces), channel="voice").strip()
            wlog.info("phone_whisper_check result=%s try=2", "followed" if await self._first_sentence_ok(again, notes) else "whisper_not_followed")
        for piece in pieces:
            yield piece
        while not ended:
            try:
                yield await it.__anext__()
            except StopAsyncIteration:
                break

    async def _consume(self, queue: asyncio.Queue[str | None], tm: TurnTimings, epoch: int) -> None:
        rate = int(getattr(self.tts, "sample_rate", 24000) or 24000)
        sent: list[str] = []
        before = speakable.removed_so_far()
        try:
            await self._speak_pieces(queue, tm, epoch, rate, sent)
        finally:
            text = "".join(sent)   # what was handed to the voice this turn: its length and a fingerprint, never the words (so a label can be told from real text afterwards)
            log.info("tts_input chars=%d sha=%s pieces=%d labels_removed=%d", len(text), speakable.fingerprint(text), len(sent), speakable.removed_so_far() - before)

    async def _speak_pieces(self, queue: asyncio.Queue[str | None], tm: TurnTimings, epoch: int, rate: int, sent: list[str]) -> None:
        so_far, looked, reply_script = "", 0, None
        heard, ended = False, False   # did the voice give any sound for this reply?
        while not ended:
            following = await queue.get()
            ended = following is None
            if following is None:   # the last net, after every check: a reply of which nothing was left gets one line, never silence (24 Dec 2026)
                net = getattr(self.tts, "instead_of_silence", None)
                if heard or not sent or self.voice_down or epoch != self._epoch or not callable(net) or not isinstance(following := net(self.session.language), str):
                    return
                self._code_piece = speakable.clean(following, channel="voice")
            piece = speakable.clean(following, channel="voice")   # (the loop above already took labels out of the stream; this is the last look before a voice)
            if not piece:
                continue
            sent.append(piece)
            tm.clauses += 1
            if self.on_reply_text is not None and reply_script is None and looked < REPLY_LOOK and piece != self._code_piece:
                so_far, looked = so_far + piece, looked + 1
                with suppress(Exception):
                    reply_script = self.on_reply_text(so_far)   # (it only notes a switch, for after the reply: each piece's voice is still chosen by its own script, below)
            if tm.tts_request_at is None:
                tm.tts_request_at = self.clock()
            clause: list[Any] = [piece, 0.0]
            self._clauses.append(clause)
            said: Any = None
            try:
                async for pcm in self.tts.stream(piece, voice_language(piece, reply_script or self.session.language)):
                    if epoch != self._epoch:
                        return
                    heard = True
                    if said is None and isinstance(said := getattr(self.tts, "last_said", None), str) and said != piece:
                        clause[0], self._changed_by_voice = said, True   # the guard changed the words: the history and the transcript keep what was spoken
                    if tm.first_audio_at is None:
                        tm.first_audio_at = self.clock()
                    await self._gate.wait()   # a pause for a possible interruption holds the next audio here (B2)
                    async with self._write_lock:
                        if epoch != self._epoch:
                            return
                        await self.playout.write(pcm)
                        clause[1] += len(pcm) / 2 / rate
                        self._tail += pcm
                        del self._tail[: max(0, len(self._tail) - 20 * rate * 2)]   # the last 20 s are enough to say again what a pause cut off
                if said is None and getattr(self.tts, "last_said", None) == "":   # the guard left the piece out
                    clause[0], self._changed_by_voice = "", True
            except VoiceError as err:   # the chosen voice cannot speak (and no other voice may): the words stay (caption, history), the sound is not made up
                self.voice_down = str(getattr(err, "code", "") or "tts_unavailable")
                log.warning("conversation_voice_down code=%s", self.voice_down)

    async def _filler(self, tm: TurnTimings, epoch: int, tier: str = "strong") -> None:
        if self.fillers is None:
            return
        if tier == "fast" and not self.filler_on_casual:
            return   # small talk is answered fast; "one moment" in front of it would only be noise
        # (15 Nov 2026, owner: first sound under 1.5 s on EVERY turn, so a slow data turn after a slow data turn gets its line too; the bank never says the same line twice in a row)
        await asyncio.sleep(self.filler_after_ms / 1000.0)
        await self._gate.wait()   # (the caller is speaking: no "one moment" over their words)
        if tm.first_audio_at is not None or epoch != self._epoch:
            return
        if self.filler_never_twice and self._last_filler_turn == self.turns - 1:
            return
        if self.filler_wanted is not None and not self.filler_wanted(self._said_to_us):
            return
        voice = self.voice(self.session.language) if callable(self.voice) else self.voice  # the browser voice has a different catalogue voice per language
        group = situation(self._said_to_us) if self.filler_by_situation else None
        picked = self.fillers.pick(self.session.language, voice, self.filler_line_ok, group)
        if picked is None:
            return
        async with self._write_lock:
            # the answer may have arrived while this waited for the line: then the filler is dropped, not played over it
            if epoch == self._epoch and tm.first_audio_at is None:
                tm.filler_played = True
                self._last_filler_turn = self.turns
                tm.filler_at = self.clock()
                await self.playout.write(picked[1])
