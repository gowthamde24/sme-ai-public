# ruff: noqa: E501
"""The saved GST answers of priced rows (migration 998869: gst_bps, gst_included, min_qty; null = not answered), read with the CALLER's token straight from the tables, so
the price page shows what is saved behind "More" (998870). Row-level security decides what comes back: members read catalogue items, entries and lists. No new database
function: the reads are plain PostgREST selects merged into the API answers. A data layer that cannot read them (an old fake) leaves the keys null."""

from __future__ import annotations

import uuid
from collections.abc import Callable, Iterable
from typing import Any

GST_KEYS = ("gst_bps", "gst_included", "min_qty")
LIST_GST_KEYS = ("gst_bps", "gst_included")   # a list has one GST answer for all its prices and no minimum quantity

Rows = Callable[[str, str, dict[str, str]], list[dict[str, Any]]]


def read(rows: Rows, token: str, tenant_id: uuid.UUID, table: str, ids: Iterable[str], keys: tuple[str, ...] = GST_KEYS) -> dict[str, dict[str, Any]]:
    """{id: {key: value}} for the given ids of one table (at most 200 a request)."""
    wanted = sorted({str(i) for i in ids if i})
    out: dict[str, dict[str, Any]] = {}
    for n in range(0, len(wanted), 200):
        part = wanted[n : n + 200]
        for r in rows(token, f"/{table}", {"select": "id," + ",".join(keys), "tenant_id": f"eq.{tenant_id}", "id": "in.(" + ",".join(part) + ")", "limit": str(len(part))}):
            out[str(r.get("id"))] = {k: r.get(k) for k in keys}
    return out


def blank(keys: tuple[str, ...] = GST_KEYS) -> dict[str, Any]:
    return {k: None for k in keys}
