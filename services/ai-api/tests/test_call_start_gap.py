"""1.2 seconds between two of our own call starts (23 Dec 2026). Fakes only: nobody is dialled, no network, no real waiting.

Several "processes" run on one pretend clock (VirtualTime) and share one pretend database row that follows migration 20261231998770; the real function and real processes are tested in tests/integration/test_call_start_gap.py and
in pgTAP. Proven: calls of two processes are never closer than 1.2 seconds, a process that dies after reserving blocks nobody, a call the owner starts by hand goes in between the calls of a list, a stop (or a limit, or the
end of the hours) that arrives during the wait ends the call before anything is dialled, slow reads never let a call start late, and no start time means no call and no row."""

# ruff: noqa: E501

from __future__ import annotations

import re
import threading
import uuid
from collections.abc import Callable
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import pytest

from app.tasks.call_step import TaskCallsStep
from app.telephony import gate
from app.telephony.call_start_gap import LATE_OK_S, CallStartGap
from app.telephony.plivo_api import FakePlivoApi, PlivoError
from app.telephony.plivo_outbound import OutboundRefused, PlivoOutbound, StartNotFree
from app.telephony.plivo_tasks import EmployeeOffHours, PlivoTaskDialer
from tests.test_list_calls import Rpc as StepRpc
from tests.test_list_calls import Starts, row
from tests.test_pl_inbound import BASE, OWNER
from tests.test_pl_outbound import INDIA_10AM, TENANT, FakeRepo

GAP_S, QUEUE_S, STALE_S = 2.2, 10.0, 15.0   # the numbers of the migration (20261231998775)
LEAD = uuid.uuid4()


class VirtualTime:
    """Several threads on one pretend clock. Exactly one runs at a time, so a test always goes the same way; `sleep` hands over to whoever wakes up next."""

    def __init__(self) -> None:
        self.now = 0.0
        self._turn = threading.Condition()
        self._sleeping: list[tuple[float, int]] = []
        self._ids: dict[int, int] = {}
        self._awake = -1

    def clock(self) -> float:
        return self.now

    def _next(self) -> None:
        if self._sleeping:
            self._sleeping.sort()
            at, self._awake = self._sleeping.pop(0)
            self.now = max(self.now, at)
        self._turn.notify_all()

    def _until_my_turn(self, me: int) -> None:
        if not self._turn.wait_for(lambda: self._awake == me, timeout=20):
            raise AssertionError("the pretend clock stands still")

    def sleep(self, seconds: float) -> None:
        me = self._ids.get(threading.get_ident())
        if me is None:   # a test with one process and no threads
            self.now += seconds
            return
        with self._turn:
            self._sleeping.append((self.now + seconds, me))
            self._next()
            self._until_my_turn(me)

    def run(self, *processes: tuple[float, Callable[[], None]]) -> None:
        """Each process with the moment it starts."""
        errors: list[BaseException] = []

        def body(me: int, work: Callable[[], None]) -> None:
            self._ids[threading.get_ident()] = me
            with self._turn:
                self._until_my_turn(me)
            try:
                work()
            except BaseException as exc:  # noqa: BLE001 - handed to the test below
                errors.append(exc)
            with self._turn:
                self._awake = -1
                self._next()

        threads = [threading.Thread(target=body, args=(i, work), daemon=True) for i, (_, work) in enumerate(processes)]
        self._sleeping = [(at, i) for i, (at, _) in enumerate(processes)]
        for t in threads:
            t.start()
        with self._turn:
            self._next()
        for t in threads:
            t.join(timeout=30)
        assert not any(t.is_alive() for t in threads)
        if errors:
            raise errors[0]


class Database:
    """The one row of ops.call_start_gap, as public.phone_call_start_reserve treats it."""

    def __init__(self, time: VirtualTime) -> None:
        self.time = time
        self.next_start = 0.0
        self.asked = 0
        self.down = False

    def call(self, token: str, function: str, args: dict[str, Any]) -> Any:
        assert (token, function, args) == ("server", "phone_call_start_reserve", {})
        self.asked += 1
        self.time.sleep(0.02)
        if self.down:
            raise RuntimeError("data layer down")
        now = self.time.now
        answer = None
        if self.next_start > now + STALE_S:
            self.next_start = now
        if self.next_start <= now + QUEUE_S:
            start = max(self.next_start, now)
            self.next_start = start + GAP_S
            answer = round((start - now) * 1000)
        self.time.sleep(0.02)
        return answer


