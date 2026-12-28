"""One browser voice session (job DV): the browser's microphone in, the assistant's voice out, over one WebSocket. The socket is an interface (`Socket`), so everything here runs in tests with no network.

It drives the SAME `Conversation` as the phone loop (natural-voice, #153): streamed speech recognition -> the tiers of llm.py -> the first clause to the voice at once -> streamed audio. This file adds only what the browser needs:
the protocol (docs: ~/Desktop/stack19-jobs/contract-browser-voice.md), captions, the caps, the barge-in message, and the usage line. Messages carry ids, states and numbers; the log never carries audio or words."""

# ruff: noqa: E501

from __future__ import annotations

import asyncio
import logging
import time
import uuid
from collections.abc import Callable
from contextlib import suppress
from dataclasses import dataclass, replace
from typing import Any, Literal, Protocol

from app.assistant.language import detect_owner_language
from app.browser_voice.audio import IN_RATE, OUT_RATE, PREROLL_S, BrowserPlayout, FrameBus
from app.browser_voice.limits import Ledger, Limits, Usage, log_usage, usage_lines
from app.conversation import audio_turn, speaker
from app.conversation.endpointing import endpoint_ms
from app.conversation.fillers import FillerBank
from app.conversation.parts import (
    Session,
    StreamingLlm,
    StreamingStt,
    StreamingTts,
    SttEvent,
    TurnTimings,
)
from app.conversation.pipeline import Conversation
from app.conversation.router import Tier
from app.conversation.turntaking import (
    CHECK_IN,
    GOODBYE_QUIET,
    GOODBYE_REPLY,
    RESUME_AFTER_MS,
    STOP_WORDS,
    Interruption,
    PauseModel,
    _tokens,
    classify_interruption,
    foreign_to_pin,
    is_goodbye,
    silence_action,
    soft_warning_due,
    stop_word_heard,
)
from app.conversation.voices import SPEAKS_INSTEAD
from app.logging_safety import one_line
from app.ops.usage import UsageRecorder, record_best_effort
from app.talk_training.follow_up import FollowUp
from app.turns.intent import (
    Intent,
    classify,
    is_about_assistant,
    is_identity_question,
    is_yes_no,
    normalise,
)
from app.turns.intent import Kind as TurnKind
from app.turns.lead_finder import is_answer as lf_is_answer
from app.turns.message_when import asked, wants_send_now
from app.turns.support import is_support_request
from app.turns.words import about_words
from app.voice.interface import VoiceError

log = logging.getLogger("app.browser_voice")

LANGUAGES = ("te", "en", "hi", "kn", "ta", "ml", "mr")
START_WITHIN_S = 10.0
MODES = ("live", "dictate")
LIVE_IDLE_S = 30.0   # live talk: no speech for this long and the session ends (`limit` idle); it listens again after every reply until then
CHECK_IN_VOICE_S = 2.0   # live talk: no "are you there?" while somebody was heard this recently (the recogniser can be silent through a long sentence)
CHECK_IN_WORDS_WAIT_S = 15.0   # ... nor while the final words of what they said are on their way, at most this long (a noise may never get any words)
DICTATE_MAX_S = 60.0   # dictate: words only; the whole session never runs longer than this
DICTATE_SILENCE_S = 4.0   # dictate: this long without a sound after a final transcript ends it (`limit` idle)
MAX_STT_FAILURES = 3
FLUSH_EVERY_S = 15.0
TRANSCRIPT_EVERY_S = 0.25   # an interim transcript at most this often (the newest of the recogniser's partials)
_NO_WORDS = frozenset({"no", "nope", "n", "cancel", "don't", "dont", "stop", "kaadu", "nahi", "nahin", "illa", "కాదు", "వద్దు", "नहीं", "नही", "मत", "ಇಲ್ಲ", "ಬೇಡ", "नको", "नाही"})
SAID = {
    "yes": {"en": "Okay, I will go ahead.", "te": "సరే, కొనసాగిస్తాను.", "hi": "ठीक है, मैं आगे बढ़ता हूँ।", "kn": "ಸರಿ, ಮುಂದುವರಿಯುತ್ತೇನೆ.", "ta": "சரி, தொடர்கிறேன்.", "ml": "ശരി, തുടരാം.", "mr": "ठीक आहे, मी पुढे जातो."},
    "no": {"en": "Okay, I will not do it.", "te": "సరే, చేయను.", "hi": "ठीक है, मैं नहीं करूँगा।", "kn": "ಸರಿ, ಮಾಡುವುದಿಲ್ಲ.", "ta": "சரி, செய்யமாட்டேன்.", "ml": "ശരി, ചെയ്യില്ല.", "mr": "ठीक आहे, मी ते करणार नाही."},
}
SAID_CHANGE = {   # the owner tapped "Change" on a plan: the plan is dropped, the assistant asks what to change and listens
    "en": "Okay. What would you like to change?",
    "te": "సరే. ఏమి మార్చాలి?",
    "hi": "ठीक है। क्या बदलना है?",
    "kn": "ಸರಿ. ಏನನ್ನು ಬದಲಾಯಿಸಬೇಕು?",
    "ta": "சரி. என்ன மாற்ற வேண்டும்?",
    "ml": "ശരി. എന്താണ് മാറ്റേണ്ടത്?",
    "mr": "ठीक आहे. काय बदलायचे आहे?",
}
Kind = Literal["text", "bytes", "close"]


class Socket(Protocol):
    async def send_json(self, message: dict[str, Any]) -> None: ...
    async def send_bytes(self, data: bytes) -> None: ...
    async def receive(self) -> tuple[Kind, Any]: ...


@dataclass
class Parts:
    """What the route builds from settings and the workspace; tests pass fakes."""

    stt_for: Callable[[str], StreamingStt]
    tts: StreamingTts
    llm: StreamingLlm
    system_for: Callable[[str], str]
    greeting_for: Callable[[str], str | None]
    models: dict[str, str]
    voice_for: Callable[[str], str] = lambda language: ""  # the catalogue voice id that speaks in a language (the filler bank is keyed by it)
    voice_name: Callable[[str], str] = lambda language: ""  # its name for the screen ("Ramya")
    refresh: Callable[[], None] | None = None   # reads the workspace's voice settings again (called at the start of every turn, so a change in Settings speaks from the next turn)
    fillers: FillerBank | None = None
    follow_up: FollowUp | None = None   # who the assistant says will follow up (app/talk_training/follow_up.py); None: the team
    background: dict[str, object] | None = None   # a rehearsal: the call's background for the browser to loop (app/telephony/ambience.py browser_bed); None: no background
    # job EA: the owner's yes or no to a plan the assistant proposed -> {action_id, status, task}; raises ApiError (mfa_required, action_expired, ...). None: the socket cannot confirm.
    confirm: Callable[..., dict[str, Any]] | None = None
    # live talk is one thread with the typed chat: every turn goes through the written chat's turn (router, history, storage) instead of the voice's own fast model
    one_thread: bool = False
    # casual turns (small talk, general help) go to the fast tier, which writes into the same thread; business questions and actions keep the written chat's turn
    fast_smalltalk: bool = False
    # the language pill (owner, 31 Oct 2026): None = auto (the session follows the caller's own language); a language = PINNED: the recogniser, the reply, the voice and the fillers stay in it
    pinned_language: Callable[[], str | None] = lambda: None
    set_pin: Callable[[str | None], None] = lambda language: None
    # a phone call and its rehearsal only: (the call's language) -> the second ear that hears which language the caller speaks (app/telephony/language_ear.py); None: off
    language_ear: Callable[[str], Any] | None = None
    # STT_PHONE_REQUEST: the recogniser of a call over an 8 kHz telephone line, in place of `stt_for` (run_call); None: the same as everywhere
    line_stt_for: Callable[[str], StreamingStt] | None = None
    conversation_id: str | None = None   # the thread (sent to the browser in `ready`)
    # the opening line already spoken (app/telephony/greeting_audio.py): (language, text) -> 16-bit PCM at the voice's rate, or None. A phone call plays it the moment it is admitted.
    greeting_audio: Callable[[str, str], bytes | None] | None = None
    # keeps the greeting a call has just spoken, for the next call: (language, text, pcm, rate=, engine=) -> kept?
    greeting_keep: Callable[..., bool] | None = None


