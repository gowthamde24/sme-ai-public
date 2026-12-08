"""One live developer key, one invented lead, on STAGING only (6 Dec 2026). Run it only after the planner has switched live access on for the owner's workspace.

What it does (standard library only; prints words, never the key and never a person's contact details):
  1. asks for the key at a hidden prompt (or STAGE19_LIVE_KEY for one run): it must start with sk_live_;
  2. POST /api/v1/leads with an invented person (an e-mail only, on the reserved example.test domain, so nobody can ever be phoned or written to), the enquiry time = now, and a consent record with the words kept verbatim for NO channel (an e-mail only lead names none);
  3. checks the answer: 201, mode live, the header Stack19-Mode: live, `callable` and `callable_reason` printed;
  4. repeats the SAME request with the SAME Idempotency-Key: must answer 200 with Idempotent-Replayed: true and the same id;
  5. GET /api/v1/leads/{id} reads it back; GET /api/v1/calls must be empty and POST /api/v1/calls must be refused (a live key cannot place a call);
  6. with --burst: 35 quick reads, the last ones must be refused (429, or 403 when the burst guard suspends live access first: this SUSPENDS the workspace's live access);
  7. a refused body: a lead whose notes say the person is under 18 must answer 422 sensitive_field_refused without echoing the value.
Nothing else is touched. The planner reads the lead and the processing log in the database afterwards (names only)."""

from __future__ import annotations

import getpass
import json
import os
import sys
import urllib.error
import urllib.request
import uuid
from datetime import UTC, datetime

API = "https://sme-api-620338396268.asia-south1.run.app"   # staging only: the script refuses any other host


def call(key: str, method: str, path: str, body: dict | None = None, idem: str | None = None) -> tuple[int, dict, dict]:
    data = json.dumps(body).encode() if body is not None else None
    headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json", "User-Agent": "stack19-live-smoke/1"}
    if idem:
        headers["Idempotency-Key"] = idem
    req = urllib.request.Request(f"{API}{path}", data=data, method=method, headers=headers)  # noqa: S310 - a fixed https address
    try:
        with urllib.request.urlopen(req, timeout=30) as r:  # noqa: S310
            return r.status, json.loads(r.read() or b"{}"), {k.lower(): v for k, v in r.headers.items()}
    except urllib.error.HTTPError as e:
        raw = e.read()
        try:
            parsed = json.loads(raw or b"{}")
        except ValueError:
            parsed = {}
        return e.code, parsed, {k.lower(): v for k, v in e.headers.items()}


def say(ok: bool, what: str) -> bool:
    print(("PASS  " if ok else "FAIL  ") + what)
    return ok


def main() -> int:
    key = (os.environ.get("STAGE19_LIVE_KEY") or "").strip() or getpass.getpass("Paste the live key (sk_live_..., hidden): ").strip()
    if not key.startswith("sk_live_"):
        print("That does not look like a live key (it starts with sk_live_).")
        return 2
    now = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    tag = uuid.uuid4().hex[:8]
    lead = {
        "name": "Test Live One",
        "email": f"test-live-{tag}@example.test",
        "source_ref": f"smoke-{tag}",
        "enquiry_at": now,
        "consent": {"given": True, "text": "I asked to be contacted about my enquiry (staging test with invented data).", "at": now, "method": "web_form", "language": "en", "notice_url": "https://stack19.com/privacy", "channels": []},
    }
    idem = f"smoke-{tag}"
    results: list[bool] = []

    code, body, headers = call(key, "POST", "/api/v1/leads", lead, idem)
    results.append(say(code == 201 and body.get("mode") == "live", f"the lead is created: status {code}, mode {body.get('mode')}"))
    results.append(say(headers.get("stack19-mode") == "live", "the answer carries Stack19-Mode: live"))
    print(f"      callable={body.get('callable')} reason={body.get('callable_reason')} source={body.get('source')} duplicate={body.get('duplicate')}")
    lead_id = body.get("id")

    code2, body2, headers2 = call(key, "POST", "/api/v1/leads", lead, idem)
    results.append(say(code2 == 200 and headers2.get("idempotent-replayed", "").lower() == "true" and body2.get("id") == lead_id, f"the same request again is a replay, not a second lead: status {code2}"))

    if lead_id:
        code3, body3, _ = call(key, "GET", f"/api/v1/leads/{lead_id}")
        results.append(say(code3 == 200 and body3.get("id") == lead_id, f"the lead reads back: status {code3}"))
    code4, body4, _ = call(key, "GET", "/api/v1/calls")
    # 200 with nothing in it (key has calls:read) or 403 missing_scope (key lacks calls:read): either way no call is exposed
    results.append(say((code4 == 200 and not (body4.get("items") or body4.get("data") or [])) or code4 == 403, f"no calls are exposed to a live key: status {code4}"))
    code5, _, _ = call(key, "POST", "/api/v1/calls", {"lead_id": lead_id or str(uuid.uuid4()), "goal": "hello"}, f"call-{tag}")
    results.append(say(code5 in (403, 404, 405, 422), f"a live key cannot place a call: status {code5}"))

    bad = dict(lead, source_ref=f"smoke-bad-{tag}", email=f"test-live-bad-{tag}@example.test", notes="She is under 18 years old.")
    code6, body6, _ = call(key, "POST", "/api/v1/leads", bad, f"bad-{tag}")
    err = (body6.get("error") or {}) if isinstance(body6, dict) else {}
    results.append(say(code6 == 422 and err.get("code") == "sensitive_field_refused" and "under 18" not in json.dumps(body6).lower(), f"a note about a child is refused without being echoed: status {code6}"))

    if "--burst" in sys.argv:   # 35 quick reads of the key's own leads: the limit is 30 a minute per live key, so some of the last ones must be refused (429 rate_limited)
        # A quiet key that suddenly sends 24+ calls in a minute trips the burst guard FIRST (80% of the cap and 10x its hourly average):
        # live access is suspended and the answers become 403 live_suspended. So the expected result is a refusal of either kind, never 35 answers.
        codes = [call(key, "GET", "/api/v1/leads")[0] for _ in range(35)]
        limited = sum(1 for c in codes if c == 429)
        suspended = sum(1 for c in codes if c == 403)
        results.append(say(codes[0] == 200 and (limited + suspended) >= 1, f"35 quick reads: {codes.count(200)} answered, {limited} refused with 429, {suspended} refused with 403 (burst guard suspends live access at 24 in a minute after a quiet hour; the cap is 30)"))
        print("      After this, live access for the workspace may be SUSPENDED: an operator resumes it; do not run --burst on a key you still need.")
    print("\nALL PASS" if all(results) else "\nSOMETHING FAILED: tell the planner the FAIL lines above (no key, no contact details).")
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