class SlowRepo(FakeRepo):
    """The rules take a moment to read, as they do over a network."""

    def __init__(self, time: VirtualTime, read_s: float = 0.2, write_s: float = 0.05) -> None:
        super().__init__()
        self.time, self.read_s, self.write_s = time, read_s, write_s

    def line_for_tenant(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any] | None:
        self.time.sleep(self.read_s)
        return super().line_for_tenant(token, tenant_id)

    def begin(self, *a: Any, **kw: Any) -> uuid.UUID:
        self.time.sleep(self.write_s)
        return super().begin(*a, **kw)


class Phone(FakePlivoApi):
    def __init__(self, time: VirtualTime, starts: list[tuple[float, str]], who: str) -> None:
        super().__init__()
        self.time, self.starts, self.who = time, starts, who

    def place_call(self, **kw: Any) -> str:
        self.starts.append((self.time.now, self.who))
        return super().place_call(**kw)


class World:
    def __init__(self) -> None:
        self.time = VirtualTime()
        self.db = Database(self.time)
        self.starts: list[tuple[float, str]] = []

    def process(self, who: str, *, repo: FakeRepo | None = None, mode: str = "sandbox") -> tuple[PlivoOutbound, FakeRepo]:
        """One API process: its own placer and its own gap object; only the database row is shared."""
        repo = repo or SlowRepo(self.time)
        settings = gate.Settings(mode=mode, live_confirmed=mode == "live", sandbox_numbers=frozenset({OWNER}), max_concurrent=9, outbound=True, outbound_real=mode == "live")   # type: ignore[arg-type]
        gap = CallStartGap(self.db, lambda: "server", clock=self.time.clock, sleep=self.time.sleep)
        return PlivoOutbound(api=Phone(self.time, self.starts, who), repo=repo, gate_settings=settings, public_base=BASE, clock=lambda: INDIA_10AM + timedelta(seconds=self.time.now), do_not_contact=lambda *_: "clear", start_gap=gap), repo

    def gaps(self) -> list[float]:
        at = sorted(t for t, _ in self.starts)
        return [round(b - a, 3) for a, b in zip(at, at[1:], strict=False)]


def by_hand(out: PlivoOutbound, times: int = 1) -> None:
    for _ in range(times):
        out.place("tok", TENANT, OWNER, approval_kind="owner_test", business="Padma Silks")


def states(repo: FakeRepo) -> list[tuple[str, str | None]]:
    return [(r["state"], r["refuse_reason"]) for r in repo.rows.values()]


# ------------------------------------------------------------------------------------------------------------------ the gap
def test_the_databases_numbers_keep_the_promise() -> None:
    text = next(Path(__file__).resolve().parents[3].glob("supabase/migrations/20261231998775_*.sql")).read_text()
    spacing = {int(n) for n in re.findall(r"interval '(\d+) milliseconds'", text)}
    assert spacing == {int(GAP_S * 1000)} and min(spacing) / 1000 - LATE_OK_S >= 1.2 - 1e-9
    assert set(re.findall(r"interval '(\d+) seconds'", text)) == {str(int(QUEUE_S)), str(int(STALE_S))} and QUEUE_S + GAP_S < STALE_S   # a real queue never looks stale


def test_a_call_with_nobody_before_it_is_placed_at_once_and_its_rules_are_read_once() -> None:
    w = World()
    out, repo = w.process("api")
    by_hand(out)
    assert w.starts and w.starts[0][0] < 0.5 and len(repo.tokens) == 1 and states(repo) == [("ringing", None)]


def test_two_processes_at_the_same_moment_start_their_calls_at_least_1_2_seconds_apart() -> None:
    w = World()
    (a, repo_a), (b, repo_b) = w.process("a"), w.process("b")
    w.time.run((0.0, lambda: by_hand(a, 3)), (0.0, lambda: by_hand(b, 3)))
    assert len(w.starts) == 6 and min(w.gaps()) >= 1.2
    assert states(repo_a) + states(repo_b) == [("ringing", None)] * 6   # none was lost, none was placed twice


def test_a_process_that_dies_after_reserving_blocks_nobody() -> None:
    w = World()
    dead = CallStartGap(w.db, lambda: "server", clock=w.time.clock, sleep=w.time.sleep)
    assert dead.reserve() is not None   # ... and it is never heard of again
    out, repo = w.process("api")
    by_hand(out)
    assert w.starts[0][0] <= GAP_S + LATE_OK_S and states(repo) == [("ringing", None)]


