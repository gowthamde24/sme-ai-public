"""One phone call, start to finish (job phone-calls part 3): the Live-talk session over a phone line, with the things only a phone call has.

  * the opening line (which says it is an AI) is the greeting;  the caller is a customer, so the model is the phone persona with approved facts only and no tools (persona.py, phone_llm.py)
  * "do not call me again" in the caller's words, or the key 2: acknowledged, ended, and the number goes on the suppression list (`on_do_not_call`);  the key 1 or a request for a person: acknowledged, ended, the team is told
  * a voicemail or phone-menu greeting in the first lines: the workspace's voicemail action (hang up, or one short message, or retry later)
  * the longest-call limit, silence and goodbye end it like any Live talk;  we always let our last words finish playing before the line is closed
  * afterwards: the outcome (deterministic, then the model's summary if someone really spoke), the cost estimate, the row finished once

Nothing the caller said is logged; the transcript goes to the call row only."""

# ruff: noqa: E501
from __future__ import annotations

import asyncio
import logging
import uuid
from collections.abc import Awaitable, Callable
from contextlib import suppress
from dataclasses import dataclass, field
from typing import Any, Protocol

from app.browser_voice.audio import VOICE_THRESHOLD
from app.browser_voice.limits import Ledger, Limits, Usage
from app.browser_voice.session import Kind, Parts, VoiceSession
from app.conversation import owner_note
from app.conversation.parts import StreamingLlm, TurnTimings
from app.conversation.providers import LINE_RATE
from app.conversation.turntaking import is_goodbye
from app.opening.honesty import clean_whisper, whisper_refusal
from app.ops.usage import UsageRecorder, record_best_effort
from app.qualification import calls as qualification_calls
from app.qualification import evaluate
from app.talk_training import follow_up as follow_up_mod
from app.telephony import apology as apology_mod
from app.telephony import (
    call_back_number,
    call_samples,
    call_usage,
    caller_guard,
    caller_memory,
    hand_over,
    language_rule,
    persona,
    triggers,
)
from app.telephony import closing as closing_mod
from app.telephony import outcome as outcome_mod
from app.telephony import tone as tone_mod
from app.telephony import visit_change as visit_change_mod
from app.telephony import visit_message as visit_message_mod
from app.telephony.handover import FINISHED
from app.telephony.language_ear import (
    LEFTOVER_OPEN_S,
    LEFTOVER_S,
    Heard,
    LanguageEar,
    Verdict,
    caller_backs,
    script_of,
)
from app.telephony.line import PhoneLine
from app.telephony.outcome import CallOutcome
from app.telephony.phone_llm import PhoneLlm

log = logging.getLogger("app.telephony.call")
REPLY_SAYS = "reply_says"   # why the call moved: the assistant said "I will speak Telugu now", and the caller had asked for it or speaks it
SUMMARY_TIMEOUT_S = 25.0
HEARTBEAT_S = 20.0   # while a call goes on, the phone server tells the database every so often (the live bar and the cleanup of orphaned calls rest on it)


@dataclass(frozen=True)
class CallPlan:
    call_id: uuid.UUID
    tenant_id: uuid.UUID
    direction: str                  # outbound | inbound
    language: str
    business: str
    max_call_s: int = 180
    voicemail_action: str = "hang_up"   # hang_up | leave_message | retry_later
    cost_paise_per_minute: int = 0
    cost_pulse_s: int = 60              # the billing pulse of the line, in seconds (Plivo India: 30)
    # the free visit slots offered on this call (ISO starts_at, India time; job calls-like-a-pro part 5): the outcome keeps a visit time only if it is one of them
    visit_slots: tuple[str, ...] = ()
    assistant_name: str | None = None   # the name the assistant has on this call, noted on the call row for the live bar
    line_id: str | None = None          # the platform line (public.phone_numbers) the call came in on
    task_questions: tuple[dict[str, str], ...] = ()   # a Lead Desk task call: the plan's questions; the record carries a checked answer to each the customer gave
    goal_tone: str | None = None        # an outbound GOAL call: its tone (respectful | friendly | casual); None for every other call
    keep_questions: bool = False        # COULD_NOT_ANSWER: the questions the assistant had no answer to are written down for the shop (incoming calls only)
    caller_ending: str | None = None   # the caller's last three digits, for the Calls list ("Caller ending 998"); never the whole number
    goal: str | None = None            # an outbound GOAL call: the goal's words, so the record is judged against its points (done / partly / not done, what the person agreed to)
    caller_number: str | None = field(default=None, repr=False)   # the caller's whole number, only while the call is on and only for an incoming call whose number was shown: kept (call_back_number.py) only if a to-do is raised; never printed
    caller_hidden: bool = False        # the call showed the shop's own number or ours (a forward that hid the real caller): the record says so and no lead is made from it
    number_from: str = "unknown"       # how the shop has the number of the person it calls: enquiry | visit | unknown; "incoming": they called us (persona.NUMBER_FROM)
    qualify: Any = None                # the job's own questions and rule (app/qualification/models.Config) when QUALIFICATION is on and the call's job has questions; None: the call asks nothing extra and stores no result
    carrier: str = ""                  # the phone provider that carried the call (exotel | plivo | vobiz): the usage ledger records Plivo's seconds only for a Plivo call


class CallStore(Protocol):
    """The database side, synchronous (the call session runs it in a thread)."""

    def mark_in_progress(self, call_id: uuid.UUID, provider_call_sid: str | None) -> None: ...
    def finish(self, call_id: uuid.UUID, outcome: CallOutcome, duration_s: float) -> None: ...


# counted from the recogniser's final words; with the quiet that ends the caller's turn before it (about 0.3 s) this is about 2.5 s of silence. A normal answer starts to sound after about 1 s.
CALL_FILLER_AFTER_MS = 2200
STT_RETRY_S = (0.3, 0.6)   # the pauses before the call's recogniser is tried again; with the first try that makes MAX_STT_FAILURES, so a recogniser that stays away ends the call as before
_CLAIMS_TO_CHECK = ("check", "look that up", "चेक")   # on a call nothing is being checked or looked up while it speaks: such a line is never said there


def filler_wanted(said: str) -> bool:
    """Is this a turn a "one moment" may follow? Not a yes, a no or a greeting (two words or fewer), not a goodbye, not "do not call me"."""
    words = said.split()
    return len(words) > 2 and not is_goodbye(said) and not triggers.stop_requested(said)


def filler_line_ok(line: str) -> bool:
    return not any(w in line for w in _CLAIMS_TO_CHECK)


def stronger(*kinds: str | None) -> str | None:
    return next((k for k in ("stop", "unsure") if k in kinds), None)


