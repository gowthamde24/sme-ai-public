"""The invitation before a goodbye (owner's phone test, 1 Dec 2026: "సరే అండి, ఇంకేమైనా ఉంటే చెప్పండి, thanks bye", and the line closed). An invitation ends the turn: no goodbye, no hang-up. "No" or about five quiet
seconds: one short goodbye, then the end. A question is answered and the call goes on. At most once. Talking over the goodbye keeps the call open; "do not call me" ends at once. Phone and practice alike.
The phone-path tests run one call against the simulated telephone with made-up speech parts; no real line, recogniser, model or voice is used."""

# ruff: noqa: E501
from __future__ import annotations

import asyncio
import functools
import time
from collections.abc import AsyncIterator
from dataclasses import replace
from typing import Any

import pytest

from app.browser_voice.limits import Ledger, Limits, Usage
from app.browser_voice.routes import PracticeCallSession
from app.conversation.fakes import FakeStt, FakeTts
from app.conversation.parts import SttEvent
from app.telephony import closing, persona, tone
from app.telephony.phone_llm import PhoneLlm
from tests.test_dv_browser_voice import TENANT, USER, FakeSocket, fake_parts, until
from tests.test_ph_call import CALL, Call, parts_for
from tests.test_ph_call import TENANT as CALL_TENANT

OWNER_HEARD = "సరే అండి, ఇంకేమైనా ఉంటే చెప్పండి, thanks bye"


def arun(test: Any) -> Any:
    """Run an async test, keeping its arguments (parameters and fixtures)."""
    @functools.wraps(test)
    def run(*args: Any, **kwargs: Any) -> None:
        asyncio.run(asyncio.wait_for(test(*args, **kwargs), 60))

    return run


class ScriptLlm:
    """One scripted reply for each time the model is asked."""

    def __init__(self, *replies: str, step: int = 3) -> None:
        self.replies, self.step, self.asked, self.finished = list(replies), step, 0, 0

    async def stream(self, system: str, messages: list[dict[str, str]], model: str) -> AsyncIterator[str]:
        text = self.replies[min(self.asked, len(self.replies) - 1)]
        self.asked += 1
        for i in range(0, len(text), self.step):
            yield text[i:i + self.step]
        self.finished += 1


class ScriptStt(FakeStt):
    """What the caller "said", turn by turn."""

    def __init__(self, *texts: str) -> None:
        super().__init__(texts[0], silence_ms=300)
        self.texts, self.turn = list(texts), 0

    async def events(self, frames: AsyncIterator[bytes]) -> AsyncIterator[SttEvent]:
        async for event in super().events(frames):
            if event.kind == "final":
                self.turn += 1
                self.text = self.texts[min(self.turn, len(self.texts) - 1)]
            yield event


async def spoken(llm: PhoneLlm, messages: list[dict[str, str]]) -> str:
    return "".join([piece async for piece in llm.stream("system", messages, "m")])


def said(role: str, text: str) -> dict[str, str]:
    return {"role": role, "content": text}


# ------------------------------------------------------------------------------------------------------------------------ the rule on its own
INVITATIONS = [*(f"{tone.CLOSE_TE[name]} thanks bye {persona.END_MARK}" for name in tone.CLOSE_TE), OWNER_HEARD + " " + persona.END_MARK, OWNER_HEARD,
               "Anything else you would like to say? Thank you, bye! [END]", "Okay. Is there anything else I can help with, bye [END]", "सर, और कुछ बताना है? धन्यवाद, bye [END]",
               "ಸರಿ, ಇನ್ನೇನಾದರೂ ಇದ್ರೆ ಹೇಳಿ, thank you, bye [END]", "சரி, வேற ஏதாவது இருந்தா சொல்லுங்க. bye [END]"]


