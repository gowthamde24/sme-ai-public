"""Free talking time per person over all workspaces, and for the whole platform (app/browser_voice/free_talk.py): the counting, the real routes, the alarm, and what is never touched."""

# ruff: noqa: E501
from __future__ import annotations

import threading
import time
import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any

import pytest

from app import spend_limits
from app.billing.mail import Email, FakeEmailSender
from app.browser_voice.free_talk import FreeTalk, PersonLedger, PlatformAlarm
from app.browser_voice.limits import IST, Ledger, Limits
from app.config import Settings
from app.main import _free_talk
from app.tenancy.models import TenantPlanOut
from tests.fakes import TENANT_A, USERS, make_client
from tests.test_dv_browser_voice import bv_of, first_fatal, token_of
from tests.test_speech_transcribe import FakeStt, post, wav
from tests.test_speech_transcribe import fresh as fresh  # noqa: F401  (the recogniser fixture)

ANNA, BINA = uuid.UUID(int=1), uuid.UUID(int=2)
W1, W2, W3 = uuid.UUID(int=11), uuid.UUID(int=12), uuid.UUID(int=13)


class Db:
    """The two functions of migration 20261231998750: each add is one step, the answer names the day of the database's own clock."""

    def __init__(self, today: Callable[[], str] | None = None) -> None:
        self.today = today or (lambda: datetime.now(IST).date().isoformat())
        self.timeouts = 0   # so many writes are counted and their answer is lost
        self.people: dict[uuid.UUID, int] = {}
        self.platform = 0
        self.down = False
        self.calls = 0
        self._lock = threading.Lock()

    def _answer(self, user: uuid.UUID) -> dict[str, Any]:
        return {"day": self.today(), "person_seconds": self.people.get(user, 0), "platform_seconds": self.platform}

    def get(self, user_id: uuid.UUID) -> dict[str, Any]:
        self.calls += 1
        if self.down:
            raise RuntimeError("down")
        with self._lock:
            return self._answer(user_id)

    def add(self, user_id: uuid.UUID, seconds: int) -> dict[str, Any]:
        self.calls += 1
        if self.down:
            raise RuntimeError("down")
        assert 1 <= seconds <= 600
        with self._lock:
            self.people[user_id] = self.people.get(user_id, 0) + seconds
            self.platform += seconds
            if self.timeouts:
                self.timeouts -= 1
                raise TimeoutError("no answer in time")
            return self._answer(user_id)


class Rpc:
    def __init__(self, fails: int = 0) -> None:
        self.fails = fails

    def object(self, token: str, function: str, args: dict[str, Any]) -> dict[str, Any]:
        assert function == "ops_alert_recipients"
        if self.fails:
            self.fails -= 1
            raise RuntimeError("down")
        return {"emails": ["owner@stack19.test"]}


def free_talk(db: Db | None, person: int = 900, platform: int = 36_000, **kw: Any) -> FreeTalk:
    return FreeTalk(db, person_seconds=person, platform_seconds=platform, **kw)


def wait_for(check: Any) -> None:
    end = time.monotonic() + 3
    while not check():
        assert time.monotonic() < end, "it did not happen in time"
        time.sleep(0.01)


# ---- the person ------------------------------------------------------------------------------------------------------------------------------------
def test_one_person_has_one_day_over_all_workspaces_and_another_person_their_own() -> None:
    shared, free = Ledger(Limits(day_seconds=900)), free_talk(Db())
    one, two, other = PersonLedger(shared, free, ANNA, "free"), PersonLedger(shared, free, ANNA, "payer"), PersonLedger(shared, free, BINA, "free")
    assert one.admit(W1, "t") is None
    one.add_seconds(W1, 500)
    one.flush(W1, "t")
    one.release(W1)
    assert two.seconds_left(W2) == 400 and two.admit(W2, "t") is None
    two.add_seconds(W2, 400)
    assert two.seconds_left(W2) == 0 and shared.seconds_left(W2) == 500, "the workspace has time left, the person has not"
    two.release(W2)
    assert PersonLedger(shared, free, ANNA, "free").admit(W3, "t") == "daily_limit"
    assert other.admit(W3, "t") is None and other.seconds_left(W3) == 900


