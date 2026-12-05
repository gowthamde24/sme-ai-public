"""The receiver-side check script (scripts/webhook_receiver_check.py): its signature rule is the documented one and agrees with the signer the worker uses; a changed body, a wrong secret, an old stamp and a phone number in the data are all caught."""

# ruff: noqa: E501

from __future__ import annotations

import importlib.util
import json
import time
from pathlib import Path
from typing import Any

from app.webhooks_out import signing

SPEC = importlib.util.spec_from_file_location("webhook_receiver_check", Path(__file__).resolve().parents[3] / "scripts" / "webhook_receiver_check.py")
assert SPEC is not None and SPEC.loader is not None
check = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(check)

SECRET = "whsec_" + "k" * 32


def request(body: dict[str, Any], *, secret: str = SECRET, stamp: int | None = None, tamper: bool = False, extra: dict[str, str] | None = None) -> dict[str, Any]:
    raw = json.dumps(body, separators=(",", ":")).encode()
    header = signing.header(secret, stamp if stamp is not None else int(time.time()), raw)
    headers = {"Content-Type": ["application/json"], "User-Agent": ["Stack19-Webhooks/1"], "Stack19-Signature": [header], "Stack19-Event-Id": [body["id"]], "Stack19-Event": [body["type"]], "Stack19-Delivery": ["d1"], **{k: [v] for k, v in (extra or {}).items()}}
    return {"method": "POST", "headers": headers, "content": (raw + b" " if tamper else raw).decode(), "created_at": time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime())}


LEAD = {"id": "evt_1", "type": "lead.created", "created_at": "2026-12-05T10:00:00Z", "data": {"lead": {"id": "l1", "contact": {"name": "Test Hook One", "phone": None, "email": None}}}}


def results(req: dict[str, Any]) -> dict[str, bool]:
    return {name: ok for name, ok, _ in check.check_request(SECRET, req)}


def test_a_good_request_passes_every_check() -> None:
    got = results(request(LEAD))
    assert got and all(got.values()), got


def test_the_signature_is_the_same_rule_the_signer_uses_and_the_wrong_secret_a_changed_body_and_an_old_stamp_fail() -> None:
    assert results(request(LEAD))["signature checks out from the receiver's side"]
    assert not results(request(LEAD, secret="whsec_" + "x" * 32))["signature checks out from the receiver's side"]
    assert not results(request(LEAD, tamper=True))["signature checks out from the receiver's side"]
    assert not results(request(LEAD, stamp=int(time.time()) - 3600))["signature checks out from the receiver's side"]
    now = int(time.time())
    assert signing.verify(SECRET, signing.header(SECRET, now, b"{}"), b"{}", now) and check.signature_ok(SECRET, signing.header(SECRET, now, b"{}"), b"{}", time.time())[0], "the receiver's rule and the signer's agree"
    assert check.signature_ok(SECRET, "garbage", b"{}", time.time())[0] is False and check.signature_ok(SECRET, "t=abc,v1=zz", b"{}", time.time())[0] is False


def test_a_phone_number_in_the_data_a_missing_header_and_a_header_that_differs_from_the_body_are_caught() -> None:
    leaky = {**LEAD, "data": {"lead": {"contact": {"name": "T", "phone": "+9190000"}}}}
    assert not results(request(leaky))["no phone number in the data (send_phone is off by default)"]
    req = request(LEAD)
    del req["headers"]["Stack19-Delivery"]
    assert not results(req)["all Stack19 headers present"]
    other = request(LEAD, extra={"Stack19-Event-Id": "evt_other"})
    assert not results(other)["header Event-Id equals body id"]
    assert results(request({**LEAD, "type": "test.ping", "data": {"message": "This is a test event from Stack19."}}))["no phone number in the data (send_phone is off by default)"]
