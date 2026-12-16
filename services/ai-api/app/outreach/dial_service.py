"""The API side of the worker's speed-to-lead calls (16 Dec 2026; OUTREACH_DIAL_ROUTE, off by default).

A call is placed where it is ANSWERED: the call's goal, tone and source live in the API process's memory (app/telephony/plivo_outbound.PENDING), and the answer URL and the VoiceLink routing are the API's. So the
worker does not place calls itself: it asks `POST /v1/internal/outreach/dial` with its own scheduler token, and this service runs the SAME `PlivoDialer` the Lead Desk uses (so `PlivoOutbound.place` and its gate decide
every call: consent, proof of the person's own request within 7 days, the calling window, the weekly limit, suppression, the workspace's own verified number, billing, OUTBOUND_REAL, TELEPHONY_MODE). Only the registered
scheduler account may ask (`public.scheduler_check`). Nothing is logged but closed words and counts: no number, no name."""

from __future__ import annotations

import logging
import uuid
from collections.abc import Callable
from typing import Any

from app.rpc_base import RpcClient

log = logging.getLogger("app.outreach.dial_service")


class NotSchedulerError(Exception):
    """The caller is not the registered scheduler account."""


class OutreachDialService:
    def __init__(self, rpc: RpcClient, placer: Any, outbound_repo: Any, *, say_ai_for: Callable[[str, uuid.UUID, str | None], bool] | None = None, max_wait_s: float = 100.0, make_dialer: Callable[[str], Any] | None = None) -> None:
        self._rpc, self._placer, self._repo, self._say_ai_for, self._max_wait = rpc, placer, outbound_repo, say_ai_for, max_wait_s
        self._make_dialer = make_dialer   # tests only: a dialer on a fake clock

    def check(self, token: str) -> None:
        try:
            self._rpc.object(token, "scheduler_check", {})
        except Exception as exc:  # noqa: BLE001 - any refusal of the database, or its absence, means: not allowed
            log.info("outreach dial: caller is not the scheduler (%s)", exc.__class__.__name__)
            raise NotSchedulerError from None

    def dial(self, token: str, call: dict[str, Any]) -> dict[str, Any]:
        """Blocks for the length of the call (the dialer polls the call's row), at most `max_wait_s`. A refusal, a provider failure or a call still going at the limit is the plain result `failed`; the refused call's
        row holds the closed reason, and the database counts the attempt (its own limits stop a retry storm)."""
        from app.telephony.plivo_outbound import PlivoDialer

        if self._placer is None or self._repo is None:
            return {"result": "failed", "minutes": 0.0, "outcome": None, "stop": False, "reason": "outbound_not_available"}
        dialer = self._make_dialer(token) if self._make_dialer else PlivoDialer(self._placer, self._repo, lambda: token, max_wait_s=self._max_wait, say_ai_for=self._say_ai_for)
        got = dialer.dial(call)
        return {"result": got.result, "minutes": float(got.minutes), "outcome": got.outcome, "stop": bool(got.stop), "reason": None}
