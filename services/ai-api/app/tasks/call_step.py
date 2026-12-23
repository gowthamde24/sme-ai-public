"""The worker's step for "Call people" (21 Dec 2026): POST /v1/internal/tasks/calls. The API keeps the switch (TASKS_DIALER), the line and the gate; the worker only asks it, once a pass, to go one step further:

  1. scheduler_task_calls_collect: the calls that ended since the last step write their people's results (a refusal about the person = skipped with its reason; about the moment = waiting again);
  2. scheduler_task_calls_claim: the next person of each approved list that may be called now (hours, limits, the staff pause; one person at a time per workspace);
  3. the call is STARTED through PlivoTaskDialer.start, so PlivoOutbound.place and its gate decide every call. Nothing waits for a call.

A person is claimed before the call and a call row is written before anything is dialled, so a step that dies in between never rings anyone twice. Only counts and closed words are logged."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any

from app.rpc_base import RpcClient

log = logging.getLogger("app.tasks.call_step")
MAX_PER_STEP = 5
MAX_UNREAD = 5   # one person's facts could not be read that many passes in a row: they go to the end of their list and rest for 30 minutes, so the people behind them and the next list get their turn


@dataclass(frozen=True)
class StepCount:
    collected: int = 0
    started: int = 0
    refused: int = 0
    held: int = 0
    failed: int = 0


class TaskCallsStep:
    def __init__(self, rpc: RpcClient, dialer: Any) -> None:
        self._rpc, self._dialer = rpc, dialer
        self._unread: dict[str, int] = {}   # list row -> how often in a row its facts could not be read (this process only: a restart starts again)

    def check(self, token: str) -> None:
        """Only the registered scheduler account may ask: the same check as the speed-to-lead dial route."""
        from app.outreach.dial_service import OutreachDialService

        OutreachDialService(self._rpc, None, None).check(token)

    def _put_back(self, person: str, unread: bool) -> str:
        """The function that lets this person wait again, always with no try counted: nobody is closed for a fault of ours. One whose facts cannot be read again and again goes to the END of the list, because the claim takes the
        first person who waits and they would hold it; there they rest for 30 minutes (in the database), or a list of one would hold the next list. The calling hours end the asking for the day; the error line calls us."""
        if not unread:
            self._unread.pop(person, None)
            return "scheduler_task_call_release"
        n = self._unread[person] = self._unread.get(person, 0) + 1   # (not set back when they go to the end: at their next turn one more unread pass is enough)
        if n < MAX_UNREAD:
            return "scheduler_task_call_release"
        if n % MAX_UNREAD == 0:
            log.error("task calls: the facts of one person could not be read %d times in a row; they go to the end of their list and rest for 30 minutes", n)
        return "scheduler_task_call_to_end"

    def step(self, token: str, limit: int = MAX_PER_STEP) -> StepCount:
        from app.telephony.plivo_api import PlivoError
        from app.telephony.plivo_outbound import FactsUnread, OutboundRefused, StartNotFree
        from app.telephony.plivo_tasks import EmployeeOffHours

        done = self._rpc.object(token, "scheduler_task_calls_collect", {"p_limit": 50})
        rows = self._rpc.call(token, "scheduler_task_calls_claim", {"p_limit": max(1, min(int(limit), MAX_PER_STEP))})
        started = refused = held = failed = 0
        for row in rows if isinstance(rows, list) else []:
            person = str(row["row_id"])
            try:
                self._dialer.start(row, token)
                started += 1
                self._unread.pop(person, None)
            except (EmployeeOffHours, StartNotFree) as why:
                held += 1   # nobody was called and nothing was decided about the person (off duty, no start time, no login at the phone company, facts that could not be read): they wait, and no try is counted
                try:
                    self._rpc.call(token, self._put_back(person, isinstance(why, FactsUnread)), {"p_row_id": person})
                except Exception as exc:  # noqa: BLE001 - the sweep frees them later
                    log.warning("task calls: a held person was not released (%s)", exc.__class__.__name__)
            except OutboundRefused as exc:
                refused += 1
                self._unread.pop(person, None)
                log.info("task calls: refused reason=%s", exc.reason)
            except PlivoError as exc:
                failed += 1
                log.warning("task calls: the provider did not take the call (%s)", exc.__class__.__name__)
            except Exception as exc:  # noqa: BLE001 - one person's trouble never stops the others; the row and the claim decide, nothing is redialled here
                failed += 1
                log.error("task calls: a call could not be started (%s)", exc.__class__.__name__)
        out = StepCount(int(done.get("collected") or 0), started, refused, held, failed)
        if any((out.collected, started, refused, held, failed)):
            log.info("task calls: %s collected, %s started, %s refused, %s held, %s failed", out.collected, started, refused, held, failed)
        return out
