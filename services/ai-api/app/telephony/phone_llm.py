"""The phone assistant's model, with the rules of a call in code (job phone-calls part 3). Wraps a streaming model and decides, BEFORE the model is asked, the replies a call must get right every time:

  * "are you a robot?" -> the honest answer from `opening.honesty`, never the model's; when something else was asked in the same breath, the model answers that after it;
  * "do not call me again" -> the fixed acknowledgement, and the call ends after it;
  * a voicemail or phone-menu greeting in the first lines -> nothing is said to it (or, if the workspace asked for a message, one short fixed message), and the call ends;
and, after the model, it cuts any reply that starts to claim it is human and puts the honest answer in its place.
`on_event("stop" | "voicemail" | "handover")` tells the call session, which closes the line after the audio of this turn has played.
An invitation ("anything else?") ends the turn (app/telephony/closing.py): nothing after it is spoken and nothing hangs up; `on_event("invited")` tells the session to wait a few seconds for the answer."""

# ruff: noqa: E501
from __future__ import annotations

import logging
import re
from collections.abc import AsyncGenerator, AsyncIterator, Callable
from contextlib import aclosing

from app.conversation import own_thoughts, owner_note
from app.conversation.parts import StreamingLlm
from app.opening.honesty import (
    about_the_goods,
    about_this_thing,
    asked_beside,
    asked_besides,
    claims_to_be_human,
    is_identity_question,
)
from app.talk_training import follow_up as follow_up_mod
from app.telephony import (
    apology,
    call_back_number,
    call_samples,
    caller_memory,
    closing,
    general_rules,
    language_rule,
    owner_wish,
    persona,
    photo_claims,
    price_note,
    tone,
    triggers,
    visit_change,
    visit_question,
)

logger = logging.getLogger(__name__)

SENTENCE_END = re.compile(r"[.!?\u0964]+[\"')\u201d]*(?:\s+|$)")
_SHORTENED = re.compile(r"(?:^|[\s(])(?:rs|dr|st|రూ|డా|रु|रू|डॉ|ರೂ|ಡಾ)$", re.IGNORECASE)   # "Rs. 900", "Dr. Rao": no sentence ends here
_NUMBER_OR_NO = re.compile(r"(?:\d|(?:^|[\s(])nos?)$", re.IGNORECASE)   # "2." can go on as "2.5", "No." as "No. 5"; when a word follows, it was the end
_ONLY_NO = re.compile(r"\W*(?:no|yes|yeah|అవును|కాదు|లేదు|हाँ|हां|जी|नहीं|ಹೌದು|ಇಲ್ಲ|ಅಲ್ಲ)(?![\w\u0900-\u0d7f])", re.IGNORECASE)


def first_sentence(text: str) -> int:
    """Where the first whole sentence of a reply that is still arriving ends (0: not yet). A short beginning ("No, sir.") waits for what comes after it."""
    for m in SENTENCE_END.finditer(text):
        before, after = text[:m.start()], text[m.end():m.end() + 1]
        if text[m.start()] == "." and (_SHORTENED.search(before) or (_NUMBER_OR_NO.search(before) and (not after or after.isdigit()))):
            continue
        words = len(before.split())
        if words >= (4 if _ONLY_NO.match(before) else 2):
            return m.end()
    return 0

DECIDED = frozenset({"stop", "stop_unsure", "handover", "voicemail"})
VOICEMAIL_LOOKS = 2   # only the first lines of a call can be a mailbox greeting


GOODBYE_AT_END = re.compile(r"(?:\bbye(?:\s+bye)?|\bgoodbye|\bhave an? (?:good|nice|great|lovely|wonderful) (?:day|evening|night|one)(?:,? [a-z'’]{1,12})?|\btake care|బై|బాయ్|అలవిదా|अलविदा|ಬೈ|பை)[\s!.\u0964,)\"']*$", re.IGNORECASE)   # the reply ends on a goodbye word


