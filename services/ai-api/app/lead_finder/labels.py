"""The four words a found business gets instead of points (owner, 1 Dec 2026;
docs/contracts/find-customers-labels.md). Pure: worked out when the list is read, from what the
scoring stored and the owner's bar as it is now. No rating, review count or other Google text is
ever part of a reason."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, Literal

from app.lead_finder.decide import SKIP_BELOW

Label = Literal["strong_match", "possible_match", "check_first", "not_a_match"]
LABELS: tuple[Label, ...] = ("strong_match", "possible_match", "check_first", "not_a_match")
Warning_ = Literal["possible_competitor", "very_large", "low_stock"]
Block = Literal["no_phone", "contacted_recently", "do_not_call"]

_WARNINGS: dict[str, Warning_] = {"competitor": "possible_competitor",
                                  "very_large": "very_large", "low_stock": "low_stock"}
_BLOCKS: dict[str, Block] = {"no_phone": "no_phone", "contacted_recently": "contacted_recently",
                             "suppressed": "do_not_call"}


def warnings_of(row: Mapping[str, Any]) -> list[Warning_]:
    word = _WARNINGS.get(str(row.get("decision_reason") or ""))
    return [word] if word else []


def blocks_of(row: Mapping[str, Any]) -> list[Block]:
    found: list[Block] = []
    word = _BLOCKS.get(str(row.get("decision_reason") or ""))
    if word:
        found.append(word)
    if row.get("suppressed") and "do_not_call" not in found:
        found.append("do_not_call")
    return found


def _matched(row: Mapping[str, Any]) -> list[str]:
    stock = row.get("stock_match")
    names = stock.get("matched") if isinstance(stock, Mapping) else None
    return [str(n) for n in names][:2] if isinstance(names, list) else []


def label_of(row: Mapping[str, Any], bar: int, *, uses_stock: bool = True) -> Label:
    reason, fit = str(row.get("decision_reason") or ""), row.get("fit_score")
    if warnings_of(row):   # a possible competitor is never hidden, whatever its score
        return "check_first"
    if reason in ("not_a_buyer", "fit_low") or not isinstance(fit, int) or fit < SKIP_BELOW:
        return "not_a_match"
    has_stock = bool(_matched(row)) or not uses_stock
    return "strong_match" if fit >= bar and has_stock else "possible_match"


def reasons_of(row: Mapping[str, Any], label: Label) -> list[dict[str, Any]]:
    """The kind of buyer (our own list's name, the first part of our one-line reason) and what of
    the owner's own stock they may need."""
    if label == "not_a_match":
        return []
    found: list[dict[str, Any]] = []
    buyer = str(row.get("fit_reason") or "").split(";")[0].strip()
    if buyer and buyer != "Business":
        found.append({"code": "buyer_type", "buyer": buyer[:80]})
    items = _matched(row)
    if items:
        found.append({"code": "may_need", "items": items})
    return found
