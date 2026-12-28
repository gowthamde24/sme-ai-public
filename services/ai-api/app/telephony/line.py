"""The phone line as a socket (job phone-calls part 2): the same `Socket` the browser WebSocket is to the Live-talk session, so a call runs the same session loop, with a different wire.

  from the provider   media (any line rate) -> 16 kHz PCM frames for the recogniser;  dtmf -> {"type": "dtmf"};  stop or a closed wire -> close
  to the provider     the voice's 24 kHz audio -> the line rate, in 100 ms chunks (multiples of 320 bytes), never more than LEAD_S ahead of what has played (real-time pace, also for a greeting already in memory);  audio_stop -> `clear` (the barge-in);  audio_end -> the rest of the audio and a mark
  from the session    only `caption` lines with final=True are kept (the transcript); every other message of the browser protocol means nothing on a phone and is dropped
  barge-in            a browser decides when the caller starts talking over the assistant; on a phone the line does: sound above a threshold, for long enough, while our audio is still playing, becomes {"type": "barge_in",
                      "verify": true}, and the session's own verification (the recogniser must hear words) decides whether it was a person, a cough or the line's echo

Nothing is logged here and no audio is kept."""

# ruff: noqa: E501

from __future__ import annotations

import array
import asyncio
import inspect
import logging
import re
import time
import unicodedata
from collections import deque
from collections.abc import Awaitable, Callable
from contextlib import suppress
from typing import Any, Literal, Protocol

from app import speakable
from app.browser_voice.audio import OUT_RATE
from app.conversation.endpointing import rms
from app.telephony import backchannel as backchannel_mod
from app.telephony import closing as closing_mod
from app.telephony import exotel, triggers
from app.telephony.ambience import Bed
from app.telephony.pcm import Resampler, pad_to_multiple
from app.telephony.wire import EXOTEL, WireProtocol
from app.text_spacing import space_scripts

Kind = Literal["text", "bytes", "close"]
STT_RATE = 16000
FRAME_BYTES = STT_RATE * 2 * 20 // 1000   # 20 ms at 16 kHz
OPEN_TIMEOUT_S = 10.0
# natural barge-in (owner, 6 Nov 2026): while we talk, the caller's sound is judged by its LENGTH. "haa", "hmm", "avunu", "sare", "ji", a cough: shorter than STOP_SPEECH_MS, ignored, we keep
# talking. Real speech longer than that: we stop, and the voice FADES out over FADE_MS (ending in a quiet moment between words when there is one) instead of a hard cut.
GOODBYES_KEPT = 2             # how often in one call a sound over our goodbye keeps the call (28 Dec 2026); a short one once, unless it is a question or a request
CLOSING_LISTEN_S = 1.2        # (24 Dec 2026) the caller began to speak just as the goodbye ended: the line waits this much longer to hear whether it is the CLOSING_STOP_SPEECH_MS that keeps the call
CLOSING_STOP_SPEECH_MS = 800   # owner, 12 Nov 2026: while the assistant says its CLOSING line only a stop word or a sound of this length stops it (a 460 ms sound cut the goodbye of the round 2 call)
NO_WORDS_GRACE_MS = 450        # owner, 12 Nov 2026 (250), 23 Nov 2026 (200, with the 300 ms stop): at 300 ms the recogniser may not have produced a word yet ("ఆ" is a backchannel, but its text arrives late): wait this much longer for words before treating the sound as speech
STOP_SPEECH_MS = 350   # 28 Nov 2026 (the brother's first call: the assistant was cut by a 500 ms loud sound with no word in it; 7 shorter ones were rightly ignored): 350 ms of sound and a word, or 800 ms with no word at all. Before: 300 (planner/owner, 23 Nov 2026, planner/owner, 23 Nov 2026 was 450, before that 600): a real interruption stops her within about 300 ms of the caller's sound; a sound without a word yet waits NO_WORDS_GRACE_MS more, and a longer one is still ignored when the live transcript says it is only a backchannel (humanness audit item 2)
SPEECH_START_GRACE_MS = 300   # 28 Nov 2026: the first 300 ms after the assistant STARTS a stretch of speech never count as the caller's sound (the line's own echo and the click of the start)
FLOOR_FRAMES = 50              # the first second of the call (50 frames of 20 ms) says how noisy this caller's line is
FLOOR_FACTOR = 2.5             # the sound that counts must be this many times louder than that line's quiet level (the fixed threshold is the lowest it can be)
FLOOR_MAX_THRESHOLD = 2000     # a very noisy line never raises the bar beyond this (real speech must still be able to stop us)
# Spoken STOP words, matched in the caller's live transcript while the assistant talks: they stop it at once, whatever the length of the sound (owner, 11 Nov 2026).
STOP_WORDS = ("ఆగండి", "ఆగు", "ఆపండి", "ఆపు", "ఒక్క నిమిషం", "ఒక్క నిముషం", "ఒక్క నిమిషము", "stop", "wait", "hold on", "hang on", "रुकिए", "रुको", "ruko")
# Backchannels: the sounds of listening. A sound that lasts long enough to be an interruption but whose live transcript is ONLY these is ignored.
BACKCHANNELS = frozenset({"ఆ", "ఆహా", "హా", "హ", "అవును", "అవునా", "అవునండీ", "అవునండి", "అండీ", "అండి", "సరే", "సరేనండీ", "ఊ", "ఊహూ", "హ్మ్", "హమ్", "ఓహో", "ok", "okay", "ఓకే", "ओके", "ಓಕೆ", "hmm", "hm", "mm", "uh", "huh", "yes", "yeah", "yep", "haan", "ji", "जी", "हाँ", "हां", "हूं", "अच्छा"})


def _words_of(text: str) -> list[str]:
    cleaned = "".join(c if unicodedata.category(c)[0] in "LMN" else " " for c in unicodedata.normalize("NFC", text).casefold())
    return cleaned.split()


def has_stop_word(text: str) -> str | None:
    """The stop word (or phrase) the caller said, else None. Whole words only."""
    padded = " " + " ".join(_words_of(text)) + " "
    for word in STOP_WORDS:
        if f" {' '.join(_words_of(word))} " in padded:
            return word
    return None


def only_backchannel(text: str) -> bool:
    """True when the live transcript holds words and ALL of them are backchannels ("ఆ, అవును", "ok hmm")."""
    words = _words_of(text)
    return bool(words) and all(w in BACKCHANNELS for w in words)


