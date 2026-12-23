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
from tests.test_pl_inbound import OWNER
from tests.test_pl_outbound import TENANT


class List:
    """One person of a list, as the database keeps them (scheduler_task_calls_claim / _release / _collect, 20261231998580): a pass a minute."""

    def __init__(self) -> None:
        self.minute = 0
        self.status, self.attempts, self.claimed = "waiting", 0, 0
        self.open_row = False
        self.to_end = 0
        self.rests_until = 0

    def object(self, token: str, name: str, args: dict[str, Any]) -> dict[str, Any]:
        if self.status == "in_progress" and not self.open_row and self.minute - self.claimed > 10:
            self.status = "waiting" if self.attempts < 3 else "failed"
        return {"collected": 0}

    def call(self, token: str, name: str, args: dict[str, Any]) -> Any:
        if name in ("scheduler_task_call_release", "scheduler_task_call_to_end"):
            self.to_end += name.endswith("to_end")
            self.status, self.attempts = "waiting", max(0, self.attempts - 1)
            self.rests_until = self.minute + 30 if name.endswith("to_end") else 0   # 20261231998785
            return True
        if self.status != "waiting" or self.minute < self.rests_until:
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


def test_a_person_whose_facts_can_never_be_read_goes_to_the_end_and_is_never_closed(caplog: pytest.LogCaptureFixture) -> None:
    w, _, repo, people, step = setting()
    repo.facts_error = True
    with caplog.at_level(logging.ERROR):
        passes(step, w, people, call_step.MAX_UNREAD - 1)
        assert people.to_end == 0 and not caplog.records
        passes(step, w, people, 1)
        assert people.to_end == 1 and len(caplog.records) == 1   # from now on the people behind them come first, and we are told
        passes(step, w, people, 200)
    assert people.to_end == 7 and len(caplog.records) == 2   # asked every 30 minutes, not every minute
    assert (people.status, people.attempts) == ("waiting", 0) and w.starts == [] and repo.rows == {}
    repo.facts_error = False
    passes(step, w, people, 30)
    assert len(w.starts) == 1


def test_one_good_read_starts_the_count_again() -> None:
    w, out, repo, people, step = setting()
    repo.facts_error = True
    passes(step, w, people, call_step.MAX_UNREAD - 1)
    repo.facts_error = False
    w.db.down = True   # the facts are read, no start time is free
    passes(step, w, people, 1)
    repo.facts_error = True
    passes(step, w, people, call_step.MAX_UNREAD - 1)
    assert people.to_end == 0


# ------------------------------------------------------------------------------------------------------------------ the row that could not be written
@pytest.mark.parametrize("what", ["begin", "set_proof"])
def test_a_row_that_cannot_be_written_is_no_call_and_no_try(what: str, monkeypatch: pytest.MonkeyPatch) -> None:
    w, _, repo, people, step = setting()

    def down(*_: Any, **__: Any) -> Any:
        raise UpstreamError("down")

    with monkeypatch.context() as broken:
        broken.setattr(repo, what, down)
        passes(step, w, people, 3)
    assert (people.status, people.attempts) == ("waiting", 0) and w.starts == [] and {s for s, _ in states(repo)} <= {"refused"}
    passes(step, w, people, 1)
    assert len(w.starts) == 1


def test_the_owners_own_test_call_still_hears_the_error(monkeypatch: pytest.MonkeyPatch) -> None:
    w = World()
    out, repo = w.process("api")

    def down(*_: Any, **__: Any) -> Any:
        raise UpstreamError("down")

    monkeypatch.setattr(repo, "begin", down)
    with pytest.raises(UpstreamError):
        by_hand(out)
    assert w.starts == []


