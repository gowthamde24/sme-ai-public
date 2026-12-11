"""How much a request may send, how long it may take to send it, and that a log line is made quickly whatever its length (app/hardening/headers.py, observe.py)."""

# ruff: noqa: E501

from __future__ import annotations

import asyncio
import json
import logging
import time
from typing import Any

import pytest

from app.hardening.headers import (
    MAX_BODY_BYTES,
    OPEN_BODY_BYTES,
    SecurityHeadersMiddleware,
    open_limit,
)
from app.hardening.observe import scrub
from tests.fakes import TENANT_A, auth, make_client


@pytest.mark.parametrize("text", ["a" * 60_000, "1-" * 30_000, "a@" * 30_000, "x@" + "y" * 60_000, "9 " * 30_000])
def test_masking_a_very_long_log_message_stays_quick(text: str) -> None:
    began = time.perf_counter()
    out = scrub(text)
    assert time.perf_counter() - began < 0.5 and len(out) <= 8_100


def test_a_long_message_is_cut_and_no_half_address_is_left_at_the_cut() -> None:
    text = "word " * 1590 + "someone.long@example-business.co.in " + "word " * 100
    out = scrub(text)
    assert out.endswith("[cut]") and "someone" not in out and "example-bus" not in out
    assert scrub("write to a.b@example.com or +91 98480 12345 today") == "write to [email] or [number] today"


def test_the_names_a_phone_door_logs_are_short(caplog: pytest.LogCaptureFixture) -> None:
    client, _ = make_client()
    with caplog.at_level(logging.INFO, logger="app.telephony"):
        client.get("/v1/telephony/exotel/stream-url", params={"n" * 3_000: "1", "m" * 3_000: "2"})
    lines = [r.getMessage() for r in caplog.records if r.name.startswith("app.telephony")]
    assert lines and all(len(line) < 1_000 for line in lines)


def _json(size: int) -> bytes:
    return json.dumps({"x": "y" * size}).encode()


@pytest.mark.parametrize("path", ["/v1/public/contact", "/v1/public/waitlist", "/api/v1/leads", "/v1/telephony/exotel/stream-url", f"/v1/tenants/{TENANT_A.id}/leads"])
def test_without_a_sign_in_a_large_body_is_not_read(path: str) -> None:
    client, _ = make_client()
    r = client.post(path, content=_json(100_000), headers={"content-type": "application/json"})
    assert r.status_code == 413 and r.json()["error"]["code"] == "payload_too_large", (path, r.status_code)
    r = client.post(path, content=_json(100_000), headers={"content-type": "application/json", "authorization": "Bearer aaaa.bbbb.cccc"})
    assert r.status_code == 413, "a word that is not a valid sign-in counts as none"


def test_a_signed_in_person_may_still_send_more() -> None:
    client, _ = make_client()
    r = client.post(f"/v1/tenants/{TENANT_A.id}/leads", content=_json(1_000_000), headers={"content-type": "application/json", **auth("a_owner")})
    assert r.status_code != 413


def test_the_doors_that_take_more_without_a_sign_in_keep_their_own_size() -> None:
    assert open_limit("/v1/webhooks/whatsapp") == 3 * 1024 * 1024 and open_limit("/v1/webhooks/meta-leads") == 1_048_576
    assert open_limit("/v1/lead-intake/abc") == 262_144 and open_limit("/v1/webhooks/commerce/shopify/abc") == 512 * 1024
    assert open_limit("/api/v1/campaigns") == 4 * 1024 * 1024
    assert open_limit("/v1/webhooks/wa/11111111-1111-4111-8111-111111111111") == 3 * 1024 * 1024 and open_limit("/v1/webhooks/wa/x") == 64 * 1024
    assert open_limit("/api/v1/leads") == open_limit("/v1/webhooks/whatsapp/x") == open_limit("/anything") == OPEN_BODY_BYTES == 64 * 1024
    assert MAX_BODY_BYTES == 20 * 1024 * 1024


async def _reading(scope: Any, receive: Any, send: Any) -> None:
    while (await receive()).get("more_body"):
        pass
    await send({"type": "http.response.start", "status": 200, "headers": []})
    await send({"type": "http.response.body", "body": b"ok"})


def _run(app: Any, parts: list[bytes], *, wait: float = 0.0, headers: list[tuple[bytes, bytes]] | None = None) -> int:
    queue = list(parts)
    sent: list[dict[str, Any]] = []

    async def receive() -> dict[str, Any]:
        await asyncio.sleep(wait)
        body = queue.pop(0)
        return {"type": "http.request", "body": body, "more_body": bool(queue)}

    async def send(message: dict[str, Any]) -> None:
        sent.append(message)

    asyncio.run(app({"type": "http", "path": "/v1/public/contact", "method": "POST", "headers": headers or []}, receive, send))
    return int(sent[0]["status"])


def test_a_body_sent_in_pieces_stops_at_the_same_size_and_a_sign_in_raises_it() -> None:
    pieces = [b"x" * 30_000] * 4
    assert _run(SecurityHeadersMiddleware(_reading), pieces) == 413
    signed = SecurityHeadersMiddleware(_reading, signed_in=lambda token: token == "good")
    assert _run(signed, pieces, headers=[(b"authorization", b"Bearer good")]) == 200
    assert _run(signed, pieces, headers=[(b"authorization", b"Bearer other")]) == 413


def test_a_body_that_arrives_too_slowly_is_given_up() -> None:
    app = SecurityHeadersMiddleware(_reading, read_seconds=0.05)
    assert _run(app, [b"{", b"}"], wait=0.2) == 408
    assert _run(app, [b"{", b"}"]) == 200
