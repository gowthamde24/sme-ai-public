"""24 Dec 2026: the "okay" rules on the simulated phone line, where what was really HEARD decides (tests/test_okay_is_an_answer.py has the rules on their own). All words are invented."""

# ruff: noqa: E501

from __future__ import annotations

import asyncio

from app.telephony import persona
from tests.test_call_invitation import (
    INVITE_EN,
    ScriptLlm,
    arun,
    assistant_lines,
    invited,
    phone_call,
)
from tests.test_dv_browser_voice import until


@arun
async def test_words_over_the_goodbye_after_a_no_are_the_next_turn_and_not_lost() -> None:
    llm = ScriptLlm(INVITE_EN, "Yes, we have it.")
    call = phone_call(llm, "I have noted it", "no", "wait do you have cotton")
    await invited(call)
    call.line.close_pause_s = 2.0   # (long enough that "during the goodbye" does not depend on the machine's speed)
    await call.after_opening()
    await call.say()
    await until(lambda: getattr(call.line, "_closing_wait", False), 10)
    await call.sim.speak_for(1200)
    await call.sim.quiet_for(700)
    await until(lambda: any("we have it" in line for line in assistant_lines(call)), 10)
    assert call.line.goodbye_interrupted == 1 and call.line.end_reason is None and llm.asked == 2
    await call.sim.hang_up()
    assert (await call.result()).end_reason == "caller_hung_up"


@arun
async def test_okay_over_the_answer_before_anything_else_was_heard_does_not_end_the_call() -> None:
    more = persona.ANYTHING_ELSE["en"]
    llm = ScriptLlm("Yes, we are open on Sunday from ten to nine. Thank you. [END]", "Okay, thank you. [END]")
    call = phone_call(llm, "what about Sunday", "okay so", "okay", line_ms=3000)
    await call.start()
    await call.after_opening()
    await call.say()
    await until(lambda: call.line.playing() and llm.asked == 1, 10)
    await asyncio.sleep(0.6)            # the answer is playing, "anything else?" has not been said yet
    await call.sim.speak_for(1400)
    await call.sim.quiet_for(700)
    await until(lambda: llm.asked >= 2, 10)
    await until(lambda: any(line.endswith(more) for line in assistant_lines(call)[1:]), 15)
    assert call.line.end_reason is None, "asked now, and no hang-up"
    await call.sim.hang_up()
    assert (await call.result()).end_reason == "caller_hung_up"
