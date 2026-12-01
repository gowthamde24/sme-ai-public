"""The phone assistant's model, with the rules of a call in code (job phone-calls part 3). Wraps a streaming model and decides, BEFORE the model is asked, the replies a call must get right every time:

  * "are you a robot?" -> the honest answer from `opening.honesty`, never the model's;
  * "do not call me again" -> the fixed acknowledgement, and the call ends after it;
  * a voicemail or phone-menu greeting in the first lines -> nothing is said to it (or, if the workspace asked for a message, one short fixed message), and the call ends;
and, after the model, it cuts any reply that starts to claim it is human and puts the honest answer in its place.
`on_event("stop" | "voicemail" | "handover")` tells the call session, which closes the line after the audio of this turn has played."""

# ruff: noqa: E501
from __future__ import annotations

import re
from collections.abc import AsyncIterator, Callable

from app.conversation.parts import StreamingLlm
from app.opening.honesty import claims_to_be_human, is_identity_question
from app.talk_training import follow_up as follow_up_mod
from app.telephony import persona, triggers

VOICEMAIL_LOOKS = 2   # only the first lines of a call can be a mailbox greeting


GOODBYE_AT_END = re.compile(r"(?:\bbye(?:\s+bye)?|\bgoodbye|\bhave an? (?:good|nice|great|lovely|wonderful) (?:day|evening|night|one)(?:,? [a-z'’]{1,12})?|\btake care|బై|బాయ్|అలవిదా|अलविदा|ಬೈ|பை)[\s!.\u0964,)\"']*$", re.IGNORECASE)   # the reply ends on a goodbye word


class PhoneLlm:
    def __init__(self, inner: StreamingLlm, business: str, language: Callable[[], str], *, on_event: Callable[[str], None] | None = None, voicemail_action: str = "hang_up",
                 honest_line: Callable[[str], str | None] | None = None) -> None:
        self._inner, self._business, self._language = inner, business, language
        self._on_event, self._voicemail_action = on_event, voicemail_action
        self.follow_up: follow_up_mod.FollowUp | None = None   # who the hand-over line names (set by the call and the rehearsal); None: the team
        self._honest_line = honest_line   # an outbound goal call's own honest answer (no "I will get your work done": a promise); None: the standard words
        self.honest_answers = 0
        self.awaiting_confirm = False   # "shall we not call you again?" was asked and not yet answered: a call that ends now counts as "do not call" (for the Owner to review)

    def _honest(self, language: str) -> str:
        return (self._honest_line(language) if self._honest_line is not None else None) or persona.HONEST_AI.get(language, persona.HONEST_AI["en"])   # the owner's short, warm words (6 Nov 2026): honest, never claims to be human

    def _event(self, name: str) -> None:
        if self._on_event is not None:
            self._on_event(name)

    async def stream(self, system: str, messages: list[dict[str, str]], model: str) -> AsyncIterator[str]:
        last = next((m["content"] for m in reversed(messages) if m.get("role") == "user"), "")
        language = self._language()
        user_turns = sum(1 for m in messages if m.get("role") == "user")
        if self.awaiting_confirm:
            self.awaiting_confirm = False
            answer = triggers.confirm_answer(last)
            if answer != "call_ok":   # yes or any refusal: do not call; no clear answer: do not call until the Owner has looked
                self._event("stop" if answer == "stop" else "stop_unsure")
                yield persona.STOP_ACK.get(language, persona.STOP_ACK["en"])
                return
        else:
            kind = triggers.refusal_kind(last)
            if kind == "stop":
                self._event("stop")
                yield persona.STOP_ACK.get(language, persona.STOP_ACK["en"])
                return
            if kind == "unsure":
                self.awaiting_confirm = True
                yield persona.DNC_CONFIRM.get(language, persona.DNC_CONFIRM["en"])
                return
        if user_turns <= VOICEMAIL_LOOKS and triggers.voicemail_greeting(last):
            self._event("voicemail")
            if self._voicemail_action == "leave_message":
                yield persona.VOICEMAIL_MESSAGE.get(language, persona.VOICEMAIL_MESSAGE["en"]).replace("{business}", self._business)
            return
        if triggers.person_asked_explicitly(last):
            # "let me talk to a person" (owner, 5 Nov 2026): the fixed hand-over line, and the call ends after it; the team calls back (Today shows the call); checked AFTER the identity question, which is answered honestly
            self._event("handover")
            yield follow_up_mod.hand_over(language, self.follow_up, persona.HANDOVER_ACK)
            return
        if is_identity_question(last):
            self.honest_answers += 1
            yield self._honest(language)
            return
        if triggers.person_requested(last):
            # "let me talk to a person" (owner, 5 Nov 2026): the fixed hand-over line, and the call ends after it; the team calls back (Today shows the call); checked AFTER the identity question, which is answered honestly
            self._event("handover")
            yield follow_up_mod.hand_over(language, self.follow_up, persona.HANDOVER_ACK)
            return
        said = ""
        held = ""   # text that may be the start of the end mark ("[EN" ... "D]"): held back until it is clear
        mark = persona.END_MARK
        async for piece in self._inner.stream(system, messages, model):
            if claims_to_be_human(said + piece):
                self.honest_answers += 1
                yield self._honest(language)
                return
            said += piece
            held += piece
            if mark in held:
                # the model says the conversation is over (owner, 6 Nov 2026): this line is the last, and the call ends right after it has played
                before = held.split(mark, 1)[0]
                if before:
                    yield before
                held = ""
                self._event("end")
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
        if said and triggers.says_wont_call(said):
            # what the assistant tells the caller is what is recorded (30 Nov 2026): "we will not call you again" ends the call as a do-not-call, however the model came to say it
            self._event("stop")
            return
        if said and GOODBYE_AT_END.search(said) and mark not in said:
            # the model said goodbye in its own words and forgot the end mark (owner, 11 Nov 2026: it said bye, the silence check fired and it said bye again): a goodbye is the end of the call
            self._event("end")