def test_conversations_at_once_in_many_workspaces_share_the_persons_day() -> None:
    db = Db()
    shared, free = Ledger(Limits(day_seconds=10_000)), free_talk(db)
    ledgers = [(PersonLedger(shared, free, ANNA, "free"), uuid.UUID(int=100 + i)) for i in range(8)]

    def talk(ledger: PersonLedger, tenant: uuid.UUID) -> None:
        for _ in range(200):
            if ledger.seconds_left(tenant) <= 0:
                break
            ledger.add_seconds(tenant, 1)
            ledger.flush(tenant, "t")

    threads = [threading.Thread(target=talk, args=pair) for pair in ledgers]
    for t in threads:
        t.start()
    for t in threads:
        t.join(20)
    assert 900 <= db.people[ANNA] <= 907 and db.platform == db.people[ANNA], "at most the second each of them was in; nothing lost, nothing written twice"


def test_two_servers_and_a_restart_share_the_count() -> None:
    db = Db()
    a, b = free_talk(db), free_talk(db)
    a.add(ANNA, 899.5)
    a.flush(ANNA)
    b.add(ANNA, 5)
    b.flush(ANNA)
    a.sync(ANNA)
    assert a.left(ANNA, "free") == 0 and b.left(ANNA, "free") == 0
    again = free_talk(db)
    again.sync(ANNA)
    assert again.left(ANNA, "free") == 0


def test_the_count_starts_again_with_a_new_day() -> None:
    day = ["2026-12-28"]
    free = free_talk(None, person=60, platform=60, today=lambda: day[0])
    free.add(ANNA, 60)
    assert free.left(ANNA, "free") == 0
    day[0] = "2026-12-29"
    assert free.left(ANNA, "free") == 60


# ---- the platform ------------------------------------------------------------------------------------------------------------------------------------
def test_the_platforms_day_stops_free_workspaces_and_never_one_that_topped_up() -> None:
    free = free_talk(Db(), person=900, platform=1000)
    for i in range(10):
        free.add(uuid.UUID(int=50 + i), 100)
    assert free.left(ANNA, "free") == 0 and free.left(ANNA, "payer") == 900
    assert free_talk(None, platform=0).left(ANNA, "free") == 900, "0: no platform limit"


def test_a_counter_that_cannot_be_read_lets_people_talk_with_this_servers_own_count_and_is_not_asked_again_at_once() -> None:
    db, now = Db(), [0.0]
    db.down = True
    free = free_talk(db, clock=lambda: now[0])
    free.sync(ANNA)
    assert free.left(ANNA, "free") == 900
    free.add(ANNA, 300)
    free.flush(ANNA)
    free.sync(ANNA)
    assert db.calls == 1 and free.left(ANNA, "free") == 600
    db.down, now[0] = False, 31.0
    free.flush(ANNA)
    assert db.people[ANNA] == 300 and free.left(ANNA, "free") == 600, "what was not written is written, once"


def test_a_write_whose_answer_was_lost_is_never_counted_twice() -> None:
    db, now = Db(), [0.0]
    db.timeouts = 1
    free = free_talk(db, clock=lambda: now[0])
    free.add(ANNA, 100)
    free.flush(ANNA)
    assert db.people[ANNA] == 100 and free.left(ANNA, "free") == 800
    now[0] = 31.0
    free.add(ANNA, 50)
    free.flush(ANNA)
    assert db.people[ANNA] == 150 and db.platform == 150 and free.left(ANNA, "free") == 750 and free._platform_used() == 150


def test_a_write_that_was_not_counted_is_missing_in_the_database_only_and_a_long_outage_costs_that_one() -> None:
    db, now = Db(), [0.0]
    free = free_talk(db, clock=lambda: now[0])
    free.add(ANNA, 100)
    db.down = True
    free.flush(ANNA)
    for at in (31.0, 62.0, 93.0):   # the outage goes on: only read, nothing more is risked
        now[0] = at
        free.add(ANNA, 20)
        free.flush(ANNA)
    assert free.left(ANNA, "free") == 740 and db.people == {}
    db.down, now[0] = False, 124.0
    free.flush(ANNA)
    assert db.people[ANNA] == 60 and free.left(ANNA, "free") == 740, "this server still counts all of it; the database misses the first 100, in the person's favour"


