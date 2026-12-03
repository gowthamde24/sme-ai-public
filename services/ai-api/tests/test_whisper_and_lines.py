"""The owner's whisper reaches the very next reply and outranks "no extras" (call 94d1b9fb, 2 Dec 2026: accepted at t=52 s, applied only at the caller's next turn, which was the last one, and the model
closed the call); the whisper word list; and the cheap read of one call's lines (GET /calls/{id}/lines), with a hang-up that is seen at once. Fakes only."""

# ruff: noqa: E501

from __future__ import annotations

import asyncio
import inspect
import logging
import types
from collections.abc import AsyncIterator
from typing import Any

import pytest

from app.conversation.fakes import FakeAudioSource, FakePlayout, FakeStt, FakeTts
from app.conversation.parts import Session
from app.conversation.pipeline import Conversation
from app.telephony import persona
from app.telephony.call_session import CallVoiceSession
from app.telephony.live import LiveCalls
from app.telephony.plivo_outbound import frame_goal
from tests.fakes import TENANT_A, auth
from tests.test_ph_calls_api import DONE_ID, LIVE_ID, FakeCallsRepo
from tests.test_to_takeover_switch import Line, client, live_with

URL = f"/v1/tenants/{TENANT_A.id}/calls"
NOTE = "ask how is she?"


def run(coro: Any) -> Any:
    return asyncio.run(coro)


# ---------------------------------------------------------------------------------------------------------------------------------- the instruction
def test_the_whisper_block_says_it_outranks_the_no_extras_rule_and_comes_before_any_goodbye_but_never_over_the_hard_limits() -> None:
    head = CallVoiceSession.WHISPER_HEAD
    assert "INSTRUCTION FOR THIS CALL" in head and "part of the goal" in head and "WINS over" in head
    assert "no extras" in head and "ask each point once" in head
    assert "BEFORE anything else and before any goodbye" in head and "ONCE" in head and "do not repeat it" in head and "do not end the call" not in head   # 2 Dec 2026: was "do not end the call until you have done it"; a note is for one reply
    assert "never read it out" in head
    assert "truth" in head and "promises" in head and "personal data" in head and "not calling again" in head and "AI" in head
    goal = persona.outbound_goal_prompt(business="Stack19", assistant="Bhavani", language="te", goal=frame_goal("Ask about silk sarees"), tone="friendly", opening="x", person_name=None, person_gender=None, caller_address=None)
    assert "NO EXTRAS" in goal and "ASK EACH POINT ONCE" in goal   # the rules the whisper is allowed to outrank are the ones it names


def fake_session(line: Any, base: str = "GOAL PROMPT") -> Any:
    me = types.SimpleNamespace(socket=types.SimpleNamespace(_line=line), conv=types.SimpleNamespace(session=Session(system=base, language="te")), parts=types.SimpleNamespace(system_for=lambda lang: base), language="te", WHISPER_HEAD=CallVoiceSession.WHISPER_HEAD)
    me.WHISPER_TURN = CallVoiceSession.WHISPER_TURN
    me.apply = types.MethodType(CallVoiceSession._apply_whispers, me)
    me.for_reply = types.MethodType(CallVoiceSession._whispers_for_reply, me)
    me._apply_whispers = me.apply
    return me


def test_a_whisper_is_in_the_instructions_when_the_reply_is_requested_and_is_gone_from_the_reply_after(caplog: pytest.LogCaptureFixture) -> None:
    # changed 2 Dec 2026 (second review, finding 12): a note was kept for every later reply; now it is for ONE reply
    line = Line()
    me = fake_session(line)
    me.apply()
    assert me.conv.session.system == "GOAL PROMPT"   # nothing whispered: the instructions are untouched
    line.whispers.append(NOTE)
    with caplog.at_level(logging.INFO):
        me.for_reply()
    assert me.conv.session.system.startswith("GOAL PROMPT") and CallVoiceSession.WHISPER_HEAD in me.conv.session.system and f"- {NOTE}" in me.conv.session.system
    assert line.whispers == []   # taken
    me.apply()   # the next reply
    assert me.conv.session.system == "GOAL PROMPT" and NOTE not in me.conv.session.system, "given once, then gone"
    logged = " ".join(r.getMessage() for r in caplog.records)
    assert "phone_whisper applied=1" in logged and "phone_whisper in_reply notes=1" in logged and "how is she" not in logged   # a count, never the words


def test_only_the_last_five_whispers_are_kept() -> None:
    line = Line()
    me = fake_session(line)
    for n in range(7):
        line.whispers.append(f"note {n}")
        me.apply()   # (no reply asked yet: the notes pile up, the last five are kept)
    kept = me.conv.session.system
    assert "- note 6" in kept and "- note 2" in kept and "- note 1" not in kept


# ---------------------------------------------------------------------------------------------------------------------------------- the whisper lands in the very next reply, also when the caller then says the goal-ending sentence
class SeenLlm:
    def __init__(self, replies: list[str]) -> None:
        self.replies = replies
        self.systems: list[str] = []

    async def stream(self, system: str, messages: list[dict[str, str]], model: str) -> AsyncIterator[str]:
        self.systems.append(system)
        yield self.replies[min(len(self.systems), len(self.replies)) - 1]


