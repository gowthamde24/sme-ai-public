# ruff: noqa: E501
"""One save for prices (migration 998865): POST /v1/tenants/{t}/prices. The Owner only (second factor when turned on), 200 when saved, 409 with the same body when a row is
refused (nothing saved), quotes_updated false until 998867. The database half is pgTAP 513."""

from __future__ import annotations

import uuid

from tests.fakes import TENANT_A, auth
from tests.test_catalogue_routes import I1, World

URL = f"/v1/tenants/{TENANT_A.id}/prices"


def _body(item: str = I1, price: int | None = 1300000) -> dict[str, object]:
    return {"request_id": str(uuid.UUID(int=5)), "items": [{"kind": "catalogue", "id": item, "price_paise": price}]}


def test_the_owner_saves_prices_and_hears_that_quotes_are_not_updated_yet() -> None:
    w = World()
    r = w.client.post(URL, json=_body(), headers=auth("a_owner"))
    assert r.status_code == 200, r.text
    assert r.json()["ok"] is True and r.json()["quotes_updated"] is False and r.json()["items"][0]["result"] == "saved"
    name, _, args = w.db.calls[-1]
    assert name == "prices_set" and args["p_items"] == [{"kind": "catalogue", "id": I1, "price_paise": 1300000}]


def test_a_refused_row_answers_409_with_which_row_and_why() -> None:
    w = World()
    r = w.client.post(URL, json=_body(item=str(uuid.UUID(int=9))), headers=auth("a_owner"))
    assert r.status_code == 409 and r.json()["ok"] is False and r.json()["items"][0]["reason"] == "not_found"


def test_only_the_owner_and_with_the_second_factor_when_turned_on() -> None:
    for user in ("a_admin", "a_sales", "a_viewer"):
        w = World()
        assert w.client.post(URL, json=_body(), headers=auth(user)).status_code == 403, user
        assert not [c for c in w.db.calls if c[0] == "prices_set"], user
    w = World()
    r = w.client.post(URL, json=_body(), headers=auth("a_owner", aal="aal1"))
    assert r.status_code == 403 and r.json()["error"]["code"] == "mfa_required"
    w = World()
    assert w.client.post(URL, json=_body(), headers=auth("b_owner")).status_code == 404, "another shop's owner learns nothing"


def test_a_bad_body_is_refused_before_the_database() -> None:
    w = World()
    for body in ({"request_id": str(uuid.UUID(int=5)), "items": []},
                 {"request_id": str(uuid.UUID(int=5)), "items": [{"kind": "quote", "id": I1, "price_paise": 1}]},
                 {"request_id": str(uuid.UUID(int=5)), "items": [{"kind": "list_row", "id": I1, "column": "Bad Key", "price_paise": 1}]}):
        assert w.client.post(URL, json=body, headers=auth("a_owner")).status_code == 422, body
    assert not [c for c in w.db.calls if c[0] == "prices_set"]

