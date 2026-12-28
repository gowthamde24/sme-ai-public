# ruff: noqa: E501
"""Shared parts of the connect checks (tests/integration/test_connect_*.py, 28 Dec 2026): a fresh shop on an app with JOBS on (as in production), a scheduler account that receives
the posts (SCHEDULER_EMAIL), and the reads through the real API and PostgREST with the Owner's own token."""

from __future__ import annotations

import secrets
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, replace
from typing import Any
from unittest import mock

import httpx
import operator_sql
from conftest import TEST_SUPPRESSION_KEY, Stack, User, bearer
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.config import Settings
from app.hardening import ratelimit
from app.main import create_app

BASE = "http://testserver"


@dataclass
class Shop:
    client: TestClient
    stack: Stack
    owner: User
    tenant: str
    scheduler: User | None = None   # the account the worker runs as (it receives the posts, and part 4 runs the IndiaMART puller with it)

    def api(self, method: str, path: str, **kw: Any) -> httpx.Response:
        r: httpx.Response = self.client.request(method, f"/v1/tenants/{self.tenant}{path}", headers=bearer(self.owner), **kw)
        return r

    def rest(self, table: str, params: dict[str, str]) -> list[dict[str, Any]]:
        r = httpx.get(f"{self.stack.rest}/{table}", headers=self.stack.headers(self.owner.token), params={"tenant_id": f"eq.{self.tenant}", **params}, timeout=15)
        assert r.status_code == 200, (table, r.text)
        return r.json()  # type: ignore[no-any-return]

    def card(self, kind: str) -> dict[str, Any]:
        r = self.api("GET", "/lead-sources/cards")
        assert r.status_code == 200, r.text
        return next(c for c in r.json()["items"] if c["kind"] == kind)

    def address(self, connected: dict[str, Any]) -> str:
        url = str(connected["connect"]["fields"][0]["value"])
        assert url.startswith(f"{BASE}/v1/lead-intake/"), url
        return url[len(BASE):]

    def arrivals(self, tag: str | None) -> list[dict[str, Any]]:
        """This shop's arrivals, oldest first; `tag` None: from every source (a portal mail is stored with its portal's own tag, e.g. justdial)."""
        params = {"select": "lead_id,message,source_tag,kind", "order": "received_at.asc"}
        if tag is not None:
            params["source_tag"] = f"eq.{tag}"
        return self.rest("lead_arrivals", params)

    def contact_of(self, lead_id: str) -> dict[str, Any]:
        """The lead's own contact (two steps: leads and contacts have more than one relationship, so PostgREST cannot embed one without a hint)."""
        (lead,) = self.rest("leads", {"select": "contact_id", "id": f"eq.{lead_id}"})
        (contact,) = self.rest("contacts", {"select": "full_name,phone", "id": f"eq.{lead['contact_id']}"})
        return contact

    def consent(self, lead_id: str) -> dict[str, Any]:
        r = self.api("GET", f"/leads/{lead_id}/consent")
        assert r.status_code == 200, r.text
        return r.json()  # type: ignore[no-any-return]

    def asks_first(self, lead_id: str) -> None:
        """Nothing claims an agreement: no channel granted, no words, no way, no evidence row."""
        got = self.consent(lead_id)
        assert got["phone"] != "granted" and got["whatsapp"] != "granted" and got["words"] is None and got["via"] is None, got
        assert not self.rest("lead_consent_evidence", {"select": "id", "lead_id": f"eq.{lead_id}"})


@contextmanager
def shop_for(stack: Stack, signup: Any, label: str, **settings_more: Any) -> Iterator[Shop]:
    scheduler = signup(f"{label}-scheduler", mfa=False)
    operator_sql.sql(f"select app.operator_register_scheduler('{scheduler.email}')")
    settings = Settings(  # type: ignore[call-arg]
        _env_file=None,
        api_env="development",
        supabase_url=stack.url,
        supabase_anon_key=stack.anon_key,
        suppression_hmac_key=SecretStr(TEST_SUPPRESSION_KEY),
        jobs="on",   # as in production; LEAD_FORM_TEMPLATES stays absent (off) until release B
        public_base_url=BASE,
        scheduler_email=scheduler.email,
        scheduler_password=SecretStr(scheduler.password),
        **settings_more,
    )
    roomy = tuple(replace(rule, limit=100_000) for rule in ratelimit.ACCOUNT_RULES)   # as conftest's client: these are tests, not people
    owner = signup(f"{label}-owner")
    try:
        with mock.patch.object(ratelimit, "ACCOUNT_RULES", roomy), TestClient(create_app(settings), headers={"x-request-id": f"integration-test-{label}"}) as client:
            created = client.post("/v1/tenants", json={"name": "Ravi's Silks", "slug": f"{label}-{uuid.uuid4().hex[:10]}"}, headers=bearer(owner))
            assert created.status_code == 200, created.text
            yield Shop(client, stack, owner, created.json()["id"], scheduler)
    finally:
        operator_sql.sql(f"select app.operator_remove_scheduler('{scheduler.email}')")


def another_shop(shop: Shop, signup: Any, label: str) -> Shop:
    """A second business on the same app (the same worker and secret store), with an Owner of its own."""
    owner = signup(f"{label}-owner2")
    created = shop.client.post("/v1/tenants", json={"name": "Lakshmi Textiles", "slug": f"{label}-{uuid.uuid4().hex[:10]}"}, headers=bearer(owner))
    assert created.status_code == 200, created.text
    return Shop(shop.client, shop.stack, owner, created.json()["id"], shop.scheduler)


def plus00() -> str:
    return "+0098" + "".join(secrets.choice("0123456789") for _ in range(7))


def connect_needs_the_tick(shop: Shop, kind: str) -> None:
    for body in ({}, {"consent_confirmed": False}):
        r = shop.api("POST", f"/lead-sources/cards/{kind}/connect", json=body)
        assert r.status_code == 422 and r.json()["error"]["code"] == "consent_required", (body, r.text)
    assert shop.card(kind)["state"] not in ("connected", "waiting")
    assert not shop.rest("lead_sources", {"select": "id", "kind": f"eq.{kind}"}), "no source was made"


def connect_with_the_tick(shop: Shop, kind: str, word: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
    r = shop.api("POST", f"/lead-sources/cards/{kind}/connect", json=body or {"consent_confirmed": True})   # exactly what the web sends
    assert r.status_code == 200, r.text
    assert shop.card(kind)["state"] in ("connected", "waiting"), "connected; 'waiting' until its first lead"
    (source,) = shop.rest("lead_sources", {"select": "consent_confirmed_by,consent_confirmed_at,consent_text_version", "kind": f"eq.{kind}"})
    assert source["consent_confirmed_by"] == str(shop.owner.id) and source["consent_confirmed_at"] is not None
    assert source["consent_text_version"] == word
    return r.json()  # type: ignore[no-any-return]
