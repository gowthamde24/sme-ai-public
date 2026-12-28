# ruff: noqa: E501
"""The price page reads the saved GST answers (998870): every catalogue item (list and one item), every "What you sell" entry and every list the shop made carries
gst_bps, gst_included and min_qty (a list: gst_bps and gst_included only), null = not answered. Read with the caller's token straight from the tables (no new database
function); the rights are the reads' own (every member). A built-in list gets none (its prices carry their own answers where they are edited)."""

from __future__ import annotations

import uuid
from typing import Any

from app.jobs.wiring import JobsRuntime
from tests.fakes import TENANT_A, auth, make_client
from tests.test_catalogue_routes import BASE as CATALOGUE
from tests.test_catalogue_routes import I1, World
from tests.test_jobs_sell_routes import FakeSell
from tests.test_sell_lists_routes import FakeLists

E1, E2 = str(uuid.UUID(int=0xE1)), str(uuid.UUID(int=0xE2))
L1, B1 = str(uuid.UUID(int=0x11)), str(uuid.UUID(int=0xB1))


class Reads:
    def __init__(self, rows: dict[str, dict[str, Any]]) -> None:
        self.data, self.asked = rows, []  # type: ignore[var-annotated]

    def __call__(self, token: str, path: str, params: dict[str, str]) -> list[dict[str, Any]]:
        self.asked.append((token, path, params))
        ids = params["id"][len("in.(") : -1].split(",")
        return [{"id": i, **self.data[i]} for i in ids if i in self.data]


def test_the_catalogue_list_and_an_item_carry_the_saved_gst_answers() -> None:
    w = World()
    reads = Reads({I1: {"gst_bps": 500, "gst_included": True, "min_qty": 2}})
    w.db.rows = reads  # type: ignore[attr-defined]
    listed = w.client.get(f"{CATALOGUE}/items", headers=auth("a_viewer"))
    assert listed.status_code == 200, listed.text
    assert {k: listed.json()["items"][0][k] for k in ("gst_bps", "gst_included", "min_qty")} == {"gst_bps": 500, "gst_included": True, "min_qty": 2}
    one = w.client.get(f"{CATALOGUE}/items/{I1}", headers=auth("a_sales")).json()
    assert (one["gst_bps"], one["gst_included"], one["min_qty"]) == (500, True, 2)
    token, path, params = reads.asked[0]
    assert path == "/catalogue_items" and params["tenant_id"] == f"eq.{TENANT_A.id}" and params["select"] == "id,gst_bps,gst_included,min_qty"


def test_an_unanswered_item_reads_null() -> None:
    w = World()
    w.db.rows = Reads({})  # type: ignore[attr-defined]
    one = w.client.get(f"{CATALOGUE}/items/{I1}", headers=auth("a_owner")).json()
    assert (one["gst_bps"], one["gst_included"], one["min_qty"]) == (None, None, None)


class Entries(FakeSell):
    def list(self, token: str, tenant_id: uuid.UUID, style: str, limit: int, cursor: str | None) -> dict[str, Any]:
        return {"style": style, "items": [{"id": E1, "name": "Blouse stitching", "price_paise": 50000}, {"id": E2, "name": "Fall", "price_paise": 20000}], "next_cursor": None}


def test_the_entries_carry_the_saved_gst_answers_and_null_when_unanswered(monkeypatch: Any) -> None:
    store = Entries()
    store.rows = Reads({E1: {"gst_bps": 0, "gst_included": None, "min_qty": 1}})  # type: ignore[attr-defined]
    client, _ = make_client(jobs=JobsRuntime(sell=store))
    r = client.get(f"/v1/tenants/{TENANT_A.id}/what-you-sell?style=services", headers=auth("a_viewer"))
    assert r.status_code == 200, r.text
    got = {i["id"]: (i["gst_bps"], i["gst_included"], i["min_qty"]) for i in r.json()["items"]}
    assert got == {E1: (0, None, 1), E2: (None, None, None)}


class Lists(FakeLists):
    def lists(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        return {"lists": [{"id": L1, "name": "Rates"}, {"id": B1, "name": "Quote price list", "builtin": "quote"}]}


def test_a_list_the_shop_made_carries_its_gst_answer_a_builtin_none() -> None:
    repo = Lists()
    repo.table_rows = Reads({L1: {"gst_bps": 1800, "gst_included": False}})  # type: ignore[attr-defined]
    client, _ = make_client(sell_lists=repo)
    body = client.get(f"/v1/tenants/{TENANT_A.id}/lists", headers=auth("a_sales")).json()
    mine, builtin = body["lists"]
    assert (mine["gst_bps"], mine["gst_included"]) == (1800, False) and "min_qty" not in mine
    assert "gst_bps" not in builtin
    one = client.get(f"/v1/tenants/{TENANT_A.id}/lists/{L1}", headers=auth("a_viewer")).json()
    assert (one["gst_bps"], one["gst_included"]) == (1800, False)
