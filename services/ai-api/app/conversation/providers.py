"""The real streaming parts of the conversation loop (job natural-voice): Sarvam realtime speech recognition (WebSocket), Sarvam streaming voice (WebSocket), Cartesia Sonic streaming voice (HTTP) and the Anthropic
streaming model (server-sent events). Each takes its key as an argument (the caller reads it from the environment; a key is never logged, never in an error) and speaks the interfaces of types.py.

A provider error is a constant code (`VoiceError`), never the provider's text. Audio and transcripts are never logged here. NOTHING in the tests or in CI imports a real socket: only scripts/voice_latency_live.py and the
explicit bake-off use these classes."""

# ruff: noqa: E501

from __future__ import annotations

import array
import asyncio
import base64
import contextlib
import json
import logging
import random
import re
from collections import deque
from collections.abc import AsyncGenerator, AsyncIterator
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlencode

import httpx
import websockets
from websockets.protocol import State

from app import speakable
from app.borrowed_words import without_hyphens
from app.conversation.endpointing import rms
from app.conversation.parts import Opens, SttEvent
from app.voice.interface import TAGS, VoiceError

log = logging.getLogger(__name__)
_SAFE_REASON = re.compile(r"[A-Za-z0-9 .,:;'\"()_/-]{1,160}")   # a provider's own reason, logged only when it is plain words (never the caller's text)

SARVAM_WS = "wss://api.sarvam.ai"
STT_OPENS = Opens()   # every realtime recogniser connection of this process (Sarvam limits how many an account opens in a minute, and refuses bursts): the second ear of a call gives way to the others
CARTESIA = "https://api.cartesia.ai"
ANTHROPIC = "https://api.anthropic.com/v1/messages"
STT_RATE = 16000
LINE_RATE = 8000


HEARD = {**{tag: code for code, tag in TAGS.items()}, "ur-IN": "hi"}   # the detected language as our code (spoken Urdu is answered as Hindi)


def _sure(value: object) -> float | None:
    """The detector's confidence: a number, or a number written as text (the API reference types it as a string)."""
    try:
        return float(str(value))
    except ValueError:
        return None


def strip_wav_header(chunk: bytes) -> bytes:
    """A streamed WAV may start with a RIFF header; the loop wants bare PCM."""
    if chunk[:4] == b"RIFF" and b"data" in chunk[:64]:
        return chunk[chunk.index(b"data") + 8 :]
    return chunk


V3, V4 = "saaras:v3-realtime", "saaras:v4"
# only for a request that has a spare (today's request has none and keeps the library's own limits):
OPEN_S = 2.0         # to open and to say "session.begin", together: a caller is waiting, and a call asks "are you there?" after 4 s. Measured 26 Dec 2026 from Germany: 0.45 to 0.52 s to open, "session.begin" 0 to 40 ms later
CLOSE_S = 1.0        # for a normal close (measured: 0.15 s), then the connection is cut; after a failure it is cut at once (the library waits up to 10 s for an answer that a silent service never gives)
CLOSED_LOOK_S = 0.25  # how often a quiet connection is looked at: has the service closed it?
BUSY = frozenset({429, 1003})   # refused because too many connections were opened: the spare waits a little, like every new try of a call (0.3 s and up to 0.2 s more)
BUSY_WAIT_S = 0.3
DEAF_S = 2.0         # the caller spoke this long after "session.begin" and the service said nothing at all: it does not hear them (review of 26 Dec 2026: without a limit such a call stayed deaf to its end)
SPEECH_OVER = 2.5    # speech is this many times louder than the line's own quiet level (as app/telephony/line.py has it): a steady noise is none
EMPTY_FINALS = 3     # this many turns in a row with speech in them (EMPTY_SPEECH_S or more) that came back without a word
EMPTY_SPEECH_S = 0.6
SOUND = 300.0        # sound at least this loud may be the caller (an open line is quieter, speech much louder)
QUIET_ENDS = 3       # this many turns in a row that the service ended by itself, without a sound in them, are a failure too: else a call would open connections for ever
FELL_CODES = frozenset({"unreachable", "stt_invalid_request", "stt_invalid_model", "stt_invalid_config", "stt_invalid_subscription_key", "stt_inactivity_timeout", "stt_rate_limit", "stt_error", "stt_deaf", "stt_empty"})
_QUIET = logging.getLogger(__name__ + ".quiet")
_QUIET.setLevel(logging.WARNING)


