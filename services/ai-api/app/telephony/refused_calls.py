# ruff: noqa: E501
"""An incoming call we could not take because every line was busy (23 Dec 2026): the shop still learns that somebody called, and the team learns that the lines are full.

Until now such a call was closed after about 0.6 s and left nothing: no row, no number, no alert. Now:
  * `MissedCalls` (only with REFUSED_CALLS_RECORD or HUNG_UP_CALL_BACK, both off by default: the public privacy text must say first that such a number is kept) writes the call as a missed call: the same row as any other call nobody answered (state `busy`, never answered, no seconds, no cost: nothing is billed), so it is in the Missed list, in Today's missed count and
    in the `call.missed` webhook, and the caller's number goes where every call-back number goes (app/telephony/call_back_number.py: 14 days, emptied when somebody marks the call done, marked when it is on the do-not-call list).
  * `CapacityAlarm` tells the staff owner accounts by e-mail (the recipients of the other staff alerts): once when the live calls come within two of the limit, and about refused calls. Counts only.

Neither may ever delay or break a call: both only hand work to their own small pool of threads (never the shared one that the live calls' database work uses), what waits is bounded, and a failure is one log line with the
class of the error, never a number."""

from __future__ import annotations

import asyncio
import hashlib
import logging
import threading
import time
import uuid
from collections import OrderedDict
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Any

from app.billing.mail import Email, EmailSender
from app.telephony import caller_guard
from app.telephony.line_language import read_shop_language
from app.telephony.outcome import CallOutcome

log = logging.getLogger("app.telephony.refused_calls")
SEEN_TTL_S = 3600.0        # the same call asked again within this time is the same call
MAX_SEEN = 5000
MAX_WAITING = 100          # calls waiting to be written; over it a call is dropped, loudly
FINISH_PAUSES_S = (0.0, 1.0, 3.0)
CLOSE_AGAIN_S = 60.0       # a row that did not close is tried again every minute, for as long as the server runs, up to CLOSE_FOR_S
CLOSE_FOR_S = 6 * 3600.0
TELL_AGAIN_S = 300.0       # an e-mail that could not be sent is tried again after this long
NEAR_EVERY_S = 3600.0      # "nearly full" at most once an hour
REFUSED_EVERY_S = 900.0    # refused calls: at once, then at most one e-mail in 15 minutes that counts them all


def void(_: object) -> None:
    """Drops a result."""


# ---------------------------------------------------------------------------------------------------------------- the missed call
@dataclass(frozen=True)
class RefusedCall:
    key: str                          # a fingerprint of the provider's call id: the same call twice is one missed call
    line: str = field(repr=False)     # our own number that was called
    provider: str
    language: str
    ending: str | None                # the caller's last three digits, as on every call row
    hidden: bool                      # a forward hid the real caller
    keeper_for: Callable[[uuid.UUID], Any] = field(repr=False)   # the workspace -> its NumberKeeper for this caller


