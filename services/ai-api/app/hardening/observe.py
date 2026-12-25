"""What an operator can see without seeing a customer (job CB, ADR 0082): a request id on every response, one structured access line per request, and a few counters (the /metrics page).

NO PERSONAL DATA: the access line holds the request id, the method, the ROUTE (the pattern, e.g. /v1/tenants/{tenant_id}/orders, never the raw path with its ids), the status, the milliseconds, and a short hash
of the caller's address (to tell one noisy caller from another; the address cannot be recovered from it). No user id, no tenant id, no query string, no header, no body. The log formatter (JSON when LOG_FORMAT=json)
also masks anything in any log message that looks like an e-mail address or a long number, as a last line of defence for a message somebody wrote carelessly."""

from __future__ import annotations

import contextvars
import json
import logging
import re
import threading
import time
import uuid
from collections import defaultdict
from collections.abc import Awaitable, Callable, MutableMapping
from datetime import UTC, datetime
from typing import Any

from app.hardening.clientip import client_ip, short_hash

Scope = MutableMapping[str, Any]
Message = MutableMapping[str, Any]
Receive = Callable[[], Awaitable[Message]]
Send = Callable[[Message], Awaitable[None]]

_REQUEST_ID = re.compile(r"^[A-Za-z0-9-]{8,64}$")
BUCKETS = (0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0)
access_logger = logging.getLogger("app.access")


