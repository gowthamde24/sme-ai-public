# ruff: noqa: E501
"""A last page that is exactly full offers no next page (planner, 24 Dec 2026): the screens said "Nothing here yet" or "Connect WhatsApp" there, although the page before was full."""

from __future__ import annotations

import uuid
from typing import Any

import pytest

from app import paging
from app.outbox.adapter import LocalFakeAdapter
from tests.catalogue_fakes import FakeCatalogue, FakeStorage, item_row, photo_row
from tests.cn_fakes import FakeSites
from tests.cn_fakes import item_row as material_row
from tests.cp_fakes import LEDGER_STATEMENT, FakeCampaigns, call_item
from tests.cr_fakes import FakeEducation, admission_row, student_row
from tests.fakes import TENANT_A, auth, make_client
from tests.outbox_fakes import FakeOutbox, message_row
from tests.suppression_fakes import RING, FakeSuppression
from tests.test_cn_routes import site_body
from tests.test_cp_routes import LedgerDues
from tests.test_cp_routes import body as campaign_body
from tests.test_ct_customer_timeline import FakeTimeline
from tests.test_whatsapp_routes import World as WhatsApp

T = f"/v1/tenants/{TENANT_A.id}"


def _id(n: int) -> str:
    return str(uuid.UUID(int=0x9000 + n))


def _outbox(n: int, tab: bool) -> Any:
    db = FakeOutbox()
    rows = [message_row(_id(i), status="needs_approval") for i in range(n)]
    db.messages = {r["id"]: r for r in rows}
    db.filtered_rows = rows if tab else []
    return make_client(outbox=db, outbox_adapter=LocalFakeAdapter(), suppression=FakeSuppression(), key_ring=RING)[0]


def _catalogue(n: int) -> Any:
    db = FakeCatalogue()
    db.items = {_id(i): item_row(_id(i), [photo_row(_id(i), _id(500 + i))], name=f"Item {i}") for i in range(n)}
    return make_client(catalogue=db, catalogue_storage=FakeStorage())[0]


def _materials(n: int) -> Any:
    db = FakeCatalogue()
    db.items = {_id(i): material_row(uuid.UUID(_id(i)), active=True, rank=1, name=f"Item {i}") for i in range(n)}
    return make_client(catalogue=db, catalogue_storage=FakeStorage())[0]


def _sites(n: int) -> Any:
    client, _ = make_client(sites=FakeSites())
    for i in range(n):
        assert client.put(f"{T}/sites/{_id(i)}", json=site_body(name=f"Site {i}"), headers=auth("a_owner")).status_code < 300
    return client


def _campaigns(n: int) -> Any:
    client, _ = make_client(campaigns=FakeCampaigns())
    for i in range(n):
        assert client.put(f"{T}/campaigns/{_id(i)}", json=campaign_body(name=f"C{i}"), headers=auth("a_owner")).status_code < 300
    return client


def _call_list(n: int) -> Any:
    fake = FakeCampaigns()
    fake.items = {_id(i): call_item(uuid.UUID(_id(i))) for i in range(n)}
    return make_client(campaigns=fake)[0]


def _ledger(n: int) -> Any:
    class Dues(LedgerDues):
        def party_summary(self, token: str, tenant_id: uuid.UUID, as_of: Any, limit: int, after: Any, party: str | None) -> list[dict[str, Any]]:
            return ([{**LEDGER_STATEMENT, "party_kind": "company", "party_name": "Company"}] * n)[:limit]

    return make_client(dues=Dues())[0]


def _school(n: int) -> Any:
    class School(FakeEducation):
        def pending(self, token: str, tenant_id: uuid.UUID, filters: dict[str, Any], limit: int, after: Any) -> list[dict[str, Any]]:
            return (super().pending(token, tenant_id, filters, 1, after) * n)[:limit]

    fake = School()
    fake.students_rows = [student_row(_id(i)) for i in range(n)]
    fake.admissions_rows = [admission_row(_id(i)) for i in range(n)]
    return make_client(education=fake)[0]


def _chats(n: int) -> Any:
    w = WhatsApp()
    w.repo.conversations = [{"lead_id": _id(i), "last_at": f"2026-10-05T10:0{i}:00+00:00"} for i in range(n)]
    return w.client


LISTS: list[tuple[str, str, str, Any]] = [
    ("/outbox/messages", "items", "next_cursor", lambda n: _outbox(n, False)),
    ("/outbox/messages?tab=waiting", "items", "next_cursor", lambda n: _outbox(n, True)),
    ("/outbox/approvals", "items", "next_cursor", lambda n: _outbox(n, False)),
    ("/catalogue/items", "items", "next_cursor", _catalogue),
    ("/materials/items", "items", "next_cursor", _materials),
    ("/sites", "items", "next_cursor", _sites),
    ("/campaigns", "items", "next_cursor", _campaigns),
    ("/call-list", "items", "next_cursor", _call_list),
    ("/ledger/summary", "items", "next_cursor", _ledger),
    ("/institution/students", "items", "next_cursor", _school),
    ("/institution/admissions", "items", "next_cursor", _school),
    ("/institution/fees/pending", "items", "next_cursor", _school),
    ("/conversations", "conversations", "next_before", _chats),
    (f"/customers/{_id(1)}/timeline", "items", "next_before", lambda n: make_client(timeline=FakeTimeline(n))[0]),
]


@pytest.mark.parametrize(("path", "rows", "cursor", "world"), LISTS, ids=[p[0].split("/", 1)[1] for p in LISTS])
@pytest.mark.parametrize("there", [0, 1, 2, 3, 4])
def test_a_next_page_is_offered_only_when_something_is_on_it(path: str, rows: str, cursor: str, world: Any, there: int) -> None:
    r = world(there).get(f"{T}{path}{'&' if '?' in path else '?'}limit=2", headers=auth("a_owner"))
    assert r.status_code == 200, r.text
    got = r.json()
    assert len(got[rows]) == min(there, 2)
    assert (got[cursor] is not None) == (there > 2)


def test_the_database_is_never_asked_for_more_than_it_takes() -> None:
    assert [paging.ask(n, 50) for n in (1, 49, 50)] == [2, 50, 50]
    rows: list[dict[str, Any]] = [{"n": i} for i in range(50)]
    assert paging.cut(rows, 49, 50) == (rows[:49], True)
    assert paging.cut(rows[:49], 49, 50) == (rows[:49], False)
    assert paging.cut(rows, 50, 50) == (rows, True), "at the maximum nobody can know: the old rule stays"
    assert paging.cut(rows[:49], 50, 50) == (rows[:49], False)