class MissedCalls:
    """The API runs as one instance (a live call lives on the server that answered it), so remembering the calls seen in this process is enough to write a retried call once."""

    def __init__(self, *, clock: Callable[[], float] = time.monotonic, sleep: Callable[[float], None] | None = None, close_again_s: float = CLOSE_AGAIN_S) -> None:
        self._stopping = threading.Event()
        self._clock, self._sleep, self._again = clock, sleep or (lambda s: void(self._stopping.wait(s))), close_again_s
        self._open: dict[uuid.UUID, tuple[Any, CallOutcome, float]] = {}   # rows that did not close yet: their writer, how the call ended, until when it is tried
        self._timer: threading.Timer | None = None
        self._pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="missed-call")
        self._lock = threading.Lock()
        self._seen: OrderedDict[str, float] = OrderedDict()
        self._waiting = 0

    def answered(self, key: str) -> None:
        """This call was taken: if its stream comes back while the lines are full it is not a missed call."""
        with self._lock:
            self._remember(key)

    def record(self, store: Any, call: RefusedCall) -> bool:
        """Hands the call to the writers and returns at once. False when it is already known or too many are waiting."""
        with self._lock:
            at = self._seen.get(call.key)
            if at is not None and self._clock() - at < SEEN_TTL_S:
                return False
            if self._waiting >= MAX_WAITING:
                log.error("missed_call not_recorded why=too_many_waiting")
                return False
            self._remember(call.key)
            self._waiting += 1
        try:
            self._pool.submit(self._run, store, call)
        except RuntimeError:   # the server is stopping
            with self._lock:
                self._waiting -= 1
            log.error("missed_call not_recorded why=stopping")
            return False
        return True

    def _remember(self, key: str) -> None:
        self._seen[key] = self._clock()
        self._seen.move_to_end(key)
        while len(self._seen) > MAX_SEEN:
            self._seen.popitem(last=False)

    def _run(self, store: Any, call: RefusedCall) -> None:
        try:
            self._write(store, call)
        except Exception as exc:  # noqa: BLE001 - only the class is logged
            log.error("missed_call not_recorded why=%s", exc.__class__.__name__)
            with self._lock:
                self._seen.pop(call.key, None)   # nothing was written: the provider's retry may still be
        finally:
            with self._lock:
                self._waiting -= 1

    def _write(self, store: Any, call: RefusedCall) -> None:
        found = store.line_find(call.line)   # remembered from the refusal: no new wait
        if not found:
            log.error("missed_call not_recorded why=no_line")
            return
        tenant = uuid.UUID(str(found["tenant_id"]))
        row = store.begin(tenant, read_shop_language(store, tenant, call.language), call.provider, ai_disclosed=False)   # nothing was said on this call
        # from here on the row exists: whatever fails below, the call is never written a second time
        rows = store.for_call(tenant)
        captured = {"caller_number": caller_guard.HIDDEN} if call.hidden else {"caller_ending": call.ending} if call.ending else {}
        closed = self._finish(rows, row, CallOutcome(state="busy", end_reason="busy", outcome="no_answer", captured=captured))
        try:
            rows.note(row, None, str(found["line_id"]) if found.get("line_id") else None)
        except Exception as exc:  # noqa: BLE001 - which line it came in on is a detail
            log.warning("missed_call line_not_noted why=%s", exc.__class__.__name__)
        try:
            call.keeper_for(tenant).keep_missed(row)   # logs its own failure, without the number
        except Exception as exc:  # noqa: BLE001
            log.error("missed_call number_not_kept why=%s", exc.__class__.__name__)
        if closed:
            log.info("missed_call recorded call_fp=%s", str(row)[:8])

    def stop(self) -> None:
        """The server is stopping (blocking, called from a thread): what waits is written now, without pauses, and every row that did not close gets one more try."""
        self._stopping.set()
        with self._lock:
            if self._timer is not None:
                self._timer.cancel()
        self._pool.shutdown(wait=True)
        self._close_open(last=True)

    def _close_later(self) -> None:
        """(under the lock) One timer for every row that did not close."""
        if self._timer is None and self._open and not self._stopping.is_set():
            self._timer = threading.Timer(self._again, self._close_open)
            self._timer.daemon = True
            self._timer.start()

    def _close_open(self, last: bool = False) -> None:
        with self._lock:
            waiting = list(self._open.items())
        for row, (rows, outcome, until) in waiting:
            closed = self._close(rows, row, outcome) is None
            if closed or last or self._clock() >= until:
                with self._lock:
                    self._open.pop(row, None)
                if not closed:
                    log.error("missed_call left_open call_fp=%s", str(row)[:8])
        with self._lock:
            self._timer = None
            self._close_later()

    def _close(self, rows: Any, row: uuid.UUID, outcome: CallOutcome) -> str | None:
        """None when the row is closed (also when an earlier try closed it and only its answer was lost), otherwise the class of the error."""
        try:
            rows.finish(row, outcome, 0.0)
            return None
        except Exception as exc:  # noqa: BLE001
            why = exc.__class__.__name__
        try:
            return None if rows.state(row) == outcome.state else why
        except Exception:  # noqa: BLE001
            return why

    def _finish(self, rows: Any, row: uuid.UUID, outcome: CallOutcome) -> bool:
        """Closes the row: an open one counts as a live call for some minutes and is not in the Missed list. Three tries at once, then every minute."""
        why = ""
        for pause in FINISH_PAUSES_S:
            if pause:
                self._sleep(pause)
            failed = self._close(rows, row, outcome)
            if failed is None:
                return True
            why = failed
        log.error("missed_call finish_failed call_fp=%s why=%s", str(row)[:8], why)
        with self._lock:
            self._open[row] = (rows, outcome, self._clock() + CLOSE_FOR_S)
            self._close_later()
        return False


# ---------------------------------------------------------------------------------------------------------------- the alarm
def _calls(n: int) -> str:
    return "1 call" if n == 1 else f"{n} calls"


