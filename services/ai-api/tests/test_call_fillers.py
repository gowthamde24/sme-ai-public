"""When a call may say "one moment" (owner, 30 Nov 2026): only when the answer is really late, once,
never on two turns running, never after a yes or no, a goodbye or "do not call me"."""

from __future__ import annotations

import asyncio

from app.conversation.fakes import FakeLlm, FakePlayout, FakeTts, ScriptedStt
from app.conversation.fillers import BANK_LINES, FillerBank
from app.conversation.parts import Session, TurnTimings
from app.conversation.pipeline import Conversation
from app.telephony.call_session import (
    CALL_FILLER_AFTER_MS,
    CallVoiceSession,
    filler_line_ok,
    filler_wanted,
)
from tests.test_dv_browser_voice import FakeSocket, bv_of, fake_parts, session_of


def test_a_call_waits_long_enough_that_a_normal_answer_gets_no_filler() -> None:
    assert CALL_FILLER_AFTER_MS >= 2000, "a normal answer starts to sound after about 1 s"
    bv, talk = bv_of(), session_of(FakeSocket(), fake_parts())
    call = CallVoiceSession(
        FakeSocket(), fake_parts(), tenant_id=talk.tenant_id, user_id=talk.user_id, language="te",
        limits=bv.limits, ledger=bv.ledger, usage=talk.usage,
    )
    assert call.conv.filler_after_ms == CALL_FILLER_AFTER_MS and call.conv.filler_never_twice
    assert call.conv.filler_wanted is filler_wanted and call.conv.filler_line_ok is filler_line_ok
    # Live talk as before
    assert talk.conv.filler_wanted is None and not talk.conv.filler_never_twice


def test_no_filler_after_a_yes_a_goodbye_or_do_not_call_me() -> None:
    for said in ("yes", "సరే అండీ", "హలో", "ok bye", "thank you bye", "మళ్ళీ call చేయొద్దు అండీ"):
        assert not filler_wanted(said), said
    assert filler_wanted("What is the price of the blue one?")


def test_each_language_keeps_two_short_lines_and_none_claims_to_be_checking() -> None:
    for language in ("en", "te", "hi", "kn"):
        kept = [line for line in BANK_LINES[language] if filler_line_ok(line)]
        assert len(kept) >= 2, language
        assert not any("check" in line or "चेक" in line for line in kept)


class _Bank(FillerBank):
    def __init__(self) -> None:
        super().__init__(seed=3)
        lines = {text: b"\x00\x00" * 160 for text in BANK_LINES["en"]}
        self._audio[("en", "v")] = lines


def _fillers(first_token_delay: float, turns: list[str]) -> list[bool]:
    async def run() -> list[bool]:
        conv = Conversation(
            stt=ScriptedStt([]), llm=FakeLlm(("Okay. ",), first_token_delay=first_token_delay),
            tts=FakeTts(chunks=1, chunk_ms=20), playout=FakePlayout(),
            session=Session(system="s", language="en"), models={"fast": "m", "strong": "m"},
            fillers=_Bank(), voice="v", filler_after_ms=40,
        )
        conv.filler_on_casual, conv.filler_never_twice = True, True
        conv.filler_wanted, conv.filler_line_ok = filler_wanted, filler_line_ok
        out: list[bool] = []
        for said in turns:
            tm = await conv.respond(said, TurnTimings())
            out.append(tm.filler_played)
        return out

    return asyncio.run(run())


def test_only_a_late_answer_gets_one_and_never_two_turns_running() -> None:
    slow = ["what is the price of this", "and do you have it in blue", "when can I come to see it"]
    assert _fillers(0.0, slow) == [False, False, False], "an answer in time: nothing before it"
    assert _fillers(0.2, slow) == [True, False, True], "late: once, and not on the next turn"
    assert _fillers(0.2, ["yes", "ok bye"]) == [False, False]
