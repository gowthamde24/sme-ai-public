# ruff: noqa: E501
"""Free talking time over all workspaces (23 Dec 2026, before sign-up opens). `limits.Ledger` counts a WORKSPACE's day; a person with many workspaces had the free minutes of each. `FreeTalk` counts the same seconds twice more:
  * per signed-in person, over every free workspace they talk in. The limit is the longest free day a workspace can have today (BROWSER_VOICE_PAYER_DAY_SECONDS or BROWSER_VOICE_FREE_DAY_SECONDS, whichever is longer);
  * for the whole platform: FREE_TALK_PLATFORM_DAY_SECONDS, with an e-mail to the staff owner accounts at 80% and when it is used up.

Which talks count (app/spend_limits.py `talk_ledger`): live talk, the practice call and voice typing in a workspace that has a free talking day. An exempt workspace is never counted and never refused, nor is a plan that
SPEND_LIMIT_PLANS leaves out (empty, as in production: every plan counts). A workspace that has topped up AND HAS MONEY LEFT counts, and has the person's limit, but the PLATFORM's limit never refuses it: a customer who paid does not
lose the talk because others used it up. When its credits are used up it is a free workspace again, and the platform's limit holds for it too. Phone calls never come here.

Counting is the Ledger's way: the database adds in one statement (migration 20261231998750, written with the server's own sign-in, so nobody can change a count), this process adds what it has not written yet, and every conversation asks
once a second, so several conversations of one person end together, within a second (another server's seconds arrive with the next write, 15 s). The database says which day it answers for: around midnight an answer for another day is ignored.

A WRITE THAT FAILED IS NEVER SENT AGAIN: after a timeout nobody knows whether it was counted, and counting it twice would take the person's minutes. This process goes on counting those seconds; the database may miss them (after a restart
the person then has them again). After a failure the database is read before the next write, so a long outage costs one write and not one after the other.

WHEN THE COUNTER CANNOT BE READ the talk goes on, with this process's own count: it fails open. The workspace's own day still holds, and the API runs as one instance, so what can be lost is what was used before a restart."""

from __future__ import annotations

import hashlib
import logging
import threading
import time
import uuid
from collections import defaultdict
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from typing import Any, Literal, Protocol

from app.billing.mail import Email, EmailSender
from app.browser_voice.limits import IST, Ledger
from app.rpc_base import RpcClient

log = logging.getLogger("app.browser_voice.free_talk")
Kind = Literal["free", "payer", "unknown"]   # unknown: the plan or the top-up could not be read: counted, never refused here (it may be a customer who pays)
MAX_WRITE_S = 600
RETRY_S = 30.0        # after a failed read or write the database is left alone this long: a talk never waits for it again and again
TELL_AGAIN_S = 300.0  # a failed e-mail is tried again after this long
NO_LIMIT = 10**9


class CountStore(Protocol):
    def get(self, user_id: uuid.UUID) -> dict[str, Any]: ...
    def add(self, user_id: uuid.UUID, seconds: int) -> dict[str, Any]: ...


class PostgrestCountStore:
    def __init__(self, rpc: RpcClient, token: Callable[[], str]) -> None:
        self._rpc, self._token = rpc, token

    def get(self, user_id: uuid.UUID) -> dict[str, Any]:
        return self._rpc.object(self._token(), "scheduler_free_talk_get", {"p_user_id": str(user_id)})

    def add(self, user_id: uuid.UUID, seconds: int) -> dict[str, Any]:
        return self._rpc.object(self._token(), "scheduler_free_talk_add", {"p_user_id": str(user_id), "p_seconds": seconds})


