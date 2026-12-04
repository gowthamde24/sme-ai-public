"""The staff invoice register against the real local stack (30 Nov 2026): what the database answers is accepted by the API's own response model, so the staff screen gets items and totals {invoices, credit_notes, net}.
A staff session is real here (second factor), and a business's Owner is refused. All data is synthetic."""

# ruff: noqa: E501, S608

from __future__ import annotations

import uuid
from collections.abc import Iterator
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from typing import Any
from unittest import mock

import operator_sql
import pytest
from conftest import TEST_SUPPRESSION_KEY, Stack, bearer
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.config import Settings
from app.hardening import ratelimit
from app.main import create_app

IST = timezone(timedelta(hours=5, minutes=30))


@pytest.fixture
def console(stack: Stack) -> Iterator[TestClient]:
    settings = Settings(_env_file=None, api_env="development", supabase_url=stack.url, supabase_anon_key=stack.anon_key,  # type: ignore[call-arg]
                        suppression_hmac_key=SecretStr(TEST_SUPPRESSION_KEY), admin_console=True)
    roomy = tuple(replace(rule, limit=100_000) for rule in ratelimit.ACCOUNT_RULES)
    with mock.patch.object(ratelimit, "ACCOUNT_RULES", roomy), TestClient(create_app(settings), headers={"x-request-id": "integration-test-0002"}) as client:
        yield client


def test_the_register_the_credit_note_and_the_downloads_answer_in_the_shapes_the_staff_screen_reads(console: TestClient, signup: Any, eval_world: Any) -> None:
    staff = signup("finance-staff")
    operator_sql.sql(f"select app.operator_register_staff('{staff.email}', 'Fay Finance', 'finance')")
    try:
        ref = f"pay_REG{uuid.uuid4().hex[:12]}"
        operator_sql.sql(f"select pricing.invoice('{eval_world.a.id}', 'subscription', '{ref}', 100000)")
        number = operator_sql.sql(f"select number from pricing.invoices where ref = '{ref}'")
        today = datetime.now(IST).date().isoformat()
        who = bearer(staff)
        got = console.get(f"/v1/admin/money/invoices?from={today}&to={today}&q={number}", headers=who)
        assert got.status_code == 200, got.text
        body = got.json()
        [item] = body["items"]
        assert item["number"] == number and item["creditable_paise"] == 118000 and item["credit_notes"] == []
        assert set(body["totals"]) == {"invoices", "credit_notes", "net"} and body["totals"]["invoices"]["count"] == 1 and body["totals"]["net"]["total_paise"] == 118000

        key = f"k{uuid.uuid4().hex[:20]}"
        note = console.post(f"/v1/admin/businesses/{eval_world.a.id}/invoices/{number}/credit-note", headers=who,
                            json={"total_paise": 59000, "reason_code": "customer_asked", "reason_text": "Half refunded on request", "idempotency_key": key})
        assert note.status_code == 201, note.text
        assert note.json()["against_number"] == number and note.json()["replayed"] is False

        after = console.get(f"/v1/admin/money/invoices?from={today}&to={today}&q={number}", headers=who).json()
        assert after["items"][0]["credit_notes"] == [note.json()["number"]] and after["items"][0]["creditable_paise"] == 59000
        notes = console.get(f"/v1/admin/money/invoices?from={today}&to={today}&kind=credit_note&limit=200", headers=who)
        assert notes.status_code == 200 and any(x["number"] == note.json()["number"] and x["against_number"] == number for x in notes.json()["items"]), notes.text

        csv = console.get(f"/v1/admin/money/invoices.csv?from={today}&to={today}", headers=who)
        assert csv.status_code == 200 and "cgst_inr" in csv.text and number in csv.text and "TEST MODE" in csv.text.splitlines()[0]
        alerts = console.get("/v1/admin/alerts", headers=who)
        assert alerts.status_code == 200, alerts.text

        shop = console.get(f"/v1/admin/money/invoices?from={today}&to={today}", headers=bearer(eval_world.a.users["owner"]))
        assert shop.status_code == 403 and shop.json()["error"]["code"] == "not_staff"
    finally:
        operator_sql.sql(f"select app.operator_remove_staff('{staff.email}')")