class PhoneLlm:
    def __init__(self, inner: StreamingLlm, business: str, language: Callable[[], str], *, on_event: Callable[[str], None] | None = None, voicemail_action: str = "hang_up",
                 honest_line: Callable[[str], str | None] | None = None) -> None:
        self._inner, self._business, self._language = inner, business, language
        self._on_event, self._voicemail_action = on_event, voicemail_action
        self.follow_up: follow_up_mod.FollowUp | None = None   # who the hand-over line names (set by the call and the rehearsal); None: the team
        self._honest_line = honest_line   # an outbound goal call's own honest answer (no "I will get your work done": a promise); None: the standard words
        self.code_says: Callable[[str], None] = lambda _line: None   # tells the voice's guard that the next words are the code's own (app/talk_training/guard.py)
        self.asks_again: Callable[[str], None] = lambda _line: None   # a question of ours that is said once more, or "anything else?": checked like the model's words, but not dropped as a repeat (guard.py)
        self.photo_line: Callable[[str], str] | None = None   # the true line about photos on an incoming call (the voice guard's, app/telephony/photo_claims.py); None: "did you send them?" goes to the model
        self.honest_answers = 0
        self.no_number = False   # an incoming call whose number was hidden: nobody can call back, so the hand-over line promises nothing (call_back_number.py)
        self.samples: call_samples.CallSamples | None = None   # photos on WhatsApp during the call (CALL_SAMPLES and the business's own choice); None or not on: nothing here changes
        self.memory: caller_memory.CallerMemory | None = None   # what is known about a returning caller (CALLER_MEMORY); None: nothing here changes
        self.visit_change: visit_change.VisitChanges | None = None   # moving or cancelling a visit on the call (CALL_VISIT_CHANGES); None: nothing here changes
        self.awaiting_confirm = False   # "shall we not call you again?" was asked and not yet answered: a call that ends now counts as "do not call" (for the Owner to review)
        self.late_refusal: Callable[[], str | None] = lambda: None   # "stop" | "unsure": a "do not call me" that recogniser was late with, or not sure of; read once
        self.also_heard: Callable[[], tuple[str, ...]] = tuple   # the same turn as a second recogniser wrote it (a caller in another language than the call's: app/telephony/language_ear.py); the fixed rules below look at both
        self._denied = False            # a reply about the goods ended on "it is not a machine" and named no goods
        self.number_from = "unknown"    # how the shop has this person's number, for "who gave you my number?" (persona.NUMBER_FROM)
        self.please_check = False       # their answer to that question was not clear: the call went on, and the Owner looks before anybody calls them again
        self._offered = False           # "if you do not want our calls, tell me" was the last thing said
        self._kept: list[str] | None = None   # events of the reply that is being looked at after a bare "okay"
        self.connecting: Callable[[str], str | None] | None = None   # set by the call: what is said when the caller is being connected to a person, None when they are not
        self.goal_call = False          # an outgoing goal call: a wish for the owner is heard in more words there (nothing else writes it down: owner_wish.py)
        self._refused = False           # somebody who may not hear the subject was refused on this call (the {refusal} tag is seen only here: it is taken out before the history and the voice)
        self._invite_heard = False      # "anything else?" was heard by the caller at some point of this call
        self._spoke_in: str | None = None   # the call's language at the reply before this one, and whether it ever changed on this call
        self._switched = False
        self.speaks_now: Callable[[str, bool], bool] = lambda _language, named: named   # the reply says "I will speak Telugu now" (and: did the caller name Telugu in this turn?): may it say so? The call then follows (call_session.py: reply_says)
        self._asked_again = False       # "sorry, say that again?" was said in place of such a sentence
        self.replies = self.language_notes = self.other_script = self.other_script_switched = self.notes_cut = self.thoughts_cut = 0   # (counts())
        self._prices_wait: tuple[str, bool, str] = ("", False, "")   # these instructions, whether prices wait for the question in them, and the owner's own words about prices (price_note: read once per text)
        self.languages_unsaid = 0       # sentences that announced a language nobody had asked for, and were not spoken
        self.invited = False            # "anything else?" was said once in this call
        self.awaiting_more = False      # ... and not yet answered
        self.goodbyes_kept: Callable[[], int] = lambda: 0   # set by the call: how often something said over our goodbye kept the call
        self._goodbyes_seen = 0
        self._kept_for_nothing = False  # ... and since then they have asked for nothing: the model's next goodbye counts
        self.fixed_reply = False        # the reply being streamed is one of the phone's own fixed lines (no model words in it): the whisper check leaves it alone

    def starts_in(self, language: str) -> None:
        """The line's language, before the first word: a switch in the caller's very first turn counts as one too."""
        self._spoke_in = language

    @property
    def raw(self) -> StreamingLlm:
        """The bare model behind the phone's rules (the whisper check asks it a question that must not meet the call's triggers)."""
        return self._inner

    def _honest(self, language: str) -> str:
        return (self._honest_line(language) if self._honest_line is not None else None) or persona.HONEST_AI.get(language, persona.HONEST_AI["en"])   # the owner's short, warm words (6 Nov 2026): honest, never claims to be human

    def _handover(self, language: str) -> str:
        if self.connecting is not None and (line := self.connecting(language)) is not None:   # a person's phone is being tried (hand_over.py)
            return line
        if self.no_number:
            return call_back_number.NO_NUMBER_HANDOVER.get(language, call_back_number.NO_NUMBER_HANDOVER["en"])
        return follow_up_mod.hand_over(language, self.follow_up, persona.HANDOVER_ACK)

    def _calls_back(self, language: str) -> str:
        """That somebody calls back, after the emergency number; "" where nobody can (no number, or a goal call, which promises nothing)."""
        if self.goal_call or self.no_number:
            return ""
        return follow_up_mod.in_rules(general_rules.DANGER_BACK.get(language, general_rules.DANGER_BACK["en"]), self.follow_up or follow_up_mod.TEAM, language)

    def _fixed(self, line: str) -> str:
        """One of the code's own lines, on its way to the voice: the voice is told, so that it is not taken for the model's words."""
        self.code_says(line)
        return line

    def _wants_person(self, text: str, asked: Callable[[str], bool]) -> bool:
        return owner_wish.heard(text, asked) if self.goal_call else asked(text)

    def _once_more(self, line: str) -> str:
        """A line the code adds that is NOT one of its fixed answers: the voice's guard looks at it like at the model's own words."""
        self.asks_again(line)
        return line

    def _heard_ours(self, messages: list[dict[str, str]]) -> tuple[list[str], bool, bool]:
        """Our lines as the caller HEARD them (the history keeps no more), whether the last one asked "anything else?", and whether any did. Asked but cut off before it was heard (24 Dec 2026): not asked."""
        ours = [m.get("content", "") for m in messages if m.get("role") == "assistant"]
        before = messages[-2] if len(messages) > 1 else {}   # (a reply of which nothing was heard is not in the history: then two caller turns stand together)
        asked = before.get("role") == "assistant" and closing.has_invitation(before.get("content", ""))
        self._invite_heard = self._invite_heard or any(closing.has_invitation(text) for text in ours)
        return ours, asked, self._invite_heard

    def _in_the_calls_language(self, lines: list[str]) -> list[str]:
        """Our earlier lines that still count for the language of the next one: once the call has changed its language, the old language's lines do not."""
        return [t for t in lines if not self._switched or closing.language_of([t], self._language()) == self._language()]

    def _line_language(self, lines: list[str]) -> str:
        """The language of a line the code adds: that of these lines (the reply, else our line before it), but after a switch always the call's own (24 Dec 2026: a call had just become Kannada, the model still wrote
        "సరే అండీ, thank you.", and "anything else?" was asked in Telugu)."""
        return self._language() if self._switched else closing.language_of(lines, self._language())

    def _anything_else(self, lines: list[str], said: str = "") -> str:
        """The one "anything else?". `said`: what this reply has already spoken; an "okay" in it is not said a second time ("సరే అండీ. సరే, ఇంకేమైనా ఉంటే చెప్పండి.")."""
        line = persona.ANYTHING_ELSE.get(self._line_language(lines), persona.ANYTHING_ELSE["en"])
        return self._once_more(closing.without_first_okay(line) if closing.says_okay(said) else line)

    def _bye(self, lines: list[str]) -> str:
        return self._fixed(persona.CALL_BYE.get(self._line_language(lines), persona.CALL_BYE["en"]))

    def _walk_in(self) -> bool:
        return not self.goal_call and self.follow_up is not None and self.follow_up.walk_in

    def _times_of_a_visit(self) -> bool:
        """The limit on questions about a visit's day and time: not for a caller who has a visit already, whose move or cancel needs its one question answered."""
        return self._walk_in() and not (self.visit_change is not None and self.visit_change.visits)

    def _event(self, name: str) -> None:
        if self._kept is not None:
            self._kept.append(name)   # after a bare "okay": `stream` decides what becomes of it
        elif self._on_event is not None:
            self._on_event(name)

    async def _after_admitting(self, system: str, messages: list[dict[str, str]], model: str, language: str, about_goods: bool) -> AsyncIterator[str]:
        """The model's answer to the rest of a turn whose identity question has been answered: whole sentences, none that claims to be human. When that leaves nothing the model is asked once more; then the usual line for
        "I do not have that here" is said, so a question is never left with the AI sentence only."""
        for _ in range(2):
            held, said = "", ""
            async for piece in self._model(system, messages, model):
                held += piece
                while (end := first_sentence(held)) and not (claims_to_be_human(said + held[:end], about_goods=about_goods) and claims_to_be_human(said + held, about_goods=about_goods)):   # (a good sentence is kept, also when a claim comes in the same piece)
                    yield held[:end]
                    said, held = said + held[:end], held[end:]
                if claims_to_be_human(said + held, about_goods=about_goods, unfinished=True):
                    held = ""
                    break
            if claims_to_be_human(said + held, about_goods=about_goods):
                held = ""
            if held.strip():
                yield held
            if said or held.strip():
                return
        yield self._cannot_say(language)

    async def _about_goods(self, pieces: AsyncIterator[str]) -> AsyncIterator[str]:
        """The answer to "machine or handloom?": "it is not a machine" waits for the words that say how it is made. When none come, `stream` cuts it like any other claim."""
        said = held = ""
        self._denied = False
        async for piece in pieces:
            held += piece
            if claims_to_be_human(said + held, about_goods=True) and not claims_to_be_human(said + held, about_goods=True, unfinished=True):
                continue
            yield held
            said, held = said + held, ""
        if held:
            self._denied = True
            yield held

    async def _model(self, system: str, messages: list[dict[str, str]], model: str) -> AsyncIterator[str]:
        """What the model writes, without a note of ours it repeats (owner_note.unspoken) and without its own notes (own_thoughts.only_spoken). When only a note of ours was written, the caller is asked to say it again;
        when only its own notes were, the model is asked once more, and after that the honest "I will ask the owner" is said: never silence."""
        language = self._language()
        thoughts, notes = self.thoughts_cut, self.notes_cut

        def note() -> None:
            self.notes_cut += 1

        def thought() -> None:
            self.thoughts_cut += 1

        for attempt in range(2):
            wrote, waiting = False, ""   # (blanks and the end mark wait for a word: a reply of nothing but notes must not end the call)
            try:
                async for piece in own_thoughts.only_spoken(owner_note.unspoken(self._inner.stream(system, messages, model), note), language, thought, keep=persona.END_MARK, phone=True):
                    if not wrote:
                        waiting += piece
                        words = waiting.replace(persona.END_MARK, "").strip()
                        if persona.END_MARK.startswith(words):   # ("" too)
                            continue
                        wrote, piece = True, waiting
                    yield piece
            except Exception as err:   # noqa: BLE001 - only the second try: the line below is said instead of nothing
                if attempt == 0 or wrote:
                    raise
                logger.warning("phone_thoughts second try failed: %s", err.__class__.__name__)
            if wrote:
                return
            if self.thoughts_cut == thoughts:
                if self.notes_cut > notes:
                    yield self._fixed(apology.lines_of(language)[0])
                elif waiting:
                    yield waiting
                return
        yield self._fixed(apology.lines_of(language)[0]) if self.goal_call else self._cannot_say(language)   # (a goal call promises nothing)

    def _cannot_say(self, language: str) -> str:
        if self.no_number:
            return self._fixed(call_back_number.NO_NUMBER_HANDOVER.get(language, call_back_number.NO_NUMBER_HANDOVER["en"]))
        return follow_up_mod.deflect_line(language, self.follow_up or follow_up_mod.TEAM)

    def counts(self) -> str:
        """For one log line at the end of a call: numbers only. replies: written ones (also those talked over); language_note: requests that carried the call's language after a switch; other_script: replies in
        another language's letters than the call's (English from three words on), and how many of them came after a switch; unsaid: "I will speak Telugu now" not spoken; notes_cut: notes of ours the model repeated; thoughts_cut: sentences of its own notes that were left out."""
        return (f"replies={self.replies} language_note={self.language_notes} other_script={self.other_script} other_script_after_switch={self.other_script_switched} "
                f"unsaid={self.languages_unsaid} notes_cut={self.notes_cut} thoughts_cut={self.thoughts_cut}")

    async def stream(self, system: str, messages: list[dict[str, str]], model: str) -> AsyncIterator[str]:
        """The reply (`_reply`), counted for the end of the call."""
        before, wrote = self._language(), ""
        if self.memory is not None or self.visit_change is not None:
            last = owner_note.caller_text(next((m["content"] for m in reversed(messages) if m.get("role") == "user"), ""))
            heard, ours = [last, *self.also_heard()], next((m["content"] for m in reversed(messages) if m.get("role") == "assistant"), "")
            if self.memory is not None:
                system = self.memory.for_turn(system, heard, ours)
            if self.visit_change is not None:
                system = self.visit_change.for_turn(system, heard, ours, before)
        try:
            async with aclosing(self._reply(system, messages, model)) as pieces:
                async for piece in pieces:
                    wrote += piece
                    yield piece
        finally:
            if wrote.strip():
                self.replies += 1
                if closing.language_of([wrote], self._language()) not in (before, self._language()):   # (the call may follow its own reply)
                    self.other_script += 1
                    self.other_script_switched += self._switched

    async def _reply(self, system: str, messages: list[dict[str, str]], model: str) -> AsyncGenerator[str, None]:
        """(24 Dec 2026, two synthetic calls ended after a plain "okay") A caller's bare polite word ("okay", "సరే", "ठीक है", "ಸರಿ") that is not the answer to "anything else?": every sentence of the reply is spoken
        as soon as it would be after any other turn; only a goodbye, a thank-you or an "anything else?" of the model is kept back. Did the model try to close (its end mark, a goodbye, or only a thank-you)?
          * it also said something ("Sunday at four is noted. Thank you."): the one "anything else?" of the call comes after it, unless it asks something itself;
          * it was nothing but a goodbye: the real question our last line ended on once more (once), else "anything else?", else (asked before, or somebody was refused on this call) one short goodbye;
          * a bare "okay" of the model in the language the call has just left is not spoken (24 Dec 2026), and "okay" is said once, not twice;
          * nothing but "Great!" (to a question of ours) or "Sure! Thank you.": that word, and our question again only when a yes does not answer it ("which day?"), else "anything else?".
        Any other reply is spoken as the model wrote it."""
        self._kept = None
        self._switched = self._switched or self._spoke_in not in (None, self._language())
        self._spoke_in = self._language()
        last = owner_note.caller_text(next((m["content"] for m in reversed(messages) if m.get("role") == "user"), ""))
        ours, asked_more, invited_before = self._heard_ours(messages)
        if asked_more or not closing.polite_only(last):
            async for piece in self._stream_once(system, messages, model):
                yield piece
            return
        events: list[str] = []
        self._kept = events
        flow = closing.WithoutGoodbye()
        raw, spoken, decided = "", "", False   # `decided`: one of the code's own answers (do not call, hand-over, a mailbox): spoken whole, as it is
        try:
            async for piece in self._stream_once(system, messages, model):
                raw += piece
                decided = decided or bool(DECIDED & set(events))
                for out in (piece,) if decided else flow.feed(piece):
                    if decided or not self._old_okay(out):
                        spoken += out
                        yield out
            for out in flow.rest():
                if not self._old_okay(out):
                    spoken += out
                    yield out
        finally:
            if self._kept is events:   # (a turn that was talked over may be tidied up only after the next one has begun)
                self._kept = None
        news = spoken.strip()
        question = closing.last_question(ours[-1]) if self._in_the_calls_language(ours[-1:]) else None   # (never word for word in the language the call has left)
        if question is not None and self._times_of_a_visit() and visit_question.asked_enough(messages) and visit_question.of_a_visit(messages, question):
            question = None   # asked twice already, in whatever words
        tried_to_close = flow.closing or (not news and bool(flow.said.strip())) or bool({"invited", "end"} & set(events))
        if DECIDED & set(events) or not (raw.strip() or events) or (not tried_to_close and (question is None or closing.has_substance(news))):
            for name in events:
                self._event(name)
            return
        self.awaiting_more = False
        lines = [raw, *self._in_the_calls_language(ours[-1:])]
        gap = " " if spoken and not spoken[-1].isspace() else ""
        if closing.has_substance(news):
            if closing.asks_something(news):
                return   # their answer is waited for, as after any question
            if not invited_before and not self._refused and not flow.invited:
                yield gap + self._anything_else(lines, spoken)
            self.invited = self.awaiting_more = True
            self._event("invited")
            return
        if question is not None and closing.times_asked(question, ours) < 2 and (not news or closing.wants_more_than_yes(question)):
            yield gap + self._once_more(question)   # the question they did not answer, once more, briefly (no thank-you)
            return
        if not invited_before and not self._refused:
            self.invited = self.awaiting_more = True
            self._event("invited")
            yield gap + self._anything_else(lines, spoken)
            return
        self._event("end")   # nothing is left to ask: one short goodbye now, not eight silent seconds first (they can still talk over it)
        yield gap + self._bye(lines)

    def _old_okay(self, out: str) -> bool:
        """After a switch: nothing but a polite word, in the letters of another language than the call's."""
        return self._switched and closing.polite_only(out) and closing.language_of([out], self._language()) != self._language()

    async def _true_about_language(self, pieces: AsyncIterator[str], both: list[str]) -> AsyncIterator[str]:
        """(24 Dec 2026) "I will speak Telugu now" is spoken only when it is true: the call speaks it already, or the caller named that language in this turn (or was heard speaking it), and then the call follows. Else the sentence is left out.
        A sentence is held only while it is short (as GoodbyeStripper does) or names a language; anything else flows."""
        buf, passing, passed, dropped = "", False, "", False

        def keep(sentence: str) -> str:
            nonlocal dropped
            language = language_rule.announced(sentence)
            if language is None or language == self._language():
                return sentence
            if self.speaks_now(language, any(language_rule.names(text, language) for text in both)):
                return sentence
            dropped = True
            self.languages_unsaid += 1
            logger.info("phone_language_unsaid language=%s", language)   # (a code, never the words)
            return language_rule.without_announcement(sentence)   # (only that clause goes: a price behind it is spoken)

        async for piece in pieces:
            buf += piece
            while (end := SENTENCE_END.search(buf)) is not None and (end.end() < len(buf) or buf[-1].isspace()):
                sentence, buf = buf[: end.end()], buf[end.end():]
                out, passing = (sentence if passing else keep(sentence)), False
                passed += out
                if out:
                    yield out
            if buf and (passing or (len(buf) > closing.GoodbyeStripper.HOLD_CHARS and not language_rule.names_one(buf))):
                passing = True
                passed += buf
                yield buf
                buf = ""
        if buf:
            out = buf if passing else keep(buf)
            passed += out
            if out:
                yield out
        if dropped and not closing.has_substance(passed.replace(persona.END_MARK, "")):   # nothing else was said: they are asked to say it again (once in a call), then whether there is anything else; after both the quiet check speaks
            gap = " " if passed and not passed[-1].isspace() else ""
            if not self._asked_again:
                self._asked_again = True
                yield gap + self._fixed(apology.lines_of(self._language())[0])
            elif not self._invite_heard and not self._refused:
                self.invited = self.awaiting_more = True
                self._event("invited")
                yield gap + self._anything_else([], passed)

    async def _stream_once(self, system: str, messages: list[dict[str, str]], model: str) -> AsyncIterator[str]:
        self.fixed_reply = True   # until the model is really asked below
        last = owner_note.caller_text(next((m["content"] for m in reversed(messages) if m.get("role") == "user"), ""))   # the caller's words only: the owner's one-reply note is not theirs
        both = [last, *self.also_heard()]   # each looked at by itself, never joined
        language = self._language()
        user_turns = sum(1 for m in messages if m.get("role") == "user")
        ours, asked_more, invited_before = self._heard_ours(messages)   # (from the history: a text rehearsal makes a new one of these for every turn)
        self.awaiting_more = False
        kept, self._goodbyes_seen = self.goodbyes_kept() > self._goodbyes_seen, self.goodbyes_kept()
        self._kept_for_nothing = (self._kept_for_nothing or kept) and not any(closing.is_request(text) for text in both)
        ours_last = ours[-1] if ours else ""
        offered, self._offered = self._offered or ours_last.rstrip().endswith(tuple(persona.OFFER_NO_CALLS.values())), False
        asked_not_to_call = triggers.asks_not_to_call(ours_last)   # the model itself asked it (a goal call, persona.outbound_goal_prompt rule 15), or this is a new object in a text rehearsal
        answer = None
        if self.awaiting_confirm or asked_not_to_call:
            answers = [triggers.confirm_answer(text) for text in both]
            answer = "unsure" if {"stop", "call_ok"} <= set(answers) else next((a for a in ("unsure", "stop", "call_ok") if a in answers), "unsure")   # (heard both ways: not clear)
        if answer is not None:
            # (29 Dec 2026) only a bare yes or a clear refusal ends the call. "What?", "okay" or "చీర ధర చెప్పండి" is answered and the call goes on: no promise and no entry on the list, but the Owner is asked to look before anybody calls again
            by_us, self.awaiting_confirm = self.awaiting_confirm, False
            if answer == "stop" or (not by_us and self.late_refusal() == "stop"):
                self._event("stop")
                yield self._fixed(persona.STOP_ACK.get(language, persona.STOP_ACK["en"]))
                return
            self.please_check = answer != "call_ok"
        else:
            kinds = [triggers.refusal_kind(text) for text in both]
            if not any(kinds) and offered and any(triggers.bare_yes(text) or triggers.short_no(text) for text in both):
                kinds = ["unsure"]   # "yes" or "వద్దు" ("I don't want them") to "if you do not want our calls, tell me": ask
            if any(kinds) and any(triggers.wants_call(text) for text in both):
                kinds = ["unsure"]   # one turn heard both ways: ask
            if "unsure" in kinds and "stop" not in kinds and any(triggers.asks_not_to_call(line) for line in ours):   # asked already in this call: said once more in plain words it is a refusal, else the Owner looks
                kinds = ["stop"] if all(triggers.confirm_answer(text) == "stop" for text in both) else []
                self.please_check = True
            kinds.append(self.late_refusal())
            kind = next((k for k in ("stop", "unsure") if k in kinds), None)
            if kind == "stop":
                self._event("stop")
                yield self._fixed(persona.STOP_ACK.get(language, persona.STOP_ACK["en"]))
                return
            if kind == "unsure":
                self.awaiting_confirm = True
                yield self._fixed(persona.DNC_CONFIRM.get(language, persona.DNC_CONFIRM["en"]))
                return
        if (asked_more and closing.nothing_more(last)) or (kept and closing.is_closing_signal(last, asked_more=True)):
            # asked "anything else?", they have nothing more: one short goodbye, and the call ends (they can still talk over it)
            self._event("end")
            yield self._bye(self._in_the_calls_language([ours_last]))
            return
        if user_turns <= VOICEMAIL_LOOKS and triggers.voicemail_greeting(last):
            self._event("voicemail")
            if self._voicemail_action == "leave_message":
                yield self._fixed(persona.VOICEMAIL_MESSAGE.get(language, persona.VOICEMAIL_MESSAGE["en"]).replace("{business}", self._business))
            return
        if any(self._wants_person(text, triggers.person_asked_explicitly) for text in both):
            # "let me talk to a person" (owner, 5 Nov 2026): the fixed hand-over line, and the call ends after it; the team calls back (Today shows the call); checked AFTER the identity question, which is answered honestly
            self._event("handover")
            yield self._fixed(self._handover(language))
            return
        asked = next((text for text in both if is_identity_question(text)), None)
        whose = next((text for text in both if triggers.asks_whose_number(text)), None) if language in persona.NUMBER_LINES_ON else None
        if asked is None and whose is not None and is_identity_question(triggers.beside_whose_number(whose)):
            asked = triggers.beside_whose_number(whose)
        admitted = asked is not None or whose is not None
        about_goods = any(about_the_goods(text) for text in both) and all(about_this_thing(text) for text in both if is_identity_question(text))   # "is this a machine?", "machine or handloom?": "it is handmade, not a machine" is a right answer
        if admitted:
            fixed = []
            if asked is not None:
                self.honest_answers += 1
                fixed.append(self._honest(language))
                rest = asked if about_this_thing(asked) else asked_besides(asked)   # ("is this a machine?" may be about the goods: all of it is answered too)
            if whose is not None:   # "who gave you my number?": a question, not a refusal: what is known, then the offer not to call again
                rest = asked_beside(whose, triggers.asks_whose_number)
                known = "hidden" if self.number_from == "incoming" and self.no_number else self.number_from
                fixed.append(persona.NUMBER_FROM[language][known].replace("{business}", self._business))
                if known != "hidden":
                    fixed.append(persona.OFFER_NO_CALLS[language])
                    self._offered = rest is None
            if rest is None:
                yield self._fixed(" ".join(fixed))
                return
            # "Are you a robot? What is the price?" (24 Dec 2026): the fixed sentence first, always; then the model answers the rest, which is all it is shown of this turn
            yield self._fixed(" ".join(fixed)) + " "
            content = messages[-1]["content"] if messages and messages[-1].get("role") == "user" else ""
            if not content:
                return
            messages = [*messages[:-1], {**messages[-1], "content": content.replace(last, rest, 1) if last and last in content else rest}]
            last = rest
        elif any(self._wants_person(text, triggers.person_requested) for text in both):
            # "let me talk to a person" (owner, 5 Nov 2026): the fixed hand-over line, and the call ends after it; the team calls back (Today shows the call); checked AFTER the identity question, which is answered honestly
            self._event("handover")
            yield self._fixed(self._handover(language))
            return
        sends = self.samples is not None and self.samples.on
        photos_there = None
        lately = [m for m in reversed(messages[:-1]) if isinstance(m.get("content"), str)][:4]
        earlier = [owner_note.caller_text(m["content"]) for m in lately]
        if self.photo_line is not None and not self.goal_call and not (sends and self.samples is not None and self.samples.nothing_yet() and any(self.samples.wish(text, earlier) == "send" for text in both)):
            about = any(photo_claims.names_photos(owner_note.caller_text(m["content"])) for m in messages[-5:-1] if isinstance(m.get("content"), str))
            photos_there = next((text for text in both if photo_claims.asks_if_sent(text, about=about)), None)
            if photos_there is not None:   # "have you sent the photos?", "they did not come": the code knows, the model would guess
                rest = asked_beside(photos_there, lambda part: photo_claims.asks_if_sent(part, about=True))
                yield self._fixed(self.photo_line(language)) + " "
                content = messages[-1]["content"] if messages and messages[-1].get("role") == "user" else ""
                if rest is None or not content:
                    return
                messages = [*messages[:-1], {**messages[-1], "content": content.replace(last, rest, 1) if last and last in content else rest}]
                last, admitted = rest, True
        if self.samples is not None and self.samples.on:
            system = f"{system}\n\n{self.samples.rule}"
            said_by_us = [line for m, line in zip(lately, earlier, strict=True) if m.get("role") == "assistant"]
            photos = self.samples.asked(both, ours_last, language, earlier, said_by_us) if photos_there is None else None
            if photos is not None:   # the code sends them and says what became of it; the model answers whatever else was asked in the same breath
                ask = self.samples.starts and self.samples.wish(photos, earlier) == "ask" and not self.samples.accepts(photos, ours_last)
                async for line in self.samples.lines([photos], earlier, language, ask=ask, ours=said_by_us):
                    yield self._fixed(line) + " "
                rest = None if ask else self.samples.rest_of(photos, earlier)   # (asked "shall I send them?": their yes comes first)
                content = messages[-1]["content"] if messages and messages[-1].get("role") == "user" else ""
                if rest is None or not content:
                    return
                messages = [*messages[:-1], {**messages[-1], "content": content.replace(last, rest, 1) if last and last in content else rest}]
                last, admitted = rest, True
        said = ""
        held = ""   # text that may be the start of the end mark ("[EN" ... "D]"): held back until it is clear
        mark = persona.END_MARK
        invitation = closing.InvitationFilter(first=not invited_before)
        self.fixed_reply = admitted   # (the honest sentence stays first: no whisper check asks for the reply again)
        # 3 Dec 2026: a goodbye is allowed ONLY when the caller's last turn closes (a no / nothing else / that's all / bye, or a bare 'okay' right after the invitation): 'కాస్ట్ చెప్తారా?' and 'అదే ప్రైస్ డీటెయిల్స్ కావాలి' were answered with 'bye' and the line hung up
        # (28 Dec 2026) not when they had closed already and only something said over our goodbye, no question and no wish, kept the call (a television): the model's goodbye ends it
        stripper = None if self._kept_for_nothing or closing.is_closing_signal(last, asked_more=asked_more) else closing.GoodbyeStripper()
        may_close = stripper is None   # only a closing caller turn lets the model's own goodbye arm the hang-up
        end_blocked = False            # the model wrote the end mark in a place the stripper could not take out (a long sentence): not acted on
        if self._prices_wait[0] != system:
            self._prices_wait = (system, price_note.waits(system), price_note.owner_quote(system))
        if self._prices_wait[1] and price_note.wanted(messages, both, self._prices_wait[2]):
            logger.info("phone_price_note in_reply")   # (never the words)
            messages = [*messages[:-1], {**messages[-1], "content": owner_note.with_price_check(messages[-1]["content"], persona.LANGUAGE_NAMES.get(language, ""), self._prices_wait[2])}]
        if self._switched and messages and messages[-1].get("role") == "user" and language in persona.LANGUAGE_NAMES:
            self.language_notes += 1
            messages = [*messages[:-1], {**messages[-1], "content": owner_note.with_language(messages[-1]["content"], persona.LANGUAGE_NAMES[language])}]
        model_pieces = self._after_admitting(system, messages, model, language, about_goods) if admitted else self._model(system, messages, model)
        self._denied = False
        if about_goods and not admitted:
            model_pieces = self._about_goods(model_pieces)
        if self._times_of_a_visit() and visit_question.asked_enough(messages):   # "noon or one o'clock?" a third time (24 Dec 2026): it is let go
            model_pieces = visit_question.let_go(messages, model_pieces, visit_question.LET_GO.get(self._line_language(ours[-1:]), visit_question.LET_GO["en"]))
        model_pieces = general_rules.only_the_emergency(model_pieces, self._calls_back(language))   # "call 112": nothing about medicine or first aid after it
        shown = invitation.run(stripper.run(model_pieces) if stripper is not None else model_pieces)
        async for piece in shown if stripper is None else self._true_about_language(shown, both):
            if claims_to_be_human(said + piece, about_goods=about_goods, unfinished=not self._denied):
                if not admitted:   # (else it was said at the start of this reply)
                    self.honest_answers += 1
                    yield self._fixed(self._honest(language))
                return
            said += piece
            held += piece
            if mark in held:
                # the model says the conversation is over (owner, 6 Nov 2026): this line is the last, and the call ends right after it has played
                before = held.split(mark, 1)[0]
                if before:
                    yield before
                held = ""
                if may_close:
                    self._event("end")
                else:
                    end_blocked = True
                continue
            cut = held.rfind("[")
            if cut >= 0 and mark.startswith(held[cut:]):
                if held[:cut]:
                    yield held[:cut]
                held = held[cut:]
            else:
                yield held
                held = ""
        if held and held != mark:
            yield held
        self._refused = self._refused or any(tone.is_refusal(text) for text in [*ours, said])
        if said and triggers.says_wont_call(said):
            # what the assistant tells the caller is what is recorded (30 Nov 2026): "we will not call you again" ends the call as a do-not-call, however the model came to say it
            self._event("stop")
            return
        if stripper is not None and (stripper.stripped or end_blocked or (said and GOODBYE_AT_END.search(said))) and not invitation.invited:
            # the answer is given, the goodbye is not (24 Dec 2026: before, the call then closed after five quiet seconds without anyone asking "anything else?"). The reply asks a question already:
            # their answer is waited for, as after any question. Else the one "anything else?" of the call; once that was asked, the old way
            if closing.asks_something(said.replace(mark, "")):
                return
            if not invited_before and not self._refused:   # (12 Nov 2026: a person who may not hear the subject is not asked "anything else?")
                yield (" " if said and not said[-1].isspace() else "") + self._anything_else([said.replace(mark, ""), *self._in_the_calls_language([ours_last])], said)
            self.invited = self.awaiting_more = True
            self._event("invited")
            return
        if invitation.invited:
            # they were asked to speak: this turn ends here, with no goodbye and no hang-up, however the model wrote it
            self.invited = self.awaiting_more = True
            self._event("invited")
            return
        closes = may_close
        if may_close and self._kept_for_nothing and invitation.dropped:   # (29 Dec 2026) kept by something said over our goodbye, and "Monday" to our "anything else?" ended a booking
            earlier = [owner_note.caller_text(m["content"]) for m in messages[:-1] if m.get("role") == "user"]
            closes = not any(closing.says_something_new(text, earlier) for text in both)
        if not closes and invitation.dropped and mark not in said and not GOODBYE_AT_END.search(said) and not closing.ends_on_thanks(said) and len(said.split()) <= 3:
            # a second "anything else?" and nothing else worth saying, after a turn that does not close: the call goes on; the quiet that follows gives the one short goodbye
            self.invited = self.awaiting_more = True
            self._event("invited")
            return
        if closes and invitation.dropped and mark not in said and not GOODBYE_AT_END.search(said) and not closing.ends_on_thanks(said) and len(said.split()) <= 3:
            # a second "anything else?" and nothing else worth saying: the call is over
            self._event("end")
            yield (" " if said and not said[-1].isspace() else "") + self._fixed(persona.CALL_BYE.get(language, persona.CALL_BYE["en"]))
            return
        if said and mark not in said and (GOODBYE_AT_END.search(said) or (closing.clearly_closed(last, asked_more=asked_more) and closing.ends_on_thanks(said))):
            # the model said goodbye in its own words and forgot the end mark (owner, 11 Nov 2026: it said bye, the silence check fired and it said bye again): a goodbye is the end of the call. Our closing line is a thank-you now
            # (21 Dec 2026), and people thank each other in the middle of a call too: it counts only when the caller had clearly closed.
            self._event("end")