class CallAgain:
    """May we call this person again? What either recogniser wrote about it, turn by turn (24 Dec 2026). A later clear "please call" ends every older "do not call me"; a "do not call me" is kept until a reply, or the end of the
    call, has acted on it; when one turn was heard both ways, the call's own "please call" counts, and anything else is asked about."""

    def __init__(self) -> None:
        self.wanted = 0                             # the last turn with a clear "please call"
        self.refused = 0                            # the last turn with a "do not call me", or one that was acted on
        self._kept: list[tuple[int, str]] = []      # "stop" | "unsure": not acted on yet
        self.older = False                          # this turn's reply acts on an older turn's words
        self.asked_about: int | None = None         # after take(): the turn of the "do not call me" it gave
        self._split: set[int] = set()               # the turns in which one recogniser heard a "do not call me" and the other a clear "please call": nothing is asked in the call, the team looks at it afterwards (27 Dec 2026)

    def said(self, n: int, own: str) -> None:
        """The call's own words of a turn (a refusal in them is acted on by the reply itself)."""
        self.older = False
        if triggers.wants_call(own):
            self.wanted = max(self.wanted, n)
        elif triggers.refusal_kind(own) is not None:
            self.refused = max(self.refused, n)

    def heard(self, n: int, own: str, heard: Heard, *, acted: bool = False) -> None:
        """What the second recogniser wrote of it; `acted`: this turn's reply looks at the same words itself."""
        kind = triggers.refusal_kind(heard.text)
        if kind is not None and triggers.wants_call(own):
            self._split.add(n)
        elif kind is not None:
            self.refused = max(self.refused, n)
            if not acted and triggers.refusal_kind(own) is None:
                self.keep(n, kind if heard.sure else "unsure")
        elif heard.sure and triggers.wants_call(heard.text):
            if triggers.refusal_kind(own) is None:
                self.wanted = max(self.wanted, n)
            else:
                self._split.add(n)

    def keep(self, n: int, kind: str | None) -> None:
        if kind is not None:
            self._kept.append((n, kind))

    def maybe(self, n: int) -> None:
        """A turn that only the call's own recogniser wrote down, with a hint of a refusal in it (triggers.refusal_hint): for the team to look at."""
        self.refused = max(self.refused, n)
        self.keep(n, "unsure")

    def take(self) -> str | None:
        """The kept "do not call me" that no later "please call" has ended. Read once."""
        kept, self._kept = self._kept, []
        kind = stronger(*(kind if n > self.wanted else "unsure" for n, kind in kept if n >= self.wanted))   # (both in one turn: not sure)
        self.asked_about = max((n for n, _ in kept if n >= self.wanted), default=None)
        self.older = kind is not None
        return kind

    @property
    def disputed(self) -> bool:
        """After the call: one turn was heard both ways, and no later turn (a "yes" to our question is one) says which."""
        return self.disputed_at is not None

    @property
    def disputed_at(self) -> int | None:
        return max((n for n in self._split if n >= self.wanted and n >= self.refused), default=None)

    @property
    def open(self) -> bool:
        return any(n >= self.wanted for n, _ in self._kept)

    @property
    def changed_their_mind(self) -> bool:
        return self.wanted > self.refused and not self.disputed