class CountingTts:
    """Counts the characters sent to each voice engine (for the cap and the usage line); everything else passes through to the real voice."""

    def __init__(self, inner: StreamingTts, usage: Usage, on_chars: Callable[[int], None]) -> None:
        self._inner, self._usage, self._on_chars = inner, usage, on_chars
        self.sample_rate = inner.sample_rate

    def __getattr__(self, name: str) -> Any:
        return getattr(self._inner, name)

    async def prewarm(self) -> None:
        await self._inner.prewarm()

    async def stream(self, text: str, language: str):  # type: ignore[no-untyped-def]
        counted = False
        async for chunk in self._inner.stream(text, language):
            if not counted:
                counted = True
                self._count(text)
            yield chunk
        if not counted:
            self._count(text)  # asked and answered with nothing: the provider still saw the characters

    def _count(self, text: str) -> None:
        engine = str(getattr(self._inner, "served_engine", "") or "unknown")
        self._usage.tts_chars[engine] += len(text)
        self._on_chars(len(text))


class VoiceSession:
    def __init__(
        self,
        socket: Socket,
        parts: Parts,
        *,
        tenant_id: uuid.UUID,
        user_id: uuid.UUID,
        language: str,
        limits: Limits,
        ledger: Ledger,
        usage: Usage,
        token: str = "",
        mode: str = "live",
        idle_s: float | None = None,
        clock: Callable[[], float] = time.monotonic,
        usage_recorder: UsageRecorder | None = None,
    ) -> None:
        self.socket, self.parts, self.tenant_id, self.user_id = socket, parts, tenant_id, user_id
        self.limits, self.ledger, self.usage, self.clock = limits, ledger, usage, clock
        self._recorder = usage_recorder   # the per-provider usage ledger (best effort, never breaks the end of a session)
        self._token = token  # the member's own token, to write the day's numbers back (empty: memory only)
        self.mode = mode if mode in MODES else "live"
        self.idle_s = LIVE_IDLE_S if idle_s is None else idle_s
        self._last_sound = clock()   # dictate: the last time the recogniser heard anything
        self.session_id = uuid.uuid4()
        self.bus = FrameBus(clock)
        self._speaking_sent = False   # the screen was told "speaking" for the sound that is going out now (reset by every other state)
        self.playout = BrowserPlayout(self._audio_out, self._send_stop, clock, ahead_s=limits.audio_ahead_ms / 1000.0 if limits.audio_ahead_ms > 0 else None)
        self.language = self._speakable(language) if language in LANGUAGES else "en"
        self.tts = CountingTts(parts.tts, usage, lambda n: ledger.add_chars(tenant_id, n))
        self.conv = Conversation(
            stt=parts.stt_for(self.language),
            llm=parts.llm,
            tts=self.tts,
            playout=self.playout,
            session=Session(system=parts.system_for(self.language), language=self.language),
            models=parts.models,  # type: ignore[arg-type]
            fillers=parts.fillers,
            voice=self._filler_voice,
            filler_after_ms=limits.filler_after_ms,
            filler_on_casual=limits.filler_on_casual,
            # (Ask can take seconds: a data turn whose answer is not audible after filler_after_ms gets a short pre-rendered line; small talk never)
            tools_available=True,
            on_stt=self._on_stt,
            router=self._route,
            semantic_turns=limits.semantic_turns,
            can_speculate=self._can_speculate if limits.speculative else None,
            audio_turn=audio_turn.load(limits.audio_turn_model) if limits.audio_turn in ("shadow", "on") else None,
            audio_turn_mode=limits.audio_turn,
            command_hold_ms=limits.command_wait_ms,
            audio_tail=self.bus.recent,
            pause_model=PauseModel(highest=limits.pause_cap_ms),
        )
        self._tune_fillers()
        # the speaker check (owner, 31 Oct 2026): a signature of this session's speaker, in memory, dropped at the end; browser sessions only (a phone call never has one)
        self._voice = speaker.new_session_voice(speaker.load(limits.speaker_model)) if limits.speaker_check in ("shadow", "on") and mode == "live" and not getattr(self, "is_phone", False) and not getattr(self, "is_practice", False) else None
        self._previous: TurnKind | None = None
        self.pending_action: uuid.UUID | None = None
        self._second_asked: uuid.UUID | None = None   # the big plan whose second question was asked (the next yes to it is the second yes)
        self._second_text = ""
        self.pending_search = False   # the Lead Finder's plan card waits for the owner's OK: a bare yes or no goes to the chat's own turn (app/turns/lead_finder.py), never to the fast tier
        self._utterance_at: float | None = None
        self._tr_seq = 0
        self._tr_sent_at = 0.0
        self._tr_text = ""
        self._tr_pending: str | None = None
        self._tr_flush: asyncio.Future[None] | None = None
        self._greeting: asyncio.Task[None] | None = None
        self._background: list[asyncio.Future[None]] = []   # spoken answers to a tap on Yes / No / Change
        self._turn_voice: tuple[str, str] | None = None   # (voice id, language) of the turn in progress: every chunk of the turn is this voice
        self._turn_active = False
        self._pending_language: str | None = None
        self._ended = "client"
        self._started = clock()
        self._accounted = 0.0
        self._closing = asyncio.Event()
        self._carry: str | None = None   # what the caller said while we spoke and it turned out to be a real interruption: their next turn, already heard
        self._judging: asyncio.Task[None] | None = None
        # a phone call: the caller goes on speaking before our reply has begun (28 Dec 2026)
        self._adding: asyncio.Future[None] | None = None   # what they add is being listened to
        self._added: list[tuple[str, TurnTimings, bool]] = []   # their words, already heard: the next turns; True: the reply was given up for them before a sound of it
        self._answered_anew = False      # ... which happens once in a turn
        self._given_up = 0               # ... and at most GIVE_UP_MAX times in a call
        self._held_from: float | None = None   # the reply's first sound is kept back since
        self._turn_at = 0.0              # when the turn being answered was over: from here the wait for its reply is counted
        self._goes_on = False            # they went on right after an unfinished piece (THEIR_PAUSE_S)
        self._quiet_turns = 0            # turns begun since the last sound before a reply of ours
        self._cut_short = False          # a reply was kept back for as long as it may be, once in this call: from then on the wait is shorter
        self._taken = 0                  # how many finished pieces of what is being listened to are in the reply already (the rest is the next turn)
        self._held_for_nothing = 0       # how often in this call that sound was no words: on a noisy line the reply no longer waits
        self._keep_from: float | None = None   # the caller's sound since then survives the end of an interrupted turn
        self._warned = False
        self._checked_in = False
        self._words_pending = False

    # ---- events to the browser -----------------------------------------------------------------------------------------------------------------

    # the frames that carry words for the owner say which language they are in (docs/contracts/owner-language.md)
    _TAGGED = frozenset({"caption", "confirm_action", "clarify", "action", "error"})

    async def _send(self, message: dict[str, Any]) -> None:
        if message.get("type") in self._TAGGED and "language" not in message:
            message = {**message, "language": self.language}
        with suppress(Exception):
            await self.socket.send_json(message)

    async def _send_stop(self) -> None:
        await self._send({"type": "audio_stop"})

    def emit(self, kind: str, data: dict[str, Any]) -> None:
        """Called from the tiers (any task): captions, sources, steps, errors. Fire and forget on the loop."""
        if kind == "step":
            message: dict[str, Any] = {"type": "state", "state": "thinking", "step": str(data.get("step", ""))}
        elif kind == "error":
            self.usage.errors += 1
            message = {"type": "error", "code": str(data.get("code", "error")), "message": str(data.get("message", "")), "fatal": False}
            log.warning("browser_voice_error code=%s", one_line(str(message["code"])))   # (26 Nov 2026) which closed code the owner's "That did not work" stood for: it was in no log
        elif kind == "caption":
            message = {"type": "caption", "who": data.get("who", "assistant"), "text": data.get("text", ""), "final": True, "spoken": bool(data.get("spoken", True))}
            if data.get("spoken_text"):
                message["spoken_text"] = str(data["spoken_text"])   # what the voice says of a longer, written caption
        else:
            message = {"type": kind, **data}
            if kind == "confirm_action" and str(data.get("status", "proposed")) == "proposed":
                with suppress(ValueError):
                    self.pending_action = uuid.UUID(str(data.get("action_id")))
            if kind == "lead_finder":
                self.pending_search = str((data.get("search") or {}).get("state")) == "planned"
        asyncio.ensure_future(self._send(message))

    def _on_stt(self, ev: SttEvent) -> None:
        self._last_sound = self.clock()
        self._words_pending = ev.kind == "speech_end"   # they stopped and the final words are still on their way
        if ev.kind in ("partial", "final") and ev.text:
            asyncio.ensure_future(self._send({"type": "caption", "who": "user", "text": ev.text, "final": ev.kind == "final", "spoken": True}))
            self._transcript(ev.kind == "final", ev.text)
            if ev.kind == "final" and callable(turn_heard := getattr(self._phone_line, "turn_heard", None)):
                turn_heard()   # (at once, not when the caption arrives: "thinking" may come before it)
        if ev.kind == "speech_end":
            self.bus.speech_ended_at = self.clock()

    # ---- what the person is saying, live (job EA): an interim transcript at most every 250 ms, then one final ------------------------------------

    def _transcript(self, final: bool, text: str) -> None:
        now = self.clock()
        if self._utterance_at is None:
            self._utterance_at = now
        if final:
            self._cancel_flush()
            self._send_transcript(text, True, now)
            self._utterance_at, self._tr_text, self._tr_pending, self._tr_sent_at = None, "", None, 0.0   # the next utterance starts its own window
            return
        if text == self._tr_text:
            return   # never the same text twice
        wait = self._tr_sent_at + TRANSCRIPT_EVERY_S - now
        if wait <= 0:
            self._cancel_flush()
            self._send_transcript(text, False, now)
            return
        self._tr_pending = text   # the newest partial wins; it goes out when the window is over
        if self._tr_flush is None or self._tr_flush.done():
            self._tr_flush = asyncio.ensure_future(self._flush_transcript(wait))

    def _cancel_flush(self) -> None:
        if self._tr_flush is not None and not self._tr_flush.done():
            self._tr_flush.cancel()
        self._tr_flush = None

    async def _flush_transcript(self, wait: float) -> None:
        await asyncio.sleep(wait)
        text, self._tr_pending = self._tr_pending, None
        if text and text != self._tr_text:
            self._send_transcript(text, False, self.clock())

    def _send_transcript(self, text: str, final: bool, now: float) -> None:
        self._tr_seq += 1
        self._tr_text, self._tr_sent_at = text, now
        started = self._utterance_at if self._utterance_at is not None else now
        asyncio.ensure_future(self._send({"type": "transcript", "text": text, "final": final, "seq": self._tr_seq, "t_ms": round((now - started) * 1000)}))

    def _can_speculate(self, text: str) -> bool:
        """May the model be started on these words before they are final? Only small talk and general help on the fast tier (a pure check: nothing is sent to the screen and the router's memory is not touched)."""
        return bool(self.parts.fast_smalltalk) and not self._asks_our_support(text) and classify(text, self._previous).kind in ("smalltalk", "general") and not self.pending_action and not self.pending_search

    def _asks_our_support(self, text: str) -> bool:
        """The owner in Live talk asks for Stack19's own support (app/turns/support.py), or what became of a message ("did it go?", "send it now": app/turns/message_when.py): the written chat's turn gives its fixed answer.
        Never on a phone call or its rehearsal (`one_thread` is Live talk only)."""
        return self.parts.one_thread and (is_support_request(text) or asked(text) is not None or wants_send_now(text))

    # ---- the router: the SAME one as the written chat (job EA) -------------------------------------------------------------------------------------

    def _route(self, text: str, tools_available: bool, turn_number: int) -> Tier:
        """Small talk and general help are answered by the fast model, spoken; a question about the records and an instruction go to the tool path / the planner (which decides again, the same way)."""
        intent = classify(text, self._previous)
        if self.pending_search and lf_is_answer(text):
            intent = Intent("action", "lead_finder_answer")   # the OK to the plan card on the screen: the chat's turn runs the search
        support = self._asks_our_support(text)
        if support:
            intent = Intent("general", "stack19_support")
        self._previous = intent.kind
        asyncio.ensure_future(self._send({"type": "intent", "kind": intent.kind}))
        if support:
            return "strong"   # not the fast model, which would offer to write to the support team itself
        if self.parts.one_thread and not self.parts.fast_smalltalk:
            return "strong"   # the written chat's own turn decides again and keeps the thread: small talk, general help, records and plans in ONE conversation
        return "fast" if intent.kind in ("smalltalk", "general") else "strong"

    # ---- the owner's yes or no to a plan ------------------------------------------------------------------------------------------------------------

    async def _confirm(self, action_id: uuid.UUID, decision: str, second_confirm: bool = False) -> bool:
        """The owner's answer to a plan: `yes`, `no`, or `change` (drop this plan and say what to change instead: the plan is declined like a no, the `action` message carries `change: true`).
        Returns whether the plan was answered (an error leaves it waiting)."""
        confirm = self.parts.confirm
        if confirm is None or decision not in ("yes", "no", "change"):
            await self._send({"type": "error", "code": "not_available", "message": "I cannot do that here. Use the buttons in the app.", "fatal": False})
            return False
        try:
            # a plan of more than 50 people needs a second yes: the first yes is refused with the plain question (`second_yes_required`), and the NEXT yes to the same plan carries it
            second = second_confirm or (decision == "yes" and self._second_asked == action_id)
            answer = "no" if decision == "change" else decision
            out = await asyncio.to_thread(confirm, action_id, answer, True) if second else await asyncio.to_thread(confirm, action_id, answer)
        except Exception as err:   # ApiError: the code and the plain words are the API's own (mfa_required, action_expired, action_state, not found)
            code = str(getattr(err, "code", "turn_failed"))
            await self._send({"type": "error", "code": code, "message": str(getattr(err, "message", "")) or "I could not do that.", "fatal": False})
            if code == "second_yes_required":
                self._second_asked = action_id
                self._second_text = str(getattr(err, "message", ""))
            if code in ("action_expired", "action_state", "not_found"):
                self.pending_action = None
            return False
        self.pending_action = None
        await self._send({"type": "action", "action_id": str(action_id), "status": out.get("status"), "task": out.get("task"), **({"change": True} if decision == "change" else {})})
        return True

    async def _acknowledge(self, decision: str) -> None:
        """A tap on Yes / No / Change gets the same short spoken answer as a spoken one, then the session listens again (one path: the assistant hears the decision and carries on talking)."""
        if self._turn_active or self._closing.is_set():
            return   # a turn is being spoken: the `action` message is the answer; never talk over it
        self._turn_active = True
        try:
            said = SAID_CHANGE if decision == "change" else SAID[decision]
            await self._say(said.get(self.language, said["en"]))
        finally:
            await self._end_turn()
        if not self._closing.is_set():
            self.bus.drop_before(0.0)   # our own voice through the microphone is not the owner's turn
            await self._set_state("listening")

    def _polarity(self, text: str) -> str:
        words = set(normalise(text).replace(".", " ").replace("!", " ").split())
        return "no" if words & _NO_WORDS else "yes"

    # ---- the session -----------------------------------------------------------------------------------------------------------------------------

    async def run(self) -> str:
        """Until the browser leaves, a cap is reached or something breaks. Returns why it ended."""
        await self._send(
            {
                "type": "ready",
                "session_id": str(self.session_id),
                "language": self.language,
                "audio_in": {"format": "pcm_s16le", "sample_rate": IN_RATE, "channels": 1},
                "audio_out": {"format": "pcm_s16le", "sample_rate": OUT_RATE, "channels": 1},
                "limits": {"session_seconds": self.limits.session_seconds, "day_seconds_left": self.ledger.seconds_left(self.tenant_id)},
                "mode": self.mode,
                "pinned": self.parts.pinned_language() is not None,
                **({"background": self.parts.background} if self.parts.background else {}),
                **({"conversation_id": self.parts.conversation_id} if self.parts.conversation_id else {}),
            }
        )
        tasks = [asyncio.ensure_future(c) for c in (self._reader(), self._dictate() if self.mode == "dictate" else self._turns(), self._timer())]
        try:
            await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        finally:
            self._closing.set()
            self.bus.close()
            for t in (self._greeting, *self._background, *tasks):
                if t is not None and not t.done():
                    t.cancel()
            for t in (self._greeting, *self._background, *tasks):
                if t is not None:
                    with suppress(asyncio.CancelledError, Exception):
                        await t
            if self._voice is not None:
                self._voice.close()   # the signature is forgotten with the session
                self._voice = None
            self._account_time()
            if self._token:
                with suppress(Exception):
                    await asyncio.wait_for(asyncio.to_thread(self.ledger.flush, self.tenant_id, self._token), timeout=5.0)
            log_usage(self.tenant_id, self.user_id, self.session_id, self.clock() - self._started, self.usage, self._ended)
            if self._recorder is not None:   # recognition seconds and spoken characters, every mode (dictation has the recogniser only)
                with suppress(Exception):
                    await asyncio.wait_for(asyncio.to_thread(record_best_effort, self._recorder, self.tenant_id, usage_lines(self.session_id, self.usage)), timeout=6.0)
        return self._ended

    async def _reader(self) -> None:
        """The browser's messages: audio frames, and the few controls."""
        while True:
            kind, payload = await self.socket.receive()
            if kind == "close":
                self._ended = "client"
                return
            if kind == "bytes":
                self.usage.stt_seconds += len(payload) / 2 / IN_RATE
                self.bus.push(payload)
                continue
            if not isinstance(payload, dict):
                continue
            what = payload.get("type")
            if what == "barge_in":
                await self._barge_in(verify=bool(payload.get("verify")) and self.limits.verify_barge_in)
            elif what == "caller_since" and self._phone_line is not None:
                self._keep_from = self.clock() - float(payload["seconds"])   # (a barge-in follows)
            elif what == "caller_sound" and self._phone_line is not None:
                self._quiet_turns = 0
                if self._adding is None or self._adding.done():   # (else what is being listened to decides)
                    self._hold_reply() if payload.get("on") else self._let_reply_go()
            elif what == "caller_adds" and self._phone_line is not None:
                self._quiet_turns = 0
                if self._adding is None or self._adding.done():
                    self._hold_reply()
                    self._adding = asyncio.ensure_future(self._hear_added(float(payload["seconds"]), bool(payload.get("over_us")), self.bus.bytes_in))
                    self._background = [*(t for t in self._background if not t.done()), self._adding]
            elif what == "set_language" and (payload.get("language") in LANGUAGES or payload.get("language") == "auto"):
                if self._turn_active:
                    self._pending_language = str(payload["language"])   # a turn never changes voice or language half way: it takes effect at the next turn
                else:
                    await self._choose_language(str(payload["language"]))
            elif what == "confirm":
                try:
                    decision = str(payload.get("decision"))
                    if await self._confirm(uuid.UUID(str(payload.get("action_id"))), decision, payload.get("second_confirm") is True):
                        self._background.append(asyncio.ensure_future(self._acknowledge(decision)))   # off the reader: the microphone keeps being read while the answer is spoken
                except ValueError:
                    await self._send({"type": "error", "code": "validation_error", "message": "That plan id is not valid.", "fatal": False})
            elif what == "stop":
                self._ended = "client"
                return
            elif what == "ping":
                await self._send({"type": "pong"})

    async def _choose_language(self, choice: str) -> None:
        """The language pill changed (owner, 31 Oct 2026). A language PINS the session to it (the recogniser writes it, the reply, the voice and the fillers are in it, nothing the caller says moves it); "auto" lets the session
        follow the caller again from the next turn (the recogniser is opened on auto, the language stays as it is until the caller's own words change it)."""
        if choice == "auto":
            self.parts.set_pin(None)
            self.conv.stt = self.parts.stt_for(self.language)
            await self._send({"type": "language", "language": self.language, "pinned": False})
            return
        choice = self._speakable(choice)
        self.parts.set_pin(choice)
        await self._set_language(choice)

    def _speakable(self, language: str) -> str:
        """Job M1: a language with no voice in the catalogue yet (Marathi) is listened to, answered and spoken as the language of the same script that has voices (Hindi), exactly as before Marathi was a
        language: the session never switches to a language it cannot say a word in. A language with voices is itself."""
        if language in SPEAKS_INSTEAD:
            try:
                self.parts.voice_for(language)
            except VoiceError:
                return SPEAKS_INSTEAD[language]
        return language

    async def _set_language(self, language: str) -> None:
        """The language the assistant listens for, answers in and speaks (its voice, its fillers, the pronunciation map) from now on."""
        self.language = language
        self.conv.session.language = language
        self.conv.session.system = self.parts.system_for(language)
        self.conv.stt = self.parts.stt_for(language)
        await self._send({"type": "language", "language": language, "pinned": self.parts.pinned_language() is not None})

    async def _refresh_voices(self) -> None:
        if self.parts.refresh is not None:
            with suppress(Exception):
                await asyncio.to_thread(self.parts.refresh)   # the settings are read again; a failure keeps the voices of the last turn

    def _filler_voice(self, language: str) -> str:
        """The voice the filler bank is asked for: the turn's own voice only. Another voice or language than the turn's gets NO filler (the orb shows "thinking"), never a different voice."""
        voice = self.parts.voice_for(language)
        if self._turn_voice is None:
            return voice
        return voice if (voice, language) == self._turn_voice else ""

    async def _announce_voice(self, turn: int) -> None:
        """Before the first audio chunk of a turn (the greeting and the filler included): which voice speaks it. One voice and one language for the whole turn."""
        voice, language = self.parts.voice_for(self.language), self.language
        self._turn_voice = (voice, language)
        await self._send({"type": "voice", "turn": turn, "voice_id": voice, "language": language, "name": self.parts.voice_name(language)})

    async def _audio_end(self, turn: int) -> None:
        voice, language = self._turn_voice or (self.parts.voice_for(self.language), self.language)
        await self._send({"type": "audio_end", "turn": turn, "voice_id": voice, "language": language})

    async def _end_turn(self) -> None:
        self._turn_active = False
        if self._pending_language is not None:
            language, self._pending_language = self._pending_language, None
            await self._choose_language(language)

    async def _follow_language(self, text: str) -> None:
        """The reply is in the language of the owner's LAST turn (also romanised Telugu): the voice, the filler and the answer all follow it. A short English word ("ok") does not switch a Telugu chat back."""
        if self.parts.pinned_language() is not None:
            return   # the person chose the language on the assistant bar: nothing the caller says changes it
        found: str = detect_owner_language(text)
        found = self._speakable(found) if found in LANGUAGES else found
        if found == self.language or found not in LANGUAGES:
            return
        if found == "en" and len(text.split()) < 3:
            return
        await self._set_language(found)

    async def _barge_in(self, verify: bool = False) -> None:
        """'The caller started speaking': stop the voice within ~200 ms. Without `verify` it is final: the line is stopped FIRST (the browser flushes what it queued), then the model and the voice are cancelled.
        With `verify` (standard B1/B2) the line is only PAUSED and the sound is judged: a cough, a click, a TV or a "hmm" lets the reply go on where it stopped; real words end it."""
        t0 = self.clock()
        self._bargein_at = t0   # when the browser's speech detector told us: the server's own stopwatch for the log line below
        if self._greeting is not None and not self._greeting.done():
            self._greeting.cancel()
            verify = False
        if verify and self.conv.speaking and not self.conv.is_paused:
            ms = await self.conv.pause()
            if ms is not None:
                await self._send({"type": "state", "state": "paused"})
                await self._send({"type": "paused", "ms": round(ms)})
                self._judging = asyncio.ensure_future(self._judge_interruption())
                return
        await self._hard_stop(t0)

    async def _hard_stop(self, t0: float) -> None:
        # three numbers for the log line (15 Nov, the owner's first real Talk test took 1.1 s and 2.7 s here against 18 ms with a synthetic client): how much audio the browser still had queued, how late the
        # event loop answers right now, and how long the line-stop itself took (it ends with the stop message handed to the socket)
        unplayed_ms = round(float(getattr(self.playout, "unplayed_seconds", lambda: 0.0)()) * 1000)
        lag_from = self.clock()
        await asyncio.sleep(0)
        loop_lag_ms = round((self.clock() - lag_from) * 1000)
        interrupt_from = self.clock()
        ms = await self.conv.interrupt()
        interrupt_ms = round((self.clock() - interrupt_from) * 1000)
        if ms is None and not self.playout.active:
            await self._send({"type": "interrupted", "ms": 0})
            return
        await self._send_stop()
        self.usage.interrupts += 1
        total = round((self.clock() - t0) * 1000)
        since = round((self.clock() - getattr(self, "_bargein_at", t0)) * 1000)
        log.info("talk barge-in: stop_ms=%d interrupt_ms=%d unplayed_ms=%d loop_lag_ms=%d since_signal_ms=%d judged=%s phone=%s", total, interrupt_ms, unplayed_ms, loop_lag_ms, since, since > total + 5, getattr(self, "is_phone", False))   # numbers only
        self._drop_our_voice()  # our own voice in the microphone is gone; the first syllable of the interrupting caller stays
        spoken = self.conv._current.spoken_text if self.conv._current is not None else ""  # noqa: SLF001
        await self._send({"type": "interrupted", "ms": round((self.clock() - t0) * 1000), "spoken": spoken})

    def _drop_our_voice(self) -> None:
        if self._adding is None or self._adding.done():   # (else somebody is listening to it)
            self.bus.drop_before(PREROLL_S if self._keep_from is None else max(PREROLL_S, self.clock() - self._keep_from))

    # ---- a phone call: what the caller adds before our reply has begun (28 Dec 2026) ----------------------------------------------------------------

    # Our reply is never kept back more than 3.5 s after the end of the turn, whatever goes on beside the caller (a television). A reply to more words has to be made first, about a second: the listening ends that much earlier
    HOLD_MAX_S = 2.4
    HOLD_AGAIN_S = 1.5       # ... and after that has happened once in a call
    THEIR_PAUSE_S = 0.9      # the caller goes on this soon after an unfinished piece of their own was written ("call me back at", 0.6 to 1.2 s, "five o'clock"): one sentence, never cut in two,
    HOLD_PAUSED_S = 3.0      # ... and waited for until here; then the reply goes out, and the whole sentence is the next turn
    QUIET_TURNS = 2          # after this many turns with no sound beside the caller, the waits are the ordinary ones again
    CUT_LATE_S = 0.3         # the end of the wait came later than that: there is no time left for a new reply
    NO_VOICE_S = 0.5         # quiet for this long and the recogniser found no voice in it: a noise
    NO_WORDS_S = 1.2         # ... it found a voice, and no words came
    LAST_WORDS_S = 3.0       # ... words came, and neither the final ones nor an end of the wait for more
    GIVE_UP_MAX = 3          # replies given up in one call (a television that goes on talking must not keep us from ever answering)
    ADDED_MAX_S = 20.0
    NOISY_AFTER = 2          # sounds without words in this call, after which no reply waits any more

    @property
    def _phone_line(self) -> Any:
        return getattr(getattr(self, "socket", None), "_line", None)

    def _hold_reply(self) -> None:
        if self._held_from is None and not self._answered_anew and not self._added and self._given_up < self.GIVE_UP_MAX and self._held_for_nothing < self.NOISY_AFTER and self.clock() - self._turn_at < self._hold_max_s and self.conv.hold():
            self._held_from = self.clock()

    @property
    def _hold_max_s(self) -> float:
        return self.HOLD_AGAIN_S if self._cut_short else self.HOLD_MAX_S

    def _let_reply_go(self) -> None:
        if self._held_from is not None:
            self._held_from = None
            self.conv.let_go()

    async def _hear_added(self, seconds: float, over_us: bool, heard_bytes: int) -> None:
        """They went on speaking: the recogniser hears it from its start while our reply is made. Words, and not a sound of the reply is out yet: the reply is given up and the whole turn answered (once in a turn). Words
        later than that are the next turn, right after our reply. A noise, a "hmm" or our own echo is nothing: the reply goes on."""
        began, mine, text = self.clock(), TurnTimings(), None
        held, self._taken, self._goes_on = self._held_from is not None, 0, False
        try:
            await self.conv.recogniser_free()
            self.bus.rewind(seconds + (self.bus.bytes_in - heard_bytes) / 2 / IN_RATE)   # (the length of the sound, not of the time: a line that stalls hands over a second of it at once, and the first words would be missing)
            text = await self._listen_to_added(mine, began, over_us)
        except Exception as err:
            text = self.conv.words_after(self._taken) or None   # (what is in the transcript is answered)
            log.warning("phone_added_words_failed code=%s", getattr(err, "code", type(err).__name__))
        finally:
            real = text is not None and self._is_more(text, over_us)
            anew = real and self._held_from is not None and self.conv.nothing_heard and self._may_answer_anew()
            log.info("phone_added_words words=%d kept=%s answered_anew=%s held_ms=%d", len((text or "").split()), real, anew, 0 if self._held_from is None else round((self.clock() - self._held_from) * 1000))   # numbers only
            if text is None and held and not self._taken:
                self._held_for_nothing += 1
            if callable(heard := getattr(self._phone_line, "sound_was_heard", None)):
                heard()
            if real and text is not None:
                self._add_turn(text, mine, anew)
                if callable(over := getattr(self._phone_line, "words_over_goodbye", None)):
                    over(text)
            if anew:
                await self._give_up_reply()
            self._let_reply_go()

    async def _give_up_reply(self) -> None:
        self._answered_anew = True
        self._given_up += 1
        await self.conv.interrupt()

    def _waits_for_the_rest(self, mine: TurnTimings) -> bool:
        """The caller's own unfinished sentence ("call me back at") and not a sound after it: the ordinary wait of an unfinished turn. When they go on after a short pause: up to HOLD_PAUSED_S."""
        if len(self.conv.final_words) != 1 or mine.final_at is None:
            return False
        since = self.clock() - mine.final_at
        if not self.bus.heard_within(since):
            return self.conv.words_after(1) == ""
        self._goes_on = self._goes_on or since <= self.THEIR_PAUSE_S
        return self._goes_on and not self._cut_short and self.clock() - self._turn_at < self.HOLD_PAUSED_S

    async def _end_the_wait(self, mine: TurnTimings, over_us: bool) -> None:
        """The reply has been kept back for as long as it may be, and there is still something to hear. The words finished by now go into the reply (too late for that, or in the middle of their sentence: they are the next turn); the listening goes on, and what comes later is the next turn."""
        late = self.clock() - self._turn_at > self._hold_max_s + self.CUT_LATE_S
        pieces = self.conv.final_words
        text = " ".join(pieces)
        self._cut_short, anew = True, False
        if text and self._is_more(text, over_us):
            anew = (not (late or (self._goes_on and len(pieces) == 1)) or self._alone("", text)) and self.conv.nothing_heard and self._may_answer_anew()   # (a "do not call me" is never too late)
            self._taken = len(pieces)
            self._add_turn(text, replace(mine), anew)
            if anew:
                await self._give_up_reply()
        log.info("phone_reply_wait_ended pieces=%d answered_anew=%s late=%s", len(pieces), anew, late)   # numbers only
        self._let_reply_go()

    def _add_turn(self, text: str, mine: TurnTimings, anew: bool) -> None:
        """Words that wait for their answer: one turn with those that wait already, except beside a "do not call me"."""
        if self._added and not self._alone(self._added[-1][0], text):
            before, _, first_anew = self._added.pop()
            self._added.append((f"{before} {text}", mine, first_anew))
        else:
            self._added.append((text, mine, anew))

    def _alone(self, first: str, added: str) -> bool:
        return callable(alone := getattr(self._phone_line, "answered_alone", None)) and bool(alone(first, added))

    async def _listen_to_added(self, mine: TurnTimings, began: float, over_us: bool) -> str | None:
        listening = asyncio.ensure_future(self.conv.listen(self.bus, mine, interrupt=False, enough=lambda text: not self._is_more(text, over_us)))   # (nothing is waited for after a "hmm")
        try:
            while not listening.done():
                await asyncio.wait({listening}, timeout=0.05)
                if listening.done():
                    break
                waits = self._waits_for_the_rest(mine)   # (at every look: it notes when they go on)
                if self._held_from is not None and self.clock() - self._turn_at >= self._hold_max_s and not waits:
                    await self._end_the_wait(mine, over_us)   # (they may still be speaking: we go on listening, and they can talk over the reply)
                words, now = self.conv.words_after(self._taken), self.clock()
                quiet_s = self.LAST_WORDS_S if words else self.NO_WORDS_S if mine.speech_start_at is not None else self.NO_VOICE_S
                if (now - began >= quiet_s and not self.bus.heard_within(quiet_s)) or now - began >= self.ADDED_MAX_S:
                    return words or None
            text = listening.result()
            return text if not self._taken else self.conv.words_after(self._taken) or None
        finally:
            if not listening.done():
                listening.cancel()
                with suppress(asyncio.CancelledError, Exception):
                    await listening

    def _is_more(self, text: str, over_us: bool) -> bool:
        """Words of the caller, not only a sound of listening, and not the first words of our own reply come back (only where the sound began over them)."""
        if classify_interruption(self.limits.barge_in_ms, text, min_ms=self.limits.barge_in_ms) != "barge_in" and "saree" not in _tokens(text):   # ("saree" stands among the listening sounds as a spelling of సరే)
            return False
        current = self.conv._current  # noqa: SLF001
        said, ours = _tokens(text), _tokens(current.reply_text if current is not None else "")
        return not (over_us and said and ours[: len(said)] == said)

    def _may_answer_anew(self) -> bool:
        """Not a fixed line of the phone (it may have done something already), not a reply with the owner's note, not one after which the call ends."""
        may = getattr(self._phone_line, "may_answer_anew", None)
        return callable(may) and bool(may()) and not self.conv.reply_has_note and not getattr(self.conv.llm, "fixed_reply", False)

    def _whole_turn(self, first: str, added: str) -> str:
        """The turn whose reply was given up, with what they added; each by itself where one of them may be a "do not call me"."""
        if callable(unheard := getattr(self.parts.tts, "unheard", None)):
            unheard()
        if self._alone(first, added):
            return added
        self.conv.take_back(first)
        return f"{first} {added}"

    async def _after_turn(self, interrupted: bool) -> None:
        """What of the sound that came in during our reply is the caller's: it stays for the next listening."""
        ended = self.clock()
        listened = self._adding is not None
        if self._added and self._added[0][2]:
            return   # (the reply was given up for these words; the listening may go on beside the next one)
        if self._adding is not None:
            await asyncio.wait({self._adding})   # (they are still speaking, or their last words are being written)
            self._adding = None
        if self._added and self._added[0][2]:
            return
        if self._added:
            kept = self._kept_after_turn_s()
            if kept > 0.0 or (interrupted and self.bus.heard_within(self.NO_WORDS_S)):   # and they said more later in our reply (not: a sound that was listened to until it was quiet)
                self._carry, self._added = " ".join(text for text, _, _ in self._added), []
                self.bus.drop_before(max(kept, self._keep_s()) if interrupted else kept)
                return
        if interrupted:
            self.bus.drop_before(self._keep_s())
        elif not self._spoken_over_goodbye():   # (else: the call stays open because they talked over the goodbye, and that is their next turn)
            self.bus.drop_before(max(self._kept_after_turn_s(), self.clock() - ended if listened else 0.0))

    def _keep_s(self) -> float:
        since, self._keep_from = self._keep_from, None
        return PREROLL_S if since is None else max(PREROLL_S, self.clock() - since)

    async def _judge_interruption(self) -> None:
        """The line is paused for a sound. Listen to what it was: words (two real ones, or a longer speech) end the reply and become the caller's next turn; "hmm", "haan", "ok", a cough or a TV let it go on after
        ~1.8 s of quiet (B2/B4)."""
        t0 = self.clock()
        tm = TurnTimings()
        text: str | None = None
        try:
            text = await asyncio.wait_for(self.conv.listen(self.bus, tm, interrupt=False, hold=False), timeout=RESUME_AFTER_MS / 1000.0 + 1.5)
        except TimeoutError:
            text = None
        except asyncio.CancelledError:
            raise
        except Exception as err:
            log.warning("browser_voice_judge_failed code=%s", getattr(err, "code", type(err).__name__))
        speech_ms = max(0, int((tm.eot_at - tm.speech_start_at) * 1000) - endpoint_ms(self.language)) if tm.eot_at is not None and tm.speech_start_at is not None else 0   # (the recogniser's end comes after the quiet that ends a turn)
        if text is None and tm.speech_start_at is not None and tm.eot_at is None:
            speech_ms = max(speech_ms, 1000)   # the judge's time ran out while the voice was STILL going (a sentence longer than the wait): that is a person talking, not a cough (found 1 Nov 2026 on staging)
        pin = self.parts.pinned_language()
        foreign = bool(self.limits.language_gate and pin is not None and foreign_to_pin(text, pin))   # the TV in another language (never a stop word, never Tenglish)
        kind = classify_interruption(speech_ms, text, foreign=foreign, min_ms=self.limits.barge_in_ms, **({"stop_words": self.limits.stop_words} if self.limits.stop_words else {}))
        log.info("talk judge: kind=%s speech_ms=%d words=%d text_seen=%s", kind, speech_ms, len((text or "").split()), text is not None)   # numbers only (no words), so a "hmm" that stopped the reply can be explained
        if self._voice is not None and kind == "barge_in" and not stop_word_heard(text, self.limits.stop_words or STOP_WORDS):
            kind = await self._speaker_verdict(kind)
        if kind == "barge_in":
            self._carry = text
            await self._hard_stop(t0)
            return
        quiet = RESUME_AFTER_MS / 1000.0 - (self.clock() - (tm.eot_at or t0))
        if quiet > 0:
            await asyncio.sleep(quiet)   # picks up again only after the line has been quiet for a moment
        if await self.conv.resume():
            await self._send({"type": "state", "state": "speaking"})
            await self._send({"type": "resumed", "after": kind})

    def _enrol_voice(self, tm: TurnTimings) -> None:
        """The person's turn is confirmed: add what they just said to this session's signature (in memory, off the critical path)."""
        voice = self._voice
        if voice is None:
            return
        seconds = (tm.final_at - tm.speech_start_at) if tm.final_at is not None and tm.speech_start_at is not None else 4.0
        clip = self.bus.recent()[-int((min(8.0, max(1.0, seconds)) + 0.4) * IN_RATE * 2) :]

        async def enrol() -> None:
            result = await asyncio.to_thread(voice.enrol, clip)
            if result:
                log.info("browser_voice_speaker_enrol kept=%s speech_s=%.1f clip_s=%.1f", result[0], result[1], len(clip) / 2 / IN_RATE)   # numbers only

        asyncio.ensure_future(enrol())

    async def _speaker_verdict(self, kind: Interruption) -> Interruption:
        """The sound that paused the reply was words: is it the session's speaker? In `on` a different voice is background (the reply goes on); no signature yet, too little speech or an unclear score is the person (stopping beats talking
        over them). In `shadow` it only measures. The score goes to the browser, nowhere else."""
        voice = self._voice
        if voice is None:
            return kind
        began = self.clock()
        clip = self.bus.recent()[-6 * IN_RATE * 2 :]   # everything since the barge-in began (the ring was trimmed to the preroll then), at most the last 6 s; a clip of the last 3 s alone often holds under a second of speech
        score = await asyncio.to_thread(voice.similarity, clip)
        ready = bool(getattr(voice, "ready", True))
        same = None if score is None or not ready else score >= speaker.SAME_AT_LEAST
        took_ms = round((self.clock() - began) * 1000)
        await self._send({"type": "speaker", "mode": self.limits.speaker_check, "same": same, "ready": ready, "score": None if score is None else round(score, 2), "ms": took_ms})
        # (owner, 31 Oct 2026) the numbers only, so the shadow run can be judged: no audio, no signature, no words, no ids
        log.info("browser_voice_speaker mode=%s same=%s ready=%s score=%s ms=%s", self.limits.speaker_check, same, ready, None if score is None else round(score, 2), took_ms)
        return "noise" if (self.limits.speaker_check == "on" and same is False) else kind

    async def _timer(self) -> None:
        """The caps: the session's length and the workspace's day."""
        last_flush = self.clock()
        while True:
            await asyncio.sleep(1.0)
            self._account_time()
            if self._token and self.clock() - last_flush >= FLUSH_EVERY_S:
                last_flush = self.clock()
                await asyncio.to_thread(self.ledger.flush, self.tenant_id, self._token)  # other instances see this session's use within seconds
            elapsed = self.clock() - self._started
            if soft_warning_due(elapsed, self.limits.session_seconds, self._warned):
                self._warned = True
                await self._send({"type": "notice", "code": "session_ending", "seconds_left": round(self.limits.session_seconds - elapsed)})
            if elapsed >= self.limits.session_seconds:
                await self._limit("session")
                return
            if self.ledger.seconds_left(self.tenant_id) <= 0:
                await self._limit("daily_limit")
                return

    def _account_time(self) -> None:
        now = self.clock() - self._started
        self.ledger.add_seconds(self.tenant_id, max(0.0, now - self._accounted))
        self._accounted = now

    async def _limit(self, reason: str) -> None:
        self._ended = reason
        await self._send({"type": "limit", "reason": reason, "fatal": True})

    async def _set_state(self, state: str) -> None:
        self._speaking_sent = state == "speaking"
        await self._send({"type": "state", "state": state})

    async def _audio_out(self, pcm: bytes) -> None:
        """The assistant's voice to the browser. The first sound of an answer (or of a "one moment" line) tells the screen "speaking" first, so the orb never has to guess from audio arriving (owner, 13 Nov 2026: the states are listening, thinking, speaking)."""
        if not self._speaking_sent:
            await self._set_state("speaking")
        await self.socket.send_bytes(pcm)

    async def _turns(self) -> None:
        failures = 0
        answering = ""
        if await self._greet():
            self.bus.drop_before(0.0 if self._keep_from is None else self._keep_s())  # the greeting came back through the microphone: not the caller's words (on a phone, what they said over it is theirs)
        while not self._closing.is_set():
            if self.ledger.chars_left(self.tenant_id) <= 0:
                await self._limit("daily_limit")
                return
            await self._set_state("listening")
            tm = TurnTimings()
            added = self._added.pop(0) if self._added else None
            self._answered_anew = added is not None and added[2]
            try:
                carried, self._carry = self._carry, None
                # (carried: they spoke over us and it was a real interruption: already their turn, with whatever they are still saying)
                text: str | None
                if added is not None:
                    text, tm = added[0], added[1]
                else:
                    text = await self._finish_turn(tm, carried) if carried is not None else await self._listen_for_turn(tm)
            except TimeoutError:
                await self._end_for_silence()
                return
            except asyncio.CancelledError:
                raise
            except Exception as err:
                failures += int(getattr(err, "tries", 1))   # (a phone call has tried again by itself, with a pause: MAX_STT_FAILURES in a row are the end either way)
                self.usage.errors += 1
                log.warning("browser_voice_stt_failed code=%s", getattr(err, "code", type(err).__name__))
                await self._send({"type": "error", "code": "stt_unavailable", "message": "I could not hear that. Please try again.", "fatal": failures >= MAX_STT_FAILURES})
                if failures >= MAX_STT_FAILURES:
                    self._ended = "stt_unavailable"
                    return
                self.bus.drop_before(0.0)
                continue
            if not text:
                if self.bus._closed:  # noqa: SLF001 - the browser left
                    return
                await self._maybe_apologise(tm)
                continue
            failures = 0
            latest = text   # (which language they speak now, and "do not call me", are read from the new words)
            if self._answered_anew:
                text = self._whole_turn(answering, text)
            answering, self._keep_from, self._turn_at = text, None, self.clock()
            if not self._answered_anew:
                self._cut_short = self._cut_short and self._quiet_turns < self.QUIET_TURNS
                self._quiet_turns += 1
            self._checked_in = False
            if self.apology is not None:
                self.apology.heard()
            if carried is None and self._voice is not None:
                self._enrol_voice(tm)
            if is_goodbye(text):
                await self._say_goodbye(text)
                return
            if self.pending_action is not None and is_yes_no(text):
                decision = self._polarity(text)
                answered = await self._confirm(self.pending_action, decision)
                self._turn_active = True
                try:
                    await self._refresh_voices()
                    await self._announce_voice(self.usage.turns)
                    if not answered and decision == "yes" and self._second_asked == self.pending_action and self._second_text:
                        await self._say(self._second_text)   # a big plan: the plain second question is spoken; the next yes starts it
                    else:
                        await self._say(SAID[decision].get(self.language, SAID[decision]["en"]))
                finally:
                    await self._end_turn()
                continue
            self._turn_active = True
            try:
                await self._follow_language(latest)
                await self._set_state("thinking")
                self.usage.turns += 1
                await self._refresh_voices()
                await self._announce_voice(self.usage.turns)
                tm.end_of_speech_at = self.bus.speech_ended_at
                await self._answer(text, tm)
            finally:
                await self._end_turn()
            await self._after_turn(tm.interrupted)

    def _spoken_over_goodbye(self) -> bool:
        """The caller talked over the goodbye just said (a phone call overrides it): their sound is kept for the next turn."""
        return False

    def _kept_after_turn_s(self) -> float:
        """How much of the audio that came in while we answered survives the turn's end. A browser: none (it is our own voice through the microphone). A phone call overrides it (the caller's sound the line ignored)."""
        return 0.0

    async def _finish_turn(self, tm: TurnTimings, carried: str) -> str:
        """The rest of what they said over us. On a phone: once it is quiet, what is written is answered (28 Dec 2026: a sound without words after an unfinished piece, a television, was waited for without end)."""
        rest, began = asyncio.ensure_future(self.conv.finish_turn(self.bus, tm, carried)), self.clock()
        try:
            while not rest.done():
                await asyncio.wait({rest}, timeout=0.1)
                if not rest.done() and self._phone_line is not None and self.clock() - began >= self.LAST_WORDS_S and not self.bus.heard_within(self.LAST_WORDS_S):
                    return f"{carried} {self.conv.words_after(0)}".strip()
            return rest.result()
        finally:
            if not rest.done():
                rest.cancel()
                with suppress(asyncio.CancelledError, Exception):
                    await rest

    async def _listen_for_turn(self, tm: TurnTimings) -> str | None:
        """Listen for the caller's turn. When the line has been quiet for ~8 s one gentle check-in; the end comes at the idle limit (standard D3)."""
        started = self.clock()
        self._last_sound = started
        self._words_pending = False
        task = asyncio.ensure_future(self.conv.listen(self.bus, tm))
        try:
            while True:
                done, _ = await asyncio.wait({task}, timeout=1.0)
                if done:
                    return task.result()
                if self._our_words_still_playing():
                    self._last_sound = self.clock()
                if self._rehearsal_over(tm):
                    raise TimeoutError
                quiet = self.clock() - max(started, self._last_sound)
                if self.silence_s is not None:   # a phone call's own timings (check-in, end), owner 6 Nov 2026
                    check_after, end_after = self.silence_s
                    action = "end" if quiet >= end_after else ("check_in" if quiet >= check_after and not self._checked_in else "wait")
                else:
                    check_after = 8.0
                    action = silence_action(quiet, self._checked_in) if self.idle_s >= 15 else ("end" if quiet >= self.idle_s else "wait")
                if action == "end":
                    if not await self._goodbye_and_keep_listening():
                        raise TimeoutError
                    if not self._spoken_over_goodbye():
                        self.bus.drop_before(0.0)   # our own words came back through the microphone (not when the caller talked over the goodbye: those are their words)
                    started = self._last_sound = self.clock()
                if action == "check_in" and self.silence_s is None:   # Live talk (a phone call keeps its own check-in, below)
                    if (self._words_pending and quiet < CHECK_IN_WORDS_WAIT_S) or self.bus.heard_within(CHECK_IN_VOICE_S):
                        continue   # they are talking, or their words are being written down: ask again at the next look
                    self._checked_in = True
                    if not await self._ask_if_there(task):
                        started = self._last_sound = self.clock() - check_after   # (the quiet clock goes on from where it was)
                    continue
                if action == "check_in":
                    self._checked_in = True
                    await self._say(self.check_in_words().get(self.language) or CHECK_IN.get(self.language, CHECK_IN["en"]))
                    self.bus.drop_before(0.0)   # our own question came back through the microphone
                    started = self.clock() - check_after   # (the quiet clock goes on from where it was: the end still comes at the same time in all)
                    self._last_sound = self.clock() - check_after
        finally:
            if not task.done():
                task.cancel()
                with suppress(asyncio.CancelledError, Exception):
                    await task

    async def _ask_if_there(self, listening: asyncio.Future[Any]) -> bool:
        """Live talk's "are you there?". The recogniser keeps listening while it is said: a person who starts to talk stops the line at once, and nothing they said is thrown away. True: they started to talk."""
        began = self.clock()
        line = asyncio.ensure_future(self._say(self.check_in_words().get(self.language) or CHECK_IN.get(self.language, CHECK_IN["en"])))
        try:
            while not line.done():
                await asyncio.wait({line, listening}, timeout=0.05, return_when=asyncio.FIRST_COMPLETED)
                if self._last_sound >= began or listening.done():
                    break
        finally:
            spoke = self._last_sound >= began or listening.done()
            if not line.done():
                line.cancel()   # (`_say` ends its line for the browser by itself)
                with suppress(asyncio.CancelledError):
                    await line
        if spoke:
            await self.playout.stop()   # what the browser had queued of it
        return spoke

    # a phone call sets this (app/telephony/apology.py): a long stretch of caller speech that gave no words is apologised for, once in a while; Live talk leaves it None
    apology: Any = None

    async def _maybe_apologise(self, tm: TurnTimings) -> None:
        """The caller spoke for a real stretch but nothing was recognised: "sorry, could you say that again?" (humanness audit item 4)."""
        ap = self.apology
        if ap is None or tm.speech_start_at is None or tm.eot_at is None:
            return
        now = self.clock()
        if not ap.should(int((tm.eot_at - tm.speech_start_at) * 1000), None, now):
            return
        line = ap.line(self.language)
        ap.spoke(now)
        log.info("browser_voice_apology language=%s n=%d", self.language, ap.said)   # the count, never the words
        await self._say(line)
        self.bus.drop_before(0.0)   # our own question came back through the microphone

    def _our_words_still_playing(self) -> bool:
        return False   # (a phone call's wait after "anything else?" counts from when it was heard)

    def _rehearsal_over(self, tm: TurnTimings) -> bool:
        return False   # (a phone rehearsal ends a moment after its goodbye)

    async def _goodbye_and_keep_listening(self) -> bool:
        """The quiet has run out. True: a goodbye was said and the line is still open for a moment (the person may talk over it); False: the session ends as it does for silence."""
        return False

    # how long the line may be quiet: None = Live talk's own (check-in at ~8 s, end at the idle limit); a phone call sets (check-in after, end after) in seconds
    silence_s: tuple[float, float] | None = None

    def check_in_words(self) -> dict[str, str]:
        return CHECK_IN

    VOICE_DOWN_END_AFTER = 0   # a phone call ends after this many turns in a row in which the chosen voice could not speak (0: never; the screen keeps showing the words)

    async def _voice_unavailable(self) -> None:
        """The chosen voice cannot speak (no other voice may take its place: owner, 26 Nov 2026): one honest line, the answer stays on the screen as text."""
        self.usage.errors += 1
        await self._send({"type": "error", "code": "tts_unavailable", "message": "Voice is unavailable right now; the answer is shown here.", "fatal": False})

    async def _end_for_silence(self) -> None:
        self._ended = "idle"
        await self._say(GOODBYE_QUIET.get(self.language, GOODBYE_QUIET["en"]))
        await self._send({"type": "limit", "reason": "idle", "fatal": True})

    async def _say_goodbye(self, text: str) -> None:
        """'bye', 'thank you, that's all', 'ఇంక చాలు': a short goodbye in their language, then the microphone stops at once (D4)."""
        self._turn_active = True
        try:
            await self._follow_language(text)
            await self._say(GOODBYE_REPLY.get(self.language, GOODBYE_REPLY["en"]))
        finally:
            await self._end_turn()
        self._ended = "goodbye"
        await self._send({"type": "limit", "reason": "goodbye", "fatal": True})

    async def _dictate(self) -> None:
        """Dictate: the same recogniser (language auto, verbatim), words only. The live `transcript` partials and the final ones go to the browser to fill the text box; the assistant is NEVER called, nothing is spoken, no turn is stored.
        It ends with `limit` idle after DICTATE_MAX_S in all, or DICTATE_SILENCE_S without a sound after a final transcript (or on `stop`)."""
        failures = 0
        finals = 0
        began = self.clock()
        self._last_sound = began
        await self._set_state("listening")
        while not self._closing.is_set():
            tm = TurnTimings()
            listening = asyncio.ensure_future(self.conv.listen(self.bus, tm))
            try:
                while not listening.done():
                    await asyncio.wait({listening}, timeout=0.25)
                    now = self.clock()
                    if now - began >= DICTATE_MAX_S or (finals and now - self._last_sound >= DICTATE_SILENCE_S):
                        listening.cancel()
                        with suppress(asyncio.CancelledError, Exception):
                            await listening
                        self._ended = "idle"
                        await self._send({"type": "limit", "reason": "idle", "fatal": True})
                        return
                text = listening.result()
            except asyncio.CancelledError:
                listening.cancel()
                raise
            except Exception as err:
                failures += 1
                self.usage.errors += 1
                log.warning("browser_voice_stt_failed code=%s", getattr(err, "code", type(err).__name__))
                await self._send({"type": "error", "code": "stt_unavailable", "message": "I could not hear that. Please try again.", "fatal": failures >= MAX_STT_FAILURES})
                if failures >= MAX_STT_FAILURES:
                    self._ended = "stt_unavailable"
                    return
                self.bus.drop_before(0.0)
                continue
            if not text:
                if self.bus._closed:  # noqa: SLF001 - the browser left
                    return
                continue
            failures = 0
            finals += 1
            self._last_sound = self.clock()

    async def _answer(self, text: str, tm: TurnTimings) -> None:
        if is_about_assistant(normalise(text)) and not self._asks_our_support(text):   # "what can you do?": the fixed, accurate answer, spoken at once (no model call, nothing to wait for), the same words as the written chat
            self.conv.session.history.append({"role": "user", "content": text})
            await self._say(about_words(is_identity_question(normalise(text)), self.language))
            return
        try:
            await self.conv.respond(text, tm)
        except asyncio.CancelledError:
            raise
        except Exception as err:
            self.usage.errors += 1
            log.warning("browser_voice_turn_failed code=%s", getattr(err, "code", type(err).__name__))
            if isinstance(err, VoiceError) and str(getattr(err, "code", "")).startswith("tts"):
                await self._voice_unavailable()
                return
            await self._send({"type": "error", "code": getattr(err, "code", "turn_failed"), "message": "Something went wrong with that answer. Please ask again.", "fatal": False})
            return
        if getattr(self.conv, "voice_down", None):   # the chosen voice could not speak (and no other voice may): the answer is on the screen, said so once
            await self._voice_unavailable()
            if self.VOICE_DOWN_END_AFTER and getattr(self.conv, "voice_down_turns", 0) >= self.VOICE_DOWN_END_AFTER:
                self._ended = "voice_unavailable"
                await self._send({"type": "limit", "reason": "voice_unavailable", "fatal": True})
                return
        await self._audio_end(self.usage.turns)
        def ms(value: float | None) -> str:
            return "-" if value is None else str(round(value))

        # one line per turn: where the time went (numbers and closed words only; never a word that was said). `phone_turn` on a phone call, `talk_turn` in the browser (with the language: the Kannada tail, 15 Nov)
        kind = "phone_turn" if getattr(self, "is_phone", False) else "talk_turn"
        log.info("%s n=%d wait_end_of_turn_ms=%s transcript_ms=%s model_first_token_ms=%s voice_first_audio_ms=%s since_transcript_ms=%s to_first_sound_ms=%s route_ms=%s piece_wait_ms=%s tier=%s engine=%s filler=%s speculative=%s interrupted=%s held_ms=%s lang=%s quiet_set_ms=%s from_last_voice_ms=%s shadow=%s shadow_saved_ms=%s%s",
                 kind, self.usage.turns, ms(tm.heard_quiet_ms), ms(tm.stt_final_ms), ms(tm.llm_first_token_ms), ms(tm.tts_first_audio_ms), ms(tm.after_final_ms), ms(tm.first_sound_ms), ms(tm.route_ms), ms(tm.piece_wait_ms), tm.model_tier or "-", tm.tts_engine or "-",
                 tm.filler_played, tm.speculative, tm.interrupted, tm.held_ms, self.language, "-" if tm.quiet_set_ms is None else tm.quiet_set_ms, ms(tm.from_last_voice_ms), tm.shadow or "-", ms(tm.stt_final_ms) if tm.shadow == "same" else "-", self._line_numbers(tm))
        await self._send(
            {
                "type": "timings",
                "turn": self.usage.turns,
                "tier": tm.model_tier,
                "after_final_ms": None if tm.after_final_ms is None else round(tm.after_final_ms),
                "first_sound_ms": None if tm.first_sound_ms is None else round(tm.first_sound_ms),
                "engine": tm.tts_engine,
                "fallback": tm.tts_fallback,
                "interrupted": tm.interrupted,
                "speculative": tm.speculative,
                "audio_p": None if tm.audio_p is None else round(tm.audio_p, 3),
                "command": tm.command_turn,
                "audio_turn_ms": tm.audio_turn_ms,
                "audio_run_ms": tm.audio_run_ms,
                "filler": tm.filler_played,
                "held_ms": tm.held_ms,
            }
        )

    def _line_numbers(self, tm: TurnTimings) -> str:
        """More "name=value" numbers for the turn's log line, from the line the audio goes out on (a phone call adds them)."""
        return ""

    async def _say(self, text: str) -> None:
        """A short fixed line, spoken and captioned (the answer to a spoken yes or no)."""
        self._remember_said(text)
        await self._set_state("speaking")
        await self._send({"type": "caption", "who": "assistant", "text": text, "final": True, "spoken": True})
        with suppress(asyncio.CancelledError, Exception):
            async for pcm in self.tts.stream(text, self.language):
                await self.playout.write(pcm)
        await self._audio_end(self.usage.turns)

    def _tune_fillers(self) -> None:
        """When a "one moment" line may be said. Live talk: its own limits (the defaults of the Conversation). A call has its own rules (CallVoiceSession)."""
        self.conv.filler_by_situation = True   # 14 Dec 2026: the live talk's line is chosen by what the owner said (a request, a question, or neither); a call keeps its neutral lines

    def _remember_said(self, text: str) -> None:
        """A fixed line ("are you there?", "sorry, say that again?") is part of what was said: the model must see it, or the caller's answer to it reads as a new remark. Nothing is added before the
        caller's first words (the instructions already hold the opening, and a history starts with the caller)."""
        history = self.conv.session.history
        if not history or not text:
            return
        last = history[-1]
        if last.get("role") == "assistant":
            history[-1] = {"role": "assistant", "content": f"{last['content'].rstrip()} {text}"}
        else:
            history.append({"role": "assistant", "content": text})

    async def _greet(self) -> bool:
        text = self.parts.greeting_for(self.language) if self.limits.greeting else None
        if not text:
            return False
        await self._set_state("speaking")
        await self._refresh_voices()
        await self._announce_voice(0)
        await self._send({"type": "caption", "who": "assistant", "text": text, "final": True, "spoken": True})

        ready = self.parts.greeting_audio(self.language, text) if self.parts.greeting_audio is not None else None

        async def speak() -> None:
            if ready:   # rendered before the call was admitted: no wait for the voice engine
                step = 4_800   # about 100 ms of 24 kHz 16-bit audio per write
                for i in range(0, len(ready), step):
                    await self.playout.write(ready[i:i + step])
            else:
                spoken = bytearray()
                async for pcm in self.tts.stream(text, self.language):
                    spoken += pcm
                    await self.playout.write(pcm)
                if self.parts.greeting_keep is not None and spoken and not getattr(self.tts, "primary_off", "") and getattr(self.tts, "replaced", False) is not True:   # (a greeting the voice guard replaced is not kept: the safe line would open every later call)
                    with suppress(Exception):
                        self.parts.greeting_keep(self.language, text, bytes(spoken), rate=self.tts.sample_rate, engine=str(getattr(self.tts, "served_engine", "") or ""))
            await self._audio_end(0)

        self._greeting = asyncio.ensure_future(speak())
        with suppress(asyncio.CancelledError, Exception):
            await self._greeting
        return True
