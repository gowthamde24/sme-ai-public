"""Nobody on a call list is closed for a fault that is ours (23 Dec 2026): the phone company's login is down, or the database could not say what the rules need. Never a call then, and never a word about the person either."""

# ruff: noqa: E501

from __future__ import annotations

import logging
import uuid
from typing import Any, cast

import pytest

from app.tasks import call_step
from app.tasks.call_step import TaskCallsStep
from app.telephony.plivo_api import PlivoError
from app.telephony.plivo_outbound import FactsUnread, OutboundRefused, PlivoOutbound, StartNotFree
from app.tenancy.repository import UpstreamError
from tests.test_call_start_gap import CountingRepo, World, a_person, by_hand, call_a_person, states
from tests.test_list_calls import row


class List:
    """One person of a list, as the database keeps them (scheduler_task_calls_claim / _release / _collect, 20261231998580): a pass a minute."""

    def __init__(self) -> None:
        self.minute = 0
        self.status, self.attempts, self.claimed = "waiting", 0, 0
        self.open_row = False

    def object(self, token: str, name: str, args: dict[str, Any]) -> dict[str, Any]:
        if self.status == "in_progress" and not self.open_row and self.minute - self.claimed > 10:
            self.status = "waiting" if self.attempts < 3 else "failed"
        return {"collected": 0}

    def call(self, token: str, name: str, args: dict[str, Any]) -> Any:
        if name == "scheduler_task_call_release":
            self.status, self.attempts = "waiting", max(0, self.attempts - 1)
            return True
        if self.status != "waiting":
            return []
        self.status, self.attempts, self.claimed = "in_progress", self.attempts + 1, self.minute
        return [row()]


class Dialer:
    def __init__(self, out: PlivoOutbound, people: List) -> None:
        self.out, self.people = out, people

    def start(self, r: dict[str, Any], token: str) -> Any:
        placed = call_a_person(self.out, "list")
        self.people.open_row = True
        return placed


def passes(step: TaskCallsStep, w: World, people: List, minutes: int) -> None:
    for _ in range(minutes):
        step.step("tok")
        people.minute += 1
        w.time.now += 60


def setting() -> tuple[World, PlivoOutbound, CountingRepo, List, TaskCallsStep]:
    w = World()
    out, repo = a_person(w, write_s=0.05)
    people = List()
    return w, out, repo, people, TaskCallsStep(cast(Any, people), Dialer(out, people))


# ------------------------------------------------------------------------------------------------------------------ the login
@pytest.mark.parametrize("reason", ["auth", "unreachable"])
def test_a_login_that_is_down_for_40_minutes_loses_nobody(reason: str, caplog: pytest.LogCaptureFixture) -> None:
    w, out, repo, people, step = setting()
    down = [True]

    def sign_in() -> None:
        if down[0]:
            raise PlivoError(reason)

    out._sign_in = sign_in
    with caplog.at_level(logging.WARNING):
        passes(step, w, people, 40)
    assert (people.status, people.attempts) == ("waiting", 0) and w.starts == [] and repo.rows == {}
    loud = [r for r in caplog.records if r.levelno == logging.ERROR and "no valid login" in r.getMessage()]
    assert len(loud) == (40 if reason == "auth" else 36)   # a wrong password is an alert from the first call, a phone company we cannot reach from the fifth
    down[0] = False
    passes(step, w, people, 1)
    assert len(w.starts) == 1 and people.status == "in_progress"   # they are called


def test_an_error_while_dialling_is_still_a_failed_call_and_the_person_is_not_put_back(monkeypatch: pytest.MonkeyPatch) -> None:
    w, out, repo, people, step = setting()

    def broken(**_: Any) -> str:
        raise PlivoError("unreachable")

    monkeypatch.setattr(out._api, "place_call", broken)   # the phone may have rung
    done = step.step("tok")
    assert (done.failed, done.held) == (1, 0) and people.status == "in_progress" and [s for s, _ in states(repo)] == ["failed"]


# ------------------------------------------------------------------------------------------------------------------ facts that could not be read
def unreadable(repo: CountingRepo, out: PlivoOutbound, what: str) -> None:
    def down(*_: Any) -> Any:
        raise UpstreamError("down")

    if what == "facts":
        repo.facts_error = True
    elif what == "prospect":
        repo.prospect_error = True
    elif what == "approval":
        repo.approval_error = True
    elif what == "line":
        repo.line_for_tenant = down   # type: ignore[assignment]
    else:
        out._do_not_contact = lambda *_: "unknown"


UNREAD = ["facts", "prospect", "approval", "line", "do_not_call_list"]


@pytest.mark.parametrize("kind", ["list", "rule"])
@pytest.mark.parametrize("what", UNREAD)
def test_what_could_not_be_read_is_no_call_and_no_word_about_the_person(what: str, kind: str) -> None:
    w = World()
    out, repo = a_person(w)
    unreadable(repo, out, what)
    with pytest.raises(FactsUnread):
        call_a_person(out, kind)
    assert w.starts == [] and repo.rows == {}


@pytest.mark.parametrize("what", UNREAD)
def test_the_same_when_the_rules_are_asked_again_after_the_row_was_written(what: str) -> None:
    w = World()
    out, repo = a_person(w)   # writing the row outlasts the start time
    begin = repo.begin

    def and_then(*a: Any, **kw: Any) -> uuid.UUID:
        unreadable(repo, out, what)
        return begin(*a, **kw)

    repo.begin = and_then   # type: ignore[method-assign]
    with pytest.raises(StartNotFree):
        call_a_person(out, "list")
    (r,) = repo.rows.values()
    assert w.starts == [] and r["state"] == "refused" and "task_id" not in r["link"]   # let go: the person waits


def test_what_is_known_is_still_said() -> None:
    w = World()
    out, repo = a_person(w)
    repo.facts_error = True
    out._do_not_contact = lambda *_: "listed"
    with pytest.raises(OutboundRefused) as no:
        call_a_person(out, "list")
    assert no.value.reason == "suppressed" and states(repo) == [("refused", "suppressed")] and w.starts == []


def test_a_person_whose_facts_can_never_be_read_does_not_hold_the_list_for_ever(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(call_step, "MAX_UNREAD", 20)
    w, _, repo, people, step = setting()
    repo.facts_error = True
    passes(step, w, people, 19)
    assert (people.status, people.attempts) == ("waiting", 0)
    passes(step, w, people, 40)
    assert people.status == "failed" and w.starts == [] and repo.rows == {}   # three counted tries later the people behind them get their turn


def test_one_good_read_starts_the_count_again(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(call_step, "MAX_UNREAD", 20)
    w, out, repo, people, step = setting()
    repo.facts_error = True
    passes(step, w, people, 19)
    repo.facts_error = False
    w.db.down = True   # the facts are read, no start time is free
    passes(step, w, people, 1)
    repo.facts_error = True
    passes(step, w, people, 19)
    assert (people.status, people.attempts) == ("waiting", 0)


# ------------------------------------------------------------------------------------------------------------------ the row of a dialled call always gets its id
def test_the_id_of_a_dialled_call_is_written_again_when_the_database_hiccups(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.telephony.plivo_outbound.RING_NOTE_PAUSES_S", (0.0, 0.0, 0.0))
    w = World()
    out, repo = w.process("api")
    ringing, tries = repo.ringing, []

    def twice_down(*a: Any) -> None:
        tries.append(1)
        if len(tries) < 3:
            raise UpstreamError("down")
        ringing(*a)

    monkeypatch.setattr(repo, "ringing", twice_down)
    by_hand(out)
    assert len(w.starts) == 1 and states(repo) == [("ringing", None)]
