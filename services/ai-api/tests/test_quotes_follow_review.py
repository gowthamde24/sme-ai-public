# ruff: noqa: E501
"""998870 review fixes, the API half (the database half is pgTAP 518):
  * F1: the assistant's find_price never reads a row that follows a catalogue item or entry (from_item), the quote store is not a source for what it says;
  * a 0% line fits both tax modes: it never makes a quote mixed;
  * the privacy export carries price_item_links (a tenant table)."""

from __future__ import annotations

import uuid
from datetime import date
from types import SimpleNamespace
from typing import Any

from app.assistant.tools import Ctx, FindPriceArgs, State, find_price
from app.privacy.export_builder import WORKSPACE_TABLES
from app.quotes.builder import (
    Line,
    Pick,
    Policy,
    PriceItem,
    RequirementFacts,
    build_request,
    quote_tax_mode,
)


class Db:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str, dict[str, str]]] = []

    def rest_rows(self, what: str, path: str, params: dict[str, str]) -> list[dict[str, Any]]:
        self.calls.append((what, path, params))
        if path == "/price_list_versions":
            return [{"id": str(uuid.UUID(int=7))}]
        return []


def test_find_price_leaves_out_the_rows_that_follow_an_item() -> None:
    db = Db()
    c = Ctx(db=db, runtime=SimpleNamespace(), token="t", tenant=uuid.UUID(int=1), run_id=uuid.UUID(int=2), state=State())  # type: ignore[arg-type]
    find_price(c, FindPriceArgs(query="silk"))
    ((_, _, params),) = [x for x in db.calls if x[1] == "/price_list_items"]
    assert params["from_item"] == "is.false"


def item(pid: str, tax: int, included: bool) -> PriceItem:
    return PriceItem(pid, f"SKU-{pid}", f"Synthetic {pid}", "piece", 100000, 1, tax, (), included)


def test_a_zero_rate_line_never_makes_a_quote_mixed() -> None:
    assert quote_tax_mode([item("a", 500, True), item("b", 0, False)]) == "inclusive"
    assert quote_tax_mode([item("a", 500, False), item("b", 0, True)]) == "exclusive"
    assert quote_tax_mode([item("a", 0, True), item("b", 0, False)]) == "exclusive"
    policy = Policy(0, 0, None, 1800, 15, 5000, 2500, 30, 30, "half_up", 0, "TG")
    facts = RequirementFacts(lines=[Line(1, "kanjivaram", 2, "piece"), Line(2, "kanjivaram", 2, "piece")])
    items = {"a": item("a", 500, True), "b": item("b", 0, False)}
    request = build_request(date(2026, 10, 6), "new", facts, [Pick(1, "a", 2, "piece"), Pick(2, "b", 2, "piece")], items, policy)
    assert request["policy"]["tax_mode"] == "inclusive"


def test_the_privacy_export_carries_the_links() -> None:
    assert "price_item_links" in WORKSPACE_TABLES
