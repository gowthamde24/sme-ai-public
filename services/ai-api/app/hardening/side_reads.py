"""Independent reads of ONE page request, side by side (fast-reads, 30 Dec 2026, docs/runbooks/api-capacity.md).

A page read that needs four answers which do not depend on each other used to ask them one after another: four round trips to the database. `together(...)` asks them at the same time and gives each answer back
in the order the reads were given, so the code that uses them stays exactly as it was. Rules:

* Its OWN small pool of threads (SIDE_READ_THREADS), never the shared pool that FastAPI runs every sync route and the live calls' database work on: a page that loads can never take a thread a call needs.
  At most SIDE_READ_THREADS such reads run at once in the whole process. A read the pool has not started when the caller gets to it is taken back and run by the caller itself, so a busy pool never makes
  a page slower than reading one after another (the page still holds its PAGE_MAX_INFLIGHT slot, so pages stay bounded too).
* A read started from inside a side read runs inline (one after another): the pool never waits for itself.
* Each read runs in a copy of the caller's context (the request's timing and its bootstrap memo go with it). Nothing is shared between two page requests.
* A read that raises gives its exception back in its place; the caller decides, exactly as before, whether that fails the page (`value()` raises it again) or is skipped.
"""

# ruff: noqa: E501

from __future__ import annotations

import contextvars
import threading
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from typing import Any, Generic, TypeVar

T = TypeVar("T")

SIDE_READ_THREADS = 8
_POOL = ThreadPoolExecutor(max_workers=SIDE_READ_THREADS, thread_name_prefix="side-read")
_INSIDE = threading.local()


class Outcome(Generic[T]):
    """One read's answer or its exception."""

    __slots__ = ("result", "error")

    def __init__(self, result: T | None = None, error: BaseException | None = None) -> None:
        self.result, self.error = result, error

    def value(self) -> T:
        """The answer; the read's own exception again if it failed (the same failure the page had when the reads ran one after another)."""
        if self.error is not None:
            raise self.error
        return self.result  # type: ignore[return-value]

    @property
    def ok(self) -> bool:
        return self.error is None


def _run(fn: Callable[[], T]) -> Outcome[T]:
    try:
        return Outcome(result=fn())
    except Exception as exc:  # noqa: BLE001 - handed back to the caller, who decides
        return Outcome(error=exc)


def _in_pool(ctx: contextvars.Context, fn: Callable[[], T]) -> Outcome[T]:
    _INSIDE.active = True
    try:
        return ctx.run(_run, fn)
    finally:
        _INSIDE.active = False


class NotWaitedFor(Exception):
    """The outcome of a read nobody waited for: the deciding first read had already failed (`together(..., stop_if_first_fails=True)`)."""


def together(*reads: Callable[[], Any], stop_if_first_fails: bool = False) -> list[Outcome[Any]]:
    """Run the reads at the same time; their outcomes in the same order. One read (or none) runs inline: there is nothing to overlap.
    `stop_if_first_fails`: the first read decides the answer (a refusal ends the request); when it fails, the reads the pool has not started are dropped and nobody waits for the others: their
    outcomes are NotWaitedFor, and the caller answers with the first read's failure at once."""
    if len(reads) <= 1 or getattr(_INSIDE, "active", False):
        out: list[Outcome[Any]] = []
        for fn in reads:
            out.append(_run(fn))
            if stop_if_first_fails and not out[0].ok:
                return out + [Outcome(error=NotWaitedFor()) for _ in reads[len(out):]]
        return out
    futures: list[Future[Outcome[Any]]] = [_POOL.submit(_in_pool, contextvars.copy_context(), fn) for fn in reads[1:]]
    first = _run(reads[0])   # the calling thread does one of them itself: one thread fewer from the pool
    if stop_if_first_fails and not first.ok:
        for future in futures:
            future.cancel()   # not started: dropped; already running: finishes on its own, its answer is not used
        return [first, *(Outcome[Any](error=NotWaitedFor()) for _ in futures)]
    # every read the pool has not started yet (it is busy with other pages) is taken back and run here, BEFORE waiting for the ones that run: a busy pool can make a page no slower than reading one
    # after another (review of #1867)
    done: dict[int, Outcome[Any]] = {i: _run(fn) for i, (fn, future) in enumerate(zip(reads[1:], futures, strict=True)) if future.cancel()}
    return [first, *(done[i] if i in done else future.result() for i, future in enumerate(futures))]
