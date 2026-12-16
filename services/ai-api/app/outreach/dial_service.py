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
        """Raises NotSchedulerError only when the database SAID no (not the scheduler, or a token it rejects); a database that could not be asked is `ApiError 503` (the worker retries; it is not a verdict)."""
        from app.errors import ApiError
        from app.tenancy.repository import Forbidden, TokenRejected

        try:
            self._rpc.object(token, "scheduler_check", {})
        except (Forbidden, TokenRejected, PermissionError) as exc:
            log.info("outreach dial: caller is not the scheduler (%s)", exc.__class__.__name__)
            raise NotSchedulerError from None
        except Exception as exc:  # noqa: BLE001 - only the class is logged: the database could not be asked
            log.error("outreach dial: the scheduler check could not be made (%s)", exc.__class__.__name__)
            raise ApiError(503, "unavailable", "Try again shortly.") from None

    def dial(self, token: str, call: dict[str, Any]) -> dict[str, Any]:
        """Starts ONE call and returns AT ONCE (the worker never waits for a call: a call can last minutes and the worker job has a short task timeout). The call's row carries the contact and the item; the worker's own
        sweep (scheduler_outreach_collect) writes the item's result when the row has ended. Answers: `accepted` (a call was placed or is ringing), `refused` (the gate said no: the closed word is in `reason`; the row is
        written), `already_called` (this item has a call that is not finished or not collected yet: never a second call), `unknown` (something failed after the provider may have taken the call: nothing is redialled,
        the row and the item's claim decide)."""
        from app.telephony.plivo_api import PlivoError
        from app.telephony.plivo_outbound import OutboundRefused, PlivoDialer

        if self._placer is None or self._repo is None:
            return {"result": "refused", "call_id": None, "reason": "outbound_not_available"}
        try:
            if self._rpc.call(token, "scheduler_outreach_call_open", {"p_item_id": str(call["item_id"])}) is not False:
                return {"result": "already_called", "call_id": None, "reason": "already_called"}   # a doubt counts as a call: nothing is dialled twice
        except Exception as exc:  # noqa: BLE001 - only the class is logged; unreadable means: do not place
            log.error("outreach dial: the call guard could not be read (%s)", exc.__class__.__name__)
            return {"result": "unknown", "call_id": None, "reason": "guard_unreadable"}
        dialer = self._make_dialer(token) if self._make_dialer else PlivoDialer(self._placer, self._repo, lambda: token, max_wait_s=self._max_wait, say_ai_for=self._say_ai_for)
        try:
            placed = dialer.start(call)
        except OutboundRefused as refused:
            return {"result": "refused", "call_id": None, "reason": str(refused.reason)}
        except PlivoError as exc:
            log.warning("outreach dial: the provider did not take the call (%s)", exc.__class__.__name__)
            return {"result": "unknown", "call_id": None, "reason": "provider"}
        except Exception as exc:  # noqa: BLE001 - after the provider may have taken the call: never a redial
            log.error("outreach dial: failed after the placing step (%s)", exc.__class__.__name__)
            return {"result": "unknown", "call_id": None, "reason": "error"}
        return {"result": "accepted", "call_id": str(placed.call_id), "reason": None}
