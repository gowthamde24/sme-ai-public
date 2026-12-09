"""The worker's pass for recurring reminders (one per scheduler tick, only while RECURRING_REMINDERS is on). It asks the database to make the reminder campaign of every due date that has come up; the database decides
EVERYTHING (both switches, the modules, which due date, never twice) and answers with counts. Nothing here sends, and nothing here knows a name, a number or a word: counts only are logged."""

# ruff: noqa: E501

from __future__ import annotations

import logging
from typing import Any

from app.rpc_base import RpcClient
from app.tenancy.repository import UpstreamError

logger = logging.getLogger("app.recurring.runner")

BATCH = 100


class RecurringRunner:
    def __init__(self, rpc: RpcClient, *, batch: int = BATCH) -> None:
        self._rpc, self._batch = rpc, batch

    def run(self, token: str) -> dict[str, int]:
        """One pass. A refused token is raised (the worker signs in again); anything else is the caller's to log by class name."""
        out: dict[str, Any] = self._rpc.object(token, "scheduler_recurring_run", {"p_limit": self._batch})
        counts = {k: out.get(k) for k in ("created", "skipped", "off", "errors")}
        if not all(isinstance(v, int) for v in counts.values()):
            raise UpstreamError("unexpected function result")
        done = {k: int(v) for k, v in counts.items() if isinstance(v, int)}
        if done["created"] or done["errors"]:
            logger.info("recurring reminders: %s made, %s skipped, %s waiting for the switches, %s failed", done["created"], done["skipped"], done["off"], done["errors"])
        return done