QUESTION_TAG = re.compile(r"\{(?:q_[a-z0-9_]{1,30}|refusal)\}\s*", re.IGNORECASE)
SPEECH_GAP_MS = 140    # a short dip inside speech does not end it
MIN_SOUND_MS = 100     # shorter than this is not logged at all (a click)
FADE_MS = 200
KEEP_SENT_S = 1.0      # how much of what we sent is kept, to fade from where the caller's ear is
TAIL_KEEP_S = 2.5      # 3 Dec 2026 (the brother's Bhavani call: a question asked over the tail of a reply was thrown away): a caller sound of at least STOP_SPEECH_MS that was ignored while we talked
TAIL_MERGE_S = 1.0     # two ignored runs this close are one question said in two pieces
TAIL_MAX_S = 4.0       # is still kept for the next listen when it ended within this many seconds of the turn's end (or is still going); never more than TAIL_MAX_S of audio is kept
# 28 Dec 2026: what the caller adds after their turn, before our reply has begun (or in the first SPEECH_START_GRACE_MS of it), is theirs too: it was thrown away
ADDED_HOLD_MS = 160      # a sound of this length before our first sound: the reply waits to see whether it becomes words
ADDED_LEAD_S = 0.3       # heard again from this long before the sound; also how long before the final words a new sound may have begun (the recogniser was still writing)
log = logging.getLogger("app.telephony.line")
LEAD_S = 0.3   # how far ahead of the caller's ear we may send: a small cushion for the network, never a burst of the whole clip


class Wire(Protocol):
    """The provider's WebSocket, text frames only."""

    async def send_text(self, data: str) -> None: ...
    async def receive_text(self) -> str | None: ...   # None: the provider closed the connection


