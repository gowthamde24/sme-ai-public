"""Close the calls nobody is on any more (owner, 9 Nov 2026: the live bar must never lie). Every scheduler tick, `public.phone_calls_close_orphans` marks as failed any call that is still "ringing" or
"in progress" but has said nothing for the call cap + 60 seconds (the phone server died, or the line dropped without a word), or is older than 15 minutes. An outgoing call that was written and
never dialled (still "queued", no id of the phone company after 15 minutes) is let go: its person waits again (public.phone_calls_let_go_queued). A failure is logged by class name only
and never fails the tick (a refused token does, so the worker signs in again)."""

# ruff: noqa: E501

from __future__ import annotations

import logging
import time
from collections.abc import Callable

from app.rpc_base import RpcClient
from app.tenancy.repository import TokenRejected

logger = logging.getLogger("app.telephony.housekeeping")
EXTRA_S = 60
MAX_CAP_S = 300   # the phone gate never allows a longer call (app/telephony/wiring.py)


def stale_seconds(call_cap_s: int) -> int:
    """The seconds of silence after which a call is over: the call cap + 60 s."""
    return max(1, min(int(call_cap_s), MAX_CAP_S)) + EXTRA_S


class OrphanCalls:
    def __init__(self, call: Callable[[str], int], let_go: Callable[[str], int] | None = None) -> None:
        self._call, self._let_go = call, let_go

    @classmethod
    def over_rpc(cls, rest_url: str, anon_key: str, call_cap_s: int) -> OrphanCalls:
        rpc = RpcClient(rest_url, anon_key)
        seconds = max(60, stale_seconds(call_cap_s))
        return cls(lambda token: int(rpc.call(token, "phone_calls_close_orphans", {"p_stale_seconds": seconds}) or 0), lambda token: int(rpc.call(token, "phone_calls_let_go_queued", {}) or 0))

    def run(self, token: str) -> int | None:
        self._queued(token)
        try:
            n = self._call(token)
        except TokenRejected:
            raise
        except Exception as exc:   # noqa: BLE001 - never fails the tick
            logger.error("closing orphaned calls failed: %s", exc.__class__.__name__)
            return None
        if n:
            logger.warning("orphaned calls closed: %d", n)   # (a number only)
        return n

    def _queued(self, token: str) -> None:
        """The outgoing calls that were written and never dialled; said on their own line, because each is a call our own server lost."""
        if self._let_go is None:
            return
        try:
            n = self._let_go(token)
        except TokenRejected:
            raise
        except Exception as exc:   # noqa: BLE001 - never fails the tick
            logger.error("letting go of queued calls failed: %s", exc.__class__.__name__)
            return
        if n:
            logger.warning("queued calls that were never dialled let go: %d", n)   # (a number only)


class NumberPurge:
    """Nothing about a caller's number is kept past 14 days (1 Dec 2026): the worker removes the numbers kept for call-backs and the missed-call numbers older than that (`scheduler_purge_caller_numbers`). Once an hour is enough;
    a failure is logged by class name only and never fails the tick."""

    EVERY_S = 3600.0

    def __init__(self, call: Callable[[str], dict[str, int]], clock: Callable[[], float] = time.monotonic) -> None:
        self._call, self._clock = call, clock
        self._last: float | None = None

    @classmethod
    def over_rpc(cls, rest_url: str, anon_key: str) -> NumberPurge:
        rpc = RpcClient(rest_url, anon_key)
        def both(token: str) -> dict[str, int]:
            done = dict(rpc.call(token, "scheduler_purge_caller_numbers", {}) or {})
            try:   # the mail events and the block list (docs/contracts/signup-bounces.md): a missing function (an older database) never fails the tick
                done.update(dict(rpc.call(token, "scheduler_purge_mail_events", {}) or {}))
            except TokenRejected:
                raise
            except Exception:  # noqa: BLE001
                logger.warning("housekeeping: the mail events were not purged")
            try:   # setup flows finished, cancelled or untouched for 180 days
                done.update(dict(rpc.call(token, "scheduler_purge_setup_flows", {}) or {}))
            except TokenRejected:
                raise
            except Exception:  # noqa: BLE001
                logger.warning("housekeeping: the setup flows were not purged")
            try:   # the call lists of employees that call chosen people: 180 days
                done.update(dict(rpc.call(token, "scheduler_purge_call_lists", {}) or {}))
            except TokenRejected:
                raise
            except Exception:  # noqa: BLE001
                logger.warning("housekeeping: the call lists were not purged")
            try:   # the words said on calls, for the workspaces that chose to delete them after N days (an older database has no such function: never fails the tick)
                done.update(dict(rpc.call(token, "scheduler_purge_call_text", {}) or {}))
            except TokenRejected:
                raise
            except Exception:  # noqa: BLE001
                logger.warning("housekeeping: the call text was not purged")
            try:   # the questions the assistant could not answer: 90 days, also while COULD_NOT_ANSWER is off (an older database has no such function: never fails the tick)
                done.update(dict(rpc.call(token, "scheduler_purge_unanswered_questions", {}) or {}))
            except TokenRejected:
                raise
            except Exception:  # noqa: BLE001
                logger.warning("housekeeping: the unanswered questions were not purged")
            try:   # the developer sandbox (leads, simulated calls, the activity log, usage) after 30 days: the retention the developer contract promises (a database without the function never fails the tick)
                done.update({f"developer_{k}": v for k, v in dict(rpc.call(token, "scheduler_developer_purge", {}) or {}).items()})
            except TokenRejected:
                raise
            except Exception:  # noqa: BLE001
                logger.warning("housekeeping: the developer sandbox was not purged")
            return done

        return cls(both)

    def run(self, token: str) -> dict[str, int] | None:
        now = self._clock()
        if self._last is not None and now - self._last < self.EVERY_S:
            return None
        try:
            done = self._call(token)
        except TokenRejected:
            raise
        except Exception as exc:  # noqa: BLE001 - never fails the tick
            logger.error("purging old caller numbers failed: %s", exc.__class__.__name__)
            return None
        self._last = now
        if any(done.values()):
            logger.info("old caller numbers removed: %s", ",".join(f"{k}={v}" for k, v in sorted(done.items())))   # (counts only)
        return done
