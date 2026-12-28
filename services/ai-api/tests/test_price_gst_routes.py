# ruff: noqa: E501
"""GST fields and the shop's one GST question (migration 998869): POST /v1/tenants/{t}/prices/quote-fields and POST /v1/tenants/{t}/prices/gst. The Owner only (second factor when
turned on), 200 when done, 409 with the same body when a row is refused or a rate is needed, a rate with more than one decimal refused before the database. The database half is pgTAP 516."""

from __future__ import annotations

import uuid
from typing import Any

from app.catalogue.routes import ONE_DECIMAL
from tests.fakes import TENANT_A, auth
from tests.test_catalogue_routes import I1, World

FIELDS = f"/v1/tenants/{TENANT_A.id}/prices/quote-fields"
GST = f"/v1/tenants/{TENANT_A.id}/prices/gst"


def _fields(item: str = I1, **row: Any) -> dict[str, Any]:
    return {"request_id": str(uuid.UUID(int=7)), "items": [{"kind": "catalogue", "id": item, "gst_bps": 500, "gst_included": False, "min_qty": None, **row}]}


def _calls(w: World, name: str) -> list[Any]:
    return [c for c in w.db.calls if c[0] == name]


def test_the_owner_saves_the_gst_fields_of_an_item_and_a_list() -> None:
    w = World()
    body = _fields()
    body["items"].append({"kind": "list", "id": str(uuid.UUID(int=3)), "gst_bps": 1250, "gst_included": False})
    r = w.client.post(FIELDS, json=body, headers=auth("a_owner"))
    assert r.status_code == 200, r.text
    assert r.json()["ok"] is True and r.json()["items"][0]["result"] == "saved"
    name, _, args = w.db.calls[-1]
    assert name == "price_quote_fields_set" and args["p_items"] == [{"kind": "catalogue", "id": I1, "gst_bps": 500, "gst_included": False, "min_qty": None},
                                                                   {"kind": "list", "id": str(uuid.UUID(int=3)), "gst_bps": 1250, "gst_included": False}], "a list: no minimum quantity key"


def test_a_refused_row_answers_409_with_the_same_body() -> None:
    w = World()
    r = w.client.post(FIELDS, json=_fields(item=str(uuid.UUID(int=9))), headers=auth("a_owner"))
    assert r.status_code == 409 and r.json()["ok"] is False and r.json()["items"][0]["reason"] == "not_found"


def test_the_shop_gst_question_previews_saves_and_needs_a_rate_when_extra() -> None:
    w = World()
    r = w.client.post(GST, json={"preview": True, "gst_included": True, "gst_bps": None}, headers=auth("a_owner"))
    assert r.status_code == 200 and r.json()["ok"] is True and "changed" not in r.json() and "already_answered" in r.json()
    assert _calls(w, "prices_gst_shop")[-1][2] == {"p_preview": True, "p_gst_included": True, "p_gst_bps": None, "p_replace_answered": False}, "answers already given stay unless asked"
    w.client.post(GST, json={"preview": True, "gst_included": True, "gst_bps": None, "replace_answered": True}, headers=auth("a_owner"))
    assert _calls(w, "prices_gst_shop")[-1][2]["p_replace_answered"] is True
    r = w.client.post(GST, json={"preview": False, "gst_included": None, "gst_bps": 0}, headers=auth("a_owner"))
    assert r.status_code == 200 and "changed" in r.json(), "we do not charge GST"
    r = w.client.post(GST, json={"preview": False, "gst_included": False, "gst_bps": None}, headers=auth("a_owner"))
    assert r.status_code == 409 and r.json() == {"ok": False, "reason": "rate_needed", "preview": False}


def test_a_rate_takes_at_most_one_decimal() -> None:
    w = World()
    for url, body in ((FIELDS, _fields(gst_bps=1225)), (GST, {"preview": True, "gst_included": False, "gst_bps": 1225})):
        r = w.client.post(url, json=body, headers=auth("a_owner"))
        assert r.status_code == 422 and r.json()["error"]["message"] == ONE_DECIMAL == "The GST rate takes at most one decimal (for example 12.5).", r.text
    assert not _calls(w, "price_quote_fields_set") and not _calls(w, "prices_gst_shop")
    assert w.client.post(FIELDS, json=_fields(gst_bps=1250), headers=auth("a_owner")).status_code == 200, "12.5% is fine"


def test_only_the_owner_and_with_the_second_factor_when_turned_on() -> None:
    for url, body in ((FIELDS, _fields()), (GST, {"preview": True, "gst_included": True, "gst_bps": None})):
        for user in ("a_admin", "a_sales", "a_viewer"):
            w = World()
            assert w.client.post(url, json=body, headers=auth(user)).status_code == 403, (url, user)
            assert not _calls(w, "price_quote_fields_set") and not _calls(w, "prices_gst_shop")
        w = World()
        r = w.client.post(url, json=body, headers=auth("a_owner", aal="aal1"))
        assert r.status_code == 403 and r.json()["error"]["code"] == "mfa_required"
        assert World().client.post(url, json=body, headers=auth("b_owner")).status_code == 404, "another shop's owner learns nothing"


def test_a_bad_body_is_refused_before_the_database() -> None:
    w = World()
    rid = str(uuid.UUID(int=7))
    for body in ({"request_id": rid, "items": []}, _fields(kind="list_row"), _fields(gst_bps=10001), _fields(gst_bps=-10), _fields(gst_bps="500"), _fields(gst_bps=5.5),
                 _fields(gst_included="yes"), _fields(min_qty=0), _fields(extra=1), {"request_id": rid, "items": [{"kind": "catalogue", "id": I1}]},
                 {"request_id": rid, "items": [{"kind": "list", "id": I1, "min_qty": None}]}):
        assert w.client.post(FIELDS, json=body, headers=auth("a_owner")).status_code == 422, body
    for body in ({"preview": "yes", "gst_included": True, "gst_bps": None}, {"preview": True, "gst_included": True, "gst_bps": None, "extra": 1}, {"preview": True, "gst_included": True, "gst_bps": 20000},
                 {"gst_included": True, "gst_bps": None}, {"preview": True, "gst_included": True, "gst_bps": None, "min_qty": 5}, {"preview": True, "gst_included": True, "gst_bps": None, "replace_answered": "yes"}):
        assert w.client.post(GST, json=body, headers=auth("a_owner")).status_code == 422, body
    assert not _calls(w, "price_quote_fields_set") and not _calls(w, "prices_gst_shop")


def test_a_left_out_field_is_not_sent_and_an_explicit_null_is() -> None:
    """#1854 review: a left-out key keeps the saved value in the database (min_qty is never wiped by accident); an explicit null clears it."""
    w = World()
    rid = str(uuid.UUID(int=8))
    r = w.client.post(FIELDS, json={"request_id": rid, "items": [{"kind": "catalogue", "id": I1, "gst_included": True}]}, headers=auth("a_owner"))
    assert r.status_code == 200, r.text
    assert _calls(w, "price_quote_fields_set")[-1][2]["p_items"] == [{"kind": "catalogue", "id": I1, "gst_included": True}]
    w.client.post(FIELDS, json={"request_id": rid, "items": [{"kind": "catalogue", "id": I1, "min_qty": None}]}, headers=auth("a_owner"))
    assert _calls(w, "price_quote_fields_set")[-1][2]["p_items"] == [{"kind": "catalogue", "id": I1, "min_qty": None}]

