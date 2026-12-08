# ruff: noqa: E501
"""Check Stack19's outbound webhooks from the RECEIVER's side, on a throwaway receiver (webhook.site) and with invented data only (staging, 5 Dec 2026).

What the owner clicks (4 steps; docs/contracts/webhooks-out.md):
  1. Open https://webhook.site : it shows "Your unique URL". Copy that URL.
  2. In Stack19 (staging, your workspace) Settings > Developers > Webhooks: Add: paste the URL, tick "A new lead came in", Save. Copy the secret shown ONCE (whsec_...).
  3. Press "Send test" on the endpoint, then add ONE invented person (name "Test Hook One", phone +00 90000 66661) in Stack19.
  4. In your terminal: `! python3 -I scripts/webhook_receiver_check.py <the unique id from the URL: the last part after webhook.site/>` and paste the secret at the hidden prompt.

What it checks, for every request the receiver got (it prints PASS/FAIL words, never the secret and never a person's number):
  - the headers (POST, JSON, User-Agent Stack19-Webhooks/1, Stack19-Signature, Stack19-Event-Id = the body's id, Stack19-Event, Stack19-Delivery);
  - the signature: HMAC-SHA256 of "<t>.<raw body>" with your secret, compared in constant time, and the stamp within 5 minutes of when the receiver got it;
  - the body: {id, type, created_at, data}; a test ping is `test.ping`; for a lead the phone number is NOT in the data while "send the phone number" is off (the default), and no transcript;
  - a retry carries the SAME event id (so your receiver can ignore repeats).
Longer checks (the receiver is told to fail with `--fail`, set it back with `--ok`): the first retry arrives about a minute after a failure; after the sixth failure (about 9 hours) the delivery is dead and the Replay button sends it again; after ten dead deliveries in a row the endpoint is switched off ("Paused after ten failed sends"). The hourly cap of 600 is proven by the database tests, not here.
Nothing here is sent to Stack19: it only READS the receiver (webhook.site's public API) and the secret stays in this process."""

from __future__ import annotations

import argparse
import getpass
import hashlib
import hmac
import json
import os
import re
import sys
import time
import urllib.request
from datetime import UTC, datetime
from typing import Any

API = "https://webhook.site"
SIGNATURE_WINDOW_S = 300
REQUIRED = ("content-type", "user-agent", "stack19-signature", "stack19-event-id", "stack19-event", "stack19-delivery")


def lower_headers(raw: dict[str, Any]) -> dict[str, str]:
    """webhook.site gives each header as a list of values; one value each is all we send."""
    return {str(k).lower(): str(v[0] if isinstance(v, list) and v else v) for k, v in raw.items()}


def signature_ok(secret: str, header: str, raw_body: bytes, received_at: float, window: int = SIGNATURE_WINDOW_S) -> tuple[bool, str]:
    """The receiver's check from docs/developer/webhooks.md: t=<unix>,v1=<hex>; HMAC-SHA256(secret, "<t>." + raw body); constant-time compare; the stamp not older (or newer) than the window."""
    try:
        parts = dict(p.split("=", 1) for p in header.split(","))
    except ValueError:
        return False, "the header is not t=...,v1=..."
    stamp, got = parts.get("t", ""), parts.get("v1", "")
    if not stamp.isdigit() or not re.fullmatch(r"[0-9a-f]{64}", got):
        return False, "the header has no usable t or v1"
    if abs(received_at - int(stamp)) > window:
        return False, "the stamp is more than five minutes from when the receiver got it"
    want = hmac.new(secret.encode(), stamp.encode() + b"." + raw_body, hashlib.sha256).hexdigest()
    return (True, "ok") if hmac.compare_digest(want, got) else (False, "the signature does not match (wrong secret, or the body was changed)")