class PlatformAlarm:
    """Tells the staff owner accounts (the recipients of the other staff alerts), from a thread of its own: once a day at 80% and once when it is used up. No person and no workspace.
    The e-mail's key is the day, the step and the limit, so a restart does not send it twice. The text says nothing that is not in the key: the same key with another text is refused as a conflict."""

    def __init__(self, rpc: Any, token: Callable[[], str], sender: EmailSender | None, *, clock: Callable[[], float] = time.monotonic) -> None:
        self._rpc, self._token, self._sender, self._clock = rpc, token, sender, clock
        self._pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="free-talk-alarm")
        self._lock = threading.Lock()
        self._next: dict[tuple[str, int], float] = {}   # (day, step) -> when it may be told (again); told: never

    def check(self, day: str, used: float, limit: int) -> None:
        if limit <= 0:
            return
        step = 100 if used >= limit else 80 if used >= 0.8 * limit else 0
        if not step:
            return
        with self._lock:
            if self._clock() < self._next.get((day, step), float("-inf")):
                return
            self._next = {k: v for k, v in self._next.items() if k[0] == day}
            self._next[(day, step)] = float("inf")
        try:
            self._pool.submit(self._mail, day, step, limit)
        except RuntimeError:   # the server is stopping
            log.error("free_talk_alarm not_told why=stopping")

    def _mail(self, day: str, step: int, limit: int) -> None:
        why = "no_sender"
        try:
            if self._sender is not None:
                emails = [e for e in (self._rpc.object(self._token(), "ops_alert_recipients", {}).get("emails") or []) if isinstance(e, str) and "@" in e]
                subject = "Free talking minutes are used up for today" if step == 100 else "80% of today's free talking minutes are used"
                body = (f"{'All' if step == 100 else '80%'} of today's {limit // 60} free browser minutes are used, all free workspaces together. "
                        + ("New free talks are refused until midnight, India time." if step == 100 else "At the limit new free talks are refused until midnight, India time.")
                        + " Workspaces with money left and phone calls go on. The limit is FREE_TALK_PLATFORM_DAY_SECONDS.")
                sent = [self._sender.send(Email(to=e, subject=f"[Stack19] {subject}", body=body, idempotency_key=f"free-talk-{step}-{day}-{limit}-{hashlib.sha256(e.lower().encode()).hexdigest()[:8]}")) for e in emails]
                if sent and all(sent):
                    return
                why = "send_failed" if sent else "no_recipient"
        except Exception as exc:  # noqa: BLE001 - an alarm that fails never touches a talk
            why = exc.__class__.__name__
        log.error("free_talk_alarm not_told step=%d why=%s", step, why)
        with self._lock:
            self._next[(day, step)] = self._clock() + TELL_AGAIN_S


class FreeTalk:
    def __init__(self, store: CountStore | None, *, person_seconds: int, platform_seconds: int, alarm: PlatformAlarm | None = None, clock: Callable[[], float] = time.monotonic, today: Callable[[], str] | None = None) -> None:
        self.person_seconds, self.platform_seconds = person_seconds, platform_seconds   # platform 0: no platform limit
        self._store, self._alarm, self._clock = store, alarm, clock
        self._today = today or (lambda: datetime.now(IST).date().isoformat())
        self._lock = threading.Lock()
        self._day = ""
        self._people: dict[uuid.UUID, int] = {}                          # the database's last answer today
        self._platform = 0
        self._pending: dict[uuid.UUID, float] = defaultdict(float)       # counted here, not written yet
        self._quiet_until = float("-inf")
        self._read_first = False                                         # the last call failed: read before writing again

    def _turn_day(self) -> str:
        """(under the lock) A new India day starts from nothing."""
        day = self._today()
        if day != self._day:
            self._day, self._people, self._platform, self._pending = day, {}, 0, defaultdict(float)
        return day

    def _merge(self, user_id: uuid.UUID, answer: dict[str, Any]) -> None:
        """(under the lock) A day's count only grows, so an answer that comes late never lowers it. The database's clock and this one do not pass midnight together: an answer for another day says nothing about this one."""
        self._read_first = False
        if answer.get("day") != self._turn_day():
            return
        self._people[user_id] = max(self._people.get(user_id, 0), int(answer.get("person_seconds") or 0))
        self._platform = max(self._platform, int(answer.get("platform_seconds") or 0))

    def _platform_used(self) -> float:
        return self._platform + sum(self._pending.values())

    def _failed(self, what: str, exc: Exception) -> None:
        log.warning("free_talk_%s_failed code=%s", what, exc.__class__.__name__)
        with self._lock:
            self._quiet_until, self._read_first = self._clock() + RETRY_S, True

    def sync(self, user_id: uuid.UUID) -> None:
        """Reads today's counts (blocking). A database that cannot answer changes nothing."""
        with self._lock:
            if self._store is None or self._clock() < self._quiet_until:
                return
        try:
            answer = self._store.get(user_id)
        except Exception as exc:  # noqa: BLE001 - only the class is kept
            return self._failed("read", exc)
        with self._lock:
            self._merge(user_id, answer)

    def flush(self, user_id: uuid.UUID) -> None:
        """Writes what is not written yet (blocking). A write that failed stays counted here and is not sent again (see the top)."""
        with self._lock:
            self._turn_day()
            read_first = self._read_first and self._pending[user_id] >= 1
        if read_first:
            self.sync(user_id)   # if this fails too, the loop below finds the database left alone
        while True:
            with self._lock:
                self._turn_day()
                take = min(int(self._pending[user_id]), MAX_WRITE_S)
                if self._store is None or take < 1 or self._clock() < self._quiet_until:
                    break
                self._pending[user_id] -= take   # taken here, so two writers never write the same seconds
                self._people[user_id] = self._people.get(user_id, 0) + take   # and counted all the while
                self._platform += take
            try:
                answer = self._store.add(user_id, take)
            except Exception as exc:  # noqa: BLE001
                self._failed("write", exc)
                break
            with self._lock:
                self._merge(user_id, answer)
        self._tell()

    def _tell(self) -> None:
        if self._alarm is not None:
            with self._lock:
                day, used = self._turn_day(), self._platform_used()
            self._alarm.check(day, used, self.platform_seconds)

    def add(self, user_id: uuid.UUID, seconds: float) -> None:
        with self._lock:
            self._turn_day()
            self._pending[user_id] += seconds

    def left(self, user_id: uuid.UUID, kind: Kind) -> int:
        """Seconds this person may still talk in a workspace of this kind."""
        if kind == "unknown":
            return NO_LIMIT
        with self._lock:
            self._turn_day()
            person = self.person_seconds - self._people.get(user_id, 0) - self._pending.get(user_id, 0.0)
            platform = self.platform_seconds - self._platform_used() if kind == "free" and self.platform_seconds > 0 else NO_LIMIT
        return max(0, int(min(person, platform)))