def hint_query(model: str, hints: tuple[str, ...]) -> dict[str, str]:
    """docs.sarvam.ai, Realtime Streaming, read 26 Dec 2026: `keyterms` (a JSON list) is for saaras:v4 only and refused on saaras:v3-realtime; `prompt` ("optional terminology hint applied to the final transcript") has no such limit."""
    if not hints:
        return {}
    return {"keyterms": json.dumps(hints, ensure_ascii=False, separators=(",", ":"))} if model == V4 else {"prompt": ", ".join(hints)}


@dataclass
class Fell:
    """Shared by the recognisers of one call: the chosen model failed once, the rest of the call is heard by the spare."""

    yes: bool = False
    quiet_ends: int = 0
    empty: int = 0


class _Took:
    """What a request that has a spare took of the caller's sound."""

    def __init__(self, frames: AsyncIterator[bytes]) -> None:
        self._frames = frames
        self.any = False     # some of it (the spare can then hear it only in a new try of the loop, which keeps it)
        self.sound = False   # something loud enough to be a voice
        self.over = False    # all of it: the turn was ended by us
        self.speech = 0.0    # seconds of speech in it (a pause takes a little away again: some clicks over a minute are no sentence)
        self.said = 0.0      # ... the most it came to
        self.since: float | None = None   # when the first of it went out (sound that waited is sent all at once: the service gets its time)
        self.answered = False             # the service said something after "session.begin"
        self._levels: deque[float] = deque(maxlen=150)
        self._tail = 0.0

    def _measure(self, frame: bytes) -> None:
        level, seconds = rms(frame), len(frame) / 2 / STT_RATE
        self.sound = self.sound or level >= SOUND
        self._levels.append(level)
        quiet = sorted(self._levels)[len(self._levels) // 5]
        self._tail = 0.2 if level >= max(SOUND, SPEECH_OVER * quiet) else self._tail - seconds   # (between two syllables it is still speech)
        self.speech = self.speech + seconds if self._tail > 0 else max(0.0, self.speech - seconds / 10)
        self.said = max(self.said, self.speech)
        if self.speech and self.since is None:
            self.since = asyncio.get_running_loop().time()

    @property
    def deaf(self) -> bool:
        return not self.answered and self.since is not None and self.speech >= DEAF_S and asyncio.get_running_loop().time() - self.since >= DEAF_S

    async def frames(self) -> AsyncIterator[bytes]:
        self.any = True
        async for frame in self._frames:
            self._measure(frame)
            yield frame
        self.over = True


def line_sound(pcm: bytes) -> bytes:
    """The caller's A-law bytes as the telephone line sent them (8 kHz), from the 16 kHz sound of app/telephony/line.py: that is made by putting one sample between each two, so every second sample is still the line's own.
    Only for sound that came from an 8 kHz line."""
    from app.telephony.voicelink import pcm_to_alaw

    samples = array.array("h", pcm[: len(pcm) // 2 * 2])
    return pcm_to_alaw(samples[::2].tobytes())


def _cut(ws: Any) -> None:
    """End a connection without waiting for the other side."""
    transport = getattr(ws, "transport", None)
    if transport is not None:
        transport.abort()


async def _next(incoming: AsyncIterator[Any], ws: Any, took: _Took) -> Any:
    """The next message. A service that has said it closes, and then does not end the connection, is not waited for (the library waits until the line itself ends), and neither is one that says nothing while the caller speaks."""
    task = asyncio.ensure_future(anext(incoming))
    try:
        while not (await asyncio.wait({task}, timeout=CLOSED_LOOK_S))[0]:
            if getattr(ws, "state", None) is State.CLOSING:
                _cut(ws)
            elif took.deaf:
                raise VoiceError("stt_deaf")
        return task.result()
    finally:
        if not task.done():
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await task


class SarvamRealtimeStt:
    """saaras:v3-realtime / saaras:v4 over `GET /speech-to-text-realtime/ws` (docs.sarvam.ai, Realtime Streaming): 16 kHz linear16 in, `vad.speech_start`, `vad.speech_end`, `transcript.partial`, `transcript.final` out."""

    sample_rate = STT_RATE

    def __init__(self, key: str, *, language: str = "te", model: str = "saaras:v3-realtime", stream_type: str = "fast", silence_ms: int = 350, min_speech_ms: int = 150, mode: str | None = None, end: bool = False, counted: bool = False, hints: tuple[str, ...] = (), spare: str | None = None, fell: Fell | None = None, line: bool = False, spare_mode: str | None = None) -> None:
        self._hints = hints   # the words of the business (app/telephony/word_hints.py); () = none are sent
        self._line = line   # a call over an 8 kHz telephone line: the sound goes as the line sent it (8 kHz A-law), the spare gets 16 kHz as today
        self._spare_mode = spare_mode if spare_mode is not None else mode   # what the spare writes, where that is another mode than the one asked for first
        self._spare = spare if spare is not None and (spare != model or self._hints or line or self._spare_mode != mode) else None   # the model a call goes on with, at 16 kHz and without the words, when the one above cannot be used; None: no other way, a failure is a failure
        self.fell = fell if fell is not None else Fell()
        self._counted = counted   # already in STT_OPENS (the second ear asks there before it opens)
        self.close_code: int | None = None   # how the last connection was closed by the service, a number only
        self._end = end   # when the frames end, say so: the words so far are finished at once and not after the pause (the second ear of a call)
        self._key, self._language, self._model, self._stream_type, self._silence_ms, self._min_speech_ms = key, language, model, stream_type, silence_ms, min_speech_ms
        self._mode = mode   # what the final transcript is: transcribe (default), verbatim, translit, codemix ("translate" would turn the owner's Telugu into English, which is never wanted)

    def __repr__(self) -> str:
        return f"SarvamRealtimeStt(model={self._model})"

    def set_silence_ms(self, ms: int) -> None:
        """The quiet that ends a turn, for the NEXT turn (the speaker's own pause, learned in the session)."""
        self._silence_ms = int(ms)

    async def events(self, frames: AsyncIterator[bytes]) -> AsyncIterator[SttEvent]:
        """One turn. With a spare model: the first failure of the chosen one, whatever it is, puts the rest of the call on the spare. Before the service has said "session.begin" nothing of the caller's sound is taken, so the same turn is
        heard by the spare at once; after that the turn fails as before, and the loop's new try (pipeline._listen_once, which kept the sound) is heard by the spare."""
        if self._spare is not None and not self.fell.yes:
            took = _Took(frames)
            try:
                async with contextlib.aclosing(self._connection(took.frames(), self._model, self._hints, self._mode, took=took, line=self._line)) as events:
                    async for ev in events:
                        yield ev
                return
            except VoiceError as err:
                self._fall(err.code, took)
                if took.any:
                    raise
            await self._spare_may_open()
        spare = self._spare if self.fell.yes else None
        async with contextlib.aclosing(self._connection(frames, spare or self._model, () if spare else self._hints, self._spare_mode if spare else self._mode, line=self._line and not spare)) as events:
            async for ev in events:
                yield ev

    def _fall(self, code: str, took: _Took) -> None:
        if not self.fell.yes:
            self.fell.yes = True
            log.warning("stt_fell_back hints=%d in_turn=%d code=%s", bool(self._hints), took.any, code if code in FELL_CODES else "other")   # never the service's own words: they could repeat ours

    async def _spare_may_open(self) -> None:
        """The spare is one more connection of this process, a moment after the one that failed."""
        if self.close_code in BUSY:
            await asyncio.sleep(BUSY_WAIT_S + random.uniform(0.0, 0.2))  # noqa: S311 - calls refused in the same moment must not all come back in the same moment
        if not self._counted:
            return   # (_connection counts it; a call's own recogniser gives way to nobody)
        from app.telephony.language_ear import GIVE_WAY_S, OPENS_A_MINUTE, OPENS_APART_S

        clock = asyncio.get_running_loop().time
        until = clock() + GIVE_WAY_S
        while (wait := STT_OPENS.take(OPENS_APART_S, OPENS_A_MINUTE)) > 0:   # the second ear asks for each connection (language_ear.LanguageEar._may_open): for this one too
            if clock() + wait > until:
                raise VoiceError("unreachable")
            await asyncio.sleep(wait)

    def _ended_early(self, took: _Took, spoke: bool) -> None:
        """The service ended the turn by itself and gave no words. With a sound of the caller in it that is a failure (else those words are lost, and those of every later turn); without one it is only a quiet turn."""
        if took.over:
            return   # we said the sound was over
        self.fell.quiet_ends += 1
        if spoke or took.sound or self.fell.quiet_ends >= QUIET_ENDS:
            raise VoiceError("unreachable")

    async def _connection(self, frames: AsyncIterator[bytes], model: str, hints: tuple[str, ...], mode: str | None, *, took: _Took | None = None, line: bool = False) -> AsyncGenerator[SttEvent, None]:
        """One connection. With `took` (the request that has a spare) it must open and say "session.begin" within OPEN_S (a refused word list is an "error" in its place), only then the sound is sent, and closing never keeps a caller waiting."""
        loop = asyncio.get_running_loop()
        until = loop.time() + OPEN_S
        query = urlencode({"language_code": "auto" if self._language == "auto" else TAGS.get(self._language, "unknown"), "model": model, "stream_type": self._stream_type, "silence_duration_ms": self._silence_ms, "min_speech_duration_ms": self._min_speech_ms, "sample_rate": LINE_RATE if line else STT_RATE, **({"mode": mode} if mode else {}), **hint_query(model, hints), "encoding": "alaw" if line else "linear16"})
        self.close_code = None
        if not self._counted:
            STT_OPENS.note()
        more: dict[str, Any] = {"open_timeout": OPEN_S, "close_timeout": CLOSE_S} if took is not None else {}
        if hints:
            more["logger"] = _QUIET   # (at the debug level the library writes the address, with the words in it)
        try:
            async with websockets.connect(f"{SARVAM_WS}/speech-to-text-realtime/ws?{query}", additional_headers={"api-subscription-key": self._key}, max_size=None, **more) as ws:

                async def send() -> None:
                    async for frame in frames:
                        await ws.send(json.dumps({"event": "audio_input", "audio": base64.b64encode(line_sound(frame) if line else frame).decode()}))
                    if self._end:
                        await ws.send(json.dumps({"event": "end"}))

                sender: asyncio.Future[None] | None = None if took is not None else asyncio.ensure_future(send())
                told: Any = None
                spoke = False
                incoming = aiter(ws)
                try:
                    while True:
                        try:
                            if took is None:
                                raw = await anext(incoming)
                            else:
                                raw = await asyncio.wait_for(_next(incoming, ws, took), None if sender is not None else max(0.0, until - loop.time()))
                        except StopAsyncIteration:
                            if sender is None:   # closed before it began
                                raise VoiceError("unreachable") from None
                            if took is not None:
                                self._ended_early(took, spoke)
                            return
                        try:
                            msg = json.loads(raw)
                        except ValueError:
                            if took is None:
                                raise
                            raise VoiceError("unreachable") from None
                        name = msg.get("event") or msg.get("type") or ""
                        text = str(msg.get("text") or (msg.get("data") or {}).get("text") or "")
                        text = without_hyphens(text)
                        if took is not None and sender is not None:
                            took.answered = True
                        spoke = spoke or name in ("vad.speech_start", "transcript.partial")
                        if name == "vad.speech_start":
                            yield SttEvent("speech_start")
                        elif name == "vad.speech_end":
                            yield SttEvent("speech_end")
                        elif name == "transcript.partial":
                            yield SttEvent("partial", text)
                        elif name == "transcript.final":
                            self.fell.quiet_ends = 0
                            if took is not None and (text.strip() or took.said >= EMPTY_SPEECH_S):
                                self.fell.empty = 0 if text.strip() else self.fell.empty + 1
                                if self.fell.empty >= EMPTY_FINALS:
                                    raise VoiceError("stt_empty")
                            yield SttEvent("final", text, HEARD.get(str(msg.get("language") or "")), _sure(msg.get("language_confidence")))   # (both only with language_code=auto)
                            return
                        elif name == "session.end":
                            if took is not None:
                                self._ended_early(took, spoke)
                            return
                        elif name == "error":
                            told = msg.get("status_code")
                            raise VoiceError(f"stt_{msg.get('code', 'error')}")
                        if sender is None:
                            sender = asyncio.ensure_future(send())
                except (VoiceError, OSError, websockets.WebSocketException) as err:
                    if took is not None:   # before the connection is closed: whoever stops waiting for that must find the spare
                        self._fall(err.code if isinstance(err, VoiceError) else "unreachable", took)
                        _cut(ws)
                    raise
                finally:
                    if took is not None:
                        loop.call_later(CLOSE_S, _cut, ws)   # (nothing happens when it is closed by then)
                    self.close_code = getattr(ws, "close_code", None) or (told if isinstance(told, int) else None)
                    if sender is not None:
                        sender.cancel()
                        with contextlib.suppress(asyncio.CancelledError, Exception):
                            await sender
        except (OSError, websockets.WebSocketException) as err:
            refused = getattr(getattr(err, "response", None), "status_code", None)   # (refused before it was open)
            self.close_code = self.close_code or (refused if isinstance(refused, int) else None)
            raise VoiceError("unreachable") from None


# TELUGU as it is spoken live. The owner's ear, 1 Dec 2026, on a test of the same lines at three expression levels: Kavitha B and C good, Tarun B good. The default (friendly) delivery is exactly B: pace 1.0
# (the engine's own base pace of 1.05 comes back to 1.0), pitch -0.05, temperature 0.5 (it was 0.75 for a few hours, and the engine's 0.6 before). A speaking style other than friendly keeps its own values,
# and the workspace's speed still applies on top. Pitch is a Bulbul v4 control.
TE_PACE = 1.0 / 1.05
TE_TEMPERATURE = 0.5
TE_PITCH = -0.05


CLOSING_PACE = 0.95   # the owner's sample 4 (21 Dec 2026): the closing line a little slower than the rest of the call


def closing_pace(text: str) -> float:
    """The speed of ONE line, on top of the voice's own: slightly slower for a line that is only our closing thank-you ("సరే అండి, thank you."), 1.0 for every other. Cartesia takes a speed with each request; Sarvam sets its pace when the
    connection opens, and that is done before the words are known, so its voices keep their pace."""
    from app.telephony.closing import thanks_only

    return CLOSING_PACE if thanks_only(text) else 1.0


class SarvamStreamTts:
    """Bulbul v3 / v4 Flash over `/text-to-speech/ws`. `prewarm()` opens and configures the connection while the model is still thinking; the next `stream()` uses it. No in-band cancel exists, so an interrupted
    piece is stopped by closing the socket (the docs' own barge-in recipe)."""

    sample_rate = 24000

    def __init__(self, key: str, *, speaker: str, language: str = "te", model: str = "bulbul:v4-flash", pace: float = 1.05, min_buffer: int = 30) -> None:
        self._key, self._model, self._speaker, self._pace, self._min_buffer, self._language = key, model, speaker, pace, min_buffer, language
        self._base_pace = pace
        self._speed = 1.0
        self._style: dict[str, Any] = {}
        self._warm: websockets.ClientConnection | None = None
        self._warm_language = ""

    def set_pace(self, speed: float) -> None:
        """The workspace's speaking speed (1.0 = normal) on top of this engine's own base pace; Bulbul takes 0.5 to 2.0. A connection that is already open keeps its pace until it is opened again."""
        self._speed = speed
        self._pace = round(max(0.5, min(2.0, self._base_pace * speed * self._style.get("pace", 1.0))), 2)

    def set_style(self, settings: dict[str, Any]) -> None:
        """The speaking style's voice settings (app/conversation/style_voice.py): pace (a factor), pitch, loudness, temperature. Empty = the engine's own sound. Applies to the next connection."""
        self._style = dict(settings)
        self._pace = round(max(0.5, min(2.0, self._base_pace * self._speed * self._style.get("pace", 1.0))), 2)

    def __repr__(self) -> str:
        return f"SarvamStreamTts(model={self._model})"

    def voice_settings(self, language: str) -> dict[str, Any]:
        """pace and (where there is one) pitch / loudness / temperature, as sent for this language."""
        own = {k: v for k, v in self._style.items() if k in ("pitch", "loudness", "temperature")}
        if language != "te":
            return {"pace": self._pace, **own}
        friendly = {"pitch": TE_PITCH} if not self._style and "v4" in self._model else {}   # no style of its own: the friendly delivery
        return {"temperature": TE_TEMPERATURE, **friendly, **own, "pace": round(max(0.5, min(2.0, self._pace * TE_PACE)), 2)}

    async def _open(self, language: str) -> websockets.ClientConnection:
        ws = await websockets.connect(f"{SARVAM_WS}/text-to-speech/ws?{urlencode({'model': self._model, 'send_completion_event': 'true'})}", additional_headers={"api-subscription-key": self._key}, max_size=None)
        await ws.send(json.dumps({"type": "config", "data": {"speaker": self._speaker, "target_language_code": TAGS.get(language, "en-IN"), "language_code": TAGS.get(language, "en-IN"), **self.voice_settings(language), "min_buffer_size": self._min_buffer, "max_chunk_length": 150, "output_audio_codec": "linear16", "speech_sample_rate": self.sample_rate}}))
        return ws

    async def prewarm(self) -> None:
        if self._warm is None:
            with contextlib.suppress(OSError, websockets.WebSocketException):
                self._warm, self._warm_language = await self._open(self._language), self._language

    async def stream(self, text: str, language: str) -> AsyncIterator[bytes]:
        text = speakable.clean(text, channel="tts")
        if not text:
            return
        ws, self._warm = (self._warm, None) if self._warm is not None and self._warm_language == language else (None, self._warm)
        try:
            ws = ws or await self._open(language)
            await ws.send(json.dumps({"type": "text", "data": {"text": text}}))
            await ws.send(json.dumps({"type": "flush"}))
            async for raw in ws:
                msg = json.loads(raw)
                kind = msg.get("type")
                if kind == "audio":
                    chunk = strip_wav_header(base64.b64decode(msg["data"]["audio"]))
                    if chunk:
                        yield chunk
                elif kind == "event" and (msg.get("data") or {}).get("event_type") == "final":
                    return
                elif kind == "error":
                    raise VoiceError("tts_error")
        except (OSError, websockets.WebSocketException):
            raise VoiceError("unreachable") from None
        finally:
            if ws is not None:
                with contextlib.suppress(Exception):
                    await ws.close()


class CartesiaStreamTts:
    """Cartesia Sonic over HTTP: `POST /tts/bytes` streamed (raw 16-bit PCM). One HTTP/2-capable client is kept, so the connection is already open when the first clause arrives."""

    sample_rate = 24000

    def __init__(self, key: str, *, voice_id: str, model: str = "sonic-3.6", client: httpx.AsyncClient | None = None) -> None:
        self._key, self._voice_id, self._model = key, voice_id, model
        self._speed = 1.0
        self._style: dict[str, Any] = {}
        self._client = client or httpx.AsyncClient(timeout=httpx.Timeout(30.0, connect=10.0))

    def set_pace(self, speed: float) -> None:
        """The workspace's speaking speed (1.0 = the voice's own). Only a speed other than 1.0 is sent (`generation_config.speed`), so a workspace that never changed it speaks exactly as before."""
        self._speed = max(0.6, min(1.5, speed))

    def set_style(self, settings: dict[str, Any]) -> None:
        """The speaking style's voice settings (app/conversation/style_voice.py): speed (a factor), volume, emotion (English only). Empty = the voice's own sound."""
        self._style = dict(settings)

    def __repr__(self) -> str:
        return f"CartesiaStreamTts(model={self._model})"

    async def prewarm(self) -> None:
        with contextlib.suppress(httpx.HTTPError):
            await self._client.head(CARTESIA)  # opens the TLS connection

    async def _log_refusal(self, resp: httpx.Response, text: str, language: str) -> None:
        """Why Cartesia said no (15 Nov 2026: a bare http_400 hid "transcript is empty or only punctuation"): its reason when it is plain words, and the SHAPE of the text (lengths and character classes), never the text."""
        reason = "unreadable"
        with contextlib.suppress(Exception):
            await resp.aread()
            raw = resp.json()
            said = str(raw.get("error") or raw.get("message") or "") if isinstance(raw, dict) else ""
            if _SAFE_REASON.fullmatch(said):
                reason = said
        log.warning("cartesia_refused status=%d model=%s language=%s chars=%d letters=%d telugu=%d latin=%d digits=%d reason=%s", resp.status_code, self._model, language, len(text),
                    sum(c.isalpha() for c in text), sum("\u0c00" <= c <= "\u0c7f" for c in text), sum(c.isascii() and c.isalpha() for c in text), sum(c.isdigit() for c in text), reason)

    async def stream(self, text: str, language: str) -> AsyncIterator[bytes]:
        text = speakable.clean(text, channel="tts")
        if not text:
            return
        body = {"model_id": self._model, "transcript": text, "voice": {"mode": "id", "id": self._voice_id}, "language": language, "output_format": {"container": "raw", "encoding": "pcm_s16le", "sample_rate": self.sample_rate}}
        speed = max(0.6, min(1.5, self._speed * self._style.get("speed", 1.0) * closing_pace(text)))
        config: dict[str, Any] = {}
        if abs(speed - 1.0) > 0.001:
            config["speed"] = round(speed, 2)
        if "volume" in self._style:
            config["volume"] = self._style["volume"]
        if self._style.get("emotion") and language == "en":   # emotion is documented for English only
            config["emotion"] = self._style["emotion"]
        if config:
            body["generation_config"] = config
        try:
            async with self._client.stream("POST", f"{CARTESIA}/tts/bytes", headers={"X-API-Key": self._key, "Cartesia-Version": "2025-04-16"}, json=body) as resp:
                if resp.status_code != 200:
                    await self._log_refusal(resp, text, language)
                    raise VoiceError(f"http_{resp.status_code}")
                carry = b""
                async for chunk in resp.aiter_bytes():
                    data = carry + chunk
                    carry = data[len(data) // 2 * 2 :]
                    if len(data) >= 2:
                        yield data[: len(data) // 2 * 2]
        except httpx.HTTPError:
            raise VoiceError("unreachable") from None


# A phone or Live-talk reply is kept short by the prompt, not by this cap: the cap only stops a runaway. Kannada costs about ten tokens a word (Telugu about five), so the old cap of 160 cut an ordinary
# 16-word Kannada reply in the middle of a word (found by the persona eval, 9 Nov 2026).
REPLY_MAX_TOKENS = 400


def _price_equivalent_input(usage: dict[str, Any]) -> int:
    """Input tokens in the ledger's one unit: what the request cost, as if all at the plain input price. Tokens read from the cache cost a tenth, tokens written to it a quarter more."""
    plain = _tokens(usage.get("input_tokens"))
    read = _tokens(usage.get("cache_read_input_tokens"))
    wrote = _tokens(usage.get("cache_creation_input_tokens"))
    return plain + round(read * 0.1) + round(wrote * 1.25)


def _tokens(value: object) -> int:
    """A token count from a provider's `usage`: a whole number of zero or more; anything else is 0."""
    return value if isinstance(value, int) and not isinstance(value, bool) and value > 0 else 0


class AnthropicStream:
    """The streaming model: `POST /v1/messages` with `stream: true`, server-sent events; yields the text pieces. Short replies only (`max_tokens`), the prompt carries the spoken-style rules."""

    def __init__(self, key: str, *, max_tokens: int = 160, client: httpx.AsyncClient | None = None) -> None:
        self._key, self._max_tokens = key, max_tokens
        self._client = client or httpx.AsyncClient(timeout=httpx.Timeout(30.0, connect=10.0))
        self._thinking_form: dict[str, str] = {}  # model -> the form of "do not think" it accepted (learned once, so no failed request is repeated)
        # the tokens the provider REPORTED for the requests of this client (its own `usage` in the stream's events); the phone call reads them at its end for the provider usage ledger (app/ops/usage.py)
        self.input_tokens = 0
        self.output_tokens = 0

    def __repr__(self) -> str:
        return "AnthropicStream()"

    async def warm(self) -> None:
        """Open the connection before the first turn (a new TLS connection is 300 ms or more from India)."""
        with contextlib.suppress(httpx.HTTPError):
            await self._client.head("https://api.anthropic.com")

    async def stream(self, system: str, messages: list[dict[str, str]], model: str) -> AsyncIterator[str]:
        # these models "think" before they answer unless told not to, and the thinking is the first second of the wait; some want `between_tools` instead of `disabled`
        forms = [self._thinking_form[model]] if model in self._thinking_form else ["disabled", "between_tools"]
        for form in forms:
            thinking = {"type": form}
            # the system prompt is the same on every turn of a call: cached (measured 24 Nov 2026: 4,550 of 4,691 tokens read from the cache, the first token no slower)
            cached_system = [{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}]
            body = {"model": model, "max_tokens": self._max_tokens, "system": cached_system, "messages": messages, "stream": True, "thinking": thinking}
            try:
                async with self._client.stream("POST", ANTHROPIC, headers={"x-api-key": self._key, "anthropic-version": "2023-06-01"}, json=body) as resp:
                    if resp.status_code == 400 and form == "disabled" and b"between_tools" in await resp.aread():
                        continue
                    if resp.status_code != 200:
                        raise VoiceError(f"llm_http_{resp.status_code}")
                    self._thinking_form[model] = form
                    seen_in = seen_out = 0
                    try:
                        async for line in resp.aiter_lines():
                            if not line.startswith("data:"):
                                continue
                            event = json.loads(line[5:].strip() or "{}")
                            kind = event.get("type")
                            if kind == "content_block_delta" and (event.get("delta") or {}).get("type") == "text_delta":
                                yield str(event["delta"]["text"])
                            elif kind == "message_start":   # the input tokens of the request (and the first count of the output)
                                usage = (event.get("message") or {}).get("usage") or {}
                                seen_in, seen_out = _price_equivalent_input(usage), _tokens(usage.get("output_tokens"))
                            elif kind == "message_delta":   # the output tokens so far (a running total)
                                seen_out = max(seen_out, _tokens((event.get("usage") or {}).get("output_tokens")))
                    finally:   # also when the caller spoke over the reply and the stream was closed early: the provider bills what it produced
                        self.input_tokens += seen_in
                        self.output_tokens += seen_out
                    return
            except httpx.HTTPError:
                raise VoiceError("unreachable") from None


class SarvamChatStream:
    """Sarvam's hosted model (India) over `POST /v1/chat/completions`, streamed (OpenAI-shaped events). Its first token came in about 500 ms from this Mac, 200 ms before the Anthropic one; which model answers a job is
    a deployment setting (ADR 0102), this class only makes the Sarvam one usable in the streaming loop."""

    def __init__(self, key: str, *, max_tokens: int = 160, client: httpx.AsyncClient | None = None) -> None:
        self._key, self._max_tokens = key, max_tokens
        self._client = client or httpx.AsyncClient(timeout=httpx.Timeout(30.0, connect=10.0))

    def __repr__(self) -> str:
        return "SarvamChatStream()"

    async def warm(self) -> None:
        with contextlib.suppress(httpx.HTTPError):
            await self._client.head("https://api.sarvam.ai")

    async def stream(self, system: str, messages: list[dict[str, str]], model: str) -> AsyncIterator[str]:
        body = {"model": model, "messages": [{"role": "system", "content": system}, *messages], "stream": True, "max_tokens": self._max_tokens, "reasoning_effort": None}  # no reasoning pass before the answer
        try:
            async with self._client.stream("POST", "https://api.sarvam.ai/v1/chat/completions", headers={"api-subscription-key": self._key}, json=body) as resp:
                if resp.status_code != 200:
                    raise VoiceError(f"llm_http_{resp.status_code}")
                async for line in resp.aiter_lines():
                    if not line.startswith("data:") or "[DONE]" in line:
                        continue
                    choice = (json.loads(line[5:].strip() or "{}").get("choices") or [{}])[0]
                    piece = (choice.get("delta") or {}).get("content")
                    if piece:
                        yield str(piece)
        except httpx.HTTPError:
            raise VoiceError("unreachable") from None
