# ruff: noqa: E501
"""998870, third review round: the price-list page and import with a quote store that follows the items.
  * current(): the version valid TODAY is read directly (a shop with two later lists and many price saves still sees today's list), and every later day shows its highest version;
  * one price, one place: a file row for a product that stands for an item is not used; the preview and the commit answer name it in kept_from_items."""

from __future__ import annotations

import datetime
import uuid
from typing import Any

from tests.fakes import TENANT_A, auth
from tests.pricelists_fakes import P_RED
from tests.test_pricelists_routes import GOOD, World, commit, preview


def version(no: int, day: datetime.date, items: int = 3) -> dict[str, Any]:
    return {"id": str(uuid.UUID(int=no)), "version_no": no, "effective_from": day.isoformat(), "item_count": items, "created_at": "2026-12-28T10:00:00+00:00"}


def test_todays_list_is_found_after_many_price_saves_with_two_later_lists() -> None:
    w = World()
    today = datetime.datetime.now(datetime.UTC).date()
    d1, d2 = today + datetime.timedelta(days=11), today + datetime.timedelta(days=30)
    rows = [version(1, today - datetime.timedelta(days=40)), version(2, d1), version(3, d2)]
    no = 3
    for _ in range(13):   # each price save writes a copy of today's version and of each later list
        rows += [version(no + 1, today), version(no + 2, d1), version(no + 3, d2)]
        no += 3
    w.p.stored_versions = sorted(rows, key=lambda v: (v["effective_from"], v["version_no"]), reverse=True)  # type: ignore[attr-defined]
    w.p.stored_rows = [{"sku": "SYN-1", "name": "Saree", "sale_unit": "piece", "unit_price_paise": 420000, "minimum_order_quantity": 1, "tax_bps": 500}]  # type: ignore[attr-defined]
    body = w.client.get(f"/v1/tenants/{TENANT_A.id}/price-lists/current", headers=auth("a_owner")).json()
    assert body["current"] is not None and body["current"]["version_no"] == 40 and body["current"]["effective_from"] == today.isoformat()
    assert body["upcoming"]["version_no"] == 41 and body["upcoming"]["effective_from"] == d1.isoformat()
    assert [(v["effective_from"], v["version_no"]) for v in body["later"]] == [(d1.isoformat(), 41), (d2.isoformat(), 42)]


def test_the_preview_names_the_rows_the_items_own_prices_keep() -> None:
    w = World()
    w.p.linked = {P_RED: 500000}  # type: ignore[attr-defined]
    r = preview(w)
    assert r.status_code == 200, r.text
    assert r.json()["kept_from_items"] == [{"name": "SYNTHETIC Kanjivaram silk saree, red", "sku": "SYN-KJ-RED-01", "file_price_paise": 420000, "kept_price_paise": 500000}]


def test_the_commit_answer_carries_the_kept_rows() -> None:
    w = World()
    kept = [{"name": "SYNTHETIC Kanjivaram silk saree, red", "sku": "SYN-KJ-RED-01", "file_price_paise": 420000, "kept_price_paise": None}]
    w.p.kept = kept  # type: ignore[attr-defined]
    r = commit(w, GOOD)
    assert r.status_code in (200, 201), r.text
    assert r.json()["kept_from_items"] == kept