def test_around_midnight_an_answer_for_another_day_is_ignored() -> None:
    ours, theirs = ["2026-12-28"], ["2026-12-28"]
    db = Db(today=lambda: theirs[0])
    free = free_talk(db, platform=1000, today=lambda: ours[0])
    free.add(ANNA, 500)
    free.flush(ANNA)
    ours[0] = "2026-12-29"   # our clock is past midnight, the database's is not
    free.sync(ANNA)
    assert free.left(ANNA, "free") == 900 and free._platform_used() == 0
    free.add(ANNA, 10)
    free.flush(ANNA)
    assert free.left(ANNA, "free") == 890, "the answer to a write says yesterday too; what was talked since is counted here"
    theirs[0], db.people, db.platform = "2026-12-29", {}, 0
    free.add(ANNA, 5)
    free.flush(ANNA)
    assert free.left(ANNA, "free") == 885
    theirs[0], db.people[ANNA] = "2026-12-30", 700   # and the other way round
    free.sync(ANNA)
    assert free.left(ANNA, "free") == 885


def test_an_unread_plan_is_counted_and_never_refused_here() -> None:
    free = free_talk(None, person=10, platform=10)
    free.add(ANNA, 100)
    assert free.left(ANNA, "unknown") > 10_000


# ---- the alarm ------------------------------------------------------------------------------------------------------------------------------------
def test_the_team_is_told_once_at_80_percent_and_once_when_it_is_used_up() -> None:
    mail = FakeEmailSender()
    free = free_talk(Db(), platform=600, alarm=PlatformAlarm(Rpc(), lambda: "tok", mail), today=lambda: "2026-12-28")
    free.add(ANNA, 479)
    free.flush(ANNA)
    time.sleep(0.05)
    assert mail.sent == []
    for _ in range(3):
        free.add(BINA, 1)
        free.flush(BINA)
    wait_for(lambda: len(mail.sent) == 1)
    assert "80%" in mail.sent[0].subject and "80% of today's 10 free browser minutes" in mail.sent[0].body and (mail.sent[0].idempotency_key or "").startswith("free-talk-80-2026-12-28-")
    free.add(BINA, 200)
    free.flush(BINA)
    free.flush(ANNA)
    wait_for(lambda: len(mail.sent) == 2)
    assert "used up" in mail.sent[1].subject and str(ANNA) not in mail.sent[1].body + mail.sent[1].subject


class StrictSender(FakeEmailSender):
    """The mail provider's rule: the same key with another text is refused."""

    def __init__(self) -> None:
        super().__init__()
        self.seen: dict[str, Email] = {}

    def send(self, message: Email) -> bool:
        first = self.seen.setdefault(message.idempotency_key or "", message)
        return super().send(message) if first == message else False


def test_the_same_alarm_after_a_restart_has_the_same_text_so_the_provider_takes_it() -> None:
    mail = StrictSender()
    for n, (used, limit) in enumerate(((480, 600), (550, 600), (600, 600), (700, 600), (1000, 1200)), 1):   # each time a new process, the count has moved on; at last with a higher limit
        PlatformAlarm(Rpc(), lambda: "tok", mail).check("2026-12-28", used, limit)
        wait_for(lambda n=n: len(mail.sent) == n)
    assert len(mail.seen) == 3


def test_an_alarm_that_could_not_be_sent_is_tried_again_later() -> None:
    mail, now = FakeEmailSender(), [0.0]
    alarm = PlatformAlarm(Rpc(fails=1), lambda: "tok", mail, clock=lambda: now[0])
    alarm.check("d", 80, 100)
    wait_for(lambda: alarm._next[("d", 80)] == 300.0)
    alarm.check("d", 81, 100)
    now[0] = 301.0
    alarm.check("d", 82, 100)
    wait_for(lambda: len(mail.sent) == 1)


# ---- the routes ------------------------------------------------------------------------------------------------------------------------------------
def routes(person: int = 3, platform: int = 0, *, exempt: str = "", plan: str = "early_access", payer: bool | None = False, free_day: int = 300, limited: str = "early_access") -> tuple[Any, Any]:
    bv = bv_of()
    bv.ledger = Ledger(Limits(day_seconds=7200))
    bv.free_day_seconds, bv.payer_day_seconds, bv.limited_plans, bv.exempt_tenants = free_day, 900, spend_limits.plans(limited), spend_limits.exempt(exempt)
    bv.free_talk = free_talk(Db(), person=person, platform=platform)

    def is_payer(token: str, tenant: uuid.UUID) -> bool:
        if payer is None:
            raise RuntimeError("unread")
        return payer

    client, repo = make_client(browser_voice=bv, today=SimpleNamespace(is_payer=is_payer))
    repo.plans[TENANT_A.id] = TenantPlanOut(plan=plan, workspace_limit=1, trial_started_at=datetime(2026, 12, 1, tzinfo=UTC))
    return client, bv


