"""The form list of the "Pick your form" step (connectors v2, docs/contracts/connectors-v2.md): only the connected Page's forms by the name the person gave them, no lead read, Owner or Admin, limited. Invented values; no network."""

# ruff: noqa: E501
from __future__ import annotations

import pytest

from app.lead_sources import meta_routes
from tests.fakes import TENANT_A, TENANT_B
from tests.test_meta_fetch_recent import setup
from tests.test_meta_leads_connect import code_of, owner
from tests.test_meta_leads_receiving import FORM_A, PAGE_A, PAGE_B

A = f"/v1/tenants/{TENANT_A.id}/lead-sources/meta"
B = f"/v1/tenants/{TENANT_B.id}/lead-sources/meta"


@pytest.fixture(autouse=True)
def _fresh_rate_window() -> None:
    meta_routes.FORM_LISTS = meta_routes.SlidingWindow(12, 600)  # type: ignore[attr-defined]


def test_the_list_names_the_connected_pages_forms_and_nothing_else() -> None:
    s = setup()
    s.world.graph.add_form(PAGE_A, "form-a-2", {"name": "Saree sale ad", "legal_content": {}})
    s.world.graph.forms[FORM_A][1]["name"] = "Diwali enquiry"
    s.world.graph.calls.clear()
    r = s.client.get(f"{A}/forms", headers=owner())
    assert r.status_code == 200, r.text
    assert r.headers["cache-control"] == "no-store"
    forms = {f["id"]: f for f in r.json()["forms"]}
    assert forms[FORM_A] == {"id": FORM_A, "name": "Diwali enquiry", "waiting": None}
    assert forms["form-a-2"]["name"] == "Saree sale ad"
    assert "form-b-1" not in forms, "another business's Page is never read"
    assert s.world.graph.calls.count("form_list") == 1 and "form_lead_refs" not in s.world.graph.calls and "lead" not in s.world.graph.calls, "no lead is read"


def test_who_may_read_it_and_not_connected_reads_nothing() -> None:
    s = setup()
    for who in ("a_sales", "a_viewer"):
        assert s.client.get(f"{A}/forms", headers=owner(who)).status_code == 403
    assert s.client.get(f"{B}/forms", headers=owner("a_owner")).status_code in (403, 404)
    s.client.post(f"{A}/disconnect", headers=owner(), json={})
    s.world.graph.calls.clear()
    r = s.client.get(f"{A}/forms", headers=owner())
    assert code_of(r) == (409, "not_connected") and "form_list" not in s.world.graph.calls
    assert PAGE_B != PAGE_A


def test_twelve_reads_in_ten_minutes_for_one_workspace() -> None:
    s = setup()
    assert [s.client.get(f"{A}/forms", headers=owner()).status_code for _ in range(12)] == [200] * 12
    r = s.client.get(f"{A}/forms", headers=owner())
    assert code_of(r) == (429, "meta_try_later") and int(r.headers["retry-after"]) > 0