class CapacityAlarm:
    """Tells the staff that the lines are nearly full, or that calls were refused. `limit` is TELEPHONY_MAX_CONCURRENT. Used from the event loop only."""

    def __init__(self, rpc: Any, token: Callable[[], str], sender: EmailSender | None, limit: int, *, recorded: bool = False, warn_at: int | None = None, clock: Callable[[], float] = time.monotonic, near_every_s: float = NEAR_EVERY_S, refused_every_s: float = REFUSED_EVERY_S, tell_again_s: float = TELL_AGAIN_S) -> None:
        self._rpc, self._token, self._sender, self.limit, self._clock = rpc, token, sender, limit, clock
        self._near_every, self._refused_every, self._again = near_every_s, refused_every_s, min(tell_again_s, refused_every_s)
        self._recorded = recorded   # REFUSED_CALLS_RECORD: a refused incoming call is in the business's Missed list
        self._warn_at = warn_at if warn_at is not None else (limit - 2 if limit > 2 else None)   # CAPACITY_WARN_AT; unset: two below the limit
        self._pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="capacity-alarm")
        self._near_at: float | None = None
        self._refused_at: float | None = None
        self._platform = 0
        self._shop = 0
        self._later: asyncio.TimerHandle | None = None

    def started(self, live_now: int) -> None:
        """A call was taken; `live_now` counts it. Unset and with a limit of 2 or less, "two below the limit" is no call at all, so there is no such warning."""
        if self._warn_at is None or live_now < self._warn_at:
            return
        now = self._clock()
        if self._near_at is not None and now - self._near_at < self._near_every:
            return
        self._near_at = now
        self._tell("near", lambda told: void(told) if told else self._near_failed(), f"Phone lines nearly full: {live_now} of {self.limit}",
                   f"{_calls(live_now)} at once; the limit for all businesses together is {self.limit}. The next calls may be refused. Raise TELEPHONY_MAX_CONCURRENT together with VoiceLink's channels if this happens often.")

    def refused(self, *, platform: bool) -> None:
        """A call was refused because every line was busy: the platform's (`platform`), or only the business's own lines."""
        if platform:
            self._platform += 1
        else:
            self._shop += 1
        wait = 0.0 if self._refused_at is None else self._refused_every - (self._clock() - self._refused_at)
        if wait <= 0:
            self._tell_refused()
        elif self._later is None:   # every refused call is told: the ones in the quiet time together, when it ends
            self._later = asyncio.get_running_loop().call_later(wait, self._tell_refused)

    def notice(self, subject: str, detail: str) -> None:
        """Another message about room on the phone server (the extra lines), from any thread: the same recipients, sent once, never waited for."""
        try:
            self._pool.submit(self._mail, "room", subject, detail)
        except RuntimeError:   # the server is stopping
            log.error("call_capacity not_told why=stopping")

    def _tell_refused(self) -> None:
        if self._later is not None:
            self._later.cancel()
            self._later = None
        platform, shop = self._platform, self._shop
        if not platform + shop:
            return
        self._refused_at = self._clock()
        parts = []
        if platform:
            parts.append(f"{_calls(platform)} refused because all {self.limit} lines of the platform were busy.")
        if shop:
            parts.append(f"{_calls(shop)} refused because all lines of that business were busy.")
        body = " The caller heard nothing and the call ended." + (" A refused incoming call is in the business's Missed list." if self._recorded else " The business is not told.")
        self._tell("refused", lambda told: self._refused_told(platform, shop, told), f"Phone lines full: {_calls(platform + shop)} refused", " ".join(parts) + body)

    def _near_failed(self) -> None:
        self._near_at = self._clock() - self._near_every + self._again

    def _refused_told(self, platform: int, shop: int, told: bool) -> None:
        """The calls of an e-mail are taken off the count only once it was sent; otherwise they are in the next one."""
        if told:
            self._platform -= platform
            self._shop -= shop
            return
        if self._later is not None:
            self._later.cancel()
        self._later = asyncio.get_running_loop().call_later(self._again, self._tell_refused)

    def _tell(self, kind: str, done: Callable[[bool], None], subject: str, detail: str) -> None:
        """Sends from the alarm's own thread; `done(sent?)` runs back on the event loop."""
        loop = asyncio.get_running_loop()

        def send() -> None:
            told = self._mail(kind, subject, detail)
            try:
                loop.call_soon_threadsafe(done, told)
            except RuntimeError:   # the server has stopped
                log.warning("call_capacity told=%s stopping", told)

        log.warning("call_capacity %s limit=%d", kind, self.limit)
        try:
            self._pool.submit(send)
        except RuntimeError:   # the server is stopping
            log.error("call_capacity not_told why=stopping")

    def _mail(self, kind: str, subject: str, detail: str) -> bool:
        """True when at least one owner account got it (or there is no sender at all: nothing to try again)."""
        if self._sender is None:
            log.warning("call_capacity not_told why=no_sender")
            return True
        try:
            emails = [e for e in (self._rpc.object(self._token(), "ops_alert_recipients", {}).get("emails") or []) if isinstance(e, str) and "@" in e]
            mark = uuid.uuid4().hex[:12]
            sent = [self._sender.send(Email(to=e, subject=f"[Stack19] {subject}"[:200], body=detail, idempotency_key=f"call-capacity-{kind}-{mark}-{hashlib.sha256(e.lower().encode()).hexdigest()[:8]}")) for e in emails]
        except Exception as exc:  # noqa: BLE001 - an alarm that fails never touches a call
            log.error("call_capacity not_told why=%s", exc.__class__.__name__)
            return False
        if not sent or not all(sent):
            log.error("call_capacity not_told why=%s", "send_failed" if sent else "no_recipient")
        return any(sent)


__all__ = ["CapacityAlarm", "MissedCalls", "RefusedCall"]