def check_request(secret: str, req: dict[str, Any]) -> list[tuple[str, bool, str]]:
    """One received request -> a list of (check, passed, why)."""
    out: list[tuple[str, bool, str]] = []
    h = lower_headers(req.get("headers") or {})
    raw = str(req.get("content") or "").encode()
    out.append(("method is POST", str(req.get("method")) == "POST", str(req.get("method"))))
    missing = [k for k in REQUIRED if k not in h]
    out.append(("all Stack19 headers present", not missing, "missing: " + ", ".join(missing) if missing else "ok"))
    out.append(("User-Agent is Stack19-Webhooks/1", h.get("user-agent") == "Stack19-Webhooks/1", h.get("user-agent", "-")))
    out.append(("content type is JSON", h.get("content-type", "").startswith("application/json"), h.get("content-type", "-")))
    created = req.get("created_at")
    try:
        received = datetime.strptime(str(created), "%Y-%m-%d %H:%M:%S").replace(tzinfo=UTC).timestamp() if created else time.time()
    except ValueError:
        received = time.time()
    ok, why = signature_ok(secret, h.get("stack19-signature", ""), raw, received)
    out.append(("signature checks out from the receiver's side", ok, why))
    try:
        body = json.loads(raw)
    except ValueError:
        return [*out, ("body is JSON", False, "not JSON")]
    shape = isinstance(body, dict) and set(body) >= {"id", "type", "created_at", "data"}
    out.append(("body has id, type, created_at, data", shape, "ok" if shape else "missing parts"))
    if shape:
        out.append(("header Event-Id equals body id", h.get("stack19-event-id") == body["id"], "ok"))
        out.append(("header Event equals body type", h.get("stack19-event") == body["type"], "ok"))
        text = json.dumps(body["data"])
        out.append(("no phone number in the data (send_phone is off by default)", '"phone"' not in text or re.search(r'"phone":\s*null', text) is not None or body["type"] == "test.ping", "a phone number is in the data" if '"phone": "' in text else "ok"))
        out.append(("no transcript in the data (off by default)", "transcript" not in text.lower() or '"transcript": null' in text.lower(), "ok"))
    return out


def fetch(token: str) -> list[dict[str, Any]]:
    with urllib.request.urlopen(f"{API}/token/{token}/requests?sorting=newest&per_page=50", timeout=20) as r:   # noqa: S310 - a fixed https address
        return list(json.load(r).get("data", []))


def set_status(token: str, status: int) -> None:
    body = json.dumps({"default_status": status}).encode()
    req = urllib.request.Request(f"{API}/token/{token}", data=body, method="PUT", headers={"Content-Type": "application/json"})  # noqa: S310
    urllib.request.urlopen(req, timeout=20).read()  # noqa: S310


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("token", help="the unique id of your webhook.site address (the last part of the URL)")
    ap.add_argument("--fail", action="store_true", help="make the receiver answer 500 (so Stack19 retries), then stop")
    ap.add_argument("--ok", action="store_true", help="make the receiver answer 200 again, then stop")
    args = ap.parse_args()
    if not re.fullmatch(r"[0-9a-f-]{36}", args.token):
        print("The id looks like 8-4-4-4-12 letters and digits (the last part of your webhook.site address).")
        return 2
    if args.fail or args.ok:
        set_status(args.token, 500 if args.fail else 200)
        print("The receiver now answers", 500 if args.fail else 200)
        return 0
    # One run without a terminal (an agent running the check for the owner): WEBHOOK_CHECK_SECRET=whsec_... for that one command only; otherwise a hidden prompt.
    secret = (os.environ.get("WEBHOOK_CHECK_SECRET") or "").strip() or getpass.getpass("Paste the endpoint secret (whsec_..., hidden): ").strip()
    if not secret.startswith("whsec_"):
        print("That does not look like an endpoint secret (it starts with whsec_).")
        return 2
    requests = fetch(args.token)
    if not requests:
        print("The receiver has received nothing yet: press Send test in Stack19 and run this again.")
        return 1
    failed = 0
    seen: dict[str, int] = {}
    for req in reversed(requests):
        h = lower_headers(req.get("headers") or {})
        event = h.get("stack19-event-id", "?")
        seen[event] = seen.get(event, 0) + 1
        print(f"\n{req.get('created_at')}  {h.get('stack19-event', '?')}  event {event[:12]}  delivery {h.get('stack19-delivery', '?')[:8]}")
        for name, passed, why in check_request(secret, req):
            print(f"  {'PASS' if passed else 'FAIL'}  {name}" + ("" if passed else f"  ({why})"))
            failed += 0 if passed else 1
    repeats = {k: v for k, v in seen.items() if v > 1}
    if repeats:
        print(f"\nRetries: {len(repeats)} event(s) arrived more than once with the SAME event id (a receiver can ignore the repeats).")
    print("\nRESULT:", "ALL CHECKS PASSED" if not failed else f"{failed} CHECK(S) FAILED")
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())
