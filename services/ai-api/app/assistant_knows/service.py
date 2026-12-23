"""What the assistant knows, for the guided setup. Pure: no I/O.

hours, sells and prices come ONLY from the built fact pack (app.telephony.fact_pack.build of the call's own pack), so the screen never claims a fact the call does not have. name_town and address_map come from the business
profile, never_promise and call_back from Talk training; a source that could not be read is passed as None and its items are known=false with no summary (only the pack is required)."""

# ruff: noqa: E501

from __future__ import annotations

import re
from collections.abc import Mapping
from datetime import datetime
from typing import Any, Literal

from app.assistant_knows.models import (
    SUMMARY_MAX,
    AddressMapData,
    CallBackData,
    CountData,
    DaysHoursData,
    ItemData,
    Key,
    KnowsItem,
    KnowsOut,
    NameTownData,
    RangeData,
    Reason,
    WeeklyHoursData,
)
from app.talk_training import follow_up
from app.telephony import fact_pack

KEYS: tuple[Key, ...] = ("name_town", "address_map", "hours", "sells", "prices", "never_promise", "call_back")
_RANGE = re.compile(r"\bfrom Rs [\d,]+(?:\.\d+)? up to Rs [\d,]+(?:\.\d+)?", re.IGNORECASE)   # the range line of migration 998670 ("from Rs 500 up to Rs 1,00,000")
_HOURS_PREFIX = "Business hours (India time): "
_LINK = re.compile(r"https?://|www\.|maps\.app|goo\.gl", re.IGNORECASE)
MAP_KEY = "maps_url"   # the field agreed with the web (22 Dec 2026, maps link PR): map_set lights up once the profile read returns it


def short(text: object) -> str | None:
    """One line, at most 80 characters (79 + "…"); None when empty."""
    words = " ".join(str(text or "").split())
    if not words:
        return None
    return words if len(words) <= SUMMARY_MAX else words[: SUMMARY_MAX - 1].rstrip() + "…"


def _n(count: int, one: str, many: str) -> str:
    return f"{count} {one if count == 1 else many}"


def _rows(raw: Mapping[str, Any], key: str) -> list[dict[str, Any]]:
    value = raw.get(key)
    return [r for r in value if isinstance(r, dict)] if isinstance(value, list) else []


def _note_lines(raw: Mapping[str, Any]) -> list[str]:
    notes = fact_pack.strip_amounts(str(raw.get("notes") or "")).strip()   # as the builder reads them
    return [" ".join(line.split()) for line in notes.splitlines() if line.strip()]


def _hhmm(minute: int) -> str:
    return f"{minute // 60:02d}:{minute % 60:02d}"


def _weekly(raw: Mapping[str, Any]) -> tuple[list[int], int, int] | None:
    """The raw pack's weekly hours as the builder reads them (days 1..7, from and to minutes)."""
    hours = raw.get("hours")
    try:
        days = sorted({int(d) for d in hours.get("days") or [] if 1 <= int(d) <= 7}) if isinstance(hours, dict) else []
        return (days, int(hours.get("from_minute") or 0), int(hours.get("to_minute") or 0)) if days and isinstance(hours, dict) else None
    except (TypeError, ValueError):
        return None


def _rupees(paise: int) -> int | float:
    return paise // 100 if paise % 100 == 0 else paise / 100


def _first_range(raw: Mapping[str, Any]) -> RangeData | None:
    """The first range of the raw pack that the builder accepts (a name, from > 0, up to >= from): the builder puts ranges first."""
    for row in _rows(raw, "price_ranges"):
        try:
            low, high = int(row["from_paise"]), int(row["up_to_paise"])
        except (KeyError, TypeError, ValueError):
            continue
        if " ".join(str(row.get("name") or "").split()) and 0 < low <= high:
            return RangeData(from_rupees=_rupees(low), up_to_rupees=_rupees(high))
    return None


def _item(key: Key, known: bool, summary: str | None, data: ItemData | None = None, *, data_when_unknown: bool = False) -> KnowsItem:
    """`data_when_unknown`: keep `data` on an item that is not known (only name_town: the name is known, the town is not)."""
    if summary is not None and (_LINK.search(summary) or (key != "prices" and fact_pack.all_amounts_paise(summary))):
        summary = None   # never a link, never an amount (a price range under "prices" is the one exception)
    return KnowsItem(key=key, known=known, summary=summary if known else None, data=data if known or data_when_unknown else None)