def test_a_whisper_typed_during_a_reply_is_in_the_next_reply_even_when_the_caller_then_ends_the_goal() -> None:
    async def go() -> list[str]:
        line = Line()
        me = fake_session(line)
        llm = SeenLlm(["పర్లేదు, చెప్పండి.", "సరే అండీ, bye!"])
        conv = Conversation(stt=FakeStt(), llm=llm, tts=FakeTts(), playout=FakePlayout(), session=me.conv.session, models={"fast": "f", "strong": "s"})
        me.conv = conv
        conv.before_reply = me.apply
        await conv.run_turn(FakeAudioSource())   # reply 1: the goal is not done yet
        line.whispers.append(NOTE)               # the owner types while the reply is being spoken and the caller is talking
        await conv.run_turn(FakeAudioSource())   # the caller's goal-ending sentence ("ok Saturday we'll come"): the reply that would be the goodbye
        return llm.systems

    first, second = run(go())
    assert CallVoiceSession.WHISPER_HEAD not in first and NOTE not in first
    assert CallVoiceSession.WHISPER_HEAD in second and f"- {NOTE}" in second, "the note is in the request of the reply that would have been the goodbye"


# ---------------------------------------------------------------------------------------------------------------------------------- the route
def test_a_whisper_the_goal_word_list_refuses_is_not_accepted_with_a_plain_reason_and_is_not_audited() -> None:
    line, repo = Line(), FakeCallsRepo()
    c = client(repo, live_with(line))
    for bad in ("tell her the price is 5000 rupees", "ask for the OTP", "threaten to take legal action"):
        r = c.post(f"{URL}/{LIVE_ID}/whisper", json={"text": bad}, headers=auth("a_owner"))
        assert r.status_code == 422 and r.json()["error"]["code"] == "whisper_not_accepted", (bad, r.text)
        assert r.json()["error"]["fields"] == ["text"] and r.json()["error"]["reason"]
        assert bad not in r.text
    assert line.whispers == [] and repo.events == []
    ok = c.post(f"{URL}/{LIVE_ID}/whisper", json={"text": NOTE}, headers=auth("a_owner"))
    assert ok.status_code == 202 and line.whispers == [NOTE]


def test_a_whisper_is_logged_when_received_by_its_length_only(caplog: pytest.LogCaptureFixture) -> None:
    line = Line()
    live = LiveCalls()
    live.add(TENANT_A.id, LIVE_ID, line)  # type: ignore[arg-type]
    with caplog.at_level(logging.INFO):
        assert live.whisper(TENANT_A.id, LIVE_ID, NOTE)
    text = " ".join(r.getMessage() for r in caplog.records)
    assert f"phone_whisper received chars={len(NOTE)}" in text and "how is she" not in text


# ---------------------------------------------------------------------------------------------------------------------------------- GET /calls/{id}/lines
def lines_of(c: Any, call_id: Any, after: int = 0, user: str = "a_owner") -> Any:
    return c.get(f"{URL}/{call_id}/lines?after={after}", headers=auth(user))


def test_a_live_call_answers_from_memory_with_an_overlap_and_the_late_english_line() -> None:
    line, repo = Line(), FakeCallsRepo()
    line.transcript = [{"who": "assistant", "text": f"a{n}", "t": float(n), "text_en": None} for n in range(6)]
    c = client(repo, live_with(line))
    first = lines_of(c, LIVE_ID).json()
    assert first["live"] is True and first["state"] == "in_progress" and first["ended"] is False and first["can_whisper"] is True and first["source"] == "memory"
    assert [x["i"] for x in first["lines"]] == [0, 1, 2, 3, 4, 5] and first["next"] == 6
    assert set(first["lines"][0]) == {"i", "who", "text", "t", "text_en"}
    line.transcript[4]["text_en"] = "English four"   # the translation arrives later
    line.transcript.append({"who": "caller", "text": "c6", "t": 7.0, "text_en": None})
    again = lines_of(c, LIVE_ID, after=first["next"]).json()
    assert [x["i"] for x in again["lines"]] == [3, 4, 5, 6] and again["next"] == 7, "the last three the page has come again, then the new one"
    assert next(x for x in again["lines"] if x["i"] == 4)["text_en"] == "English four"


def test_a_hang_up_is_seen_at_once_as_ending_and_the_closed_record_is_final() -> None:
    line, repo = Line(), FakeCallsRepo()
    line.transcript = [{"who": "assistant", "text": "Hello", "t": 0.0, "text_en": None}]
    c = client(repo, live_with(line))
    line.over = True  # type: ignore[attr-defined]   # the call session ended (run_call sets this before the row is finished)
    over = lines_of(c, LIVE_ID).json()
    assert over["live"] is False and over["state"] == "ending" and over["ended"] is False and over["can_whisper"] is False and over["lines"][0]["text"] == "Hello"
    done = lines_of(c, DONE_ID).json()   # an ended call: one read, the whole call once
    assert done["live"] is False and done["ended"] is True and done["source"] == "database" and [x["who"] for x in done["lines"]] == ["assistant", "caller"] and done["next"] == 2


def test_only_owner_and_admin_read_the_lines_and_another_workspaces_call_is_not_found() -> None:
    line, repo = Line(), FakeCallsRepo()
    c = client(repo, live_with(line))
    assert lines_of(c, LIVE_ID, user="a_sales").status_code == 403
    assert lines_of(c, LIVE_ID, user="a_admin").status_code == 200
    import uuid

    assert lines_of(c, uuid.uuid4()).status_code == 404


def test_a_call_session_that_ends_sets_over_before_the_row_is_finished() -> None:
    """The code path of a caller's hang-up: run_call sets `line.over` in the `finally` of `session.run()`, BEFORE the translator settles, the summary is made and `store.finish` writes the row."""
    from app.telephony import call_session

    source = inspect.getsource(call_session.run_call)
    assert source.index("line.over = True") < source.index("await translator.settle()") < source.index("outcome_mod.from_model(") < source.index("store.finish, call_id")
    from app.telephony.line import PhoneLine

    assert "self.over = False" in inspect.getsource(PhoneLine.__init__)
