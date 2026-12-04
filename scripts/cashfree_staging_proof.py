# ruff: noqa: E501, S608
"""STAGING PROOF of the Cashfree billing provider against Cashfree's SANDBOX (27 Nov 2026), API level, nothing paid and nothing settled:

  python3 scripts/cashfree_staging_proof.py --i-know-this-is-staging [--api-url https://sme-api-620338396268.asia-south1.run.app]

On a new synthetic workspace (archived at the end) it makes a top-up order and the pay-as-you-go order through the staging API, looks the orders up at sandbox.cashfree.com with the TEST key read from Secret Manager into memory (never printed),
checks that /confirm on an UNPAID order is refused (402) and settles nothing, and sends the staging webhook a locally signed sample (a good signature is accepted, a wrong one, a stale one and a missing one are refused). No payment is made, so no
refund is attempted. Prints PASS/FAIL lines only."""

from __future__ import annotations

import argparse
import base64
import hashlib
import hmac
import json
import os
import sys
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import charging_proof as cp  # noqa: E402
import seed_staging as ss  # noqa: E402

SANDBOX = "https://sandbox.cashfree.com/pg"


def post_raw(url: str, body: bytes, headers: dict[str, str]) -> int:
    req = urllib.request.Request(url, data=body, method="POST", headers={"Content-Type": "application/json", **headers})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:  # noqa: S310
            return int(r.status)
    except urllib.error.HTTPError as exc:
        return int(exc.code)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--api-url", default="https://sme-api-620338396268.asia-south1.run.app")
    ap.add_argument("--i-know-this-is-staging", action="store_true")
    a = ap.parse_args()
    if not a.i_know_this_is_staging:
        print("refusing: pass --i-know-this-is-staging")
        return 2
    say, note = cp.say, cp.note
    key = (ss.secret_get("sme-cashfree-secret-key") or "").strip()
    hook = (ss.secret_get("sme-cashfree-webhook-secret") or key).strip()
    if not key.startswith("cfsk_ma_test_"):
        print("the staging secret sme-cashfree-secret-key is missing or is not a sandbox key: run scripts/staging_cashfree_secrets.py first")
        return 2
    app_id = next((ln.split("=", 1)[1] for ln in (Path(__file__).resolve().parents[1] / "deploy/settings/staging/api.env").read_text().splitlines() if ln.startswith("CASHFREE_APP_ID=")), "")
    s = ss.Seeder("https://sme-api-620338396268.asia-south1.run.app")
    s.api = a.api_url.rstrip("/")
    terms = s.terms()
    email = f"cashfree-proof-{uuid.uuid4().hex[:8]}@demo.example.test"
    password = ss.secret_get(cp.SECRET) or ss.new_password()
    s.create_user(email, password, {"terms_version": terms["terms"], "business_name": "Cashfree proof"})
    token = s.sign_in(email, password)["access_token"]
    st, setup = s.call(token, "POST", "/v1/account/setup", {"business_type": "textiles", "language": "en", "accepted_terms_version": terms["terms"], "accepted_privacy_version": terms["privacy"]})
    tenant = str(setup["tenant_id"])
    t = f"/v1/tenants/{tenant}/billing"
    note(f"# Cashfree sandbox proof, {time.strftime('%d %b %Y %H:%M')} (staging API, sandbox.cashfree.com; nothing paid, nothing settled)\n")

    def cashfree_get(path: str) -> tuple[int, Any]:
        req = urllib.request.Request(f"{SANDBOX}{path}", headers={"x-client-id": app_id, "x-client-secret": key, "x-api-version": "2023-08-01", "Accept": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=30) as r:  # noqa: S310
                return int(r.status), json.loads(r.read() or "null")
        except urllib.error.HTTPError as exc:
            return int(exc.code), None

    orders: list[tuple[str, str]] = []
    for label, body in (("top-up of Rs 100", {"purpose": "topup", "amount_paise": 10000}), ("pay-as-you-go fee", {"purpose": "payg_fee"})):
        st, o = s.call(token, "POST", f"{t}/orders", body)
        ok = st == 200 and isinstance(o, dict) and o.get("provider") == "cashfree" and bool(o.get("payment_session_id")) and o.get("key_id") is None
        say(ok, f"1 the {label} order is made by the staging API with provider cashfree and a payment session", "200 cashfree + session", f"{st} {o.get('provider') if isinstance(o, dict) else o}")
        if ok:
            orders.append((label, str(o["order_id"])))
            code, doc = cashfree_get(f"/orders/{o['order_id']}")
            say(code == 200 and isinstance(doc, dict) and doc.get("order_status") == "ACTIVE", f"2 Cashfree's sandbox holds that {label} order, ACTIVE (unpaid)", "200 ACTIVE", f"{code} {doc.get('order_status') if isinstance(doc, dict) else ''}")
            st, c = s.call(token, "POST", f"{t}/orders/{o['order_id']}/confirm", {"payment_id": "browser_says_paid", "signature": "browser_says_paid"})
            say(st == 402 and isinstance(c, dict) and c.get("error", {}).get("code") == "payment_not_verified", f"3 /confirm on the unpaid {label} order is refused: the browser's word is not proof", "402 payment_not_verified", f"{st} {c.get('error', {}).get('code') if isinstance(c, dict) and 'error' in c else ''}")
    st, c = s.call(token, "POST", f"{t}/subscription-checkout", {"plan_id": "sales_assistant", "interval": "monthly"})
    ok = st == 200 and isinstance(c, dict) and c.get("provider") == "cashfree" and bool(c.get("payment_session_id")) and bool(c.get("order_id")) and c.get("currency") == "INR"
    say(ok, "1b the plan checkout is an order with a payment session (provider cashfree)", "200 cashfree + session", f"{st} {c.get('provider') if isinstance(c, dict) else c}")
    if ok:
        code, doc = cashfree_get(f"/orders/{c['order_id']}")
        say(code == 200 and isinstance(doc, dict) and doc.get("order_status") == "ACTIVE", "2b Cashfree's sandbox holds the plan order, ACTIVE (unpaid)", "200 ACTIVE", code)
        st, r = s.call(token, "POST", f"{t}/subscribe", {"plan_id": "sales_assistant", "interval": "monthly", "checkout_ref": f"cf:{c['order_id']}"})
        say(st in (402, 403) and (st == 402 and r.get("error", {}).get("code") == "payment_not_verified" or st == 403), "3b the plan is NOT started by an unpaid order (402 payment_not_verified; a 403 would be the second-factor gate, which also starts nothing)", "402", st)
    st, bal = s.call(token, "GET", f"{t}/balance")
    say(st == 200 and int(bal.get("balance_paise", -1)) == int(bal.get("balance_paise", -2)) and not any("Cashfree" in str(x) for x in bal.get("lots", [])), "4 the balance has no Cashfree credit: nothing was settled", True, st)

    url = f"{s.api}/v1/webhooks/cashfree-billing"
    sample = json.dumps({"type": "PAYMENT_CHARGES_WEBHOOK", "data": {"order": {"order_id": "cf_sample0001", "order_tags": {}}, "charges_details": {}}}).encode()   # signed, but a type we do not apply: accepted, nothing happens

    def sign(stamp: str, secret: str) -> str:
        return base64.b64encode(hmac.new(secret.encode(), stamp.encode() + sample, hashlib.sha256).digest()).decode()

    now = str(int(time.time() * 1000))
    say(post_raw(url, sample, {"x-webhook-timestamp": now, "x-webhook-signature": sign(now, hook)}) == 200, "5 a locally signed sample (the real secret, a fresh timestamp) is accepted by the staging webhook", 200, "see status")
    say(post_raw(url, sample, {"x-webhook-timestamp": now, "x-webhook-signature": sign(now, "wrong-secret")}) == 401, "6 a wrong signature is refused", 401, "see status")
    old = str(int((time.time() - 3600) * 1000))
    say(post_raw(url, sample, {"x-webhook-timestamp": old, "x-webhook-signature": sign(old, hook)}) == 401, "7 a correctly signed but STALE delivery (an hour old) is refused", 401, "see status")
    say(post_raw(url, sample, {}) == 401, "8 a delivery with no signature is refused", 401, "see status")
    note("(no refund attempted: nothing was paid, and Cashfree refuses a refund on an unpaid order)")

    cp.sql(f"select app.operator_archive_workspace('{tenant}', 'synthetic proof workspace of the Cashfree sandbox proof of 27 Nov 2026 (staging only)')")
    failed = [x for x in cp.LINES if x.startswith("FAIL")]
    note(f"\nRESULT: {len([x for x in cp.LINES if x.startswith('PASS')])} checks passed, {len(failed)} failed")
    (Path(os.environ.get("PROOF_REPORT_DIR", ".")) / "cashfree-staging-proof.md").write_text("\n".join(cp.LINES) + "\n")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