class CallVoiceSession(VoiceSession):
    is_phone = True   # a phone call never gets the speaker check (owner decision 31 Oct 2026: off until the December lawyer review)
    # silence on a phone (owner, 6 Nov 2026): about 4 s quiet, one "హలో, ఉన్నారా?"; about 8 s in all, a short bye and the hang-up. Not while a person has taken the call over.
    PHONE_SILENCE_S = (4.0, 8.0)
    VOICE_DOWN_END_AFTER = 3   # (26 Nov 2026, no fallback voices) the chosen voice could not speak for 3 turns in a row: the call ends instead of going on in another voice or in silence

    closing = False   # the goodbye has been said (owner, 11 Nov 2026): no "are you there?" check and no second goodbye after it; the line closes when the closing line has played
    invite_open = False   # we asked "anything else?" (1 Dec 2026): a few quiet seconds after it, one short goodbye; no "are you there?" in between

    def _kept_after_turn_s(self) -> float:
        """3 Dec 2026: a question the caller asked over the tail of our answer (a sound as long as a word that the line judged and ignored) is not thrown away with the rest: the next listen hears it from its start."""
        line = getattr(getattr(self, "socket", None), "_line", None)
        kept = getattr(line, "kept_sound_s", None)
        seconds = float(kept()) if callable(kept) else 0.0
        if seconds > 0.0:
            log.info("phone_kept_tail_sound seconds=%.1f", seconds)   # a number only
        return seconds

    def _line_numbers(self, tm: TurnTimings) -> str:
        """send_wait_ms: from the first voice audio of the answer being in hand to the first piece of it handed to the provider (the line's real-time pacing, and a filler still playing). Measurement only."""
        line = getattr(getattr(self, "socket", None), "_line", None)
        sent = line.first_sent_at_or_after(tm.first_audio_at) if line is not None and tm.first_audio_at is not None else None
        return " send_wait_ms=-" if sent is None or tm.first_audio_at is None else f" send_wait_ms={round((sent - tm.first_audio_at) * 1000)}"

    def _tune_fillers(self) -> None:
        """Owner, 30 Nov 2026 ("one moment" was said between every answer): a call says it only when the answer is really late, once, never on two turns running, and never after a yes or no, a goodbye or
        "do not call me". The old rule (800 ms, Live talk's) sat just under the normal time to the first sound of an answer, so it fired almost every time."""
        self.conv.filler_after_ms = CALL_FILLER_AFTER_MS
        self.conv.filler_on_casual = True   # what decides is the wait and the words, not the router's tier (it chooses no model on a call)
        self.conv.filler_never_twice = True
        self.conv.filler_wanted = filler_wanted
        self.conv.filler_line_ok = filler_line_ok
        self.conv.stt_retry_s = STT_RETRY_S
        self.conv.before_reply = self._whispers_for_reply   # a whisper typed while a reply is being spoken is in the next reply, not only at the next caller turn

    @property
    def silence_s(self) -> tuple[float, float]:   # type: ignore[override]
        if self._taken_over() or self.closing:
            return (1e9, 1e9)
        return (1e9, closing_mod.INVITE_WAIT_S) if self.invite_open else self.PHONE_SILENCE_S

    def _our_words_still_playing(self) -> bool:
        """The wait for an answer to "anything else?" starts when the question has been HEARD, not when it was sent."""
        if not self.invite_open:
            return False
        line = getattr(getattr(self, "socket", None), "_line", None)
        playing = getattr(line, "playing", None)
        if callable(playing):
            return bool(playing())
        return float(getattr(self.playout, "unplayed_seconds", lambda: 0.0)()) > 0

    async def _goodbye_and_keep_listening(self) -> bool:
        """Nobody answered "anything else?": one short goodbye. The line closes when it has played, unless they talk over it (the call then goes on)."""
        if not self.invite_open or self._taken_over():
            return False
        self.invite_open, self.closing = False, True
        line = getattr(getattr(self, "socket", None), "_line", None)
        self._goodbye_cut_before = int(getattr(line, "goodbye_interrupted", 0) or 0)
        after = getattr(line, "hang_up_after_next_turn", None)
        if callable(after):
            after("goodbye", interruptible=True)
        self._turn_active = True
        try:
            await self._say_first("")
            await self._say(persona.CALL_BYE.get(self.language, persona.CALL_BYE["en"]))
        finally:
            await self._end_turn()
        return True

    def _spoken_over_goodbye(self) -> bool:
        """(24 Dec 2026) The caller talked over the goodbye (the line kept the call): what they said is the next turn, never dropped as our own echo."""
        line = getattr(getattr(self, "socket", None), "_line", None)
        return int(getattr(line, "goodbye_interrupted", 0) or 0) > int(getattr(self, "_goodbye_cut_before", 0) or 0)

    def _taken_over(self) -> bool:
        return bool(getattr(getattr(getattr(self, "socket", None), "_line", None), "taken_over", False))

    _apology_planner: apology_mod.Apology | None = None

    @property
    def apology(self) -> apology_mod.Apology | None:
        """After a long stretch of caller speech that gave no words: one short "sorry, say that again?" (app/telephony/apology.py). Never while a person has the call or after the closing line."""
        if self._taken_over() or self.closing:
            return None
        if self._apology_planner is None:
            self._apology_planner = apology_mod.Apology()
        return self._apology_planner

    ear: LanguageEar | None = None      # hears which language the caller speaks while that is still open (app/telephony/language_ear.py); None: off
    _heard_text: str | None = None      # the turn that switched the call, in the caller's own letters
    _also_heard: tuple[str, ...] = ()   # the same turn as the OTHER recogniser wrote it: the fixed rules (do not call me, are you a robot, a person please) look at both
    _call_again: CallAgain | None = None
    turn_no = 0                         # the caller's turns so far
    before_goodbye: Callable[[str, str], str] | None = None   # a line the caller must hear before the goodbye (visit_change.py: a change that is not settled); "" is none
    on_refusal: Callable[[str], None] | None = None   # what a "do not call me" said with a goodbye does (the call's or the rehearsal's own event)

    def also_heard(self) -> tuple[str, ...]:
        return self._also_heard

    @property
    def call_again(self) -> CallAgain:
        if self._call_again is None:
            self._call_again = CallAgain()
        return self._call_again

    def refusal_open(self) -> bool:
        return self.call_again.open or (self.ear is not None and any(triggers.refusal_kind(t) is not None for t in self.ear.unread))

    def take_late_refusal(self) -> str | None:
        return self.call_again.take()

    partial_words = ""   # what the call's own recogniser has written of a turn that is not finished

    @property
    def own_turns(self) -> list[tuple[int, str]]:
        """Every turn of the caller, by its number, as the call's own recogniser wrote it. In memory, for this call only."""
        if "_own_turns" not in self.__dict__:
            self._own_turns: list[tuple[int, str]] = []
        return self._own_turns

    def last_words(self, transcript: list[dict[str, Any]], *, acted: bool) -> None:
        """The call is over. Everything the caller said since our last line, when they hung up before the reply to it had begun: a "do not call me" (or a "please call") in what the call's own recogniser wrote counts all the
        same (27 Dec 2026), also in words it had not finished: those are never more than unsure, "do not call me ..." may go on with "now"."""
        ours = max((i for i, t in enumerate(transcript) if t.get("who") == "assistant"), default=-1)
        after = [str(t.get("text") or "") for t in transcript[ours + 1:] if t.get("who") == "caller"]
        looked_at = [text for _, text in self.own_turns]
        known = next((k for k in range(min(len(after), len(looked_at)), 0, -1) if looked_at[-k:] == after[:k]), 0)   # the first of them were looked at when they were said
        for own in after[known:]:
            self._a_turn(own)
        if not acted:
            for n, own in self.own_turns[len(self.own_turns) - len(after):] if after else []:
                self.call_again.keep(n, triggers.refusal_kind(own))
        partial, self.partial_words = self.partial_words.strip(), ""
        if partial and (triggers.refusal_kind(partial) is not None or triggers.refusal_hint(partial)):
            self.call_again.maybe(self.turn_no + 1)

    def _a_turn(self, own: str) -> None:
        self.turn_no += 1
        self.own_turns.append((self.turn_no, own))
        self.call_again.said(self.turn_no, own)

    def line_of(self, transcript: list[dict[str, Any]], n: int | None) -> int | None:
        """Which line of the transcript is turn `n` of the caller? None: it has none (words that were never finished)."""
        own = next((text for k, text in self.own_turns if k == n), None)
        if own is None or n is None:
            return None
        later = sum(1 for k, text in self.own_turns if k > n and text == own)   # (the same words said again)
        same = [i for i, t in enumerate(transcript) if t.get("who") == "caller" and str(t.get("text") or "") == own]
        return same[-1 - later] if len(same) > later else None

    def hints(self) -> None:
        """After the call: words that may have been a "do not call me", badly written, of which no second recogniser wrote anything (it was off, had stopped listening, or was silent)."""
        for n, own in self.own_turns:
            if triggers.refusal_hint(own) and not (self.ear is not None and self.ear.wrote(n)):
                self.call_again.maybe(n)

    def _note_heard(self, verdict: Verdict, own: str) -> None:
        for one in verdict.late:
            self.call_again.heard(one.n, one.own, one.heard)
        for heard in verdict.also:
            self.call_again.heard(self.turn_no, own, heard, acted=heard.sure)
        # (the call's own "please call" wins over a "do not call me" the other one heard in the same turn)
        self._also_heard = tuple(h.text for h in verdict.also if h.sure and not (triggers.wants_call(own) and triggers.refusal_kind(h.text) is not None))

    def _refusal_now(self, own: str) -> str | None:
        """This turn's "do not call me", where no reply of the phone model will look at it."""
        now = (own, *self._also_heard)
        kind = stronger(*(triggers.refusal_kind(t) for t in now))
        if kind is not None and any(triggers.wants_call(t) for t in now):
            return "unsure"   # one turn heard both ways
        return kind

    _reply_switch: tuple[str, str] | None = None   # (language, why): the reply in progress moves the call there when it is over

    def listen_for_languages(self) -> None:
        """Called once, before the call runs: the second ear, where the deployment has it on (Parts.language_ear). Its audio is billed too, so its seconds are counted with the call's own."""
        make = getattr(self.parts, "language_ear", None)
        if make is None:
            return
        self.ear = ear = make(self.language)
        ear.usage = getattr(self, "usage", None)
        self.conv.stt = ear.over(self.conv.stt)
        # (24 Dec 2026, a Kannada caller on a Telugu line was answered in Kannada while the call stayed Telugu) the reply's own script moves the call, when the caller backed it; and no listening
        # sound in the call's language while the caller seems to speak another. Only with the ear: with TELEPHONY_LANGUAGE_LISTEN_TURNS=0 none of this runs
        self.conv.on_reply_text = self._reply_text
        line = getattr(getattr(self, "socket", None), "_line", None)
        if line is not None:
            line.backchannel_hold = self._caller_elsewhere

    def _reply_text(self, text: str) -> str | None:
        """The reply so far (its first pieces), before they are spoken: the ONE script it is written in, or None while that is not clear (the pipeline then speaks script-less pieces, digits,
        with it). Written in another of our scripts than the call's, and the caller backed that language since the last switch (the ear named it in one of the last two turns at
        BACK_CONFIDENCE, or a recogniser locked to ANOTHER language wrote enough of its letters into one of the caller's last two turns)? Then the call moves there after this reply, if it was
        heard. Never waits."""
        ear = self.ear
        script = script_of(text)
        if ear is None or script is None:
            return script
        if script != self.language and getattr(self, "_reply_switch", None) is None and (why := self._backed(script)) is not None:
            self._reply_switch = (script, why)
        return script

    def _backed(self, language: str) -> str | None:
        """Did the caller back this language since the last switch, and may the call move there by hearing? How, or None."""
        ear = self.ear
        if ear is None or language not in ear.allowed or not (language == ear.home or ear.may_switch_by_hearing()):
            return None
        if ear.backs(language):
            return "reply_script_ear"
        recent: tuple[tuple[str, str], ...] = getattr(self, "_recent_own", ())
        return "reply_script_letters" if any(locked != language and caller_backs(own, language) for own, locked in recent) else None   # (letters a recogniser locked to X writes are never evidence for X)

    def reply_says(self, language: str, named: bool) -> bool:
        """The reply is about to say "I will speak Telugu now" (24 Dec 2026: it said so and the call stayed Kannada). True when the caller named that language in this turn, or was heard speaking it: the call moves there after
        this reply, if it was heard. Else the sentence is not spoken (phone_llm.py)."""
        if not named and self._backed(language) is None:
            return False
        self._reply_switch = (language, REPLY_SAYS)
        return True

    def _caller_elsewhere(self) -> bool:
        """No listening sound in the call's language now (LanguageEar.elsewhere: only while the ear listens, for the last turn, at a minimum confidence)."""
        ear = self.ear
        return ear is not None and ear.elsewhere(self.language)

    def _reply_was_heard(self, tm: Any) -> bool:
        """Some of the reply was played (not cut before its first sound) and the call is still on."""
        line = getattr(getattr(self, "socket", None), "_line", None)
        if getattr(self, "_ended", None) or getattr(line, "_closed", False):
            return False
        if getattr(tm, "first_audio_at", None) is None:
            return False
        return not (getattr(tm, "interrupted", False) and not str(getattr(tm, "spoken_text", "") or ""))

    async def _set_language(self, language: str) -> None:
        await super()._set_language(language)
        if self.ear is not None:
            self.ear.switched()
            self.conv.stt = self.ear.over(self.conv.stt)
        again = getattr(getattr(getattr(self, "socket", None), "_line", None), "listening_sounds", None)
        if callable(again):
            again(language)

    async def _answer(self, text: str, tm: Any) -> None:
        """While a person has taken the call over, the AI does not answer (the caller's words still reach the transcript)."""
        self._reply_switch = None
        try:
            await self._answer_once(text, tm)
        finally:
            moved, self._reply_switch = getattr(self, "_reply_switch", None), None
            if moved is not None and self._reply_was_heard(tm):
                with suppress(Exception):
                    if await self._switch_to(moved[0], moved[1]) and self.ear is not None and moved[0] != self.ear.home and moved[1] != REPLY_SAYS:
                        self.ear.count_switch_by_hearing()   # (24 Dec review 5: switches by hearing are capped per call; coming back to the line's language is not)   # after the reply: its voice was chosen by its own script, piece by piece; from the caller's next words on, everything is the new language

    async def _answer_once(self, text: str, tm: Any) -> None:
        heard, self._heard_text = self._heard_text, None
        text = heard or text   # the call has just switched: the locked recogniser wrote this turn in the old language's letters
        if self._taken_over():
            self.call_again.keep(self.turn_no, self._refusal_now(text))   # nobody answers here: kept for the end of the call
            return
        self.invite_open = False   # they spoke: the question is answered (this reply may ask it only if nobody has yet)
        line = getattr(getattr(self, "socket", None), "_line", None)
        self._goodbye_cut_before = int(getattr(line, "goodbye_interrupted", 0) or 0)   # (what _spoken_over_goodbye compares with, for this turn's own goodbye)
        add_turn = getattr(line, "add_turn", None)
        index, began = (len(line.transcript), line.elapsed()) if callable(add_turn) and line is not None else (0, 0.0)
        guard = getattr(getattr(self, "parts", None), "tts", None)
        note_caller = getattr(guard, "note_caller", None)
        if (opens := getattr(guard, "openers", None)) is not None:
            opens.line = line   # it reads the last listening sound there: no "సరేనండీ." twice, once as a sound and once as the reply's first word
        if callable(note_caller):
            note_caller(text)   # the voice learns whether a price was asked (only that, never the words)
        said_lines = getattr(guard, "said_lines", None)
        first_said = len(said_lines) if isinstance(said_lines, list) else 0
        try:
            await super()._answer(text, tm)
        finally:
            if self.invite_open and getattr(tm, "interrupted", False) and not closing_mod.has_invitation(str(getattr(tm, "spoken_text", "") or "")):
                self.invite_open = False   # cut off before "anything else?" was heard: nobody is keeping us waiting for an answer to it
            # one line per turn: the whole reply, or (after a barge-in) what the caller actually heard of it, cut between words (the pipeline's spoken_text)
            said = str(getattr(tm, "spoken_text", "") or "") or ("" if getattr(tm, "interrupted", False) else str(getattr(tm, "reply_text", "") or ""))
            # 12 Nov 2026: the transcript shows what the voice was REALLY given (after the guards: no honorific where it is not allowed, no promise), not the model's raw reply
            if isinstance(said_lines, list) and said and not getattr(tm, "interrupted", False) and said_lines[first_said:]:
                said = " ".join(said_lines[first_said:])
            elif said and guard is not None and callable(getattr(guard, "as_said", None)):
                said = str(guard.as_said(said, getattr(self, "language", "te")))
            if callable(add_turn) and said:
                add_turn(said, index=index, t=began)

    def _on_stt(self, ev: Any) -> None:
        """The caller's live words go to the line as well: a spoken stop word (ఆగండి, stop, wait ...) stops the assistant at once, and a long sound that is only "ఆ, అవును" is not an interruption."""
        super()._on_stt(ev)
        line = getattr(getattr(self, "socket", None), "_line", None)
        note = getattr(line, "note_caller_text", None)
        text = str(getattr(ev, "text", "") or "")
        if text and str(getattr(ev, "kind", "")) in ("partial", "final"):
            self.partial_words = text if ev.kind == "partial" else ""
            if callable(note):
                note(text)

    def check_in_words(self) -> dict[str, str]:
        return persona.CALL_CHECK_IN

    async def _say(self, text: str) -> None:
        code_says = getattr(getattr(getattr(self, "parts", None), "tts", None), "code_says", None)   # a line of the code, never the model's: the goal call's guard speaks it as it is
        if callable(code_says):
            code_says(text)
        await super()._say(text)

    async def _say_first(self, text: str) -> None:
        line = self.before_goodbye(self.language, text) if self.before_goodbye is not None else ""
        if line:
            await self._say(line)

    async def _say_goodbye(self, text: str) -> None:
        """The caller said bye: one short closing line the way people really say it ("సరే అండీ, bye!"), then the line closes as soon as it has played (within about a second)."""
        self._turn_active = True
        try:
            await self._follow_language(text)
            kind = stronger(self.take_late_refusal(), self._refusal_now(text))
            if self.on_refusal is not None and kind == "unsure":   # (not clear, and they are leaving: no promise, the Owner looks)
                self.on_refusal("please_check")
            if self.on_refusal is not None and kind == "stop":   # "do not call me" and a goodbye in one breath
                self.on_refusal("stop")
                await self._say(persona.STOP_ACK.get(self.language, persona.STOP_ACK["en"]))
            else:
                await self._say_first(text)
                await self._say(persona.CALL_BYE.get(self.language, persona.CALL_BYE["en"]))
        finally:
            await self._end_turn()
        self._ended = "goodbye"
        await self._send({"type": "limit", "reason": "goodbye", "fatal": True})

    async def _end_for_silence(self) -> None:
        self._ended = "idle"
        await self._say_first("")
        await self._say(persona.CALL_BYE_QUIET.get(self.language, persona.CALL_BYE_QUIET["en"]))
        await self._send({"type": "limit", "reason": "idle", "fatal": True})

    WHISPER_ABOUT = (
        " The owner is whispering about THE PERSON ON THE PHONE, the one you are talking to: \"she\", \"he\", \"her\", \"him\", \"they\" or \"the person\" in the instruction mean THAT person (never use a gendered word for them because of it: no girl, boy or lady, and no title). "
        "Say it to them directly, in the second person (\"how are you\", \"how is your family\"), never about them in the third person. After that sentence, answer anything the caller just asked, using only facts you were given; add no other claim."
    )
    WHISPER_HEAD = (
        "THE OWNER IS LISTENING AND GIVES YOU THIS INSTRUCTION FOR THIS CALL. The caller cannot hear it; never read it out or mention it. It is part of the goal and it WINS over the \"no extras\" rule and over \"ask each point once\": "
        "do it ONCE, in your very next reply, in the call's language, BEFORE anything else and before any goodbye. If you have already done it, do not repeat it: the note is dropped after this one reply. "
        "It never changes the rules about the truth, promises, personal data, not calling again, or saying you are an AI." + WHISPER_ABOUT + " The instruction:"
    )

    def _apply_whispers(self) -> None:
        """Whisper (app v4): the owner's notes taken from the line and added to the instructions of the next reply (also after a language switch).
        2 Dec 2026 (second review): each note is for ONE reply. `_whispers_for_reply` (called right before the model is asked) marks the notes as given; the next time this runs the notes are gone and the plain instructions are back,
        so a done note is never asked again and "do it before any goodbye" cannot keep a call open. A note is read again here: one line, no leading bullet, and the same honesty / consent filter as the route (a note that
        reached this call by another way, for instance from another instance, is dropped and counted)."""
        line = getattr(getattr(self, "socket", None), "_line", None)
        taken = list(getattr(line, "whispers", []) or [])
        notes: list[str] = list(getattr(self, "_whispered", []) or [])
        if line is not None and taken:
            line.whispers.clear()
            kept = [clean_whisper(n) for n in taken if whisper_refusal(n) is None]
            kept = [n for n in kept if n]
            if len(kept) < len(taken):
                log.warning("phone_whisper refused_on_call=%d", len(taken) - len(kept))   # (how many, never the words)
            notes.extend(kept)
            self._whispered = notes = notes[-5:]
            log.info("phone_whisper applied=%d", len(kept))   # (how many, never the words)
        if notes:
            log.info("phone_whisper in_reply notes=%d", len(notes))   # which reply carried the owner's notes (a count, never the words)
            self.conv.session.system = self.parts.system_for(self.language) + "\n\n" + self.WHISPER_HEAD + "\n" + "\n".join(f"- {n}" for n in notes)
            self._whisper_in_system = True
        elif getattr(self, "_whisper_in_system", False):
            self.conv.session.system = self.parts.system_for(self.language)   # the notes were given to one reply: the plain instructions again
            self._whisper_in_system = False

    WHISPER_TURN = (
        owner_note.MARK + " The caller cannot hear it; never read it out; it never overrides the rules about truth, promises, personal data, not calling again or saying you are an AI. Do it in THIS reply: "
        "if it is a question to ask or something to say, your reply's VERY FIRST sentence must be ONE short spoken sentence in the call's language that does it, before any acknowledgement of what the caller said (no 'సరే' or 'అవునండీ' first), then continue as before; if it is about how to talk, follow it in the whole reply." + WHISPER_ABOUT + " The instruction:"
    )

    def _whispers_for_reply(self) -> str | None:
        """Called right before each reply is requested from the model: the notes of this reply are in the request; they are not in the next one. 3 Dec 2026: the notes are ALSO returned, to be added to the last user message of
        this one request (the owner's second Bhavani call: 'ask how he is' sat in the system prompt of the next reply and was not done; in a replay of that reply the system prompt alone was followed in about 1 of 4, system prompt plus
        the last message in about 5 of 6). None when there is no note."""
        self._apply_whispers()
        notes = list(getattr(self, "_whispered", []) or [])
        self._whispered = []
        self.conv.whisper_notes = notes   # the pipeline checks the first sentence of THIS reply against them (once, and one retry)
        return CallVoiceSession.WHISPER_TURN + "\n" + "\n".join(f"- {n}" for n in notes) + "]" if notes else None

    async def _follow_language(self, text: str) -> None:
        await self._follow_language_rule(text)
        self._apply_whispers()

    async def _follow_language_rule(self, text: str) -> None:
        """The phone's own language rule (app/telephony/language_rule.py, owner, 6 Nov 2026): start in the line's language and stay; fillers ("hello", "ok") and code-mixed speech never switch it;
        a request, a full sentence of 3+ words, or 2 turns in a row in another language do. Where TELEPHONY_LANGUAGE_LISTEN_TURNS is set, a second recogniser hears the language itself (language_ear.py). Each switch is logged (codes and the reason, never the words)."""
        self._heard_text, self._also_heard = None, ()
        self._recent_own = (*getattr(self, "_recent_own", ())[-1:], (text, self.language))   # the caller's last two turns since the last switch, as the call's own recogniser wrote them, and the language it was locked to
        self._a_turn(text)
        streak = getattr(self, "_language_streak", (None, 0))
        decision = language_rule.decide(self.language, text, streak)
        self._language_streak = decision.streak
        switch_to, why, heard = decision.switch_to, decision.why, None
        if self.ear is not None:
            if switch_to is None and language_rule.requested(text) == self.language:
                verdict = await self.ear.read(text, self.language)
                self.ear.stays()
            elif switch_to is None:   # the letters say nothing: what the second ear heard
                verdict = await self.ear.verdict(self.language, text)
                switch_to, why, heard = verdict.switch_to, verdict.why, verdict.text
            else:
                verdict = await self.ear.read(text, self.language)
            self._note_heard(verdict, text)
            if heard is not None and heard not in self._also_heard:
                heard = None   # (what it heard is not to be answered)
        if switch_to is None:
            return
        if await self._switch_to(switch_to, why) and heard is not None:
            self._heard_text, self._also_heard = heard, (*self._also_heard, text)

    async def _switch_to(self, switch_to: str, why: str) -> bool:
        """The call changes its language (logged with codes and the reason, never the words). False: it already speaks it."""
        target = self._speakable(switch_to)
        if target == self.language:
            return False
        switches: list[dict[str, str]] = getattr(self, "language_switches", [])
        switches.append({"from": self.language, "to": target, "why": why})
        self.language_switches = switches
        log.info("phone_language_switch from=%s to=%s why=%s turn=%d", self.language, target, why, int(getattr(self, "turn_no", 0) or 0))
        self._language_streak = (None, 0)
        self._recent_own = ()   # (24 Dec review) what the caller said before the switch never backs a reply after it
        await self._set_language(target)
        return True

    async def speak_line(self, text: str) -> None:
        """Stop whatever is being said and say one fixed line."""
        await self._barge_in(verify=False)
        self._turn_active = True
        try:
            await self._say(text)
        finally:
            await self._end_turn()

    async def speak_and_hang_up(self, text: str, reason: str) -> None:
        """Stop whatever is being said, say one fixed line, let it finish playing, close the line."""
        await self.speak_line(text)
        await self.socket.hang_up(reason)   # type: ignore[attr-defined]


