"""A memo for ONE bootstrap request (fast-reads, 30 Dec 2026, docs/runbooks/api-capacity.md).

GET /bootstrap runs thirteen parts side by side; some parts ask the database the same read-only question (workspace_modules, workspace_pack_get, lead_finder_allowance, the membership row). With the memo
on, the same question asked twice inside the same bootstrap goes to the database once and both askers get their own copy of that one answer.

What makes it safe:
* It lives only inside the bootstrap request that opened it (a context variable, set in `opened()` and reset when the request ends). Another request, another person, another workspace: never the same memo.
* The key is the WHOLE question as sent: the caller's own Authorization header (their token), the method, the full address with its query (the workspace id is in it) and the body. Two people, or one person in two workspaces,
  never share an answer even if a memo were shared.
* Only the read-only (STABLE) questions in MEMO_PATHS are remembered; anything else, every write and every other function, always goes to the database.
* Only a 200 answer is remembered; a failure is not (the next asker asks again).
"""

# ruff: noqa: E501

from __future__ import annotations

import contextlib
import contextvars
import threading
from collections.abc import Iterator
from typing import Any

# path tail after /rest/v1 -> methods that may be remembered (all STABLE functions or a plain table read)
MEMO_PATHS: dict[str, frozenset[str]] = {
    "/rpc/workspace_modules": frozenset({"POST"}),
    "/rpc/workspace_pack_get": frozenset({"POST"}),
    "/rpc/lead_finder_allowance": frozenset({"POST"}),
    "/memberships": frozenset({"GET"}),
}


_PACKING_HEADERS = {b"content-encoding", b"content-length", b"transfer-encoding"}
WAIT_FOR_FIRST_S = 2.0   # a second asker waits this long for the first one's answer, then asks itself (well under the bootstrap's 6 s part limit)


class Memo:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._answers: dict[tuple[str, str, str, bytes], tuple[int, list[tuple[bytes, bytes]], bytes]] = {}
        self._waiting: dict[tuple[str, str, str, bytes], threading.Event] = {}
        self.asked = 0      # questions that went to the database
        self.saved = 0      # questions answered from the memo

    @staticmethod
    def key(request: Any) -> tuple[str, str, str, bytes] | None:
        path = request.url.path
        at = path.find("/rest/v1/")
        if at < 0:
            return None
        tail = path[at + len("/rest/v1") :]
        if request.method not in MEMO_PATHS.get(tail, frozenset()):
            return None
        auth = request.headers.get("authorization")
        if not auth:
            return None   # never a question without the caller's own token
        return (auth, request.method, str(request.url), bytes(request.content or b""))

    def ask(self, request: Any, send: Any) -> Any:
        import httpx

        key = self.key(request)
        if key is None:
            return send()
        while True:
            with self._lock:
                kept = self._answers.get(key)
                if kept is not None:
                    self.saved += 1
                    status, headers, body = kept
                    return httpx.Response(status, headers=headers, content=body, request=request)
                event = self._waiting.get(key)
                if event is None:
                    event = self._waiting[key] = threading.Event()
                    mine = True
                else:
                    mine = False
            if not mine:
                event.wait(timeout=WAIT_FOR_FIRST_S)   # the first asker is on its way; then read its answer (or ask ourselves if it failed)
                with self._lock:
                    if key in self._answers or key not in self._waiting:
                        continue
                return send()   # the first asker took too long: ask on our own, remember nothing
            try:
                response = send()
                response.read()
                with self._lock:
                    self.asked += 1
                    if response.status_code == 200:
                        # the body is kept UNPACKED (response.content): the headers that describe the packing must not travel with it, or the replay unpacks it a second time (review of #1867)
                        headers = [(k, v) for k, v in response.headers.raw if k.lower() not in _PACKING_HEADERS]
                        self._answers[key] = (response.status_code, headers, response.content)
                return response
            finally:
                with self._lock:
                    self._waiting.pop(key, None)
                event.set()


_MEMO: contextvars.ContextVar[Memo | None] = contextvars.ContextVar("bootstrap_memo", default=None)
_INSTALLED = False
_INSTALL_LOCK = threading.Lock()


def current() -> Memo | None:
    return _MEMO.get()


@contextlib.contextmanager
def opened() -> Iterator[Memo]:
    """A new, empty memo for the code inside this block (and the tasks and threads it starts with a copy of its context); gone when the block ends."""
    memo = Memo()
    token = _MEMO.set(memo)
    try:
        yield memo
    finally:
        _MEMO.reset(token)


def install() -> None:
    """Wrap httpx.Client.send once (like hardening.observe.install_timing): with no memo open, nothing changes."""
    import httpx

    global _INSTALLED
    with _INSTALL_LOCK:
        if _INSTALLED:   # a flag of this module, not an attribute of send: another wrapper (observe's timing) may sit on top, and a second memo layer would wait for itself
            return
        _INSTALLED = True
    original = httpx.Client.send

    def remembered(self: Any, request: Any, **kwargs: Any) -> Any:
        memo = _MEMO.get()
        if memo is None or kwargs.get("stream"):
            return original(self, request, **kwargs)
        return memo.ask(request, lambda: original(self, request, **kwargs))

    remembered._timed = getattr(original, "_timed", False)  # type: ignore[attr-defined]
    httpx.Client.send = remembered  # type: ignore[method-assign]