def test_a_clock_that_was_set_back_blocks_nobody() -> None:
    w = World()
    w.db.next_start = 3600.0
    out, _ = w.process("api")
    by_hand(out)
    assert w.starts[0][0] < 0.5


def test_a_call_started_by_hand_goes_between_the_calls_of_a_list_and_not_behind_them() -> None:
    w = World()
    (lists, _), (hand, _) = w.process("list"), w.process("hand")
    w.time.run((0.0, lambda: by_hand(lists, 5)), (1.0, lambda: by_hand(hand)))
    order = [who for _, who in sorted(w.starts)]
    assert order.count("list") == 5 and order.index("hand") <= 2 and min(w.gaps()) >= 1.2
    at = next(t for t, who in w.starts if who == "hand")
    assert at - 1.0 <= 2 * GAP_S + LATE_OK_S   # at most the one or two calls that were before it


# ------------------------------------------------------------------------------------------------------------------ the rules still hold after the wait
def refused_after_waiting(w: World, call: Callable[[], None], change: Callable[[], None]) -> str:
    """The start time is taken until second 2; `change` happens at second 1, while our call waits. Answers the word it was refused with."""
    words: list[str] = []

    def ours() -> None:
        with pytest.raises(OutboundRefused) as no:
            call()
        words.append(no.value.reason)

    w.db.next_start = 2.0
    w.time.run((0.0, ours), (1.0, change))
    assert w.db.asked == 1 and w.starts == []   # it did wait for a start time, and nothing was dialled
    return words[0]


@pytest.mark.parametrize(("change", "reason"), [
    ({"suppressed": True}, "suppressed"), ({"can_contact": False}, "no_consent"), ({"platform_paused": True}, "outbound_paused_by_staff"), ({"weekly_calls": 1}, "weekly_limit"), ({"daily_cap": 1, "calls_today": 1}, "daily_cap")])
def test_a_stop_or_a_limit_that_arrives_during_the_wait_ends_the_call_before_it_is_dialled(change: dict[str, Any], reason: str) -> None:
    w = World()
    out, repo = w.process("api", mode="live")
    repo.proof_answer = {"source": "website_form"}
    repo.facts_override = {"enquiry_age_days": 1}

    def call() -> None:
        out.place("tok", TENANT, "+919000000011", lead_id=LEAD, approval_kind="task", approval_ref=uuid.uuid4(), purpose="sales_followup", kind="task")

    assert refused_after_waiting(w, call, lambda: repo.facts_override.update(change)) == reason
    assert states(repo) == [("refused", reason)]   # one refused row and no other


def test_a_list_that_is_stopped_during_the_wait_ends_the_call() -> None:
    w = World()
    out, repo = w.process("api")
    word = refused_after_waiting(w, lambda: by_hand(out), lambda: setattr(repo, "approval_answer", False))
    assert states(repo) == [("refused", word)]


def test_a_balance_spent_during_the_wait_ends_the_call() -> None:
    w = World()
    out, repo = w.process("api")
    word = refused_after_waiting(w, lambda: by_hand(out), lambda: cast(dict[str, Any], repo.line).update(billing_blocked=True))
    assert word == "billing_blocked" and states(repo) == [("refused", word)]


def test_the_calling_hours_that_end_during_the_wait_end_the_call() -> None:
    w = World()
    out, repo = w.process("api")
    out._clock = lambda: INDIA_10AM.replace(hour=15, minute=29, second=59) + timedelta(seconds=w.time.now)   # 20:59:59 in India
    word = refused_after_waiting(w, lambda: by_hand(out), lambda: None)
    assert word in ("outside_window", "outside_hours") and states(repo) == [("refused", word)]