def test_voice_typing_stops_with_a_sentence_that_says_when_it_starts_again(fresh: FakeStt) -> None:
    client, _ = routes()
    assert post(client, audio=wav(2.0)).status_code == 200
    over = post(client, audio=wav(2.0))
    assert over.status_code == 429 and "starts again at midnight" in over.json()["error"]["message"]


def test_live_talk_is_refused_with_the_same_sentence_even_when_the_minutes_were_used_in_another_workspace() -> None:
    client, bv = routes()
    bv.free_talk.add(USERS["a_owner"], 3)   # talked elsewhere
    with client.websocket_connect(f"/v1/tenants/{TENANT_A.id}/voice-chat") as ws:
        ws.send_json({"type": "start", "access_token": token_of("a_owner"), "language": "en"})
        message, code = first_fatal(ws)
    assert message["code"] == "daily_limit" and code == 4429 and "starts again at midnight" in message["message"]
    assert bv.ledger.seconds_left(TENANT_A.id) == 300, "the workspace itself had used nothing"


@pytest.mark.parametrize("kw", [{"exempt": str(TENANT_A.id)}, {"plan": "growth"}, {"free_day": 0}])
def test_an_exempt_workspace_a_paid_plan_and_a_system_without_a_free_day_are_not_counted_or_refused(fresh: FakeStt, kw: dict[str, Any]) -> None:
    client, bv = routes(person=1, platform=1, **kw)
    assert [post(client, audio=wav(2.0)).status_code for _ in range(3)] == [200, 200, 200]
    assert bv.free_talk.left(USERS["a_owner"], "free") == 1


def test_the_platforms_limit_refuses_a_free_workspace_but_not_one_that_topped_up_or_whose_top_up_is_unread(fresh: FakeStt) -> None:
    for payer, status in ((False, 429), (True, 200), (None, 200)):
        client, bv = routes(person=900, platform=100, payer=payer)
        bv.free_talk.add(BINA, 100)
        assert post(client, audio=wav(2.0)).status_code == status, payer


def test_with_productions_settings_no_plan_is_named_and_every_workspace_counts(fresh: FakeStt) -> None:
    """Production leaves SPEND_LIMIT_PLANS empty: whatever the plan is called the workspace is free, and the plan is not even read."""
    empty = Settings.model_fields["spend_limit_plans"].default
    assert empty == ""
    for payer, exempt, status in ((False, "", 429), (True, "", 200), (None, "", 200), (False, str(TENANT_A.id), 200)):
        client, bv = routes(person=900, platform=100, payer=payer, exempt=exempt, plan="any_plan", limited=empty)
        bv.free_talk.add(BINA, 98)
        assert post(client, audio=wav(2.0)).status_code == 200
        assert bv.free_talk.left(USERS["a_owner"], "payer") == (900 if exempt else 898), "counted, unless exempt"
        assert post(client, audio=wav(2.0)).status_code == status, (payer, exempt)
    client, bv = routes(person=3, payer=True, limited=empty)
    assert [post(client, audio=wav(2.0)).status_code for _ in range(2)] == [200, 429], "the person's own day holds for one that topped up too"


# ---- the settings ------------------------------------------------------------------------------------------------------------------------------------
def test_the_persons_day_is_the_longest_workspace_day_and_the_platforms_default_is_600_minutes() -> None:
    config: Any = SimpleNamespace(rest_url="https://db.test/rest/v1", anon_key="anon")
    assert _free_talk(Settings(), config, None, None) is None, "no free day is set: nothing changes"
    made = _free_talk(Settings(browser_voice_free_day_seconds=300, browser_voice_payer_day_seconds=900), config, lambda: "tok", None)
    assert made is not None and (made.person_seconds, made.platform_seconds) == (900, 36_000)
    short = _free_talk(Settings(browser_voice_free_day_seconds=300), config, None, None)
    assert short is not None and short.person_seconds == 300
