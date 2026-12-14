"""The Leads page, read by the assistant (14 Dec 2026, the owner's Telugu question "show me some contacts from our leads page"): the newest leads of the workspace, at most 8, with a "there is more" fact, a status or
source filter, and a phone number only as its last four digits unless the owner asked for the number. Read-only; the person's own token and the workspace filter apply in the data layer (tests/test_workspace_scope)."""

# ruff: noqa: E501

from __future__ import annotations

import uuid
from types import SimpleNamespace
from typing import Any

import pytest
from pydantic import ValidationError

from app.assistant import router
from app.assistant.tools import TOOLS, Ctx, ListLeadsArgs, State, list_leads

TENANT = uuid.UUID(int=1)


class Db:
    def __init__(self, rows: list[dict[str, Any]]) -> None:
        self.rows = rows
        self.calls: list[tuple[str, str, dict[str, str]]] = []

    def rest_rows(self, what: str, path: str, params: dict[str, str]) -> list[dict[str, Any]]:
        self.calls.append((what, path, params))
        return self.rows[: int(params["limit"])]


def lead(n: int, **over: Any) -> dict[str, Any]:
    return {"id": str(uuid.UUID(int=100 + n)), "status": "new", "source": "crm_import", "created_at": f"2026-12-{10 + n:02d}T09:00:00+00:00", "updated_at": f"2026-12-{10 + n:02d}T10:00:00+00:00",
            "company": {"name": f"Company {n}"}, "contact": {"full_name": f"Person {n}", "phone": f"+91 98765 4321{n}"}, **over}


def ctx(rows: list[dict[str, Any]]) -> tuple[Ctx, Db]:
    db = Db(rows)
    return Ctx(db=db, runtime=SimpleNamespace(), token="t", tenant=TENANT, run_id=uuid.UUID(int=2), state=State()), db  # type: ignore[arg-type]


def test_it_lists_the_newest_leads_with_name_status_source_and_date_and_a_masked_phone() -> None:
    c, db = ctx([lead(n) for n in range(1, 9)])
    out = list_leads(c, ListLeadsArgs())
    assert len(out.items) == 5 and out.note == "ok"
    first = out.items[0]
    assert first.label == "Person 1 (lead)" and first.fields["status"] == "new" and first.fields["source"] == "crm_import" and first.fields["added"] == "2026-12-11"
    assert first.fields["phone"] == "…3211" and "98765" not in str(first.fields) and "98765" not in first.label, "only the last four digits"
    what, path, params = db.calls[0]
    assert "contacts!leads_tenant_id_contact_id_fkey(" in params["select"], "leads has two foreign keys to contacts: the embed names one (the data layer refused it without, on staging)"
    assert path == "/leads" and params["order"] == "created_at.desc,id.desc" and params["archived_at"] == "is.null" and params["limit"] == "6", "one more is read to know there is more"
    assert out.facts and out.facts[0][0] == "more_leads_exist"


def test_no_more_fact_when_everything_fits_and_a_number_only_when_asked() -> None:
    c, _ = ctx([lead(1), lead(2)])
    out = list_leads(c, ListLeadsArgs(limit=5, with_numbers=True))
    assert out.facts == () and str(out.items[0].fields["phone"]).startswith("+91 98765")
    c2, _ = ctx([lead(1)])
    assert list_leads(c2, ListLeadsArgs()).items[0].fields["phone"] == "…3211"


def test_filters_are_closed_words_and_a_person_without_a_contact_shows_the_company() -> None:
    c, db = ctx([lead(1, contact=None)])
    out = list_leads(c, ListLeadsArgs(status="contacted", source="pasted_list"))
    assert out.items[0].label == "Company 1 (lead)" and "phone" not in out.items[0].fields
    assert db.calls[0][2]["status"] == "eq.contacted" and db.calls[0][2]["source"] == "eq.pasted_list"
    for bad in ({"status": "x; drop"}, {"source": "A B"}, {"limit": 9}, {"limit": 0}, {"surprise": 1}):
        with pytest.raises(ValidationError):
            ListLeadsArgs(**bad)


def test_an_empty_page_says_so_in_a_closed_note() -> None:
    c, _ = ctx([])
    out = list_leads(c, ListLeadsArgs())
    assert out.items == () and out.note == "no_leads"


def test_the_tool_is_read_only_and_always_offered() -> None:
    tool = next(t for t in TOOLS if t.name == "list_leads")
    assert tool.action is False and "list_leads" in router.CORE
