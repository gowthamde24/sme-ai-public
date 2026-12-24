# ruff: noqa: E501
"""Guided setup, "What your assistant knows / what is missing": always the same 7 keys in order; hours, sells and prices only from the call's own fact pack (fact_pack.build), name/town and address from the business
profile, never-promise and call-back from Talk training. No exact amount, no link, no customer data. Who may read (Owner, Admin; Sales and Viewers 403, another workspace 404, signed-out 401) and failures per source.
Made-up business data only."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

import pytest

from app.assistant_knows import service
from app.telephony import fact_pack
from app.tenancy.repository import Forbidden, TokenRejected, UpstreamError
from tests.fakes import TENANT_A, TENANT_B, auth, make_client

IST = ZoneInfo("Asia/Kolkata")
TUE_11 = datetime(2026, 11, 3, 11, 0, tzinfo=IST)
PATH = f"/v1/tenants/{TENANT_A.id}/ai-assistant/knows"
KEYS = ["name_town", "address_map", "hours", "sells", "prices", "never_promise", "call_back"]
PACK: dict[str, Any] = {
    "business_type": "Saree shop",
    "hours": {"weekly": {d: {"open": "09:00", "close": "19:00"} for d in ("mon", "tue", "wed", "thu", "fri", "sat")} | {"sun": None}},
    "holidays": ["2026-11-14"],
    "prices": [{"name": "Kanchi Pattu saree", "unit": "piece", "paise": 125000, "moq": 1, "tax_bps": 500}, {"name": "Cotton dupatta", "unit": "piece", "paise": 45000, "moq": 10, "tax_bps": 0}],
    "catalogue": [{"name": "Bridal Red Kanchi", "fabric": "kanchi_pattu", "colours": ["red", "gold"], "occasions": ["wedding"], "stock": "few_left"}],
    "items": [{"name": "Silk blouse", "category": "Blouses", "availability": "in stock", "description": "Ready in two days."}],
    "faqs": [{"q": "Do you deliver?", "a": "Yes, in the city, within two days."}],
    "notes": "We sell sarees and dupattas.\nAlterations are free.",
}
PROFILE: dict[str, Any] = {"name": "Sri Example Silks", "city": "Dharmavaram", "address_line": "12 Example Bazaar Road, near the old clock tower", "area": "Market", "pincode": "500001", "phone": None}
TRAINING: dict[str, Any] = {"doc": {"never_say": ["guaranteed", "free delivery", "best price"], "follow_up_with": {"value": "name", "name": "Ravi"}}}


def items(out: Any) -> dict[str, Any]:
    return {i.key: i for i in out.items}


def with_range(monkeypatch: pytest.MonkeyPatch) -> None:
    """The open range PR (migration 998670) as it will be: a raw price_ranges row and a range line in the built pack, first among the prices."""
    real = fact_pack.build

    def build(raw: Any, *, now: Any = None) -> fact_pack.FactPack:
        pack = real(raw, now=now)
        line = {"kind": "price", "text": "Bridal saree: from Rs 500 up to Rs 1,00,000 (a price range: say both amounts; it depends on the piece, so never name one of them as the price)"}
        return fact_pack.FactPack((line, *pack.facts), pack.allowed_paise | {50000, 10000000}, pack.tokens, pack.allowed_percents)

    monkeypatch.setattr(fact_pack, "build", build)


class FakeKnows:
    def __init__(self, raw: Any = None, error: Exception | None = None) -> None:
        self.raw, self.error = raw, error
        self.calls: list[tuple[str, uuid.UUID]] = []

    def fact_pack(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        self.calls.append((token, tenant_id))
        if self.error is not None:
            raise self.error
        return self.raw  # type: ignore[no-any-return]


class FakeWorkspace:
    def __init__(self, row: Any = None, error: Exception | None = None) -> None:
        self.row, self.error = row, error
        self.calls: list[tuple[str, uuid.UUID]] = []

    def business(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        self.calls.append((token, tenant_id))
        if self.error is not None:
            raise self.error
        return dict(self.row)


class FakeTraining:
    def __init__(self, row: Any = None, error: Exception | None = None) -> None:
        self.row, self.error = row, error
        self.calls: list[tuple[str, uuid.UUID]] = []

    def get(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any] | None:
        self.calls.append((token, tenant_id))
        if self.error is not None:
            raise self.error
        return self.row  # type: ignore[no-any-return]


# ============================================================================ the 7 items
def test_a_full_workspace_lights_every_item_in_the_agreed_order(monkeypatch: pytest.MonkeyPatch) -> None:
    with_range(monkeypatch)
    out = service.derive(PACK, PROFILE, TRAINING, now=TUE_11)
    a = items(out)
    assert out.available is True and out.reason is None and [i.key for i in out.items] == KEYS and out.notes_fit is True
    assert all(i.known for i in out.items)
    assert a["name_town"].summary == "Sri Example Silks, Dharmavaram" and a["name_town"].data.model_dump() == {"name": "Sri Example Silks", "town": "Dharmavaram"}
    assert a["address_map"].summary == "12 Example Bazaar Road, near the old clock tower" and a["address_map"].data.model_dump() == {"address_set": True, "map_set": False}
    assert a["hours"].summary == "Monday to Saturday, 9:00 to 19:00; closed on Sunday"
    assert a["hours"].data.model_dump(by_alias=True) == PACK["hours"]["weekly"]
    assert a["sells"].summary == "3 items" and a["sells"].data.model_dump() == {"count": 3}   # 2 catalogue/item facts, 3 priced rows (2 exact + 1 range): the larger
    assert a["prices"].summary == "from Rs 500 up to Rs 1,00,000"   # just the range, no item name
    assert a["never_promise"].summary == "3 things" and a["never_promise"].data.model_dump() == {"count": 3}
    assert a["call_back"].summary == "Ravi" and a["call_back"].data.model_dump() == {"name": "Ravi", "choice": "name", "saved": True}


def test_the_range_data_comes_from_the_raw_price_ranges_key(monkeypatch: pytest.MonkeyPatch) -> None:
    with_range(monkeypatch)
    raw = dict(PACK, price_ranges=[{"name": "", "from_paise": 1, "up_to_paise": 2}, {"name": "Bridal saree", "from_paise": 50000, "up_to_paise": 10000000}])
    assert items(service.derive(raw, PROFILE, TRAINING, now=TUE_11))["prices"].data.model_dump() == {"from_rupees": 500, "up_to_rupees": 100000}


def test_exact_prices_are_counted_never_said() -> None:
    a = items(service.derive(PACK, PROFILE, TRAINING, now=TUE_11))
    assert a["prices"].known is True and a["prices"].summary == "2 prices" and a["prices"].data.model_dump() == {"count": 2}
    for item in service.derive(PACK, PROFILE, TRAINING, now=TUE_11).items:
        assert item.summary is None or not fact_pack.all_amounts_paise(item.summary), item.key
        assert "1,250" not in item.model_dump_json() and "450" not in item.model_dump_json()


def test_summaries_are_short_and_carry_no_link_or_amount() -> None:
    profile = dict(PROFILE, name="A" * 70, address_line="https://maps.example/xyz")
    a = items(service.derive(PACK, profile, TRAINING, now=TUE_11))
    assert a["name_town"].summary is not None and len(a["name_town"].summary) == 80 and a["name_town"].summary.endswith("…")
    assert a["address_map"].known is True and a["address_map"].summary is None   # a link is never a summary
    priced = items(service.derive(PACK, dict(PROFILE, address_line="Shop 5, rent Rs 2000 lane"), TRAINING, now=TUE_11))
    assert priced["address_map"].summary is None
    assert service.short("x" * 81) == "x" * 79 + "…" and service.short("  ") is None


def test_holidays_only_is_not_known_hours() -> None:
    a = items(service.derive({"holidays": ["2026-11-14"]}, PROFILE, TRAINING, now=TUE_11))
    assert a["hours"].known is False and a["hours"].summary is None and a["hours"].data is None


def test_an_empty_pack_and_nothing_saved() -> None:
    out = service.derive({}, {"name": "Sri Example Silks", "city": None, "address_line": None}, None, now=TUE_11)
    a = items(out)
    assert [i.key for i in out.items] == KEYS and out.notes_fit is True
    assert {k: a[k].known for k in KEYS} == {"name_town": False, "address_map": False, "hours": False, "sells": False, "prices": False, "never_promise": False, "call_back": True}   # call_back: the default ("our team" / "owner") is a valid answer (owner, 22 Dec 2026)
    # a name alone, no town: not known, no summary, but the data says the name so the setup asks only for the town
    assert a["name_town"].summary is None and a["name_town"].data is not None and a["name_town"].data.model_dump() == {"name": "Sri Example Silks", "town": None}
    assert a["never_promise"].summary is None   # nothing saved: a real call has no never-say list (the defaults are only the practice draft)
    assert all(a[k].summary is None and a[k].data is None for k in KEYS if not a[k].known and k != "name_town")
    no_name = items(service.derive({}, {"name": None, "city": None, "address_line": None}, None, now=TUE_11))
    assert no_name["name_town"].known is False and no_name["name_town"].data is None, "nothing known: no data"


@pytest.mark.parametrize(("follow", "choice", "saved", "summary"), [(None, "owner", False, "owner"), ({"value": "team"}, "team", True, "team"), ({"value": "owner"}, "owner", True, "owner"), ({"value": "name", "name": "Ravi"}, "name", True, "Ravi")])
def test_call_back_is_always_known_with_its_choice(follow: Any, choice: str, saved: bool, summary: str) -> None:
    """Owner decision 22 Dec 2026: who calls back is never missing; the default is a valid answer. The data carries the choice so the web words it in its own language."""
    doc: dict[str, Any] = {"never_say": []} | ({"follow_up_with": follow} if follow else {})
    a = items(service.derive(PACK, PROFILE, {"doc": doc}, now=TUE_11))
    assert a["call_back"].known is True and a["call_back"].summary == summary
    assert a["call_back"].data is not None and a["call_back"].data.model_dump() == {"name": summary if choice == "name" else None, "choice": choice, "saved": saved}, "data.name is only ever a typed name, never the English 'owner' / 'team'"
    assert a["never_promise"].known is False and a["never_promise"].summary is None


def test_sells_uses_the_raw_count_when_the_pack_cut_items() -> None:
    raw = dict(PACK, catalogue=[{"name": f"Saree {n}", "fabric": "silk", "stock": "in_stock", "colours": ["red", "gold", "green"], "occasions": ["wedding", "festival"]} for n in range(40)])
    built = [f for f in fact_pack.build(raw, now=TUE_11).facts if f["kind"] in ("catalogue", "item")]
    assert len(built) < 41
    assert items(service.derive(raw, PROFILE, TRAINING, now=TUE_11))["sells"].summary == "41 items"


def test_notes_that_do_not_fit_and_no_customer_order() -> None:
    raw = dict(PACK, notes="\n".join("A long note line about the shop. " * 8 for _ in range(30)))
    assert service.derive(raw, PROFILE, TRAINING, now=TUE_11).notes_fit is False
    assert service.derive(dict(PACK, orders=[{"number": "1001"}]), PROFILE, TRAINING, now=TUE_11) == service.derive(PACK, PROFILE, TRAINING, now=TUE_11)


# ============================================================================ the route
def world(pack: Any = PACK, *, pack_error: Exception | None = None, profile: Any = PROFILE, profile_error: Exception | None = None, training: Any = TRAINING, training_error: Exception | None = None) -> tuple[Any, FakeKnows, FakeWorkspace, FakeTraining]:
    k, w, t = FakeKnows(pack, pack_error), FakeWorkspace(profile, profile_error), FakeTraining(training, training_error)
    client, _ = make_client(assistant_knows=k, workspace=w, talk_training=t)
    return client, k, w, t


def test_the_owner_and_an_admin_read_with_their_own_token() -> None:
    client, k, w, t = world()
    for user in ("a_owner", "a_admin"):
        r = client.get(PATH, headers=auth(user))
        assert r.status_code == 200, r.text
        body = r.json()
        assert set(body) == {"available", "reason", "items", "notes_fit", "setup_draft"} and body["available"] is True and body["setup_draft"] is True
        assert [i["key"] for i in body["items"]] == KEYS and all(set(i) == {"key", "known", "summary", "data"} for i in body["items"])
        assert body["items"][2]["data"] == {**{d: {"open": "09:00", "close": "19:00"} for d in ("mon", "tue", "wed", "thu", "fri", "sat")}, "sun": None}
    for fake in (k, w, t):
        assert len(fake.calls) == 2 and all(tid == TENANT_A.id for _, tid in fake.calls)
        assert fake.calls[0][0] != fake.calls[1][0]   # each caller's own token


def test_sales_and_viewers_are_refused_and_another_workspace_is_a_404() -> None:
    client, k, w, t = world()
    assert client.get(PATH, headers=auth("a_sales")).status_code == 403
    assert client.get(PATH, headers=auth("a_viewer")).status_code == 403
    assert client.get(PATH, headers=auth("b_owner")).status_code == 404
    assert client.get(f"/v1/tenants/{TENANT_B.id}/ai-assistant/knows", headers=auth("a_owner")).status_code == 404
    assert client.get(PATH).status_code == 401
    assert k.calls == [] and w.calls == [] and t.calls == []


@pytest.mark.parametrize(("error", "reason"), [(Forbidden("42501"), "refused"), (UpstreamError("down"), "unavailable")])
def test_a_refused_or_failed_pack_read_is_available_false_not_a_500(error: Exception, reason: str) -> None:
    client, _, _, _ = world(pack_error=error)
    r = client.get(PATH, headers=auth("a_owner"))
    assert r.status_code == 200, r.text
    assert r.json() == {"available": False, "reason": reason, "items": [], "notes_fit": False, "setup_draft": True}


def test_no_pack_repository_is_unavailable_and_a_rejected_sign_in_stays_a_401() -> None:
    client, _ = make_client()
    assert client.get(PATH, headers=auth("a_owner")).json() == {"available": False, "reason": "unavailable", "items": [], "notes_fit": False, "setup_draft": True}
    client, _, _, _ = world(pack_error=TokenRejected("401"))
    assert client.get(PATH, headers=auth("a_owner")).status_code == 401


def test_a_failed_profile_or_training_read_only_dims_its_own_items() -> None:
    client, _, _, _ = world(profile_error=UpstreamError("down"))
    body = client.get(PATH, headers=auth("a_owner")).json()
    got = {i["key"]: i for i in body["items"]}
    assert body["available"] is True and [i["key"] for i in body["items"]] == KEYS
    assert got["name_town"] == {"key": "name_town", "known": False, "summary": None, "data": None} and got["address_map"]["known"] is False
    assert got["hours"]["known"] and got["call_back"]["known"]
    client, _, _, _ = world(training_error=Forbidden("42501"))
    got = {i["key"]: i for i in client.get(PATH, headers=auth("a_owner")).json()["items"]}
    assert got["never_promise"] == {"key": "never_promise", "known": False, "summary": None, "data": None} and got["call_back"]["known"] is False
    assert got["name_town"]["known"] and got["sells"]["known"]


def test_review_shop_week_data_and_range_note_are_read_right() -> None:
    """C1 review (22 Dec): with the shop's own per-day hours (998650) the data is the week; the range note of 998670 is not a price; an open range is not an exact price."""
    from app.assistant_knows import service

    week = {d: {"open": "09:00", "close": "19:00"} for d in ("mon", "tue", "wed", "thu", "fri", "sat")} | {"sun": None}
    raw = {"hours": {"weekly": week, "days": [1, 2, 3, 4, 5, 6], "from_minute": 600, "to_minute": 1140}}
    out = service.derive(raw, None, None)
    hours = next(i for i in out.items if i.key == "hours")
    dumped = hours.model_dump(mode="json", by_alias=True)
    assert dumped["data"]["sun"] is None and dumped["data"]["mon"] == {"open": "09:00", "close": "19:00"}
    assert hours.summary is not None and hours.summary.count("closed on") <= 1