@pytest.mark.parametrize("reply", INVITATIONS)
@pytest.mark.parametrize("step", [1, 4, 500])
@arun
async def test_an_invitation_ends_the_turn_without_a_goodbye_or_a_hang_up(reply: str, step: int) -> None:
    events: list[str] = []
    llm = PhoneLlm(ScriptLlm(reply, step=step), "Shop", lambda: "te", on_event=events.append)
    out = await spoken(llm, [said("user", "సరే")])
    assert events == ["invited"], out
    assert closing.has_invitation(out) and not closing._BYE_START.search(out) and persona.END_MARK not in out, out
    assert out.rstrip()[-1] in ".?!।"
    assert llm.awaiting_more and llm.invited


@pytest.mark.parametrize("line", ["సరే అండి, ఇంకేమైనా ఉంటే call చేయండి, bye!", "If there is anything else, just call us. Bye!", "We do not sell anything else. Bye!"])
@arun
async def test_words_that_only_sound_like_an_invitation_still_close_the_call(line: str) -> None:
    events: list[str] = []
    out = await spoken(PhoneLlm(ScriptLlm(line + " " + persona.END_MARK), "Shop", lambda: "en", on_event=events.append), [said("user", "no, that's all")])   # (a closing caller turn: after any other turn a goodbye is cut, 3 Dec 2026)
    assert out.strip() == line and events == ["end"]


@pytest.mark.parametrize("words", ["no", "No, thank you.", "nothing", "that's all", "no that's all thanks", "thank you", "లేదు", "లేదు అండి", "ఏం లేదండి", "ఇంకేం లేదు, థాంక్స్ అండి", "అంతే", "అంతే అండీ", "వద్దు అండి", "कुछ नहीं जी", "ಇಲ್ಲ", "ஒன்னும் இல்ல", "ledu andi"])
def test_nothing_more_is_understood(words: str) -> None:
    assert closing.nothing_more(words), words


@pytest.mark.parametrize("words", ["okay", "సరే", "no, what is the fee?", "లేదు, fee ఎంత?", "నాకు ఒక doubt ఉంది", "yes", "ఉంది", "when do you open", "", "hello", "అంతే కదా, ఇంకో విషయం"])
def test_anything_else_they_say_is_not_nothing_more(words: str) -> None:
    assert not closing.nothing_more(words), words


@arun
async def test_no_after_the_invitation_gets_one_short_goodbye_without_asking_the_model() -> None:
    events: list[str] = []
    model = ScriptLlm(tone.CLOSE_TE["friendly"])
    llm = PhoneLlm(model, "Shop", lambda: "te", on_event=events.append)
    first = await spoken(llm, [said("user", "సరే")])
    out = await spoken(llm, [said("user", "సరే"), said("assistant", first), said("user", "లేదు అండి")])
    assert out == persona.CALL_BYE["te"] and events == ["invited", "end"] and model.asked == 1


@arun
async def test_a_question_after_the_invitation_is_answered_and_nobody_is_invited_twice() -> None:
    events: list[str] = []
    llm = PhoneLlm(ScriptLlm("Anything else you would like to say?", "We open at nine. Is there anything else you would like to know?"), "Shop", lambda: "en", on_event=events.append)
    first = await spoken(llm, [said("user", "okay")])
    answer = await spoken(llm, [said("user", "okay"), said("assistant", first), said("user", "when do you open?")])
    assert answer.strip() == "We open at nine." and events == ["invited"]


@arun
async def test_a_second_invitation_that_is_all_there_is_to_say_becomes_the_goodbye() -> None:
    events: list[str] = []
    llm = PhoneLlm(ScriptLlm("Anything else you would like to say?", "Okay. Anything else you would like to say?"), "Shop", lambda: "en", on_event=events.append)
    first = await spoken(llm, [said("user", "okay")])
    out = await spoken(llm, [said("user", "okay"), said("assistant", first), said("user", "hmm okay then fine")])
    assert out.split() == ["Okay."] and events == ["invited", "invited"], "('hmm okay then fine' does not close: the quiet that follows gives the goodbye; 3 Dec 2026)"