class PhoneLine:
    bytes_in = 0   # the caller's audio so far, at 16 kHz
    _added_listening = False   # the session listens to a sound of theirs (`_listen_to_added`) and has not said yet what it was

    def __init__(self, wire: Wire, *, clock: Callable[[], float] = time.monotonic, sleep: Callable[[float], Awaitable[None]] = asyncio.sleep, barge_threshold: float = 700.0, barge_ms: int = 160,
                 line_rate: int | None = None, hang_up_wait_s: float = 10.0, proto: WireProtocol = EXOTEL, close_pause_s: float = 0.6, mark_wait_s: float = 2.0) -> None:
        self._wire, self._clock, self._sleep = wire, clock, sleep
        self._p = proto   # the provider's wire protocol (Exotel unless told otherwise)
        self.hang_up_wait_s = hang_up_wait_s
        self.close_pause_s = close_pause_s     # after the last line has played, a short pause before the line closes (12 Nov 2026: a goodbye must always be heard in full)
        self.mark_wait_s = mark_wait_s         # how long we wait for the provider's own "played" word for the last checkpoint, on top of our own estimate
        self._marks_played: set[str] = set()   # the checkpoints the provider has told us it played
        self._mark_sent_at = 0.0
        self._last_clear_at = 0.0
        self._hang_up_interruptible = False
        self._closing_wait = False   # (24 Dec 2026) an interruptible hang-up is under way (the closing line was sent and may still be playing, then the short pause): the caller's voice can still keep the call
        self._closing_talk_ms = 0    # ... how long they have spoken in it (short dips allowed)
        self._closing_gap_ms = 0
        self._hang_up_cancel = False
        self.goodbye_interrupted = 0
        self._kept_by_words = False   # a short sound over the goodbye kept the call once
        self._last_kept: set[str] = set()   # what kept the call over the goodbye that was to be the last: a "question", a "refusal"; each once
        self.on_hang_up_cancelled: Callable[[], None] | None = None   # set by the call session: the caller spoke over the closing line, so the call goes on
        self.end_reason: str | None = None       # why the call ended, in the words of phone_calls.end_reason: caller_hung_up | goodbye | silence | longest_call | stopped | error
        self._forced_rate = line_rate
        self.rate = line_rate or proto.default_rate
        self.chunk = proto.chunk_bytes(self.rate)
        self.start: exotel.Start | None = None
        self.transcript: list[dict[str, Any]] = []
        self.dtmf: list[str] = []
        self.bytes_in = 0
        self.bytes_out = 0
        self.chunks_out = 0
        self._q: asyncio.Queue[tuple[Kind, Any]] = asyncio.Queue()   # what the session reads: filled by the pump, and by us when we hang up
        self._pump_task: asyncio.Future[None] | None = None
        self._cut_task: asyncio.Future[None] | None = None
        self.cut_at: float | None = None   # when we closed the provider's connection ourselves (time.monotonic), before our own work after the call
        self._hang_up_after_audio_end: str | None = None
        self._transfer_after_audio_end: str | None = None   # a caller who asked for a person (app/telephony/hand_over.py): the phone to send them to when the sentence in progress has been said
        self.transfer: str | None = None                    # None | requested | failed | over (nobody took it from us in time)
        self._transfer_at = 0.0
        self._transfer_media = 0
        self._seq = 0
        self._pending = bytearray()    # voice audio already at the line rate, waiting for a whole chunk
        self._down: Resampler | None = None
        self._up: Resampler | None = None
        self._play_until = 0.0         # when the provider will have played everything we sent
        # measurement only: when each piece of our audio left for the provider, and when each turn's checkpoint should have finished playing by our own clock
        self._sent_times: deque[float] = deque(maxlen=400)
        self._marks_due: dict[str, tuple[float, float]] = {}   # name -> (should have played by, sent at)
        self._began = clock()
        self._barge_threshold = barge_threshold
        self.stop_speech_ms = STOP_SPEECH_MS if barge_ms == 160 else barge_ms   # (barge_ms: tests may set their own)
        self.no_words_grace_ms = NO_WORDS_GRACE_MS
        self._vad_buf = bytearray()
        self._speech_began = -1e9   # when the current stretch of our speech began (the grace after it ignores the caller's sound)
        self._floor_levels: list[float] = []   # the quiet level of this line, from the call's first second
        self.noise_floor: int | None = None
        self._talk_ms = 0          # the caller's sound while we talk, in this run
        self._run_start: float | None = None   # when this run of the caller's sound began (the line's clock)
        self._ignored_run: tuple[float, float] | None = None   # (start, end) of the last ignored run that was long enough to be words: kept for the next listen (kept_sound_s)
        self._gap_ms = 0
        self._stopped_run = False
        # the caller's sound between their turn and our reply (`_hear_added`), in seconds of audio
        self._turn_heard_at: float | None = None   # when their final words were written
        self._added_open = False                   # our reply is being thought out or spoken
        self._added_buf = bytearray()
        self._added_ms = self._added_gap_ms = 0
        self._added_start = 0.0
        self._added_over_us = False                # it began over the first moment of our own sound: it may be our echo
        self._added_told = 0                       # 1: the reply was asked to wait; 2: the session listens
        self._added_waiting: tuple[float, bool] | None = None   # a sound that was over before the session began to think (start, over us)
        self._faded_at: int | None = None   # chunks_out right after the last stop: a second stop with nothing sent since is the same interruption
        self._sent = bytearray()   # the last KEEP_SENT_S of audio we sent (line rate), to fade from
        self.interruptions: dict[str, int] = {"stopped": 0, "ignored": 0}
        self.over = False   # the call session has ended (set by run_call): a poll of the lines says "ending" at once, before the row is closed
        self.whispers: list[str] = []
        self.translator: Any = None   # app/telephony/translate.LineTranslator: the English line under each non-English caption (owner, 7 Nov 2026); None: no English lines
        # Take over (app v4): an Owner or Admin talks to the caller from the app. While it lasts the AI does not answer, the caller's audio goes to them, their audio goes to the caller.
        self.taken_over = False
        self._owner_q: asyncio.Queue[bytes] | None = None
        self._owner_down: Resampler | None = None
        self._owner_pending = bytearray()   # the owner's notes for the AI during this call (app v4: Whisper); the session takes them before its next reply
        self.fade_ms: list[int] = []
        self.notice_speaker: Callable[[], Awaitable[None]] | None = None   # set by the call session: speaks the take-over announcement (only used when TAKEOVER_ANNOUNCE is on)
        self._closed = False
        self.backchannel = backchannel_mod.Planner(enabled=False)   # the assistant's small listening sounds (app/telephony/backchannel.py); switched on by the call's preparation once its clips exist
        self.backchannel_clips = backchannel_mod.Clips()
        self.backchannel_hold: Callable[[], bool] | None = None   # (24 Dec 2026) True: the caller seems to speak another language than the call's, so no listening sound in the call's language (silence is better)
        self.listening_sounds: Callable[[str], None] | None = None   # makes the clips for a language (the call's preparation sets it; the session asks again when the call changes its language)
        self._bc_buf = bytearray()
        self._bc_until = 0.0           # our own listening sound is playing until then: the caller talking over it is not a barge-in
        self._bc_task: asyncio.Future[None] | None = None
        self.backchannels_said = 0
        self.listening_word = ""     # the listening sound the caller heard since our last reply: the next reply does not open with the same word (app/telephony/openers.py takes it back)
        self.backchannels_held = 0   # listening sounds left out because the caller seemed to speak another language (backchannel_hold)
        self._bed_until = 0.0              # when the provider will have played the bed pieces sent into a pause
        self._bed_task: asyncio.Future[None] | None = None
        self.bed_chunks_out = 0
        self.ambience: Bed | None = None   # the quiet background bed (app/telephony/ambience.py), set by the call's preparation once the line's rate is known; mixed into OUR audio only
        # how the call ended, for the end-of-call log (names and numbers only, 5 Nov 2026: the 11:57 UTC call ended 0.4 s after admission and the log could not say whether Exotel sent `stop` or dropped
        # the socket, nor whether any of our audio had gone out)
        self.end_how: str | None = None          # stop | socket_closed
        self.stop_reason: str | None = None      # Exotel's `stop.reason`, as a short closed word
        self.clear_ack_ms: list[int] = []        # ms from our clearAudio to the provider's clearedAudio (Plivo says it back; Exotel does not)
        self._clear_sent_at: float | None = None
        self._caller_text = ""                   # the caller's live transcript of the sound run in progress (from the session): a backchannel is told from a real interruption by it
        self._peak = 0.0                         # the loudest 20 ms frame of the caller's sound run while we talk (a number, logged with the decision; no audio is kept)
        self.events: dict[str, int] = {}         # how many of each event name the provider sent
        self.first_out_s: float | None = None    # seconds from the line's start to our first audio chunk

    # ---- opening ---------------------------------------------------------------------------------------------------------------------------------

    async def open(self, timeout: float = OPEN_TIMEOUT_S) -> exotel.Start | None:
        """Read `connected` and `start`. None when the provider never says who is calling (the caller closes the socket)."""
        async def read() -> exotel.Start | None:
            while True:
                raw = await self._wire.receive_text()
                if raw is None:
                    self.end_how = "socket_closed"
                    return None
                name = self._p.event_name(raw)
                self.events[name] = self.events.get(name, 0) + 1
                event = self._p.parse(raw)
                if isinstance(event, exotel.Start):
                    return event
        try:
            start = await asyncio.wait_for(read(), timeout)
        except TimeoutError:
            return None
        if start is not None:
            self.start = start
            self.rate = self._forced_rate or start.sample_rate
            self.chunk = self._p.chunk_bytes(self.rate)
            self._down = Resampler(OUT_RATE, self.rate)
            self._up = Resampler(self.rate, STT_RATE) if self.rate != STT_RATE else None
            self._pump_task = asyncio.ensure_future(self._pump())
        return start

    async def _pump(self) -> None:
        """The provider's messages, one at a time, into the queue the session reads."""
        while True:
            raw = await self._wire.receive_text()
            if raw is None:
                self.end_how = self.end_how or "socket_closed"
                if self.transfer is not None:
                    self._note_after_transfer("socket_closed")
                self._finish("caller_hung_up")
                return
            name = self._p.event_name(raw)
            self.events[name] = self.events.get(name, 0) + 1
            if self.transfer is not None:
                self._note_after_transfer(name)
            if name == "clearedAudio" and self._clear_sent_at is not None:
                ms = round((self._clock() - self._clear_sent_at) * 1000)
                self._clear_sent_at = None
                self.clear_ack_ms.append(ms)
                log.info("phone_clear_ack ms=%d", ms)
            self._on_event(self._p.parse(raw))
            if self._closed:
                return

    def _finish(self, reason: str) -> None:
        if not self._closed:
            self._closed = True
            if self.transfer is not None and reason == "caller_hung_up":   # we asked for the transfer, so the end of our stream says nothing about the caller: the call stays a wish for a person
                reason = "handover"
            self.end_reason = self.end_reason or reason
            self._q.put_nowait(("close", None))

    # ---- the background in the pauses ------------------------------------------------------------------------------------------------------------

    def start_bed(self) -> None:
        """The chosen background goes on in the pauses too (owner, 30 Nov 2026: mixed only into our own words it could not be heard). Call once the bed is set and the call has started."""
        if self.ambience is not None and self.start is not None and self._bed_task is None and not self._closed:
            self._bed_task = asyncio.ensure_future(self._fill_pauses())

    async def fill_one(self) -> float:
        """One step of the pause filling: sends one piece of bed when nothing is queued at the provider, and says how long to wait before the next look.
        A bed piece is NEVER our speaking: it changes nothing the barge-in, the silence check, the listening sounds or the hang-up read (`_play_until`, the speech's start, what was sent)."""
        piece = self.chunk / 2 / self.rate
        now = self._clock()
        queued_until = max(self._play_until, self._bed_until)
        if now < queued_until:
            return min(piece, queued_until - now)
        if self.ambience is None or self.start is None or self._closed or self.taken_over or self._pending:
            return piece
        chunk = self.ambience.mix_into(bytes(self.chunk))
        self._bed_until = now + piece
        self.bed_chunks_out += 1
        await self._wire.send_text(self._p.media_message(self.start.stream_sid, chunk, self.rate))
        return piece

    async def _fill_pauses(self) -> None:
        try:
            while not self._closed:
                await self._sleep(max(0.005, await self.fill_one()))
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001 - the background is never the reason a call fails
            log.warning("phone_bed stopped: %s", exc.__class__.__name__)

    async def close(self) -> None:
        if self._bed_task is not None and not self._bed_task.done():
            self._bed_task.cancel()
            with suppress(asyncio.CancelledError, Exception):
                await self._bed_task
        if self._pump_task is not None and not self._pump_task.done():
            self._pump_task.cancel()
            with suppress(asyncio.CancelledError, Exception):
                await self._pump_task

    async def disconnect(self) -> None:
        """The caller's line itself is closed: the provider's connection, not only our side of it. The provider's answer to the close is not waited for. Not while the provider is moving the call to a person's phone: that is
        its own to end. Closing the connection again later does no harm."""
        if self.transfer == "requested" or self.cut_at is not None:
            return
        await self.close()
        self.cut_at = time.monotonic()
        shut = getattr(self._wire, "close", None)
        if shut is None:
            return

        async def close_wire() -> None:
            try:
                out = shut()
                if inspect.isawaitable(out):
                    await out
            except Exception as exc:  # noqa: BLE001 - only the class is logged; the connection is closed once more at the very end
                log.warning("phone_disconnect failed %s", exc.__class__.__name__)

        self._cut_task = asyncio.ensure_future(close_wire())
        await asyncio.sleep(0)   # (the close is on its way before we go on)

    # ---- the Socket the session reads ------------------------------------------------------------------------------------------------------------

    async def receive(self) -> tuple[Kind, Any]:
        return await self._q.get()

    def _on_event(self, event: exotel.Event) -> None:
        if isinstance(event, exotel.Media):
            pcm = self._up.process(event.pcm) if self._up is not None else event.pcm
            if not pcm:
                return
            if self.transfer == "requested":
                pcm = bytes(len(pcm))   # silence: it may be two people talking by now, which nobody listens to or writes down
            self.bytes_in += len(pcm)
            self._q.put_nowait(("bytes", pcm))
            if self._owner_q is not None:   # the person who took over hears the caller (16 kHz)
                if self._owner_q.full():
                    with suppress(asyncio.QueueEmpty):
                        self._owner_q.get_nowait()   # a slow listener loses the oldest audio, never blocks the call
                self._owner_q.put_nowait(pcm)
            if self.taken_over:
                return   # no barge-in while a person talks: the caller may talk over them
            speaking = self._clock() < self._play_until
            self._note_floor(pcm)
            self._hear_added(pcm, speaking)
            if speaking:
                self._watch_for_barge_in(pcm)
            else:
                self._end_sound_run()
                self._vad_buf.clear()
            if self._closing_wait:
                self._hear_over_closing(pcm)
            self._listen(pcm, speaking)
        elif isinstance(event, exotel.Mark):
            self._marks_played.add(event.name)   # the provider says a checkpoint has played
            self._note_mark_played(event.name)
        elif isinstance(event, exotel.Dtmf):
            self.dtmf.append(event.digit)
            self._q.put_nowait(("text", {"type": "dtmf", "digit": event.digit}))
        elif isinstance(event, exotel.Stop):
            self.end_how = self.end_how or "stop"
            self.stop_reason = exotel.closed_word(event.reason)
            self._finish("caller_hung_up")

    def _listen(self, pcm: bytes, speaking: bool) -> None:
        """Feed the caller's 20 ms frames to the backchannel planner (a pure rule); when it says now, one short listening sound goes out (never over our own speech, never while a person has the call)."""
        if not self.backchannel.enabled or not len(self.backchannel_clips):
            return
        self._bc_buf += pcm
        while len(self._bc_buf) >= FRAME_BYTES:
            frame = bytes(self._bc_buf[:FRAME_BYTES])
            del self._bc_buf[:FRAME_BYTES]
            if self.backchannel.feed(rms(frame) >= self._barge_threshold, speaking=speaking or self._closed or self._hang_up_after_audio_end is not None, caller_text=self._caller_text, taken_over=self.taken_over):
                if self._bc_task is None or self._bc_task.done():
                    self._bc_task = asyncio.ensure_future(self._say_backchannel())

    async def _say_backchannel(self) -> None:
        hold = self.backchannel_hold
        if hold is not None and hold():
            self.backchannels_held += 1
            return
        clip = self.backchannel_clips.next()
        if clip is None or self.start is None or self._down is None or self._closed or self.taken_over or self._clock() < self._play_until:
            return
        self._bc_until = self._clock() + len(clip) / 2 / OUT_RATE + 0.4   # the caller going on talking over this small sound is not an interruption
        self.backchannels_said += 1
        self.listening_word = self.backchannel_clips.last_word
        log.info("listening_sound n=%d", self.backchannels_said)
        await self.send_bytes(clip)
        await self.flush()

    def _note_floor(self, pcm: bytes) -> None:
        """The line's quiet level from the call's first second (the quietest tenth of the 20 ms frames): the bar for a real interruption is FLOOR_FACTOR times that, never lower than the fixed threshold, never above FLOOR_MAX_THRESHOLD (2,000)."""
        if self.noise_floor is not None:
            return
        self._floor_buf = getattr(self, "_floor_buf", bytearray()) + pcm
        while len(self._floor_buf) >= FRAME_BYTES and len(self._floor_levels) < FLOOR_FRAMES:
            self._floor_levels.append(rms(bytes(self._floor_buf[:FRAME_BYTES])))
            del self._floor_buf[:FRAME_BYTES]
        if len(self._floor_levels) >= FLOOR_FRAMES:
            quiet = sorted(self._floor_levels)[len(self._floor_levels) // 10]   # the quietest tenth: a caller who says hello in the first second still leaves quiet frames between the words
            self.noise_floor = round(quiet)
            raised = min(float(FLOOR_MAX_THRESHOLD), max(self._barge_threshold, quiet * FLOOR_FACTOR))
            log.info("phone_noise_floor floor=%d threshold_before=%d threshold=%d", self.noise_floor, round(self._barge_threshold), round(raised))
            self._barge_threshold = raised
            self._floor_buf = bytearray()

    def _watch_for_barge_in(self, pcm: bytes) -> None:
        """The caller's sound while we talk: a run of voiced 20 ms frames (short dips allowed). At STOP_SPEECH_MS it is an interruption: the session stops the voice (it fades, see `_fade_out`).
        A shorter run (a backchannel, a cough) changes nothing; both are logged with their length."""
        if self._clock() < self._bc_until or self._clock() < self._speech_began + SPEECH_START_GRACE_MS / 1000:
            self._vad_buf.clear()
            return
        self._vad_buf += pcm
        while len(self._vad_buf) >= FRAME_BYTES:
            frame = bytes(self._vad_buf[:FRAME_BYTES])
            del self._vad_buf[:FRAME_BYTES]
            level = rms(frame)
            self._peak = max(self._peak, level)
            if level >= self._barge_threshold:
                if self._talk_ms == 0:
                    self._run_start = self._heard_s()
                self._talk_ms += 20
                self._gap_ms = 0
                closing = (self._hang_up_interruptible and self._hang_up_after_audio_end is not None) or self._closing_wait   # the closing line is playing (or was sent and the line is about to close)
                need = max(self.stop_speech_ms, CLOSING_STOP_SPEECH_MS) if closing else self.stop_speech_ms
                if closing and self._goodbye_is_final:
                    continue
                if self._talk_ms >= need and not self._stopped_run:
                    if only_backchannel(self._caller_text):
                        continue   # long enough to be an interruption, but the words are only "ఆ, అవును, ok": it is listening, not interrupting (logged as ignored when the run ends)
                    has_words = bool(_words_of(self._caller_text))
                    if not has_words and not closing and self._talk_ms < need + self.no_words_grace_ms:
                        continue   # no word has arrived yet: it may still turn out to be a backchannel
                    self._stop(f"audio_{need}ms_closing" if closing else (f"audio_{need}ms" if has_words else f"audio_{need + self.no_words_grace_ms}ms_no_words"))
            elif self._talk_ms:
                self._gap_ms += 20
                if self._gap_ms >= SPEECH_GAP_MS:
                    self._end_sound_run()

    def _hear_added(self, pcm: bytes, speaking: bool) -> None:
        """The caller's sound that is not over our words: a run of voiced frames as in `_watch_for_barge_in`. As long as a word (STOP_SPEECH_MS), the session listens to it from its start; shorter, it is a breath or a click.
        A run that begins later in our reply is the barge-in's."""
        now = self._clock()
        ours = speaking and now >= self._bc_until and now >= self._speech_began + SPEECH_START_GRACE_MS / 1000 and not self._may_keep_the_call()   # (over the goodbye all of it is listened to: `words_over_goodbye`)
        self._added_buf += pcm
        while len(self._added_buf) >= FRAME_BYTES:
            at = self._heard_s() - len(self._added_buf) / (STT_RATE * 2)
            loud = rms(bytes(self._added_buf[:FRAME_BYTES])) >= self._barge_threshold
            del self._added_buf[:FRAME_BYTES]
            if loud:
                if self._added_ms == 0:
                    if ours:
                        continue
                    self._added_start, self._added_over_us = at, speaking
                self._added_ms += 20
                self._added_gap_ms = 0
                self._tell_added(speaking)
            elif self._added_ms:
                self._added_gap_ms += 20
                if self._added_gap_ms >= SPEECH_GAP_MS:
                    if self._added_told == 1:
                        self._q.put_nowait(("text", {"type": "caller_sound", "on": False}))
                    elif self._added_told == 0 and self._added_ms >= self.stop_speech_ms:
                        self._added_waiting = (self._added_start, self._added_over_us)
                    self._added_ms = self._added_gap_ms = self._added_told = 0

    def turn_heard(self) -> None:
        """Their final words have been written."""
        self._turn_heard_at = self._heard_s()

    def _after_their_turn(self, start: float) -> bool:
        return self._added_open and self._turn_heard_at is not None and start >= self._turn_heard_at - ADDED_LEAD_S

    def _tell_added(self, speaking: bool) -> None:
        if self._added_told == 2 or not self._after_their_turn(self._added_start):
            return
        if self._added_ms >= self.stop_speech_ms:
            self._added_told = 2
            self._listen_to_added(self._added_start, self._added_over_us)
        elif self._added_ms >= ADDED_HOLD_MS and self._added_told == 0 and not speaking:
            self._added_told = 1
            self._q.put_nowait(("text", {"type": "caller_sound", "on": True}))

    def _listen_to_added(self, start: float, over_us: bool) -> None:
        assert self._turn_heard_at is not None   # noqa: S101 - `_after_their_turn`
        self._added_listening = True
        self._q.put_nowait(("text", {"type": "caller_adds", "seconds": self._heard_s() - max(start, self._turn_heard_at) + ADDED_LEAD_S, "over_us": over_us}))

    def _session_state(self, state: str) -> None:
        self._added_open = state in ("thinking", "speaking") and (state == "thinking" or self._added_open)
        waiting, self._added_waiting = self._added_waiting, None
        if state == "thinking" and waiting is not None and self._after_their_turn(waiting[0]):   # (the second recogniser was waited for)
            self._listen_to_added(*waiting)

    def sound_was_heard(self) -> None:
        """The session has listened to everything up to now: nothing of it is kept for the next listening."""
        self._ignored_run, self._caller_text, self._added_listening = None, "", False
        if self._talk_ms:
            self._run_start = self._heard_s()

    def may_answer_anew(self) -> bool:
        """The reply on its way may be given up for a new one: not one after which the call ends or goes to a person."""
        ends = self._hang_up_after_audio_end is not None and not self._hang_up_interruptible
        return not (ends or self._transfer_after_audio_end is not None or self._closing_wait or self.taken_over or self._closed)

    @staticmethod
    def answered_alone(first: str, added: str) -> bool:
        """"Call me tomorrow" and then "no, never call me again" are never read as one sentence: what is added is looked at by itself."""
        return triggers.refusal_kind(added) is not None or triggers.refusal_kind(first) is not None

    def _hear_over_closing(self, pcm: bytes) -> None:
        """During an interruptible hang-up (the goodbye sent, playing or just played): the caller's voice for CLOSING_STOP_SPEECH_MS (short dips allowed) keeps the call open (24 Dec 2026: before, only
        while the goodbye was still being SENT; talking over most of it, or right after it, closed the line anyway)."""
        for i in range(0, len(pcm) - FRAME_BYTES + 1, FRAME_BYTES):
            if rms(pcm[i : i + FRAME_BYTES]) >= self._barge_threshold:
                self._closing_talk_ms += 20
                self._closing_gap_ms = 0
                if self._closing_talk_ms >= CLOSING_STOP_SPEECH_MS and not self._goodbye_is_final:
                    self._hang_up_cancel = True
            elif self._closing_talk_ms:
                self._closing_gap_ms += 20
                if self._closing_gap_ms >= SPEECH_GAP_MS:
                    self._closing_talk_ms = self._closing_gap_ms = 0

    @property
    def _goodbye_is_final(self) -> bool:
        """The call was kept GOODBYES_KEPT times over a goodbye: a television would keep it open until the call limit (review of 28 Dec 2026)."""
        return self.goodbye_interrupted >= GOODBYES_KEPT

    def _may_keep_the_call(self) -> bool:
        """The goodbye is being said, or was just said, and the caller can still keep the call."""
        return self._closing_wait or (self._hang_up_interruptible and self._hang_up_after_audio_end is not None)

    def words_over_goodbye(self, text: str) -> None:
        """The session has listened to a sound over the goodbye, or right after it, and it was words (28 Dec 2026: a question shorter than CLOSING_STOP_SPEECH_MS was in the transcript, and the call ended). Not "ok, bye"."""
        if not self._may_keep_the_call() or self._hang_up_cancel or closing_mod.is_closing_signal(text, asked_more=True):
            return
        what = "refusal" if triggers.refusal_kind(text) is not None else "question" if closing_mod.is_request(text) else ""
        if self._goodbye_is_final and what and what not in self._last_kept:   # a "do not call me" is acted on and a question is answered, also over the last goodbye
            self._last_kept.add(what)
        elif self._goodbye_is_final or (self._kept_by_words and not what):
            log.info("phone_goodbye interrupted=no words_over_it=yes kept_before=%d", self.goodbye_interrupted)   # (they are in the transcript)
            return
        elif not self._stopped_run:
            self._kept_by_words = True
        if self._closing_wait:
            self._hang_up_cancel = True
        elif not self._stopped_run:
            self._stop("words_over_goodbye")

    def _cancel_closing(self) -> None:
        self._hang_up_after_audio_end, self._hang_up_interruptible, self._hang_up_cancel = None, False, False
        self.goodbye_interrupted += 1
        log.info("phone_goodbye interrupted=yes hang_up=cancelled")
        if self.on_hang_up_cancelled is not None:
            self.on_hang_up_cancelled()

    def _stop(self, rule: str) -> None:
        """An interruption: the session stops the voice (it fades). `rule` says which rule fired (audio_300ms | stop_word); logged with the length and loudness of the sound."""
        self._stopped_run = True
        self.interruptions["stopped"] += 1
        log.info("phone_interruption decision=stopped rule=%s speech_ms=%d peak=%d threshold=%d words=%d", rule, self._talk_ms, round(self._peak), round(self._barge_threshold), len(_words_of(self._caller_text)))
        if self._run_start is not None and self._talk_ms:   # their words so far (28 Dec 2026: only the last 0.3 s were kept)
            self._q.put_nowait(("text", {"type": "caller_since", "seconds": min(TAIL_MAX_S, self._heard_s() - self._run_start + ADDED_LEAD_S)}))
        self._q.put_nowait(("text", {"type": "barge_in", "verify": False}))

    def note_caller_text(self, text: str) -> None:
        """The caller's live transcript (a partial or a final), handed in by the call session. While the assistant is talking, a spoken STOP word stops it at once, whatever the length of the sound; otherwise the words only decide
        whether a long sound is a backchannel (see `_watch_for_barge_in`)."""
        self._caller_text = text
        if self.taken_over or self._closed or self._stopped_run or self._clock() >= self._play_until:
            return
        word = has_stop_word(text)
        if word is not None and not (self._goodbye_is_final and self._may_keep_the_call()):
            self._stop("stop_word")

    def closed(self) -> bool:
        return self._closed

    def take_over(self) -> asyncio.Queue[bytes]:
        """A person takes the call (app v4): the AI's voice fades out (the same stop as a barge-in), the AI answers no more until `hand_back`, and the caller's audio (16 kHz PCM) goes to the queue."""
        self.taken_over = True
        self._owner_q = asyncio.Queue(maxsize=250)   # about 5 s of 20 ms frames
        self._owner_down = Resampler(STT_RATE, self.rate)
        self._owner_pending.clear()
        self._q.put_nowait(("text", {"type": "barge_in", "verify": False}))
        log.info("phone_take_over started")
        return self._owner_q

    async def announce(self) -> bool:
        """Speak the short take-over announcement to the caller, when the call session has given the line a way to (TAKEOVER_ANNOUNCE). True when it was spoken."""
        if self.notice_speaker is None or self._closed:
            return False
        try:
            await self.notice_speaker()
        except Exception:  # noqa: BLE001 - a failed announcement never blocks the person
            log.warning("phone_take_over notice_failed")
            return False
        return True

    def hand_back(self) -> None:
        """The person hands the call back: the AI answers the caller's next words."""
        if self.taken_over:
            log.info("phone_take_over ended")
        self.taken_over = False
        self._owner_q = None
        self._owner_pending.clear()

    async def send_owner_audio(self, pcm16: bytes) -> None:
        """The person's microphone (16-bit mono PCM at 16 kHz) to the caller, in the provider's chunks, at the pace it plays."""
        if not self.taken_over or self.start is None or self._closed or self._owner_down is None:
            return
        self._owner_pending += self._owner_down.process(pcm16)
        while len(self._owner_pending) >= self.chunk and not self._closed:
            part = bytes(self._owner_pending[: self.chunk])
            del self._owner_pending[: self.chunk]
            await self._emit(part, keep=False, bed=False)   # the owner's own voice: no bed

    def _heard_s(self) -> float:
        """The caller's audio received so far, in seconds (16 kHz, 16 bit): the clock the kept sound is measured in, so it is the length of AUDIO to keep whatever the pace it arrived at."""
        return self.bytes_in / (STT_RATE * 2)

    def kept_sound_s(self) -> float:
        """3 Dec 2026: how many seconds of the caller's audio the session must KEEP at the end of a turn instead of throwing away what came in while we talked: the caller's sound that was ignored (too short, no word yet)
        but is still going, or as long as a word (STOP_SPEECH_MS) and ended within TAIL_KEEP_S, plus a 300 ms lead-in. 0.0 = nothing to keep. Read once: the sound is the next listen's after this."""
        now = self._heard_s()
        start: float | None = None
        if self._talk_ms and not self._stopped_run and self._run_start is not None:
            start = self._run_start   # still going, however short so far: they may have begun just before our reply ended (28 Dec 2026)
        elif self._ignored_run is not None and now - self._ignored_run[1] <= TAIL_KEEP_S:
            start = self._ignored_run[0]
        self._ignored_run = None
        if start is None:
            return 0.0
        return min(TAIL_MAX_S, now - start + 0.3)

    def _end_sound_run(self) -> None:
        if self._talk_ms >= MIN_SOUND_MS and not self._stopped_run:
            self.interruptions["ignored"] += 1
            if self._talk_ms < self.stop_speech_ms:
                why = f"shorter_than_{self.stop_speech_ms}ms"
            elif only_backchannel(self._caller_text):
                why = "backchannel_words"
            elif self._hang_up_interruptible and self._hang_up_after_audio_end is not None:
                why = "shorter_than_800ms_closing"
            else:
                why = "no_words_arrived"
            if self._talk_ms >= self.stop_speech_ms and self._run_start is not None and why != "backchannel_words":
                before = self._ignored_run
                first = before[0] if before is not None and self._run_start - before[1] <= TAIL_MERGE_S else self._run_start   # one question said in two runs: kept from the first
                self._ignored_run = (first, self._heard_s())   # words-length sound, nobody heard it: the next listen gets it (kept_sound_s)
            log.info("phone_interruption decision=ignored rule=%s speech_ms=%d peak=%d threshold=%d words=%d", why, self._talk_ms, round(self._peak), round(self._barge_threshold), len(_words_of(self._caller_text)))   # a backchannel or a noise: we kept talking
        self._talk_ms, self._gap_ms, self._stopped_run = 0, 0, False
        self._peak = 0.0
        self._caller_text = ""

    async def _fade_out(self) -> int:
        """Stop the voice the way a person does: what the provider had queued is cleared, and the next FADE_MS of the audio the caller was about to hear is sent again with the volume going down to
        silence, cut at a quiet moment between words when there is one in that window. Returns how long the fade is, in ms (0: nothing was playing)."""
        assert self.start is not None   # noqa: S101 - callers check
        now = self._clock()
        if self._faded_at is not None and self.chunks_out == self._faded_at:   # the same interruption told twice: the voice is already stopped and faded, nothing new was sent since
            self._pending.clear()
            return 0
        unplayed = max(0.0, self._play_until - now)
        self._pending.clear()
        await self._wire.send_text(self._p.clear_message(self.start.stream_sid))
        self._clear_sent_at = self._last_clear_at = self._clock()
        self._play_until = self._bed_until = now   # (the clear takes a queued bed piece with it)
        if unplayed < 0.04 or not self._sent:
            self._faded_at = self.chunks_out
            return 0
        at = max(0, len(self._sent) - int(unplayed * self.rate) * 2)
        window = bytes(self._sent[at : at + int(self.rate * 0.25) * 2])
        frame = int(self.rate * 0.02) * 2
        cut = min(len(window), int(self.rate * FADE_MS / 1000) * 2)
        loudness = [rms(window[i : i + frame]) for i in range(0, len(window) - frame + 1, frame)]
        if loudness:
            mean = sum(loudness) / len(loudness)
            for k in range(3, len(loudness)):   # a quiet frame from 60 ms on: the end of a word
                if loudness[k] < 0.2 * mean:
                    cut = min(len(window), (k + 1) * frame)
                    break
        samples = array.array("h")
        samples.frombytes(window[: cut // 2 * 2])
        n = len(samples)
        for i in range(n):
            samples[i] = int(samples[i] * (1.0 - (i + 1) / n))
        tail = pad_to_multiple(samples.tobytes(), self.chunk)
        for i in range(0, len(tail), self.chunk):
            await self._emit(tail[i : i + self.chunk], keep=False, bed=False)   # (what was sent already carries the bed)
        ms = round(n / self.rate * 1000)
        self.fade_ms.append(ms)
        self._faded_at = self.chunks_out
        log.info("phone_interruption fade_ms=%d", ms)
        return ms

    # ---- the Socket the session writes -----------------------------------------------------------------------------------------------------------

    async def send_bytes(self, data: bytes) -> None:
        if self.start is None or self._down is None or self._closed:
            return
        self._pending += self._down.process(data)
        while len(self._pending) >= self.chunk and not self._closed:
            part = bytes(self._pending[: self.chunk])
            del self._pending[: self.chunk]
            await self._emit(part)

    def elapsed(self) -> float:
        """Seconds since the call began, as a transcript line's `t`."""
        return round(self._clock() - self._began, 1)

    def add_turn(self, text: str, *, index: int, t: float) -> None:
        """One whole assistant turn (owner, 7 Nov 2026: never one line per streaming piece, which split Telugu letters): what the caller heard of it. It goes where the turn began, so words the
        caller said over it stay after it."""
        said = space_scripts(speakable.clean(QUESTION_TAG.sub("", text), channel="transcript"))   # (a topic tag the model puts before a question, {q_parent} or any other {label}, is never shown)
        if not said:
            return
        item: dict[str, Any] = {"who": "assistant", "text": said, "t": t}
        self.transcript.insert(min(index, len(self.transcript)), item)
        if self.translator is not None:
            self.translator.submit(item)

    async def send_json(self, message: dict[str, Any]) -> None:
        kind = message.get("type")
        if kind == "audio_stop" and self._closing_wait:
            self._hang_up_cancel = True   # (they spoke over the goodbye after it was sent: hang_up sees it and keeps the call)
        if kind == "audio_stop" and self._hang_up_interruptible and self._hang_up_after_audio_end is not None:
            # the caller spoke over the CLOSING line (12 Nov 2026: the 450 ms rule cleared it mid-sentence and the pending hang-up then closed the line with no goodbye heard): the call is not over, they are talking
            self._hang_up_after_audio_end, self._hang_up_interruptible = None, False
            self.goodbye_interrupted += 1
            log.info("phone_goodbye interrupted=yes hang_up=cancelled")
            if self.on_hang_up_cancelled is not None:
                self.on_hang_up_cancelled()
        if kind == "state":
            self._session_state(str(message.get("state")))
        if kind == "caption" and message.get("final") and str(message.get("text", "")).strip():
            who = "caller" if message.get("who") == "user" else "assistant"
            self.transcript.append({"who": who, "text": space_scripts(str(message["text"]).strip()) if who == "assistant" else str(message["text"]).strip(), "t": round(self._clock() - self._began, 1)})
            if self.translator is not None:
                self.translator.submit(self.transcript[-1])
        elif kind == "audio_stop":
            if self.start is not None and not self._closed:
                await self._fade_out()
            else:
                self._pending.clear()
                self._play_until = 0.0
        elif kind == "audio_end":
            await self.flush()
            if self._transfer_after_audio_end is not None:
                target, self._transfer_after_audio_end = self._transfer_after_audio_end, None
                await self._send_transfer(target)
            if self._hang_up_after_audio_end is not None:
                interruptible = self._hang_up_interruptible
                reason, self._hang_up_after_audio_end, self._hang_up_interruptible = self._hang_up_after_audio_end, None, False
                await self.hang_up(reason, interruptible=interruptible)
        elif kind == "limit" and message.get("fatal"):
            await self.hang_up({"goodbye": "goodbye", "idle": "silence", "session": "longest_call", "daily_limit": "stopped"}.get(str(message.get("reason")), "stopped"))

    async def flush(self) -> None:
        """The voice has finished a turn: send the last part of its audio (silence-padded to a whole chunk) and ask the provider to tell us when it has played it."""
        if self.start is None or self._closed:
            return
        if self._pending:
            chunk = pad_to_multiple(bytes(self._pending), self.chunk)
            self._pending.clear()
            for i in range(0, len(chunk), self.chunk):
                await self._emit(chunk[i : i + self.chunk])
        if self._closed:
            return
        self._seq += 1
        self._mark_sent_at = self._clock()
        self._marks_due[f"turn-{self._seq}"] = (max(self._play_until, self._mark_sent_at), self._mark_sent_at)
        while len(self._marks_due) > 20:
            del self._marks_due[next(iter(self._marks_due))]
        await self._wire.send_text(self._p.mark_message(self.start.stream_sid, f"turn-{self._seq}"))

    async def _emit(self, chunk: bytes, *, keep: bool = True, bed: bool = True) -> None:
        assert self.start is not None   # noqa: S101 - callers check
        if bed and self.ambience is not None:
            chunk = self.ambience.mix_into(chunk)   # the same length in, the same length out: nothing is delayed
        if self._clock() >= self._play_until:
            self._speech_began = self._clock()   # a new stretch of our speech begins now
        ahead = self._play_until - self._clock()
        if ahead > LEAD_S:   # real-time pace: wait until what was sent has (nearly) played
            await self._sleep(ahead - LEAD_S)
            if self._closed:
                return
        self.bytes_out += len(chunk)
        self.chunks_out += 1
        if keep:
            self._sent += chunk
            del self._sent[: max(0, len(self._sent) - int(self.rate * KEEP_SENT_S) * 2)]
        if self.first_out_s is None:
            self.first_out_s = self._clock() - self._began
        now = self._clock()
        self._play_until = max(self._play_until, self._bed_until, now) + len(chunk) / 2 / self.rate   # (behind the one bed piece that may still be queued)
        self._sent_times.append(now)
        await self._wire.send_text(self._p.media_message(self.start.stream_sid, chunk, self.rate))

    @property
    def barge_threshold(self) -> float:
        """How loud a sound on this line has to be to count as the caller (raised from the line's own quiet level)."""
        return self._barge_threshold

    def first_sent_at_or_after(self, moment: float) -> float | None:
        """When the first piece of our audio from `moment` on was handed to the provider (None: none was, or it is too long ago to know). Measurement only."""
        return next((t for t in self._sent_times if t >= moment), None)

    def _note_mark_played(self, name: str) -> None:
        """The provider says a turn has played. Logged: how much later that word came than our own clock expected, which is the way there, the provider's own queue and the way back together.
        Not logged for a turn the caller cut off. Measurement only."""
        due = self._marks_due.pop(name, None)
        if due is not None and self._last_clear_at < due[1]:
            log.info("phone_mark_played mark=%s late_ms=%d", name if name.startswith("turn-") and name[5:].isdigit() else "other", round((self._clock() - due[0]) * 1000))

    async def hang_up(self, reason: str, *, interruptible: bool = False) -> None:
        """We end the call: first let the provider finish playing what we sent (a goodbye cut in half is rude), then close. The last line must have fully played: our own estimate of the playing time, then the provider's own "played"
        word for the last checkpoint (up to `mark_wait_s`, and only when that checkpoint was sent after the last clear), then a short pause (`close_pause_s`). The session's reader sees the close and the session ends."""
        if self._closed:
            return
        self._closing_wait, self._closing_talk_ms, self._closing_gap_ms, self._hang_up_cancel = interruptible, 0, 0, False
        try:
            await self.flush()
            began = self._clock()
            waited = 0.0
            while self._clock() < self._play_until and waited < self.hang_up_wait_s:
                if self._hang_up_cancel:
                    return self._cancel_closing()
                await self._sleep(0.05)
                waited += 0.05
            target = f"turn-{self._seq}"
            heard = target in self._marks_played or self._seq == 0 or self._mark_sent_at <= self._last_clear_at
            marked = 0.0
            while not heard and not self._closed and marked < self.mark_wait_s and waited + marked < self.hang_up_wait_s:
                if self._hang_up_cancel:
                    return self._cancel_closing()
                await self._sleep(0.05)
                marked += 0.05
                heard = target in self._marks_played
            if interruptible:
                paused = 0.0
                while not self._closed and (paused < self.close_pause_s or ((self._closing_talk_ms or self._added_listening) and paused < self.close_pause_s + CLOSING_LISTEN_S)):
                    if self._hang_up_cancel:
                        return self._cancel_closing()   # (they began right after the goodbye: the call goes on)
                    await self._sleep(0.05)
                    paused += 0.05
                if self._hang_up_cancel:
                    return self._cancel_closing()
            elif not self._closed and self.close_pause_s > 0:
                await self._sleep(self.close_pause_s)
        finally:
            self._closing_wait = False
        log.info("phone_hang_up reason=%s waited_ms=%d mark_played=%s pause_ms=%d", reason, round((self._clock() - began) * 1000), "yes" if target in self._marks_played else "no", round(self.close_pause_s * 1000))
        self._finish(reason)

    def hang_up_after_next_turn(self, reason: str, *, interruptible: bool = False) -> None:
        """The next thing the voice finishes saying is the last: when its audio ends we close the line (after it has fully played). `interruptible`: if the caller speaks over that closing line the hang-up is cancelled and the call goes on."""
        self._hang_up_after_audio_end = reason
        self._hang_up_interruptible = interruptible

    # ---- a person's own phone -----------------------------------------------------------------------------------------------------------------------

    def can_transfer(self) -> bool:
        return self._p.transfer_message is not None

    def transfer_after_next_turn(self, number: str) -> None:
        """The next thing the voice finishes saying is the last before the provider is asked to send the call on to this number. The AI is silent from then on, until `transfer_is_over`."""
        self._transfer_after_audio_end = number

    async def _send_transfer(self, number: str) -> None:
        if self._closed or self.start is None or self._p.transfer_message is None:
            self.transfer = "failed"
            return
        waited = 0.0
        while not self._closed and self._clock() < self._play_until and waited < self.hang_up_wait_s:   # the caller hears the sentence to its end
            await self._sleep(0.05)
            waited += 0.05
        target, marked = f"turn-{self._seq}", 0.0
        while not self._closed and target not in self._marks_played and self._mark_sent_at > self._last_clear_at and marked < self.mark_wait_s:   # as at a hang-up: the provider's own "played"
            await self._sleep(0.05)
            marked += 0.05
        if self._closed:   # they hung up during the sentence: nothing was asked for
            return
        self.taken_over = True
        self.transfer, self._transfer_at = "requested", self._clock()
        try:
            await self._wire.send_text(self._p.transfer_message(number))
        except Exception as exc:  # noqa: BLE001 - only the class is logged
            self.transfer = "failed"
            log.warning("phone_transfer failed %s", exc.__class__.__name__)
            return
        log.info("phone_transfer requested provider=%s", self._p.name)

    def transfer_is_over(self) -> None:
        """Nobody took the call from us: the AI may speak again."""
        self._transfer_after_audio_end = None
        self.transfer = "over" if self.transfer == "requested" else self.transfer
        self.taken_over = False

    def _note_after_transfer(self, name: str) -> None:
        """What the provider sends after our request, by name and time only: it is not documented (whether the phone rang, was picked up or was busy). Sound is counted, its first piece and the last count are logged."""
        ms = round((self._clock() - self._transfer_at) * 1000)
        if name == "media":
            self._transfer_media += 1
            if self._transfer_media > 1:
                return
        log.info("phone_transfer_event name=%s after_ms=%d media=%d", name, ms, self._transfer_media)

    def playing(self) -> bool:
        return self._clock() < self._play_until
