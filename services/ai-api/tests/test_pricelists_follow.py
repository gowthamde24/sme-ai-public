# ruff: noqa: E501
"""998870, third review round: the price-list page and import with a quote store that follows the items.
  * current(): the version valid TODAY is read directly (a shop with two later lists and many price saves still sees today's list), and every later day shows its highest version;
  * one price, one place: a file row for a product that stands for an item is not used; the preview and the commit answer name it in kept_from_items."""

from __future__ import annotations

import datetime
import uuid
from datetime import date
from typing import Any

from pydantic import BaseModel, ConfigDict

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


def test_the_commit_answer_carries_the_kept_rows_computed_like_the_preview() -> None:
    w = World()
    w.p.linked = {P_RED: None}  # type: ignore[attr-defined]  # linked, but the item cannot be quoted now: no row is kept
    kept = [{"name": "SYNTHETIC Kanjivaram silk saree, red", "sku": "SYN-KJ-RED-01", "file_price_paise": 420000, "kept_price_paise": None}]
    assert preview(w).json()["kept_from_items"] == kept
    r = commit(w, GOOD)
    assert r.status_code in (200, 201), r.text
    assert r.json()["kept_from_items"] == kept
    assert "kept_from_items" not in w.p.created[-1], "nothing about it goes to the database"


# ---- the LIVE API's commit model, copied VERBATIM from services/ai-api/app/pricelists/models.py at commit 65fb32ff (the API that runs before this release) ----
class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CommitOut(_Strict):
    version_id: uuid.UUID
    version_no: int
    effective_from: date
    item_count: int
    content_sha256: str
    replayed: bool
# ---- end of the frozen copy ----

# the keys of app.quote_create_price_version's answer, pinned by pgTAP 518 (F3.9) on the database itself
DATABASE_ANSWER_KEYS = ("version_id", "version_no", "effective_from", "content_sha256", "item_count", "replayed")


def test_the_live_api_still_reads_the_import_answer_of_the_new_database() -> None:
    answer = {"version_id": str(uuid.uuid4()), "version_no": 7, "effective_from": "2026-12-28", "content_sha256": "0" * 64, "item_count": 12, "replayed": False}
    assert tuple(answer) == DATABASE_ANSWER_KEYS
    CommitOut.model_validate(answer)   # extra="forbid": a new key in the database answer would fail here


def test_linked_prices_reads_more_than_a_thousand_links_page_by_page() -> None:
    import httpx

    from app.pricelists.repository import PostgrestPriceListRepository

    links = [{"product_id": str(uuid.UUID(int=n + 1))} for n in range(2500)]
    rows = [{"product_id": str(uuid.UUID(int=n + 1)), "unit_price_paise": 1000 + n} for n in range(1200)]
    seen: list[dict[str, str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        params = dict(request.url.params)
        seen.append(params)
        data = links if request.url.path.endswith("/price_item_links") else rows
        offset, limit = int(params["offset"]), int(params["limit"])
        assert limit <= 1000
        return httpx.Response(200, json=data[offset : offset + limit])

    repo = PostgrestPriceListRepository("http://rest.test", "anon-key", client=httpx.Client(base_url="http://rest.test", transport=httpx.MockTransport(handler)))
    got = repo.linked_prices("t", uuid.UUID(int=0xA), uuid.UUID(int=7))
    assert len(got) == 2500 and sum(1 for v in got.values() if v is not None) == 1200
    assert len(seen) == 3 + 2   # three pages of links, two of rows