@arun
async def test_a_second_invitation_with_the_models_own_goodbye_closes_as_before() -> None:
    events: list[str] = []
    llm = PhoneLlm(ScriptLlm("Anything else you would like to say? Bye! [END]"), "Shop", lambda: "en", on_event=events.append)
    out = await spoken(llm, [said("assistant", "Anything else you would like to say?"), said("user", "my son will come"), said("assistant", "Okay."), said("user", "no, that's all")])
    assert "anything else" not in out.lower() and "Bye!" in out and events == ["end"]


@arun
async def test_do_not_call_me_after_the_invitation_ends_at_once() -> None:
    events: list[str] = []
    llm = PhoneLlm(ScriptLlm(tone.CLOSE_TE["friendly"]), "Shop", lambda: "en", on_event=events.append)
    first = await spoken(llm, [said("user", "okay")])
    out = await spoken(llm, [said("assistant", first), said("user", "no, do not call me again")])
    assert out == persona.STOP_ACK["en"] and events == ["invited", "stop"]


@arun
async def test_a_text_rehearsal_makes_a_new_model_for_each_turn_and_follows_the_same_rule() -> None:
    events: list[str] = []
    out = await spoken(PhoneLlm(ScriptLlm("never asked"), "Shop", lambda: "te", on_event=events.append), [said("assistant", tone.CLOSE_TE["casual"]), said("user", "ఏం లేదు")])
    assert out == persona.CALL_BYE["te"] and events == ["end"]


@pytest.mark.parametrize("name", list(tone.CLOSE_TE))
def test_the_instructions_ask_for_the_invitation_alone_in_every_tone(name: str) -> None:
    prompt = persona.outbound_goal_prompt(business="Shop", assistant=None, language="te", goal="Ask whether they will come.", tone=name)
    rule = prompt.split("8. FINISH THE GOAL")[1].split("9. HONESTY")[0]
    assert tone.CLOSE_TE[name] in rule and "ENDS your turn" in rule and "at most once" in rule and "then the goodbye (after" not in rule


# ------------------------------------------------------------------------------------------------------------------------ the phone path
INVITE_EN = "Anything else you would like to say? Thank you, bye! [END]"