def _from_pack(raw: Mapping[str, Any], now: datetime | None) -> tuple[dict[Key, KnowsItem], bool]:
    pack = fact_pack.build(dict(raw), now=now)
    facts = [(f["kind"], f["text"]) for f in pack.facts]
    weekly_lines = [t for k, t in facts if k == "hours" and t.startswith(_HOURS_PREFIX)]
    weekly = _weekly(raw)
    hours_summary: str | None = None
    hours_data: DaysHoursData | WeeklyHoursData | None = None
    shop_week = raw.get("hours", {}).get("weekly") if isinstance(raw.get("hours"), dict) else None
    if weekly_lines:
        hours_summary = weekly_lines[0][len(_HOURS_PREFIX):].split(". Right now it is", 1)[0].strip()
        if isinstance(shop_week, dict):   # the shop's own per-day hours (998650): the pack's line already names the closed days; the data is the week itself
            try:
                hours_data = WeeklyHoursData.model_validate({d: shop_week.get(d) for d in ("mon", "tue", "wed", "thu", "fri", "sat", "sun")})
            except ValueError:
                hours_data = None
        elif weekly is not None:
            days, start, end = weekly
            closed = [day for i, day in enumerate(fact_pack.DAYS, start=1) if i not in days]
            if closed and len(with_closed := f"{hours_summary}; closed on {', '.join(closed)}") <= SUMMARY_MAX:
                hours_summary = with_closed
            hours_data = DaysHoursData.model_validate({"days": days, "from": _hhmm(start), "to": _hhmm(end)})
    prices = [t for k, t in facts if k == "price" and not t.startswith("Price ranges")]   # (998670 says the range instruction once, as a price fact of its own: not a price)
    ranges = [m.group(0) for t in prices if (m := _RANGE.search(t))]
    first_range = _first_range(raw) if ranges else None
    not_ranges = len(prices) - len(ranges)   # exact prices AND open-top lines ("X: from Rs 700"): counted, never said
    # what the call can name: the catalogue and list items, or the priced rows (exact, ranges, open-top), whichever is larger (a list with only prices still sells something)
    sells = max(len([1 for k, _ in facts if k in ("catalogue", "item")]), len(_rows(raw, "catalogue")) + len(_rows(raw, "items")), len(prices))
    notes_fit = len([1 for k, _ in facts if k == "notes"]) >= len(_note_lines(raw))
    return {
        "hours": _item("hours", bool(weekly_lines), short(hours_summary), hours_data),   # only holiday dates and no weekly hours: not known
        "sells": _item("sells", sells > 0, _n(sells, "item", "items"), CountData(count=sells)),
        "prices": _item("prices", bool(prices), ranges[0] if ranges else _n(not_ranges, "price", "prices"), first_range or CountData(count=not_ranges)),
    }, notes_fit


def _from_profile(profile: Mapping[str, Any] | None) -> dict[Key, KnowsItem]:
    if not isinstance(profile, Mapping):
        return {"name_town": _item("name_town", False, None), "address_map": _item("address_map", False, None)}
    name, town, address = (short(profile.get(k)) for k in ("name", "city", "address_line"))
    full_name = " ".join(str(profile.get("name") or "").split())
    full_town = " ".join(str(profile.get("city") or "").split()) or None
    return {
        # a name with no town: still not known, but its data says the name ({"name": ..., "town": null}) so the setup asks only for the town (22 Dec 2026)
        "name_town": _item("name_town", bool(town), short(f"{name}, {town}") if name and town else town, NameTownData(name=full_name, town=full_town) if full_name else None, data_when_unknown=bool(full_name)),
        "address_map": _item("address_map", bool(address), address, AddressMapData(address_set=True, map_set=bool(profile.get(MAP_KEY)))),   # the street line only, never the maps link
    }


def _from_training(row: Mapping[str, Any] | None, read_ok: bool, pack_id: str | None = None) -> dict[Key, KnowsItem]:
    if not read_ok:
        return {"never_promise": _item("never_promise", False, None), "call_back": _item("call_back", False, None)}
    doc = row.get("doc") if isinstance(row, Mapping) and isinstance(row.get("doc"), Mapping) else None
    # what a CALL enforces: GuardedTts gets (training or {}).get("never_say") and talk_training_for_call answers None when nothing is saved, so a real call has NO never-say list until one is saved (the defaults
    # are only the practice screen's draft): nothing saved -> not known
    never = [p for p in (doc.get("never_say") if doc is not None else None) or [] if isinstance(p, str) and p.strip()]
    chosen = follow_up.effective(doc or {}, pack_id, "answer_calls")   # the business type's default when nothing is chosen (packages/packs/follow_up.json), as calls use it
    # owner decision 22 Dec 2026: who calls back is never "missing": the default ("our team calls back") is a valid answer, and a person calls back only when the customer asks for one
    choice: Literal["team", "owner", "name"] = "owner" if chosen.value == "owner" else "name" if chosen.value == "name" else "team"
    return {
        "never_promise": _item("never_promise", bool(never), _n(len(never), "thing", "things"), CountData(count=len(never))),
        "call_back": _item("call_back", True, short(chosen.label), CallBackData(name=chosen.label if choice == "name" else None, choice=choice, saved=chosen.saved)),
    }


def derive(raw: Mapping[str, Any] | None, profile: Mapping[str, Any] | None, training: Mapping[str, Any] | None, *, training_ok: bool = True, now: datetime | None = None, pack_id: str | None = None) -> KnowsOut:
    """`raw`: the call's pack (the caller's store orders are dropped first: nothing about a customer); `profile`: the business profile, or None when it could not be read; `training`: the Talk training row (None =
    nothing saved yet) and `training_ok` False when it could not be read."""
    pack_raw = {k: v for k, v in raw.items() if k != "orders"} if isinstance(raw, Mapping) else {}
    items, notes_fit = _from_pack(pack_raw, now)
    items |= _from_profile(profile)
    items |= _from_training(training, training_ok, pack_id)
    return KnowsOut(available=True, reason=None, items=[items[k] for k in KEYS], notes_fit=notes_fit)


def not_available(reason: Reason) -> KnowsOut:
    return KnowsOut(available=False, reason=reason, items=[], notes_fit=False)