class PersonLedger(Ledger):
    """One person's talk in one free workspace: the workspace's own ledger (shared: every count goes to it), and the person's and the platform's count beside it. What it does not name here is the shared ledger's."""

    def __init__(self, shared: Ledger, free: FreeTalk, user_id: uuid.UUID, kind: Kind) -> None:   # (no super().__init__: it holds no count of its own)
        self.limits = shared.limits
        self._shared, self._free, self._user, self._kind = shared, free, user_id, kind

    def sync(self, tenant_id: uuid.UUID, token: str) -> None:
        self._shared.sync(tenant_id, token)
        self._free.sync(self._user)

    def flush(self, tenant_id: uuid.UUID, token: str) -> None:
        self._shared.flush(tenant_id, token)
        self._free.flush(self._user)

    def admit(self, tenant_id: uuid.UUID, token: str | None = None) -> str | None:
        if token is not None:
            self._free.sync(self._user)
        if self._free.left(self._user, self._kind) <= 0:
            return "daily_limit"
        return self._shared.admit(tenant_id, token)

    def release(self, tenant_id: uuid.UUID) -> None:
        self._shared.release(tenant_id)

    def add_seconds(self, tenant_id: uuid.UUID, seconds: float) -> None:
        self._shared.add_seconds(tenant_id, seconds)
        self._free.add(self._user, seconds)

    def add_chars(self, tenant_id: uuid.UUID, chars: int) -> None:
        self._shared.add_chars(tenant_id, chars)

    def seconds_left(self, tenant_id: uuid.UUID) -> int:
        return min(self._shared.seconds_left(tenant_id), self._free.left(self._user, self._kind))

    def chars_left(self, tenant_id: uuid.UUID) -> int:
        return self._shared.chars_left(tenant_id)

    def day_limit(self, tenant_id: uuid.UUID) -> int:
        return self._shared.day_limit(tenant_id)

    def set_day_seconds(self, tenant_id: uuid.UUID, seconds: int | None) -> None:
        self._shared.set_day_seconds(tenant_id, seconds)


__all__ = ["CountStore", "FreeTalk", "Kind", "PersonLedger", "PlatformAlarm", "PostgrestCountStore"]