def phone_call(llm: ScriptLlm, *caller: str, line_ms: int = 300) -> Call:
    parts = parts_for(llm=llm)
    stt = ScriptStt(*caller)
    return Call(replace(parts, stt_for=lambda lang: stt, tts=FakeTts(chunks=max(1, line_ms // 100), chunk_ms=100)))


def assistant_lines(call: Call) -> list[str]:
    return [t["text"] for t in call.line.transcript if t["who"] == "assistant"]


async def invited(call: Call) -> None:
    await call.start()
    await call.after_opening()
    await call.say()
    await until(lambda: any("Anything else" in line for line in assistant_lines(call)), 6)


@arun
async def test_phone_eight_quiet_seconds_after_the_invitation_one_goodbye_then_the_line_closes() -> None:   # (24 Dec 2026: 5 s before)
    call = phone_call(ScriptLlm(INVITE_EN), "I have noted it")
    await invited(call)
    asked = time.monotonic()
    assert assistant_lines(call)[-1] == "Anything else you would like to say?", "no goodbye with the question"
    await asyncio.sleep(6.0)
    assert call.line.end_reason is None and not call.task.done(), "the line is open while they think (6 s: before, it had closed)"  # type: ignore[union-attr]
    out = await call.result(15)
    waited = time.monotonic() - asked
    lines = [t["text"] for t in out.transcript if t["who"] == "assistant"]
    assert lines[-2:] == ["Anything else you would like to say?", persona.CALL_BYE["en"]], lines
    assert not any("are you there" in line.lower() for line in lines)
    assert out.end_reason == "goodbye" and 7.5 <= waited <= 12, waited


@arun
async def test_phone_no_gets_one_goodbye_and_the_line_closes() -> None:
    llm = ScriptLlm(INVITE_EN)
    call = phone_call(llm, "I have noted it", "no, that's all")
    await invited(call)
    await call.after_opening()
    await call.say()
    out = await call.result(8)
    lines = [t["text"] for t in out.transcript if t["who"] == "assistant"]
    assert lines[-1] in (persona.CALL_BYE["en"],) and lines.count(persona.CALL_BYE["en"]) == 1 and out.end_reason == "goodbye" and llm.asked == 1


@arun
async def test_phone_a_plain_no_goes_through_the_models_wrapper_and_closes_the_line() -> None:
    llm = ScriptLlm(INVITE_EN)
    call = phone_call(llm, "I have noted it", "nothing")
    await invited(call)
    await call.after_opening()
    await call.say()
    out = await call.result(8)
    assert [t["text"] for t in out.transcript if t["who"] == "assistant"][-1] == persona.CALL_BYE["en"] and out.end_reason == "goodbye" and llm.asked == 1


@arun
async def test_phone_a_question_after_the_invitation_is_answered_and_the_call_goes_on() -> None:
    llm = ScriptLlm(INVITE_EN, "We open at nine in the morning.")
    call = phone_call(llm, "I have noted it", "when do you open?")
    await invited(call)
    await call.after_opening()
    await call.say()
    await until(lambda: any("nine" in line for line in assistant_lines(call)), 6)
    await asyncio.sleep(2.5)
    assert call.line.end_reason is None and llm.asked == 2
    await call.sim.hang_up()
    out = await call.result()
    assert out.end_reason == "caller_hung_up"


@arun
async def test_phone_talking_over_the_goodbye_after_the_quiet_keeps_the_call_open() -> None:
    llm = ScriptLlm(INVITE_EN, "Yes, tell me.")
    call = phone_call(llm, "I have noted it", "wait I have one more doubt", line_ms=3000)
    await call.start()
    await call.after_opening()
    await call.say()
    await until(lambda: any(persona.CALL_BYE["en"] in line for line in assistant_lines(call)) or call.line.goodbye_interrupted > 0 or _saying_goodbye(call), 25)
    await asyncio.sleep(0.6)           # the goodbye is playing
    await call.sim.speak_for(1400)     # they talk over it (800 ms or more during a closing line)
    await call.sim.quiet_for(700)
    await until(lambda: any("tell me" in line for line in assistant_lines(call)), 10)
    assert call.line.goodbye_interrupted == 1 and call.line.end_reason is None and llm.asked == 2
    await call.sim.hang_up()
    assert (await call.result()).end_reason == "caller_hung_up"


@arun
async def test_phone_speaking_right_after_the_goodbye_has_played_keeps_the_call_open() -> None:
    """(24 Dec 2026) Before, the hang-up waited out the goodbye's playing and a short pause whatever the caller did: speaking over most of the goodbye, or just after it, closed the line anyway."""
    llm = ScriptLlm(INVITE_EN, "Yes, tell me.")
    call = phone_call(llm, "I have noted it", "wait I have one more doubt")
    await call.start()
    call.line.close_pause_s = 2.0   # (a loaded test machine reaches the line late: the pause after the goodbye is made long enough that "right after it" never depends on the machine's speed)
    await call.after_opening()
    await call.say()
    await until(lambda: getattr(call.line, "_closing_wait", False), 25)   # the goodbye was sent: the line is about to close
    await until(lambda: not call.line.playing(), 6)                       # ... and it has played
    await call.sim.speak_for(1200)                                         # they start right after it, in the pause before the line closes
    await call.sim.quiet_for(700)
    await until(lambda: any("tell me" in line for line in assistant_lines(call)), 20)
    assert call.line.goodbye_interrupted == 1 and call.line.end_reason is None and llm.asked == 2
    await call.sim.hang_up()
    assert (await call.result()).end_reason == "caller_hung_up"


@arun
async def test_phone_a_short_sound_after_the_goodbye_does_not_keep_the_line() -> None:
    call = phone_call(ScriptLlm(INVITE_EN, "Yes, tell me."), "I have noted it", "hmm")
    await call.start()
    call.line.close_pause_s = 2.0
    await call.after_opening()
    await call.say()
    await until(lambda: getattr(call.line, "_closing_wait", False), 25)
    await until(lambda: not call.line.playing(), 6)
    await call.sim.speak_for(300)   # a cough, a breath: under 800 ms
    out = await call.result(8)
    assert out.end_reason == "goodbye" and call.line.goodbye_interrupted == 0


def test_the_wait_after_anything_else_is_eight_seconds() -> None:
    assert closing.INVITE_WAIT_S == 8.0


def _saying_goodbye(call: Call) -> bool:
    return getattr(call.line, "_hang_up_after_audio_end", None) == "goodbye" and call.line.playing()


@arun
async def test_phone_do_not_call_me_after_the_invitation_ends_the_call_and_is_recorded() -> None:
    call = phone_call(ScriptLlm(INVITE_EN), "I have noted it", "please do not call me again")
    await invited(call)
    await call.after_opening()
    await call.say()
    out = await call.result(8)
    assert out.do_not_call and persona.STOP_ACK["en"] in [t["text"] for t in out.transcript] and out.end_reason == "goodbye"
    assert call.hooks["dnc"] == 1


# ------------------------------------------------------------------------------------------------------------------------ practice (the browser)
def practice(llm: ScriptLlm, *caller: str, grace: float = 0.4) -> tuple[PracticeCallSession, FakeSocket]:
    sock = FakeSocket()
    limits = Limits(greeting=False)
    stt = ScriptStt(*caller)
    session = PracticeCallSession(sock, replace(fake_parts(llm=llm), stt_for=lambda lang: stt), tenant_id=TENANT, user_id=USER, language="en", limits=limits, ledger=Ledger(limits), usage=Usage())
    session.CLOSE_GRACE_S = grace
    session.conv.llm = PhoneLlm(llm, "Shop", lambda: "en", on_event=session.note_event)
    return session, sock


def captions(sock: FakeSocket) -> list[str]:
    return [m["text"] for m in sock.json if m["type"] == "caption" and m["who"] == "assistant"]


@arun
async def test_practice_waits_after_the_invitation_then_says_one_goodbye(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(closing, "INVITE_WAIT_S", 2.0)
    session, sock = practice(ScriptLlm(INVITE_EN), "I have noted it")
    run = asyncio.ensure_future(session.run())
    sock.feed_speech()
    await until(lambda: "timings" in sock.types(), 6)
    asked = time.perf_counter()
    assert not session.closing and session.invite_open
    assert await asyncio.wait_for(run, 12) == "goodbye"
    assert time.perf_counter() - asked >= 1.5
    assert captions(sock)[-1] == persona.CALL_BYE["en"] and not any("are you there" in c.lower() for c in captions(sock))
    assert [m["reason"] for m in sock.json if m["type"] == "limit"] == ["goodbye"]


@arun
async def test_practice_words_over_that_goodbye_are_answered(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(closing, "INVITE_WAIT_S", 1.5)
    llm = ScriptLlm(INVITE_EN, "Yes, tell me.")
    session, sock = practice(llm, "I have noted it", "one more doubt", grace=2.5)
    run = asyncio.ensure_future(session.run())
    sock.feed_speech()
    await until(lambda: persona.CALL_BYE["en"] in captions(sock), 10)
    sock.feed_speech()   # they speak in the moment after the goodbye
    await until(lambda: session.usage.turns == 2 and llm.asked == 2, 8)   # the turn is counted a moment BEFORE the model is asked: wait for both (a 1-in-10 flake, also alone), the assertion itself is unchanged
    assert llm.asked == 2 and not [m for m in sock.json if m["type"] == "limit"]
    run.cancel()
    with pytest.raises(asyncio.CancelledError):
        await run


def test_the_ids_are_made_up() -> None:
    assert CALL != CALL_TENANT
