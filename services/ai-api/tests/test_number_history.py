"""One number's history (16 Dec 2026; the owner's "Numbers & channels" reference): when it was bought, its rent and until when it is paid, the calls it handled. Any member reads it; counts and dates only."""

# ruff: noqa: E501

from __future__ import annotations

import uuid
from typing import Any

from app.numbers.service import NumberListing
from tests.fakes import TENANT_A, auth, make_client
from tests.test_number_picker_routes import NUMBER, Repo

NID = uuid.UUID(int=9)
URL = f"/v1/tenants/{TENANT_A.id}/numbers/{NID}/history"
FULL = {"id": str(NID), "number": NUMBER, "bought_on": "2026-11-24T10:00:00+00:00",
        "rent": {"status": "active", "price_paise": 29900, "paid_until": "2027-01-24T10:00:00+00:00"},
        "calls": {"total": 12, "answered": 9, "last_30_days": 12, "inbound": 7, "outbound": 5, "last_at": "2026-12-15T09:00:00+00:00"}}


def world(row: dict[str, Any] | None = FULL) -> tuple[Any, Repo]:
    repo = Repo()
    if row is not None:
        repo.histories[str(NID)] = row
    client, _ = make_client(number_listing=NumberListing(repo))
    return client, repo


def test_any_member_reads_the_history_with_the_display_form_and_nothing_else() -> None:
    client, repo = world()
    for user in ("a_owner", "a_admin", "a_sales", "a_viewer"):
        got = client.get(URL, headers=auth(user))
        assert got.status_code == 200, (user, got.text)
    body = got.json()
    assert body["display"] == "+91 98765 43210" and body["rent"]["price_paise"] == 29900 and body["calls"]["total"] == 12
    assert set(body) == {"id", "number", "display", "bought_on", "rent", "calls"}, "counts and dates only: no call, no contact, no text"
    assert ("history", NID) in repo.calls


def test_a_number_without_rent_or_calls_shows_zeros_and_no_rent() -> None:
    client, _ = world({"id": str(NID), "number": NUMBER, "bought_on": "2026-12-01T10:00:00+00:00", "calls": None})
    body = client.get(URL, headers=auth("a_owner")).json()
    assert body["rent"] is None and body["calls"] == {"total": 0, "answered": 0, "last_30_days": 0, "inbound": 0, "outbound": 0, "last_at": None}


def test_a_number_that_is_not_the_workspaces_is_404_and_a_stranger_is_refused() -> None:
    client, _ = world(None)
    assert client.get(URL, headers=auth("a_owner")).status_code == 404
    assert client.get(URL).status_code == 401
    assert client.get(f"/v1/tenants/{TENANT_A.id}/numbers/not-an-id/history", headers=auth("a_owner")).status_code == 422
    assert client.get(URL, headers=auth("b_owner")).status_code == 404