# ------------------------------------------------------------------------------------------------------------------ what came of a dial is always written
def test_the_id_of_a_dialled_call_is_written_again_when_the_database_hiccups(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.telephony.plivo_outbound.AFTER_DIAL_PAUSES_S", (0.0, 0.0, 0.0))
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


def test_a_dial_that_timed_out_is_closed_as_failed_even_when_the_database_hiccups(monkeypatch: pytest.MonkeyPatch) -> None:
    """The phone company may have taken it: a row left open would be let go after 15 minutes and the person called again."""
    monkeypatch.setattr("app.telephony.plivo_outbound.AFTER_DIAL_PAUSES_S", (0.0, 0.0, 0.0))
    w, out, repo, people, step = setting()
    finish, tries = repo.finish_unanswered, []

    def timed_out(**_: Any) -> str:
        raise PlivoError("unreachable")

    def twice_down(*a: Any) -> None:
        tries.append(1)
        if len(tries) < 3:
            raise UpstreamError("down")
        finish(*a)

    monkeypatch.setattr(out._api, "place_call", timed_out)
    monkeypatch.setattr(repo, "finish_unanswered", twice_down)
    done = step.step("tok")
    assert done.failed == 1 and [s for s, _ in states(repo)] == ["failed"] and people.status == "in_progress"


@pytest.mark.parametrize("now", ["ringing", "in_progress", "completed", "no_answer"])
@pytest.mark.parametrize("dial", ["taken", "timed_out"])
def test_a_row_that_already_says_more_counts_as_written(dial: str, now: str, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture) -> None:
    """The answer to the write was lost, or the phone company's own word came first: the database refuses the write from then on."""
    monkeypatch.setattr("app.telephony.plivo_outbound.AFTER_DIAL_PAUSES_S", (0.0, 0.0, 0.0))
    w = World()
    out, repo = w.process("api")
    tries = []

    def moved_on(token: str, tenant: uuid.UUID, call_id: uuid.UUID, *_: Any) -> None:
        tries.append(1)
        repo.rows[call_id]["state"] = now
        raise UpstreamError("refused")

    def timed_out(**_: Any) -> str:
        raise PlivoError("unreachable")

    monkeypatch.setattr(repo, "ringing", moved_on)
    monkeypatch.setattr(repo, "finish_unanswered", moved_on)
    with caplog.at_level(logging.ERROR):
        if dial == "taken":
            by_hand(out)
        else:
            monkeypatch.setattr(out._api, "place_call", timed_out)
            with pytest.raises(PlivoError):
                by_hand(out)
    assert states(repo) == [(now, None)] and len(tries) == 1 and not caplog.records


@pytest.mark.parametrize("company", ["can_cancel", "cannot", "unreachable"])
def test_a_call_the_owner_cancelled_while_it_was_dialled_is_stopped_or_told(company: str, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture) -> None:
    w = World()
    out, repo = w.process("api")
    asked: list[str] = []

    def cancelled_first(token: str, tenant: uuid.UUID, call_id: uuid.UUID, sid: str) -> None:
        repo.rows[call_id]["state"] = "cancelled"
        raise UpstreamError("refused")

    def cancel(sid: str) -> bool:
        asked.append(sid)
        if company == "unreachable":
            raise PlivoError("unreachable")
        return company == "can_cancel"

    monkeypatch.setattr(repo, "ringing", cancelled_first)
    monkeypatch.setattr(out._api, "cancel_request", cancel)
    monkeypatch.setattr(out._api, "hang_up", lambda sid: False)   # as VoiceLink answers both
    with caplog.at_level(logging.WARNING):
        placed = out.place("tok", TENANT, OWNER, approval_kind="owner_test", business="Padma Silks")
    (said,) = [r for r in caplog.records if "cancelled while it was dialled" in r.getMessage()]
    assert asked == [placed.provider_call_id] and states(repo) == [("cancelled", None)] and said.levelno == logging.WARNING
    assert said.getMessage().endswith("stopped at the phone company" if company == "can_cancel" else "the phone may still ring")


@pytest.mark.parametrize("now", ["queued", "refused", "unreadable"])
def test_a_row_that_does_not_say_the_call_was_dialled_is_still_an_error(now: str, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture) -> None:
    monkeypatch.setattr("app.telephony.plivo_outbound.AFTER_DIAL_PAUSES_S", (0.0, 0.0, 0.0))
    w = World()
    out, repo = w.process("api")
    tries = []

    def refused(*_: Any) -> None:
        tries.append(1)
        raise UpstreamError("refused")

    def state(*_: Any) -> dict[str, Any]:
        if now == "unreadable":
            raise UpstreamError("down")
        return {"state": now}

    def first_dialled(*a: Any) -> None:
        monkeypatch.setattr(repo, "state", state)
        refused()

    monkeypatch.setattr(repo, "ringing", first_dialled)
    with caplog.at_level(logging.ERROR), pytest.raises(UpstreamError):
        by_hand(out)
    assert len(w.starts) == 1 and len(tries) == 3 and len([r for r in caplog.records if "could not be written" in r.getMessage()]) == 1


def test_the_clean_up_says_how_many_queued_calls_it_let_go(caplog: pytest.LogCaptureFixture) -> None:
    from app.telephony.housekeeping import OrphanCalls

    def broken(token: str) -> int:
        raise UpstreamError("down")

    with caplog.at_level(logging.WARNING):
        assert OrphanCalls(lambda token: 2, lambda token: 3).run("t") == 2
        assert OrphanCalls(lambda token: 1, broken).run("t") == 1   # one part that fails never stops the other
    said = [r.getMessage() for r in caplog.records]
    assert "queued calls that were never dialled let go: 3" in said and "orphaned calls closed: 2" in said and "letting go of queued calls failed: UpstreamError" in said
