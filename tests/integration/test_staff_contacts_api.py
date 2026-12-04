"""The "Talk to us" messages against the real local stack (1 Dec 2026): what the public form stores is what staff read, in the keys and sizes the staff screen reads
(apps/web/lib/staff/contacts.ts). A real staff session (second factor); finance staff and a business's Owner are refused. All data is synthetic: reserved phone range and example.test."""

# ruff: noqa: E501, S608

from __future__ import annotations

import json
import os
import re
import uuid
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path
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

KEYS = {"reference", "name", "phone", "email", "business_kind", "good_time", "sells", "call_ok", "terms_version", "created_at"}


@pytest.fixture
def console(stack: Stack) -> Iterator[TestClient]:
    settings = Settings(_env_file=None, api_env="development", supabase_url=stack.url, supabase_anon_key=stack.anon_key,  # type: ignore[call-arg]
                        suppression_hmac_key=SecretStr(TEST_SUPPRESSION_KEY), admin_console=True, contact_form=True, captcha_provider="none")
    roomy = tuple(replace(rule, limit=100_000) for rule in ratelimit.ACCOUNT_RULES)
    with mock.patch.object(ratelimit, "ACCOUNT_RULES", roomy), TestClient(create_app(settings), headers={"x-request-id": "integration-test-0003"}) as client:
        yield client


def test_what_the_form_stores_is_what_staff_read(console: TestClient, signup: Any, eval_world: Any) -> None:
    versions = console.get("/v1/privacy/notice")
    assert versions.status_code == 200, versions.text
    seen = {"consent": True, "terms_version": versions.json()["terms_version"], "notice_version": versions.json()["privacy_version"]}
    mail = f"visitor-{uuid.uuid4().hex[:10]}@example.test"
    phone = f"+00 {uuid.uuid4().int % 10**10:010d}"
    full = console.post("/v1/public/contact", json={**seen, "name": "N" * 120, "phone": phone, "business_kind": "k" * 80, "good_time": "g" * 80, "sells": "s" * 300, "call_ok": True})
    assert full.status_code == 201, full.text
    bare = console.post("/v1/public/contact", json={**seen, "name": "Made-up Visitor", "email": mail, "call_ok": True})
    assert bare.status_code == 201, bare.text

    support, finance = signup("support-staff"), signup("finance-staff")
    operator_sql.sql(f"select app.operator_register_staff('{support.email}', 'Sam Support', 'support')")
    operator_sql.sql(f"select app.operator_register_staff('{finance.email}', 'Fay Finance', 'finance')")
    try:
        got = console.get("/v1/admin/contact-requests?limit=100", headers=bearer(support))
        assert got.status_code == 200, got.text
        items = got.json()["items"]
        assert set(got.json()) == {"items"} and len(items) <= 100
        by_ref = {x["reference"]: x for x in items}
        a, b = by_ref[full.json()["reference"]], by_ref[bare.json()["reference"]]
        assert set(a) == KEYS and set(b) == KEYS
        assert a["phone"] == phone and a["email"] is None and a["call_ok"] is True and len(a["sells"]) == 300
        # "call me" means nothing without a number
        assert b["phone"] is None and b["email"] == mail and b["call_ok"] is False and b["business_kind"] is None and b["good_time"] is None and b["sells"] is None
        for row in (a, b):
            assert re.fullmatch(r"\d{4}-\d{2}-\d{2}T[0-9:.+\-]{1,29}", row["created_at"]), row["created_at"]
        # newest first
        assert [x["reference"] for x in items].index(b["reference"]) < [x["reference"] for x in items].index(a["reference"])
        if os.environ.get("CONTACTS_ANSWER_OUT"):   # opt-in: the real answer (these two synthetic rows only) for a check of the web's reader
            Path(os.environ["CONTACTS_ANSWER_OUT"]).write_text(json.dumps({"items": [b, a]}))

        assert console.get("/v1/admin/contact-requests", headers=bearer(finance)).status_code == 403
        shop = console.get("/v1/admin/contact-requests", headers=bearer(eval_world.a.users["owner"]))
        assert shop.status_code == 403 and shop.json()["error"]["code"] == "not_staff"
        assert console.get("/v1/admin/contact-requests").status_code == 401
    finally:
        operator_sql.sql(f"select app.operator_remove_staff('{support.email}')")
        operator_sql.sql(f"select app.operator_remove_staff('{finance.email}')")
        operator_sql.sql(f"delete from privacy.contact_requests where reference in ('{full.json()['reference']}', '{bare.json()['reference']}')")