class Metrics:
    """Counters in this process's memory (like the limiters). Rendered in the Prometheus text format."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.started = time.time()
        self.requests: dict[tuple[str, str, str], int] = defaultdict(int)  # (method, route, status class)
        self.durations: dict[str, list[int]] = defaultdict(lambda: [0] * (len(BUCKETS) + 1))
        self.duration_sum: dict[str, float] = defaultdict(float)
        self.limited: dict[str, int] = defaultdict(int)

    def observe(self, method: str, route: str, status: int, seconds: float) -> None:
        with self._lock:
            self.requests[(method, route, f"{status // 100}xx")] += 1
            buckets = self.durations[route]
            for i, edge in enumerate(BUCKETS):
                if seconds <= edge:
                    buckets[i] += 1
            buckets[-1] += 1
            self.duration_sum[route] += seconds

    def limit_hit(self, rule: str) -> None:
        with self._lock:
            self.limited[rule] += 1

    def render(self) -> str:
        lines = [
            "# HELP app_uptime_seconds Seconds since this process started.",
            "# TYPE app_uptime_seconds gauge",
            f"app_uptime_seconds {time.time() - self.started:.0f}",
            "# HELP http_requests_total Requests by method, route pattern and status class.",
            "# TYPE http_requests_total counter",
        ]
        with self._lock:
            for (method, route, klass), n in sorted(self.requests.items()):
                lines.append(f'http_requests_total{{method="{method}",route="{route}",status="{klass}"}} {n}')
            lines += ["# HELP http_request_duration_seconds Request time by route pattern.", "# TYPE http_request_duration_seconds histogram"]
            for route, buckets in sorted(self.durations.items()):
                for edge, n in zip(BUCKETS, buckets, strict=False):
                    lines.append(f'http_request_duration_seconds_bucket{{route="{route}",le="{edge}"}} {n}')
                lines.append(f'http_request_duration_seconds_bucket{{route="{route}",le="+Inf"}} {buckets[-1]}')
                lines.append(f'http_request_duration_seconds_sum{{route="{route}"}} {self.duration_sum[route]:.4f}')
                lines.append(f'http_request_duration_seconds_count{{route="{route}"}} {buckets[-1]}')
            lines += ["# HELP rate_limited_total Requests refused by a rate limit, by rule.", "# TYPE rate_limited_total counter"]
            for rule, n in sorted(self.limited.items()):
                lines.append(f'rate_limited_total{{rule="{rule}"}} {n}')
        return "\n".join(lines) + "\n"


# ---------------------------------------------------------------------------------------------------------------- Server-Timing (planner, 19 Nov 2026: measure first, change after)
# One request's time spent waiting on other services, by call: the data layer (PostgREST functions, named by function) and anything else (the model, a provider). Off by default (SERVER_TIMING_HEADERS);
# the header carries only function names and milliseconds, never a value from a request or an answer.
_TIMING: contextvars.ContextVar[list[tuple[str, str, float]] | None] = contextvars.ContextVar("server_timing", default=None)
_SAFE_NAME = re.compile(r"[^A-Za-z0-9_]+")


def install_timing() -> None:
    """Wrap httpx.Client.send once: every outgoing call of a request that collects timing is measured by where it went."""
    import httpx

    if getattr(httpx.Client.send, "_timed", False):
        return
    original = httpx.Client.send

    def timed(self: Any, request: Any, **kwargs: Any) -> Any:
        sink = _TIMING.get()
        if sink is None:
            return original(self, request, **kwargs)
        started = time.perf_counter()
        try:
            return original(self, request, **kwargs)
        finally:
            ms = (time.perf_counter() - started) * 1000
            path = request.url.path
            if "/rest/v1/rpc/" in path:
                sink.append(("db", path.rsplit("/", 1)[-1], ms))
            elif "/rest/v1/" in path:
                sink.append(("db", "table", ms))
            else:
                sink.append(("upstream", _SAFE_NAME.sub("_", request.url.host or "other")[:30], ms))

    timed._timed = True  # type: ignore[attr-defined]
    httpx.Client.send = timed  # type: ignore[method-assign]


def server_timing_value(total_ms: float, calls: list[tuple[str, str, float]]) -> str:
    """The Server-Timing header: the whole request, the data layer's sum and count, the other services' sum, and the six slowest single calls by name."""
    db = [c for c in calls if c[0] == "db"]
    up = [c for c in calls if c[0] == "upstream"]
    inner = [c for c in calls if c[0] == "part"]
    parts = [f"app;dur={total_ms:.0f}", f"db;dur={sum(c[2] for c in db):.0f};desc=\"{len(db)} calls\""]
    if up:
        parts.append(f"upstream;dur={sum(c[2] for c in up):.0f};desc=\"{len(up)} calls\"")
    if inner:
        parts.append(f"parts;dur={max(c[2] for c in inner):.0f};desc=\"{len(inner)} reads, slowest\"")   # the reads run side by side: the slowest one is what the request waits for
    for i, (_, name, ms) in enumerate(sorted(calls, key=lambda c: -c[2])[:8], start=1):
        parts.append(f"c{i}_{_SAFE_NAME.sub('_', name)[:40]};dur={ms:.0f}")
    return ", ".join(parts)


class ObserveMiddleware:
    def __init__(self, app: Any, *, metrics: Metrics, trusted_hops: int = 0, server_timing: bool = False) -> None:
        self.app = app
        self.metrics = metrics
        self.hops = trusted_hops
        self.server_timing = server_timing
        if server_timing:
            install_timing()

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        supplied = next((v.decode("latin-1") for k, v in scope["headers"] if k == b"x-request-id"), "")
        request_id = supplied if _REQUEST_ID.fullmatch(supplied) else uuid.uuid4().hex
        scope.setdefault("state", {})["request_id"] = request_id  # app/errors.py puts it in every error body
        started = time.perf_counter()
        status = 500
        calls: list[tuple[str, str, float]] = []
        parent = _TIMING.get() if self.server_timing else None   # a sub-request of the bootstrap or the Today summary (made in-process): its time goes to the request that made it, by route
        if self.server_timing:
            _TIMING.set(calls)

        async def respond(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = int(message["status"])
                message = dict(message)
                extra = [(b"x-request-id", request_id.encode())]
                if self.server_timing:
                    extra.append((b"server-timing", server_timing_value((time.perf_counter() - started) * 1000, calls).encode()))
                message["headers"] = [*message.get("headers", []), *extra]
            await send(message)

        try:
            await self.app(scope, receive, respond)
        finally:
            seconds = time.perf_counter() - started
            route = getattr(scope.get("route"), "path", None) or "unmatched"
            if parent is not None and parent is not calls:
                parent.append(("part", _SAFE_NAME.sub("_", route.rsplit("}", 1)[-1].strip("/") or "workspace"), seconds * 1000))
            self.metrics.observe(scope["method"], route, status, seconds)
            access_logger.info(
                "request",
                extra={"fields": {"request_id": request_id, "method": scope["method"], "route": route, "status": status, "ms": round(seconds * 1000, 1), "caller": short_hash(client_ip(scope, self.hops))}},
            )


# ---------------------------------------------------------------------------------------------------------------- the log format
# both patterns take time in step with the length of the text: an address is tried only at the start of its word, a number is at most 62 characters
_EMAIL = re.compile(r"(?<![A-Za-z0-9._%+-])[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_LONG_NUMBER = re.compile(r"(?<![A-Za-z0-9])\+?\d[\d\s().-]{7,60}\d(?![A-Za-z0-9])")
MAX_LOG_CHARS = 8_000   # a longer message is cut
_CUT_MARGIN = 200       # and this much more is dropped, so no half of an address or a number is left at the cut


def _mask_number(match: re.Match[str]) -> str:
    digits = sum(ch.isdigit() for ch in match.group(0))
    return "[number]" if 9 <= digits <= 15 else match.group(0)  # a phone number has 9 to 15 digits; a long run of digits and dashes is an id


def scrub(text: str) -> str:
    """Mask anything in a log message that looks like an e-mail address or a phone-sized number."""
    long = len(text) > MAX_LOG_CHARS
    masked = _LONG_NUMBER.sub(_mask_number, _EMAIL.sub("[email]", text[:MAX_LOG_CHARS] if long else text))
    return masked[:-_CUT_MARGIN] + " [cut]" if long else masked


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        doc: dict[str, Any] = {
            "ts": datetime.fromtimestamp(record.created, UTC).isoformat(timespec="milliseconds"),
            "level": record.levelname.lower(),
            "severity": record.levelname if record.levelname in ("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL") else "DEFAULT",   # the key Cloud Logging reads: without it every line is "no severity" and a warnings-only filter finds nothing
            "logger": record.name,
            "msg": scrub(record.getMessage()),
        }
        fields = getattr(record, "fields", None)
        if isinstance(fields, dict):
            doc.update(fields)
        if record.exc_info and record.exc_info[0] is not None:
            doc["exc"] = record.exc_info[0].__name__  # the class only: a traceback can carry data
        return json.dumps(doc, ensure_ascii=False, separators=(",", ":"))


class ScrubFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str) and not record.args:
            record.msg = scrub(record.msg)
        elif record.args:
            record.msg = scrub(record.getMessage())
            record.args = ()
        return True


def install_logging(log_format: str) -> None:
    """LOG_FORMAT=json: every handler of the root logger writes the JSON line above; any format: messages are scrubbed. Idempotent."""
    root = logging.getLogger()
    if not root.handlers:
        root.addHandler(logging.StreamHandler())
    for handler in root.handlers:
        if not any(isinstance(f, ScrubFilter) for f in handler.filters):
            handler.addFilter(ScrubFilter())
        if log_format == "json":
            handler.setFormatter(JsonFormatter())
    access_logger.setLevel(logging.INFO)
    # the browser voice's own numbers lines (the per-session cost line and the speaker-check scores): numbers and ids, no words; the rest of the application stays at warnings
    logging.getLogger("app.browser_voice").setLevel(logging.INFO)
    # the phone calls' own lines (job phone-calls part 5): a refusal's closed word and the per-call numbers line (latency, turns, duration, cost); no number or word of a caller
    logging.getLogger("app.telephony").setLevel(logging.INFO)
    # the lead doors' outcome line (15 Nov 2026): status, rows and counts (ready, merged, invalid, blocked); numbers and closed words only, no name, number or answer
    logging.getLogger("app.lead_sources").setLevel(logging.INFO)
    # the voice guard's lines (24 Dec 2026): that an amount, a percent or a promise was blocked, with the language; counts and words of closed lists only, never a sentence, a name, a number or an amount
    # (tests/test_talk_training_logs.py reads every log line of the package)
    logging.getLogger("app.talk_training").setLevel(logging.INFO)