def priced_only(monkeypatch: pytest.MonkeyPatch, lines: list[str]) -> None:
    """A pack whose list has only price lines (no catalogue, no item facts): the lines as 998670 writes them."""
    real = fact_pack.build

    def build(raw: Any, *, now: Any = None) -> fact_pack.FactPack:
        pack = real(raw, now=now)
        return fact_pack.FactPack((*pack.facts, *({"kind": "price", "text": t} for t in lines)), pack.allowed_paise, pack.tokens, pack.allowed_percents)

    monkeypatch.setattr(fact_pack, "build", build)


def test_nothing_saved_means_the_call_has_no_never_say_list() -> None:
    """Calls enforce (training or {}).get("never_say"), and talk_training_for_call is None when nothing is saved: the screen never counts the practice defaults."""
    a = items(service.derive(PACK, PROFILE, None, now=TUE_11))
    assert a["never_promise"].known is False and a["never_promise"].summary is None and a["never_promise"].data is None
    a = items(service.derive(PACK, PROFILE, {"doc": {"never_say": ["guaranteed"]}}, now=TUE_11))
    assert a["never_promise"].known is True and a["never_promise"].summary == "1 thing"


def test_a_list_with_only_prices_still_sells_something(monkeypatch: pytest.MonkeyPatch) -> None:
    raw = {"prices": [{"name": "Cotton dupatta", "unit": "piece", "paise": 45000}, {"name": "Silk dupatta", "unit": "piece", "paise": 95000}]}
    a = items(service.derive(raw, PROFILE, TRAINING, now=TUE_11))
    assert a["sells"].known is True and a["sells"].summary == "2 items" and a["sells"].data.model_dump() == {"count": 2}
    assert a["prices"].summary == "2 prices"
    priced_only(monkeypatch, ["Bridal saree: from Rs 500 up to Rs 1,00,000 (a price range: say both amounts; it depends on the piece, so never name one of them as the price)"])
    a = items(service.derive({}, PROFILE, TRAINING, now=TUE_11))
    assert a["sells"].known is True and a["sells"].summary == "1 item"
    assert a["prices"].summary == "from Rs 500 up to Rs 1,00,000"


def test_an_open_top_only_list_is_counted_not_zero_and_never_said(monkeypatch: pytest.MonkeyPatch) -> None:
    priced_only(monkeypatch, ["Silk saree: from Rs 700", "Cotton saree: from Rs 300"])
    out = service.derive({}, PROFILE, TRAINING, now=TUE_11)
    a = items(out)
    assert a["sells"].known is True and a["sells"].summary == "2 items" and a["sells"].data.model_dump() == {"count": 2}
    assert a["prices"].known is True and a["prices"].summary == "2 prices" and a["prices"].data.model_dump() == {"count": 2}
    assert "700" not in out.model_dump_json() and "300" not in out.model_dump_json()
