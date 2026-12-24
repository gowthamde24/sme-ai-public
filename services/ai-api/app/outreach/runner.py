"""The worker's outreach step (job DR A3): find the leads a standing rule must reach, take what is due, dial it, tell the database what happened, remind whoever has not called a hot lead back. Carried out with the scheduler
account's token; the database decides everything (hours, caps, consent, the day's limits) and hands out only what may be done NOW. WhatsApp steps are sent by the database through the one outbox (they wait there for the
channel); only the calls pass through here.

No telephony exists yet: the only dialer is the FAKE one, a table of answers by the last digit of the number, and it exists only when OUTREACH_DIALER=fake (staging, local). Without a dialer the worker does not take calls
out of the queue at all (they wait), but it still finds new leads and sends the reminders. Counts only are logged: no name, no number, no word of a conversation."""

from __future__ import annotations

import logging
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any, Protocol

from app.outreach.repository import OutreachRepository
from app.tenancy.repository import RepositoryError, TokenRejected

logger = logging.getLogger("app.outreach.runner")

SCAN_LIMIT = 200
RUN_LIMIT = 50
REMINDER_LIMIT = 50


@dataclass(frozen=True)
class DialResult:
    result: str   # no_answer | busy | voicemail | connected | failed | started (a dialer that only STARTS the call: its result is written later by the database from the call's own row)
    minutes: float = 0.0
    outcome: dict[str, Any] | None = None
    stop: bool = False


class Dialer(Protocol):
    def dial(self, call: dict[str, Any]) -> DialResult: ...


class FakeDialer:
    """Answers by the last digit of the number, so a demo and a test can predict each call. Nothing is dialled."""

    def __init__(self, *, clock: Callable[[], datetime] = lambda: datetime.now(UTC)) -> None:
        self._clock = clock
        self.dialled: list[str] = []

    def dial(self, call: dict[str, Any]) -> DialResult:
        digits = "".join(ch for ch in str(call.get("phone") or "") if ch.isdigit())
        self.dialled.append(str(call.get("item_id")))
        last = int(digits[-1]) if digits else 0
        if last <= 1:
            return DialResult("no_answer", 0.3)
        if last == 2:
            return DialResult("busy", 0.1)
        if last == 3:
            return DialResult("voicemail", 0.4)
        if last <= 5:
            return DialResult("connected", 1.5, {"outcome": "negative", "category": "not_interested", "reason": "Not looking right now"})
        if last <= 7:
            return DialResult("connected", 3.0, {"outcome": "positive", "category": "interested", "captured": {"budget": "50 lakh", "area": "Gachibowli"}})
        if last == 8:
            return DialResult("connected", 1.0, {"outcome": "unclear", "category": "call_back_later", "callback_at": (self._clock() + timedelta(days=1)).isoformat()})
        return DialResult("connected", 0.5, {"outcome": "negative", "category": "wrong_number"}, stop=True)


@dataclass
class OutreachTally:
    found: int = 0
    calls: int = 0
    failed: int = 0
    whatsapp: int = 0
    paused: int = 0
    held: int = 0   # steps of the pass that failed in the database for one shop or one person; the others went on
    reminded: int = 0
    started: int = 0
    collected: int = 0
    notes: list[str] = field(default_factory=list)

    def idle(self) -> bool:
        return not (self.found or self.calls or self.failed or self.whatsapp or self.paused or self.held or self.reminded or self.started or self.collected)


class OutreachRunner:
    def __init__(self, repository: OutreachRepository, dialer: Dialer | None = None, *, run_limit: int = RUN_LIMIT) -> None:
        self._repo = repository
        self._dialer = dialer
        self._run_limit = max(1, min(int(run_limit), RUN_LIMIT))   # a dialer that blocks for the length of a call takes few items per pass

    def run(self, token: str) -> OutreachTally:
        """Three steps, and a step that fails does not take the next one with it: a hot lead's reminder goes out also when no call can be handed out. The first failure is raised at the end, so the worker's pass is still an
        ERROR line (which the alert sees). A refused token stops at once: we sign in again."""
        tally = OutreachTally()
        failure: Exception | None = None
        for name, step in (("finding new leads", self._scan), ("handing out calls", self._calls), ("reminders", self._reminders)):
            try:
                step(token, tally)
            except TokenRejected:
                raise
            except Exception as exc:
                logger.error("outreach: %s failed (%s)", name, exc.__class__.__name__)
                failure = failure or exc
        if not tally.idle():
            logger.info("outreach: %s found, %s calls (%s failed), %s started, %s collected, %s WhatsApp, %s paused, %s reminders", tally.found, tally.calls, tally.failed, tally.started, tally.collected, tally.whatsapp, tally.paused, tally.reminded)
        if failure is not None:
            raise failure
        return tally

    def _scan(self, token: str, tally: OutreachTally) -> None:
        tally.found = int(self._repo.scan(token, SCAN_LIMIT).get("added") or 0)

    def _reminders(self, token: str, tally: OutreachTally) -> None:
        tally.reminded = len(self._repo.reminders(token, REMINDER_LIMIT))

    def _calls(self, token: str, tally: OutreachTally) -> None:
        collect = getattr(self._repo, "collect", None)
        if self._dialer is not None and collect is not None and getattr(self._dialer, "name", "") == "voicelink":
            try:   # first the calls that ended since the last pass: their results free the items (and keep a finished call from being dialled again)
                tally.collected = int(collect(token, RUN_LIMIT).get("collected") or 0)
            except TokenRejected:
                raise
            except RepositoryError as exc:
                logger.error("outreach: the finished calls could not be collected (%s)", exc.__class__.__name__)
        if self._dialer is not None:
            use_token = getattr(self._dialer, "use_token", None)
            if use_token is not None:
                use_token(token)   # a dialer that asks the API to place the call speaks with the scheduler's token
            work = self._repo.run(token, self._run_limit)
            tally.whatsapp = int(work.get("whatsapp") or 0)
            tally.paused = int(work.get("paused") or 0)
            tally.held = int(work.get("failed") or 0)
            if tally.held:   # numbers and database codes only: no shop, no person
                logger.error("outreach: %s step(s) of the pass failed in the database (%s)", tally.held, ", ".join(str(code) for code in work.get("failed_codes") or []))
            for call in work.get("calls") or []:
                self._one_call(token, call, tally)

    def _one_call(self, token: str, call: dict[str, Any], tally: OutreachTally) -> None:
        assert self._dialer is not None  # noqa: S101
        try:
            answer = self._dialer.dial(call)
        except Exception as exc:   # a dialer that failed is a failed call, which the database counts and retries
            logger.error("outreach: the dialer failed (%s)", exc.__class__.__name__)
            answer = DialResult("failed")
        if answer.result == "started":
            tally.started += 1   # the call is placed (or refused, or in doubt): the database writes the result from the call's row; nothing is posted here
            return
        try:
            self._repo.result(token, uuid.UUID(str(call["tenant_id"])), uuid.UUID(str(call["item_id"])), answer.result, answer.outcome, answer.minutes, answer.stop)
        except TokenRejected:
            raise
        except RepositoryError as exc:
            tally.failed += 1
            logger.error("outreach: a result was not accepted (%s)", exc.__class__.__name__)
            return
        tally.calls += 1
        if answer.result == "failed":
            tally.failed += 1