def test_an_employee_who_goes_off_duty_during_the_wait_does_not_call(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.employees import apply

    w = World()
    out, repo = w.process("api")
    w.db.next_start = 5.0
    monkeypatch.setattr(apply, "within_hours", lambda *_: w.time.now < 3)
    dialer = PlivoTaskDialer(out, cast(Any, repo), employee_for=lambda *_: {"id": str(uuid.uuid4())}, ist_now=lambda: datetime(2026, 11, 10, 10, 0))
    with pytest.raises(EmployeeOffHours):
        dialer.start({**row(), "phone": OWNER}, "tok")
    assert w.db.asked == 1 and w.starts == [] and repo.rows == {}   # no row: the step puts the person back to waiting


# ------------------------------------------------------------------------------------------------------------------ no start time, no call
@pytest.mark.parametrize("broken", ["down", "queue"])
def test_no_start_time_means_no_call_and_no_row(broken: str) -> None:
    w = World()
    w.db.down = broken == "down"
    w.db.next_start = 11.0 if broken == "queue" else 0.0
    out, repo = w.process("api")
    with pytest.raises(StartNotFree) as no:
        by_hand(out)
    assert no.value.reason == "start_not_free" and w.starts == [] and repo.rows == {} and w.db.asked == 1


@pytest.mark.parametrize("answer", [True, "12", -1, 1.5, {}])
def test_an_answer_that_is_not_a_number_of_milliseconds_is_no_start_time(answer: Any) -> None:
    assert CallStartGap(SimpleNamespace(call=lambda *_: answer), lambda: "server").reserve() is None


def test_an_account_that_cannot_sign_in_is_no_start_time() -> None:
    def no_token() -> str:
        raise RuntimeError("sign-in")

    assert CallStartGap(SimpleNamespace(call=lambda *_: 0), no_token).reserve() is None


def test_a_person_without_a_start_time_goes_back_to_waiting_and_no_try_is_counted() -> None:
    rpc = StepRpc([row(), row()])
    done = TaskCallsStep(cast(Any, rpc), Starts(StartNotFree(), None)).step("tok")
    assert (done.held, done.started, done.refused, done.failed) == (1, 1, 0, 0) and rpc.asked.count("scheduler_task_call_release") == 1


# ------------------------------------------------------------------------------------------------------------------ slow reads
def test_rules_that_took_too_long_to_read_take_a_new_start_time_and_give_up_after_three() -> None:
    w = World()
    repo = SlowRepo(w.time, read_s=1.5)   # longer than a start time stays good
    out, _ = w.process("api", repo=repo)
    w.db.next_start = 2.0
    with pytest.raises(StartNotFree):
        by_hand(out)
    assert w.db.asked == 3 and w.starts == [] and repo.rows == {}
    repo.read_s = 0.2
    by_hand(out)
    assert len(w.starts) == 1


class CountingRepo(SlowRepo):
    """The counts of a call come from the rows, as in the real database: the call's own row is in them once it is written."""

    def facts(self, token: str, tenant_id: uuid.UUID, lead_id: uuid.UUID, number: str) -> dict[str, Any]:
        mine = [r for r in self.rows.values() if r["state"] != "refused"]
        return {**super().facts(token, tenant_id, lead_id, number), "weekly_calls": len(mine), "calls_today": len(mine), "active_to_number": len([r for r in mine if r["state"] in ("queued", "ringing")]), "daily_cap": 1, **self.facts_override}


def a_person(w: World, *, write_s: float = 1.2) -> tuple[PlivoOutbound, CountingRepo]:
    repo = CountingRepo(w.time, write_s=write_s)   # longer than a start time stays good
    out, _ = w.process("api", repo=repo, mode="live")
    repo.proof_answer = {"source": "website_form"}
    repo.facts_override = {"enquiry_age_days": 1}
    return out, repo


CONTACT, ITEM = uuid.uuid4(), uuid.uuid4()
KINDS: dict[str, dict[str, Any]] = {"list": {"approval_kind": "task", "approval_ref": ITEM}, "rule": {"approval_kind": "standing_rule", "approval_ref": ITEM, "outreach_item_id": ITEM, "job": "speed_to_lead"}}


def call_a_person(out: PlivoOutbound, kind: str) -> Any:
    return out.place("tok", TENANT, "+919000000011", lead_id=LEAD, contact_id=CONTACT, purpose="sales_followup", kind="task", **KINDS[kind])


@pytest.mark.parametrize("kind", ["list", "rule"])
def test_a_row_written_too_slowly_takes_a_new_start_time_and_the_person_is_dialled_once(kind: str) -> None:
    """The limits here are one call a week and one a day: the call's own row must not count against itself."""
    w = World()
    out, repo = a_person(w)
    call_a_person(out, kind)
    assert len(w.starts) == 1 and states(repo) == [("ringing", None)] and w.db.asked == 2 and len(repo.facts_asked) == 2   # a new start time, every rule asked again, one row, one dial
    assert w.starts[0][0] >= GAP_S


@pytest.mark.parametrize("kind", ["list", "rule"])
def test_a_row_written_too_slowly_with_no_other_start_time_lets_the_person_wait(kind: str) -> None:
    w = World()
    out, repo = a_person(w)
    begin = repo.begin

    def and_then_down(*a: Any, **kw: Any) -> uuid.UUID:
        w.db.down = True
        return begin(*a, **kw)

    repo.begin = and_then_down   # type: ignore[method-assign]
    with pytest.raises(StartNotFree):
        call_a_person(out, kind)
    (r,) = repo.rows.values()
    assert w.starts == [] and r["state"] == "refused" and "task_id" not in r["link"] and "outreach_item_id" not in r["link"]   # never failed, and nothing holds the list, the item or the week


def test_a_stop_during_the_second_wait_ends_the_call_with_its_own_word() -> None:
    w = World()
    out, repo = a_person(w)
    words: list[str] = []

    def ours() -> None:
        with pytest.raises(OutboundRefused) as no:
            call_a_person(out, "list")
        words.append(no.value.reason)

    w.time.run((0.0, ours), (1.6, lambda: repo.facts_override.update(suppressed=True)))
    assert words == ["suppressed"] and w.starts == [] and states(repo) == [("refused", "suppressed")]
    assert next(iter(repo.rows.values()))["link"]["task_id"] == ITEM   # the sweep skips the person with the word, as for any refusal


def test_a_call_the_owner_ended_while_it_waited_is_not_dialled() -> None:
    w = World()
    out, repo = a_person(w)

    def ours() -> None:
        with pytest.raises(OutboundRefused):
            call_a_person(out, "list")

    def end() -> None:
        next(iter(repo.rows.values())).update(state="cancelled")

    w.time.run((0.0, ours), (1.6, end))
    assert w.starts == [] and states(repo) == [("cancelled", None)]


def test_rules_that_cannot_be_read_after_the_row_was_written_let_the_person_wait(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.tenancy.repository import UpstreamError

    w = World()
    out, repo = a_person(w)

    def down(*_: Any) -> Any:
        raise UpstreamError("down")

    monkeypatch.setattr(repo, "state", down)
    with pytest.raises(StartNotFree):
        call_a_person(out, "list")
    assert w.starts == [] and [s for s, _ in states(repo)] == ["refused"]


# ------------------------------------------------------------------------------------------------------------------ the phone company's login
def test_a_slow_login_is_over_before_the_start_time_is_taken(monkeypatch: pytest.MonkeyPatch) -> None:
    w = World()
    (slow, repo), (other, _) = w.process("slow"), w.process("other")
    slow._sign_in = lambda: w.time.sleep(1.5)
    monkeypatch.setattr("app.telephony.plivo_outbound.time", SimpleNamespace(monotonic=w.time.clock, sleep=w.time.sleep))
    w.time.run((0.0, lambda: by_hand(slow, 2)), (1.4, lambda: by_hand(other, 2)))
    assert len(w.starts) == 4 and min(w.gaps()) >= 1.2
    assert len(repo.tokens) == 4   # the rules were asked again after each slow login


@pytest.mark.parametrize(("reason", "placed"), [("auth", False), ("unreachable", False), ("server", True)])
def test_a_login_that_is_refused_ends_the_call_before_anything_is_reserved_or_written(reason: str, placed: bool) -> None:
    w = World()
    out, repo = w.process("api")

    def sign_in() -> None:
        raise PlivoError(reason)

    out._sign_in = sign_in
    if placed:
        by_hand(out)
        assert len(w.starts) == 1
        return
    with pytest.raises(PlivoError) as no:
        by_hand(out)
    assert no.value.reason == reason and w.db.asked == 0 and repo.rows == {} and w.starts == []


# ------------------------------------------------------------------------------------------------------------------ the real service has it
@pytest.mark.parametrize("provider", ["voicelink", "plivo"])
def test_the_real_service_always_gives_the_placer_the_gap(provider: str) -> None:
    from app.telephony.wiring import build_phone_inbound
    from tests.test_voicelink_outbound import settings

    got = build_phone_inbound(settings(telephony_mode="sandbox", telephony_provider=provider, telephony_outbound=True, voicelink_ws_token="v" * 40, voicelink_username="u", voicelink_password="p", plivo_auth_id="AUTHID1", plivo_auth_token="p" * 20,
                                       public_base_url="https://api.example.test", scheduler_email="s@example.test", scheduler_password="x" * 20, telephony_sandbox_numbers="+919800000001"), "https://db.example.test/rest/v1", "https://db.example.test", "anon")
    assert got is not None and got.outbound is not None and isinstance(got.outbound._start_gap, CallStartGap)
    assert (got.outbound._sign_in is not None) is (provider == "voicelink")   # Plivo has no login: its key goes with each request