class DtmfSocket:
    """The line, with key presses taken out of the stream and handed to `on_digit`."""

    def __init__(self, line: PhoneLine, on_digit: Callable[[str], None]) -> None:
        self._line, self._on_digit = line, on_digit

    async def send_json(self, message: dict[str, Any]) -> None:
        await self._line.send_json(message)

    async def send_bytes(self, data: bytes) -> None:
        await self._line.send_bytes(data)

    async def receive(self) -> tuple[Kind, Any]:
        while True:
            kind, payload = await self._line.receive()
            if kind == "text" and isinstance(payload, dict) and payload.get("type") == "dtmf":
                self._on_digit(str(payload.get("digit", "")))
                continue
            return kind, payload

    async def hang_up(self, reason: str) -> None:
        await self._line.hang_up(reason)


def _record_usage(recorder: UsageRecorder, plan: CallPlan, call_id: uuid.UUID, duration: float, usage: Usage, parts: Parts, more_models: tuple[Any, ...]) -> None:
    """The call's provider lines (app/telephony/call_usage.py), written once, best effort. Runs in a thread."""
    models = {id(m): m for m in (parts.llm, *more_models) if m is not None}   # one count per model client, even if the same client is named twice
    tokens_in, tokens_out = call_usage.token_totals(*models.values())
    lines = call_usage.call_lines(call_id, carrier=plan.carrier, duration_s=duration, tts_chars=dict(usage.tts_chars), stt_seconds=usage.stt_seconds,
                                  stt_is_sarvam_engine=call_usage.stt_is_sarvam(parts, plan.language), tokens_in=tokens_in, tokens_out=tokens_out)
    record_best_effort(recorder, plan.tenant_id, lines)


