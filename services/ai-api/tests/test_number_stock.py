"""Number stock (16 Dec 2026; C2's picker #1476): no number for sale is an EMPTY list with a calm reason, never an error; "tell me when mobile numbers are available" is a tick the Owner or an Admin sets (migration 998220)."""

# ruff: noqa: E501

from __future__ import annotations

from typing import Any

from app.numbers.service import NumberListing
from tests.fakes import TENANT_A, auth, make_client
from tests.test_number_buyer import Fake
from tests.test_number_picker_routes import URL, Repo, world


def test_no_number_for_sale_is_an_empty_first_page_with_a_calm_reason_and_a_full_page_has_none() -> None:
    client, _, _, _ = world(fake=Fake(listed=False))
    r = client.get(f"{URL}/available?type=mobile", headers=auth("a_owner"))
    assert r.status_code == 200 and r.json() == {"numbers": [], "page": 1, "more": False, "reason": "none_in_stock"}
    later = client.get(f"{URL}/available?type=mobile&page=2", headers=auth("a_owner"))
    assert later.status_code == 200 and "reason" not in later.json(), "only an empty FIRST page says there is no stock"
    client, _, _, _ = world()
    assert "reason" not in client.get(f"{URL}/available?type=mobile", headers=auth("a_owner")).json()


def test_the_tick_is_read_with_the_numbers_and_set_by_an_owner_or_admin_only() -> None:
    repo = Repo()
    client, _ = make_client(number_listing=NumberListing(repo))
    assert client.get(URL, headers=auth("a_viewer")).json()["stock_alerts"] == {"mobile": False}
    for user in ("a_owner", "a_admin"):
        r = client.put(f"{URL}/stock-alert", json={"type": "mobile", "enabled": True}, headers=auth(user))
        assert r.status_code == 200 and r.json() == {"mobile": True}, user
    assert client.get(URL, headers=auth("a_sales")).json()["stock_alerts"] == {"mobile": True}
    assert ("stock_alert_set", ("mobile", True)) in repo.calls
    for user in ("a_sales", "a_viewer"):
        assert client.put(f"{URL}/stock-alert", json={"type": "mobile", "enabled": False}, headers=auth(user)).status_code == 403, user
    assert client.put(f"{URL}/stock-alert", json={"type": "mobile", "enabled": True}).status_code == 401
    assert client.put(f"{URL}/stock-alert", json={"type": "landline", "enabled": True}, headers=auth("a_owner")).status_code == 422
    assert client.put(f"{URL}/stock-alert", json={"type": "mobile", "enabled": "maybe"}, headers=auth("a_owner")).status_code == 422
    assert client.put(f"/v1/tenants/{TENANT_A.id}/numbers/stock-alert", json={"type": "mobile", "enabled": True}, headers=auth("b_owner")).status_code == 404


def test_the_list_of_numbers_never_fails_for_the_tick() -> None:
    class Broken(Repo):
        def stock_alerts(self, token: str, tenant_id: Any) -> dict[str, Any]:
            raise RuntimeError("boom")

    client, _ = make_client(number_listing=NumberListing(Broken()))
    r = client.get(URL, headers=auth("a_owner"))
    assert r.status_code == 200 and r.json()["stock_alerts"] is None and r.json()["numbers"] == []
