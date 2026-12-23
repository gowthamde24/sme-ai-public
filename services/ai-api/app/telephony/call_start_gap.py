"""At least 1.2 seconds between the starts of two of our own outbound calls, over the whole account (23 Dec 2026). The phone company takes ONE new call a second ("CPS Limit 1 Exceeded"); a second one in that second is lost.

The API runs as several processes, so the next free start time is one row in the database (migration 20261231998770). `reserve` takes it in one short update and answers a StartSlot; the caller waits here, with no
transaction, lock or connection held, asks every rule of the call again and places it while the slot is still good.

The database hands out start times 2.2 seconds apart and a call may start at most LATE_OK_S after its own, so two starts are never closer than 2.2 - 1.0 = 1.2 seconds. The two numbers belong together; neither is a setting.

A start time that could not be reserved (the database did not answer, or the queue is longer than 10 seconds) means the call is NOT placed: like every other check before a call. A call dialled blindly could push out
somebody else's call and be lost itself, while a call that was not placed can simply be tried again."""

# ruff: noqa: E501

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from typing import Any

log = logging.getLogger("app.telephony.call_start_gap")
LATE_OK_S = 1.0   # a call may start this long after its start time (the rules are asked again in it); the database's 2.2 seconds count on it


class StartSlot:
    """One reserved start time on this process's clock. `asked` and `answered` are the moments around the question: the database's own moment lies between them, so we wait from the later and count lateness from the earlier."""

    def __init__(self, wait_s: float, asked: float, answered: float, *, clock: Callable[[], float], sleep: Callable[[float], None]) -> None:
        self.must_wait = wait_s > 0
        self._start, self._last = answered + wait_s, asked + wait_s + LATE_OK_S
        self._clock, self._sleep = clock, sleep

    def wait(self) -> None:
        left = self._start - self._clock()
        if left > 0:
            self._sleep(left)

    def in_time(self, spare_s: float = 0.0) -> bool:
        """May a call still start on this slot, `spare_s` from now?"""
        return self._clock() + spare_s <= self._last


class CallStartGap:
    def __init__(self, rpc: Any, system_token: Callable[[], str], *, clock: Callable[[], float] = time.monotonic, sleep: Callable[[float], None] = time.sleep) -> None:
        self._rpc, self._token, self._clock, self._sleep = rpc, system_token, clock, sleep

    def reserve(self) -> StartSlot | None:
        """The next free start time, or None: then the call is not placed. Blocking (a database call): run it in a thread."""
        try:
            token = self._token()   # first: it may sign in, and that time is not the slot's
            asked = self._clock()
            out = self._rpc.call(token, "phone_call_start_reserve", {})
        except Exception as exc:  # noqa: BLE001 - only the class is logged; no start time, no call
            log.error("call start gap: no start time could be reserved (%s): the call is not placed", exc.__class__.__name__)
            return None
        if not isinstance(out, int) or isinstance(out, bool) or out < 0:
            log.warning("call start gap: %s: the call is not placed", "too many calls are waiting to start" if out is None else "the answer was not understood")
            return None
        return StartSlot(out / 1000, asked, self._clock(), clock=self._clock, sleep=self._sleep)