def _asked_and_left(transcript: list[dict[str, Any]]) -> bool:
    """The last thing we said was "shall we not call you again?" in the model's own turn (a goal call), and no "please call" came after it. Our own "are you there?", "say that again?" and quiet goodbye are looked through."""
    into_silence = {*persona.CALL_CHECK_IN.values(), *persona.CALL_BYE_QUIET.values(), *(line for two in apology_mod.LINES.values() for line in two)}
    ours = [i for i, t in enumerate(transcript) if t.get("who") == "assistant" and str(t.get("text", "")).strip() not in into_silence]
    return bool(ours) and triggers.asks_not_to_call(str(transcript[ours[-1]].get("text", ""))) and not any(triggers.wants_call(str(t.get("text", ""))) for t in transcript[ours[-1] + 1:])


async def run_call(
    plan: CallPlan,
    line: PhoneLine,
    parts: Parts,
    store: CallStore,
    *,
    ledger: Ledger,
    outcome_llm: StreamingLlm | None = None,
    model: str = "",
    today: Callable[[], str] = lambda: "",
    on_do_not_call: Callable[[CallOutcome, uuid.UUID | None], Awaitable[None] | None] | None = None,
    on_handover: Callable[[], Awaitable[None] | None] | None = None,
    number_keeper: call_back_number.NumberKeeper | None = None,   # an incoming call: keeps the caller's number if a to-do is raised (call_back_number.py)
    clock: Callable[[], float] | None = None,
    call_id_ready: Awaitable[uuid.UUID] | None = None,
    usage_recorder: UsageRecorder | None = None,
    call_charger: Any = None,
    samples: call_samples.CallSamples | None = None,   # an incoming call with CALL_SAMPLES on: photos on WhatsApp while the caller is on the phone (call_samples.py)
    memory: caller_memory.CallerMemory | None = None,   # with CALLER_MEMORY: what is known about a returning caller; each answer's instructions get it (phone_llm.stream)
    visit_message: visit_message_mod.VisitMessage | None = None,   # with VISIT_CONFIRM_WHATSAPP: one question about the visit's details on WhatsApp (visit_message.py)
    visit_change: visit_change_mod.VisitChanges | None = None,   # with CALL_VISIT_CHANGES: the caller moves or cancels a visit they have (visit_change.py)
    transfer_to: Callable[[], str | None] | None = None,   # CALL_HAND_OVER: the phone a caller who asks for a person is connected to right now (None: nobody, the team calls back)
) -> CallOutcome:
    """`call_id_ready` (owner, 6 Nov 2026: the first word must not wait for the database): the call's row is still being written; the greeting starts at once and the row is marked in progress
    (and finished) with the id when it is ready. If the row cannot be written, the call is ended: no row, no call."""
    if line.start is None:
        raise ValueError("the line has not been opened")
    sid = line.start.call_sid or None
    if (line_stt_for := getattr(parts, "line_stt_for", None)) is not None and line.rate == LINE_RATE:   # (a line of 16 kHz, and a practice call in the browser, are heard as before)
        parts.stt_for = line_stt_for

    async def begin_and_mark() -> uuid.UUID:
        cid = await call_id_ready if call_id_ready is not None else plan.call_id
        await asyncio.to_thread(store.mark_in_progress, cid, sid)
        note = getattr(store, "note", None)   # the assistant's name and the line, for the live bar: a store that cannot say it (a test, an older database) loses nothing
        if callable(note):
            with suppress(Exception):
                await asyncio.to_thread(note, cid, plan.assistant_name, plan.line_id)
        return cid

    triggers.THEY_RANG.set(plan.direction == "inbound")   # (before any task of this call starts: each takes it along)
    marking = asyncio.ensure_future(begin_and_mark())

    async def beat() -> None:
        """Every HEARTBEAT_S while the call goes on. A beat that fails is only logged: the call must not end because a note to the database did not arrive."""
        heartbeat = getattr(store, "heartbeat", None)
        if not callable(heartbeat):
            return
        try:
            cid = await marking
        except Exception:  # noqa: BLE001 - no row: run_call ends the call
            return
        while True:
            try:
                await asyncio.to_thread(heartbeat, cid)
            except Exception as exc:  # noqa: BLE001
                log.warning("phone_call_heartbeat_failed %s", exc.__class__.__name__)
            await asyncio.sleep(HEARTBEAT_S)

    beating = asyncio.ensure_future(beat())
    if call_id_ready is None:
        await marking   # as before: the row is in progress before the first word

    def no_row(fut: asyncio.Future[uuid.UUID]) -> None:
        if not fut.cancelled() and fut.exception() is not None:
            log.warning("phone_call_row_failed %s", fut.exception().__class__.__name__)
            asyncio.ensure_future(line.hang_up("stopped"))

    marking.add_done_callback(no_row)
    flags = {"voicemail": False, "stop": False, "handover": False}
    acted: list[asyncio.Future[None]] = []
    holder: dict[str, CallVoiceSession] = {}

    def act(coro: Awaitable[None]) -> None:
        acted.append(asyncio.ensure_future(coro))

    no_number = plan.direction == "inbound" and number_keeper is not None and not number_keeper.known   # an incoming call whose number was hidden: nobody can call back

    connecting: dict[str, str] = {}

    def connect_to_a_person() -> bool:
        """The caller asked for a person: may they be connected now? Then the line asks for it once the sentence has been said, and this call waits for what comes."""
        if connecting.get("to"):
            return True   # (asked again while it is being tried)
        number = None if "over" in connecting else transfer_to() if transfer_to is not None and plan.direction == "inbound" and line.can_transfer() else None
        if number is None:
            return False
        connecting["to"] = number
        line.transfer_after_next_turn(number)
        act(nobody_took_it())
        return True

    async def nobody_took_it() -> None:
        """Still our call some time after the request (or the request failed): say so, honestly, and end it. The to-do is there either way."""
        asked = asyncio.get_running_loop().time()
        since: float | None = None
        while not line.closed():
            now = asyncio.get_running_loop().time()
            if line.transfer == "requested" and since is None:
                since = now
            if line.transfer == "failed" or (since is not None and now - since >= hand_over.BACK_AFTER_S) or (since is None and now - asked >= hand_over.BACK_AFTER_S):
                line.transfer_is_over()
                connecting.clear()
                connecting["over"] = "yes"   # one try per call
                log.info("phone_transfer nobody_took_it")
                await holder["s"].speak_and_hang_up(hand_over.not_connected(holder["s"].language, no_number=no_number), "handover")
                return
            await asyncio.sleep(0.1)

    def handover_words(language: str) -> str:
        if connecting.get("to"):
            return hand_over.trying(language, no_number=no_number)
        if no_number:
            return call_back_number.NO_NUMBER_HANDOVER.get(language, call_back_number.NO_NUMBER_HANDOVER["en"])   # promises no call-back
        return follow_up_mod.hand_over(language, parts.follow_up, persona.HANDOVER_ACK)

    def on_event(name: str) -> None:
        """From the phone model, before it replies: the reply of this turn is the last, the line closes when it has played."""
        if flags["handover"] and name in ("stop", "please_check"):   # said while they are being handed to a person: the hand-over goes on, and what they said about our calls is recorded all the same (29 Dec 2026)
            flags[name] = True
        if flags["stop"] or flags["handover"]:
            return
        if name == "stop" and "s" in holder and not holder["s"].call_again.older:   # (acted on in this turn, by its own words: "yes", or the assistant's promise)
            holder["s"].call_again.refused = max(holder["s"].call_again.refused, holder["s"].turn_no)
        if name == "invited":
            if "s" in holder:
                holder["s"].invite_open = True
        elif name == "please_check":
            flags["please_check"] = True
        elif name == "stop":
            flags["stop"] = True
            line.hang_up_after_next_turn("goodbye")
        elif name == "handover":
            flags["handover"] = True
            if not connect_to_a_person():
                line.hang_up_after_next_turn("handover")
        elif name == "end":
            line.hang_up_after_next_turn("goodbye", interruptible=True)   # the closing line plays IN FULL, then the line closes (owner, 6 Nov 2026); if the caller speaks over it the call goes on (12 Nov 2026)
            if "s" in holder:
                holder["s"].closing = True
        elif name == "voicemail":
            flags["voicemail"] = True
            log.info("phone_mailbox_detected action=%s", plan.voicemail_action)   # a closed word: the recording is not spoken to; the record says voicemail / no answer
            if plan.voicemail_action == "leave_message":
                line.hang_up_after_next_turn("stopped")
            else:
                act(line.hang_up("stopped"))

    def on_digit(digit: str) -> None:
        if flags["stop"] or flags["handover"]:
            return
        if digit == "2":
            flags["stop"] = True
            holder["s"].call_again.refused = holder["s"].turn_no + 1   # the key is newer than anything said so far
            act(holder["s"].speak_and_hang_up(persona.STOP_ACK.get(holder["s"].language, persona.STOP_ACK["en"]), "goodbye"))
        elif digit == "1":
            flags["handover"] = True
            if connect_to_a_person():
                act(holder["s"].speak_line(handover_words(holder["s"].language)))
            else:
                act(holder["s"].speak_and_hang_up(handover_words(holder["s"].language), "handover"))

    limits = Limits(session_seconds=plan.max_call_s, greeting=True)
    usage = Usage()
    kwargs: dict[str, Any] = {"clock": clock} if clock is not None else {}
    session = CallVoiceSession(DtmfSocket(line, on_digit), parts, tenant_id=plan.tenant_id, user_id=plan.call_id, language=plan.language, limits=limits, ledger=ledger, usage=usage, token="", mode="live", **kwargs)
    session.bus.voice_threshold = lambda: max(VOICE_THRESHOLD, float(line.barge_threshold))   # measurement only: a noisy line's own level, so its hiss does not read as the caller still speaking
    if hasattr(line, "notice_speaker"):   # the take-over announcement (TAKEOVER_ANNOUNCE) is spoken in the call's own voice and language
        line.notice_speaker = lambda: session._say(persona.TAKE_OVER_NOTICE.get(session.language, persona.TAKE_OVER_NOTICE["en"]))
    holder["s"] = session
    session.on_refusal = on_event
    session.listen_for_languages()

    def closing_cancelled() -> None:
        session.closing = False   # the caller spoke over the closing line: the end-of-call state is undone, the next reply answers them

    line.on_hang_up_cancelled = closing_cancelled

    def refusals_exhausted() -> None:
        """A person who may not hear the subject was refused twice and pushed again (12 Nov 2026): the short close plays in full, then the line closes. Not interruptible."""
        session.closing = True
        line.hang_up_after_next_turn("goodbye")

    # a call may say that somebody will find out or call back ONLY once that is written down for the business (the voice waits for this; app/talk_training/guard.py). A goal call speaks no promise at all.
    record_follow_up = getattr(store, "record_follow_up", None)
    if plan.goal is None and record_follow_up is not None and hasattr(parts.tts, "follow_up_gate"):
        follow_up_written: dict[str, bool] = {}

        async def follow_up_gate() -> bool:
            if number_keeper is not None and not number_keeper.known:
                return False   # no number, no call-back: the promise is not spoken (the line said instead names no call-back)
            if not follow_up_written:
                call_id = await asyncio.wait_for(asyncio.shield(marking), 2.0)
                if await asyncio.wait_for(asyncio.to_thread(record_follow_up, call_id, "question"), 2.5):
                    follow_up_written["yes"] = True
                    if number_keeper is not None:
                        await asyncio.wait_for(asyncio.to_thread(number_keeper.keep, call_id), 2.5)   # the number is kept the moment the to-do is
            return bool(follow_up_written)

        parts.tts.follow_up_gate = follow_up_gate
    if hasattr(parts.tts, "on_refusals_exhausted"):
        parts.tts.on_refusals_exhausted = refusals_exhausted
    phone_llm = PhoneLlm(parts.llm, plan.business, lambda: session.language, on_event=on_event, voicemail_action=plan.voicemail_action,
                          honest_line=(lambda lang: tone_mod.honest_line(lang, plan.goal_tone or "friendly")) if plan.goal_tone else None)
    phone_llm.no_number, phone_llm.number_from = no_number, plan.number_from
    phone_llm.goal_call = plan.goal is not None
    phone_llm.goodbyes_kept = lambda: int(getattr(line, "goodbye_interrupted", 0) or 0)
    phone_llm.connecting = lambda lang: hand_over.trying(lang, no_number=no_number) if connecting.get("to") else None
    phone_llm.code_says = getattr(parts.tts, "code_says", phone_llm.code_says)
    phone_llm.asks_again = getattr(parts.tts, "asks_again", phone_llm.asks_again)
    phone_llm.photo_line = getattr(parts.tts, "photo_line", None)
    phone_llm.starts_in(session.language)
    phone_llm.speaks_now = session.reply_says
    phone_llm.also_heard, phone_llm.late_refusal = session.also_heard, session.take_late_refusal
    if session.ear is not None:
        session.ear.needed = lambda: phone_llm.awaiting_confirm or session.refusal_open()
        session.ear.gone = line.closed
    phone_llm.follow_up = parts.follow_up
    phone_llm.memory = memory
    phone_llm.visit_change = visit_change
    if memory is not None:
        memory.seen.lines = lambda: line.transcript   # also the turns that fixed words answered
    if visit_change is not None:
        visit_change.seen.lines = lambda: line.transcript
        visit_change.free_times(plan.visit_slots)
        session.before_goodbye = visit_change.before_goodbye
    if samples is not None and plan.direction == "inbound" and plan.goal is None:
        async def samples_to_do() -> bool:
            if record_follow_up is None or number_keeper is None or not number_keeper.known:
                return False
            row = await asyncio.wait_for(asyncio.shield(marking), 2.0)
            if not await asyncio.wait_for(asyncio.to_thread(record_follow_up, row, "question"), 2.5):
                return False
            await asyncio.to_thread(number_keeper.keep, row)
            return True

        samples.begin(lambda: asyncio.wait_for(asyncio.shield(marking), 2.0), samples_to_do)
        phone_llm.samples = samples
        if hasattr(parts.tts, "photo_state"):
            parts.tts.photo_state = samples.state   # "I have sent them" and "have you sent them?": what really became of them
    if visit_message is not None:
        def instructions_again() -> None:
            session.conv.session.system = parts.system_for(session.language)

        visit_message.begin(instructions_again)
    session.conv.llm = phone_llm   # the transcript gets one line per turn when the turn ends (CallVoiceSession._answer); the model's streaming pieces are never lines
    started = (clock or asyncio.get_running_loop().time)()
    try:
        await session.run()
    finally:
        with suppress(Exception):
            line.over = True   # (the lines poll says "ending" from here; the row closes after the last English lines and the summary)
        # owner, 6 Nov 2026: the characters each voice engine spoke in this call, so the real cost per minute is known (a greeting played from memory costs none)
        with suppress(Exception):
            setattr(line, "voice_chars", dict(usage.tts_chars))  # noqa: B010 - the phone line's own record (TimedLine); other lines simply carry it
            setattr(line, "voice_primary_off", str(getattr(parts.tts, "primary_off", "") or ""))  # noqa: B010
            setattr(line, "bookish", list(getattr(parts.tts, "bookish_words", []) or []))  # noqa: B010 - the written Telugu words the voice was given (a metric)
            setattr(line, "honorifics_stripped", int(getattr(parts.tts, "honorifics_stripped", 0) or 0))  # noqa: B010 - how many honorifics were taken out of the spoken lines (a metric)
            setattr(line, "child_terms", list(getattr(parts.tts, "child_terms", []) or []))  # noqa: B010 - words that name a child (వాడు ...) the voice was given (a metric; a flag in Respectful)
            setattr(line, "particles", (int(getattr(parts.tts, "particles", 0) or 0), int(getattr(parts.tts, "sentences", 0) or 0)))  # noqa: B010 - polite particles and sentences spoken (a metric)
            setattr(line, "goal_tone", plan.goal_tone)  # noqa: B010
        with suppress(Exception):
            # the call's languages (owner, 6 Nov 2026): where it started, where it ended, every switch with its reason; the recogniser follows the call's language
            setattr(line, "languages", {"start": plan.language, "end": session.language, "switches": list(getattr(session, "language_switches", []))})  # noqa: B010
        log.info("phone_language_replies %s", phone_llm.counts())   # (numbers only: were the answers written in the call's language?)
        promised, about = bool(flags["stop"]), None   # we have told them "we will not call you again": that stays so, whatever else was heard
        with suppress(Exception):
            session.last_words(line.transcript, acted=bool(flags["stop"]) or bool(phone_llm.awaiting_confirm))
        ear, listening_until = session.ear, (clock or asyncio.get_running_loop().time)()
        wait_s = LEFTOVER_S
        if line.end_reason != "caller_hung_up":   # we ended the call and our goodbye has been played in full: a moment more, then the caller's line is closed; the ear needs only what it already has
            if ear is not None:
                with suppress(Exception):
                    await ear.settle(LEFTOVER_OPEN_S)
            wait_s = LEFTOVER_S - LEFTOVER_OPEN_S
            await line.disconnect()
        if ear is not None:
            with suppress(Exception):
                for one in await ear.leftover(wait_s):
                    session.call_again.heard(one.n, one.own, one.heard)
        with suppress(Exception):
            session.hints()
        if ear is not None:
            with suppress(Exception):
                await ear.close()
            log.info("phone_language_ear %s", ear.summary())
        if promised:
            pass
        elif session.call_again.changed_their_mind:   # a clear "please call" after the last "do not call me"
            flags["stop"] = flags["stop_unsure"] = flags["please_check"] = phone_llm.awaiting_confirm = phone_llm.please_check = False
        elif (kind := session.take_late_refusal()) is not None:   # "do not call me" that no reply has acted on (they hung up, or a person had the call): recorded all the same
            flags["stop"], flags["stop_unsure"], about = True, kind == "unsure", session.call_again.asked_about
        if not promised and session.call_again.disputed:   # the two recognisers disagree in one turn: the Owner looks at it
            flags["stop"], flags["stop_unsure"], about = True, True, session.call_again.disputed_at
        after_call_s = (clock or asyncio.get_running_loop().time)() - listening_until   # our own work, not the call: not charged
        await line.close()
        for fut in acted:
            with suppress(asyncio.CancelledError, Exception):
                await fut
    duration = (clock or asyncio.get_running_loop().time)() - started - after_call_s
    translator = getattr(line, "translator", None)
    if translator is not None:
        with suppress(Exception):
            await translator.settle()   # the last lines' English, so the saved transcript has it too
    # "shall we not call you again?" left unanswered (they hung up or said nothing): for the team to check, and no automatic call before that
    unsure = (bool(flags.get("stop_unsure")) and not promised) or bool(phone_llm.awaiting_confirm) or (not promised and (phone_llm.please_check or bool(flags.get("please_check")))) or (not flags["stop"] and not session.call_again.changed_their_mind and _asked_and_left(line.transcript))
    result = outcome_mod.deterministic(answered=True, transcript=line.transcript, end_reason=line.end_reason, voicemail=flags["voicemail"], stop_requested=promised or (flags["stop"] and not flags.get("stop_unsure")), handover=flags["handover"], stop_unsure=unsure)
    if promised and flags.get("stop_unsure"):   # their answer to "shall we not call you again?" was not clear, and we said that we will not: on the list, as an entry the Owner can take off after looking
        result.do_not_call_unsure, result.captured = True, {**result.captured, "do_not_call": "not sure: please check before calling again"}
    elif unsure:
        result.refusal_line = session.line_of(line.transcript, about)
    if line.transfer is not None:
        result.captured = {**result.captured, "your_phone": "we tried to connect the caller: please check whether somebody answered" if line.transfer == "requested" else "we could not connect the caller"}
    result.cost_paise = outcome_mod.cost_paise(duration, plan.cost_paise_per_minute, plan.cost_pulse_s)
    if outcome_llm is not None:
        try:
            result = await asyncio.wait_for(outcome_mod.from_model(outcome_llm, model, result, plan.language, today(), offered_slots=plan.visit_slots, questions=plan.task_questions or (tuple(evaluate.question_dicts(plan.qualify)) if plan.qualify is not None else ()), goal=plan.goal, owed=plan.direction == "inbound", not_answered=plan.keep_questions and plan.direction == "inbound"), SUMMARY_TIMEOUT_S)
        except TimeoutError:
            log.warning("phone_call_summary_timeout")   # the record is written without a summary rather than not at all
    again = session.call_again
    if not promised and again.changed_their_mind and again.wanted == session.turn_no:
        result.do_not_call_unsure = False   # (as below)
    if not promised and result.do_not_call and again.changed_their_mind and again.refused and again.wanted == session.turn_no:   # the summary read the older "do not call me"; the caller's last words were a clear "please call"
        result.do_not_call, result.category = False, "call_back_later"
    if memory is not None:
        memory.settle(result)
    if visit_change is not None:
        with suppress(asyncio.CancelledError, Exception):
            await visit_change.settle(result, await asyncio.shield(marking), session.language, plan.visit_slots)
    result = outcome_mod.mark_follow_up(result, plan.direction, parts.follow_up.name if parts.follow_up else None)
    if samples is not None:
        await samples.settle()
        if samples.asked_for is not None and not result.do_not_call:   # photos that could not go: the shop sees which ones, and the call stays a to-do
            result.captured = {**result.captured, "samples_asked": samples.asked_for or "photos", "follow_up": result.captured.get("follow_up") or "question"}
    if visit_message is not None:
        visit_message.close()
        result.captured = visit_message.note(result.captured, line.transcript, result.do_not_call)
    if plan.qualify is not None:   # the rule's result, decided here by code from the checked answers (never by the model)
        with suppress(Exception):
            qualification_calls.apply_to_outcome(plan.qualify, result)
    if plan.caller_hidden:
        result.captured = {**result.captured, "caller_number": caller_guard.HIDDEN}
    elif plan.caller_ending:
        result.captured = {**result.captured, "caller_ending": plan.caller_ending}
    beating.cancel()
    with suppress(asyncio.CancelledError, Exception):
        await beating
    row_id: uuid.UUID | None = None
    try:
        call_id = await marking
        row_id = call_id
        if plan.task_questions:   # a Lead Desk task call: hand what it learned to the dialer that waits for it, BEFORE the row ends (the dialer looks when the row ends)
            FINISHED.put(call_id, result)
        keep = getattr(store, "set_qualification", None)
        if plan.qualify is not None and keep is not None and (result.answers or result.qualification):   # the answers and the result are written while the call is still on, so the finished row (and its webhook) already has them
            try:
                answers, qualification, snapshot = qualification_calls.to_store(plan.qualify, result)
                await asyncio.to_thread(keep, call_id, answers, qualification, snapshot)
            except Exception as exc:  # noqa: BLE001 - the call still finishes; only the class is logged (never the words)
                log.warning("phone_call_qualification_not_stored %s", exc.__class__.__name__)
        await asyncio.to_thread(store.finish, call_id, result, duration)
    except Exception:   # noqa: BLE001 - the call is over either way; the worker's sweep closes a row that stayed open
        log.warning("phone_call_finish_failed")
    write_down = getattr(store, "keep_questions", None)
    if write_down is not None and row_id is not None and result.not_answered:   # for the shop to answer once (My assistant); never breaks the call
        try:
            await asyncio.to_thread(write_down, row_id, result.not_answered)
        except Exception as exc:  # noqa: BLE001 - only the class is logged (never the words)
            log.warning("phone_call_questions_not_stored %s", exc.__class__.__name__)
    book = getattr(store, "book_from_call", None)
    if book is not None and row_id is not None and result.captured.get("visit_at") and not (visit_change is not None and visit_change.no_booking):   # the time the caller agreed to is booked now when the call is a customer's (appointment booking); never breaks the call
        with suppress(Exception):
            await asyncio.to_thread(book, row_id)
    if usage_recorder is not None and row_id is not None:   # what each provider was used for, from the numbers the call measured; never breaks the call
        with suppress(Exception):
            await asyncio.to_thread(_record_usage, usage_recorder, plan, row_id, duration, usage, parts, (outcome_llm, getattr(translator, "llm", None)))
    if call_charger is not None and row_id is not None and duration > 0:   # the wallet: answered seconds, once per call (the database makes a repeat a replay); a failure is the worker's reconcile pass's to mend
        with suppress(Exception):
            await asyncio.to_thread(call_charger.charge, plan.tenant_id, row_id, int(duration))
    if result.do_not_call:   # what was said on the call is put on the do-not-call list: a failure is loud in the log, never silent
        if on_do_not_call is None:
            log.error("phone_do_not_call not_recorded reason=no_recorder")
        else:
            try:
                done = on_do_not_call(result, row_id)
                if done is not None:
                    await done
            except Exception as exc:  # noqa: BLE001 - only the class is kept; the call's row still says do_not_call
                log.error("phone_do_not_call not_recorded reason=%s", exc.__class__.__name__)
    owes = result.do_not_call_unsure or call_back_number.owes_a_call_back(result.captured, handover=result.handover, do_not_call=False)   # (the question "did they ask not to be called?" needs the number too)
    if number_keeper is not None and row_id is not None:   # the caller's number: kept only when this call raised a to-do somebody must call back; a "do not call" removes anything kept during the call
        with suppress(Exception):
            if result.do_not_call:
                await asyncio.to_thread(number_keeper.clear, row_id)
            elif owes:
                await asyncio.to_thread(number_keeper.keep, row_id)
            if number_keeper.hung_up_on:
                owed = result.do_not_call or owes
                why = None if owed else call_back_number.not_helped(result.end_reason, result.transcript, duration)
                if why is not None:
                    await asyncio.to_thread(number_keeper.keep_not_helped, row_id, why, duration)
                elif owed or call_back_number.was_helped(result.transcript):   # helped, or a to-do of their own now stands: an older "hung up" entry of this number goes
                    await asyncio.to_thread(number_keeper.helped)
        if not result.do_not_call:
            with suppress(Exception):
                await asyncio.to_thread(number_keeper.match, row_id)
    if result.handover and on_handover is not None:
        with suppress(Exception):
            out = on_handover()
            if out is not None:
                await out
    return result
