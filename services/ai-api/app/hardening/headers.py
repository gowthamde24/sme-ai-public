"""Security headers and a size limit for every API response and request (job CB, ADR 0082). The API returns JSON for programs, never a page: so nothing may be framed, sniffed, cached by a shared cache or
sent a referrer, and no script, style or image may load from a response. (The web app has its own headers, apps/web/lib/security/headers.ts.) HSTS only in production, where the API is served over https.

Request size: a body is read before a route can look at who sent it, so the size is decided here. Without a valid sign-in: OPEN_BODY_BYTES, and more only at the doors listed in `_LARGER` (each checks its own
signature or key). A path in `streamed` may send more than that because its route reads the body piece by piece and keeps its own limits. With a valid sign-in: MAX_BODY_BYTES. A declared Content-Length over the limit is refused with 413 before anything is read; a body without a length is counted as it arrives and cut off at the
same limit. A body that does not arrive within READ_SECONDS is given up (408). Routes that take files have their own smaller limits; these are the ceilings under all of them."""

from __future__ import annotations

import asyncio
import json
import re
from collections.abc import Awaitable, Callable, MutableMapping
from typing import Any

from app.errors import error_body, request_id_of

Scope = MutableMapping[str, Any]
Message = MutableMapping[str, Any]
Receive = Callable[[], Awaitable[Message]]
Send = Callable[[Message], Awaitable[None]]

MAX_BODY_BYTES = 20 * 1024 * 1024    # a signed-in person (pictures, documents, recordings)
OPEN_BODY_BYTES = 64 * 1024          # anyone else
_LARGER: tuple[tuple[re.Pattern[str], int], ...] = (
    (re.compile(r"/v1/webhooks/whatsapp"), 3 * 1024 * 1024),      # Meta, signed (app/whatsapp/webhook.py)
    (re.compile(r"/v1/webhooks/meta-leads"), 1_048_576),          # Meta, signed (app/lead_sources/meta_routes.py)
    (re.compile(r"/v1/lead-intake/.+"), 262_144),                 # a business's own lead address (app/lead_sources/routes.py)
    (re.compile(r"/v1/webhooks/commerce/.+"), 512 * 1024),        # a shop's orders (app/commerce/service.py)
    (re.compile(r"/api/v1/campaigns"), 4 * 1024 * 1024),          # a developer key: up to 500 contacts
)
READ_SECONDS = 30.0          # to send the whole body
READ_SECONDS_LARGE = 300.0   # a signed-in upload over a slow line


def open_limit(path: str) -> int:
    """The largest body this path takes from somebody who is not signed in."""
    return next((size for pattern, size in _LARGER if pattern.fullmatch(path)), OPEN_BODY_BYTES)

_DOC_PATHS = ("/docs", "/redoc", "/openapi.json")


def api_headers(production: bool, documentation: bool) -> list[tuple[bytes, bytes]]:
    csp = b"default-src 'none'; frame-ancestors 'none'" if not documentation else b"frame-ancestors 'none'"
    headers = [
        (b"x-content-type-options", b"nosniff"),
        (b"x-frame-options", b"DENY"),
        (b"referrer-policy", b"no-referrer"),
        (b"cross-origin-resource-policy", b"same-site"),
        (b"permissions-policy", b"camera=(), microphone=(), geolocation=()"),
        (b"content-security-policy", csp),
    ]
    if not documentation:
        headers.append((b"cache-control", b"no-store"))
    if production:
        headers.append((b"strict-transport-security", b"max-age=63072000; includeSubDomains; preload"))
    return headers


class TooLarge(Exception):
    pass


class TooSlow(Exception):
    pass


class SecurityHeadersMiddleware:
    def __init__(self, app: Any, *, production: bool = False, max_body: int = MAX_BODY_BYTES, signed_in: Callable[[str], bool] | None = None, read_seconds: float = READ_SECONDS, streamed: Callable[[str], int] | None = None) -> None:
        self.app = app
        self.production = production
        self.max_body = max_body
        self.signed_in = signed_in   # is this bearer token a valid sign-in? None: nobody is (the open sizes only)
        self.read_seconds = read_seconds
        self.streamed = streamed   # path -> the size its own route reads without holding it (0: none)

    async def _is_signed_in(self, scope: Scope) -> bool:
        value = next((v for k, v in scope["headers"] if k == b"authorization"), b"").decode("latin-1")
        scheme, _, token = value.partition(" ")
        if self.signed_in is None or scheme.lower() != "bearer" or not token.strip():
            return False
        return await asyncio.to_thread(self.signed_in, token.strip())   # (the first check may fetch the signing keys)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        documentation = scope["path"] in _DOC_PATHS or scope["path"].startswith("/docs/")
        extra = api_headers(self.production, documentation)
        started = False

        async def respond(message: Message) -> None:
            nonlocal started
            if message["type"] == "http.response.start":
                started = True
                present = {k.lower() for k, _ in message.get("headers", [])}
                message = dict(message)
                message["headers"] = [*message.get("headers", []), *[(k, v) for k, v in extra if k not in present]]
            await send(message)

        streamed = self.streamed(scope["path"]) if self.streamed is not None else 0
        limit = max(min(open_limit(scope["path"]), self.max_body), streamed)
        allow_s = self.read_seconds

        async def raised() -> bool:
            """The sign-in is looked at only when a body is over the open size."""
            nonlocal limit, allow_s
            if limit >= self.max_body or not await self._is_signed_in(scope):
                return False
            limit, allow_s = self.max_body, max(allow_s, READ_SECONDS_LARGE)
            return True

        declared = next((v for k, v in scope["headers"] if k == b"content-length"), None)
        if declared is not None and declared.isdigit():
            size = int(declared)
            if size > max(self.max_body, streamed) or (size > limit and not await raised()):
                await self._too_large(respond, scope)
                return

        seen = 0
        whole = False
        began: float | None = None

        async def counted() -> Message:
            nonlocal seen, whole, began
            if whole:   # the body is in; what follows is the wait for a disconnect, which has no time limit
                return await receive()
            clock = asyncio.get_running_loop().time
            began = clock() if began is None else began
            try:
                message = await asyncio.wait_for(receive(), max(began + allow_s - clock(), 0.001))
            except TimeoutError:
                raise TooSlow from None
            if message["type"] == "http.request":
                whole = not message.get("more_body")
                seen += len(message.get("body", b""))
                if seen > limit and (not await raised() or seen > limit):
                    raise TooLarge
            return message

        try:
            await self.app(scope, counted, respond)
        except TooLarge:
            if not started:
                await self._too_large(respond, scope)
        except TooSlow:
            if not started:
                await self._refuse(respond, scope, 408, "request_timeout", "The request took too long to arrive.")

    @classmethod
    async def _too_large(cls, send: Send, scope: Scope) -> None:
        await cls._refuse(send, scope, 413, "payload_too_large", "The request is too large.")

    @staticmethod
    async def _refuse(send: Send, scope: Scope, status: int, code: str, message: str) -> None:
        body = json.dumps(error_body(code, message, request_id=request_id_of(scope))).encode()
        await send({"type": "http.response.start", "status": status, "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())]})
        await send({"type": "http.response.body", "body": body})
