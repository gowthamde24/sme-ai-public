"""Staff console: telephony stock and provider expiry dates (docs/contracts/admin-numbers-channels.md; migration 998280). The database decides who may (pgTAP 411); this tests the door: the shapes, the plain answers when VoiceLink
is not set up or does not answer (never an error), that the database is asked before VoiceLink, the 60-second keep, and the owner-only writes passing their reason on."""

# ruff: noqa: E501

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any
from zoneinfo import ZoneInfo

from app.admin.service import NotStaffError
from app.admin_numbers.service import AdminNumbersService, ExpiryIn
from app.telephony.voicelink_api import VoicelinkError
from tests.fakes import auth, make_client

EID = uuid.UUID(int=0xE1)
NOW = datetime(2026, 12, 16, 10, 0, tzinfo=UTC)


# always 30 days ahead of today in India: a fixed date turned this test red on 1 Jan 2027
EXPIRES_ON = (datetime.now(ZoneInfo("Asia/Kolkata")).date() + timedelta(days=30)).isoformat()


class Repo:
    def __init__(self) -> None:
        self.calls: list[tuple[str, Any]] = []
        self.staff = True
        self.owner = True

    def _need(self, owner: bool = False) -> None:
        if not self.staff or (owner and not self.owner):
            raise NotStaffError("SM941")

    def stock_db(self, token: str) -> dict[str, Any]:
        self.calls.append(("stock_db", None))
        self._need()
        return {"free_channels": 2, "channels_seen_at": NOW.isoformat(), "wallet_inr": 812.5, "wallet_seen_at": NOW.isoformat()}

    def expiries(self, token: str) -> dict[str, Any]:
        self._need()
        return {"items": [{"id": str(EID), "provider": "voicelink", "kind": "did", "label": "+919000000464", "expires_on": "2026-12-31", "days_left": 15, "state": "ok"}]}

    def expiry_set(self, token: str, body: ExpiryIn) -> dict[str, Any]:
        self._need(owner=True)
        self.calls.append(("set", (body.provider, body.kind, body.label, body.expires_on, body.reason)))
        return {"id": str(EID), "provider": body.provider, "kind": body.kind, "label": body.label, "expires_on": body.expires_on, "days_left": 3}

    def expiry_remove(self, token: str, expiry_id: uuid.UUID, reason: str) -> dict[str, Any]:
        self._need(owner=True)
        self.calls.append(("remove", (expiry_id, reason)))
        return {"removed": True}


class Api:
    def __init__(self, *, down: bool = False) -> None:
        self.down, self.calls = down, 0

    def _read(self) -> None:
        self.calls += 1
        if self.down:
            raise VoicelinkError("unavailable")

    def wallet(self) -> Any:
        self._read()
        return SimpleNamespace(balance=4000.0, currency="INR")

    def free_channels(self) -> int | None:
        return None if self.down else 5

    def available_dids(self, *, did_type: int, per_page: int = 20, **_: Any) -> list[Any]:
        self._read()
        return [object()] * (7 if did_type == 2 else 100)

    def purchased_dids(self) -> list[dict[str, Any]]:
        self._read()
        return [{"did_number": "919000000464", "type_label": "Mobile", "expiry_date": f"{EXPIRES_ON} 23:59:59", "is_expired": 0, "client_id": 55}]


def world(api: Any = None, repo: Repo | None = None, clock: Any = None) -> tuple[Any, Repo]:
    repo = repo or Repo()
    kwargs = {"clock": clock} if clock else {}
    client, _ = make_client(admin_numbers=AdminNumbersService(repo, api, low_limit_inr=300, **kwargs))
    return client, repo


def test_the_recorded_balance_is_named_after_the_provider_in_use() -> None:
    client, _ = make_client(admin_numbers=AdminNumbersService(Repo(), None, wallet_provider="voicelink"))
    assert client.get("/v1/admin/telephony/stock", headers=auth("a_owner")).json()["wallet_provider"] == "voicelink"   # 21 Dec 2026: VoiceLink's balance was shown as Plivo's


def test_the_stock_answers_what_was_recorded_and_what_voicelink_says_now() -> None:
    client, repo = world(Api())
    r = client.get("/v1/admin/telephony/stock", headers=auth("a_owner"))
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["free_channels"] == 2 and body["wallet_inr"] == 812.5 and body["wallet_provider"] == "plivo" and body["low_limit_inr"] == 300
    assert body["numbers_for_sale"]["mobile"] == 7 and body["numbers_for_sale"]["landline"] == 100 and body["numbers_for_sale"]["at_least"] is True
    assert body["voicelink_wallet_inr"] == 4000.0 and body["voicelink_free_channels"] == 5 and body["voicelink_reason"] is None
    assert body["our_numbers"] == [{"display": "+91 90000 00464", "type": "Mobile", "expires_on": EXPIRES_ON, "days_left": body["our_numbers"][0]["days_left"], "expired": False, "in_use": True}]


def test_without_the_login_or_with_voicelink_down_the_figures_are_null_with_a_reason_never_an_error() -> None:
    client, _ = world(None)
    body = client.get("/v1/admin/telephony/stock", headers=auth("a_owner")).json()
    assert body["numbers_for_sale"] is None and body["voicelink_wallet_inr"] is None and body["our_numbers"] == [] and body["voicelink_reason"] == "not_set_up"
    assert body["free_channels"] == 2, "what the worker recorded is still shown"
    client, _ = world(Api(down=True))
    r = client.get("/v1/admin/telephony/stock", headers=auth("a_owner"))
    assert r.status_code == 200 and r.json()["numbers_for_sale"] is None and r.json()["voicelink_reason"] == "unreachable"


def test_the_database_is_asked_first_so_a_stranger_never_reaches_voicelink() -> None:
    api = Api()
    repo = Repo()
    repo.staff = False
    client, _ = world(api, repo)
    r = client.get("/v1/admin/telephony/stock", headers=auth("a_owner"))
    assert r.status_code in (401, 403) and api.calls == 0
    assert client.get("/v1/admin/telephony/stock").status_code == 401


def test_voicelink_is_kept_for_a_minute() -> None:
    api = Api()
    t = [0.0]
    client, _ = world(api, clock=lambda: t[0])
    client.get("/v1/admin/telephony/stock", headers=auth("a_owner"))
    first = api.calls
    client.get("/v1/admin/telephony/stock", headers=auth("a_owner"))
    assert api.calls == first
    t[0] = 61.0
    client.get("/v1/admin/telephony/stock", headers=auth("a_owner"))
    assert api.calls > first


def test_the_expiry_dates_list_set_and_remove_with_a_reason() -> None:
    client, repo = world(Api())
    listing = client.get("/v1/admin/provider-expiries", headers=auth("a_owner")).json()
    assert listing["items"][0]["id"] == str(EID) and listing["items"][0]["days_left"] == 15
    put = {"provider": "voicelink", "kind": "did", "label": "+919000000464", "expires_on": "2027-01-31", "reason": "Renewed for a month"}
    r = client.put("/v1/admin/provider-expiries", json=put, headers=auth("a_owner"))
    assert r.status_code == 200 and r.json()["id"] == str(EID) and r.json()["state"] == "soon"
    assert ("set", ("voicelink", "did", "+919000000464", "2027-01-31", "Renewed for a month")) in repo.calls
    rm = client.post(f"/v1/admin/provider-expiries/{EID}/remove", json={"reason": "Not needed any more"}, headers=auth("a_owner"))
    assert rm.status_code == 200 and rm.json() == {"removed": True} and ("remove", (EID, "Not needed any more")) in repo.calls


def test_a_bad_body_is_refused_before_the_database_and_a_non_owner_staff_is_refused_by_it() -> None:
    client, repo = world(Api())
    bad = [
        {"provider": "nobody", "kind": "did", "label": "x", "expires_on": "2027-01-31", "reason": "Renewal"},
        {"provider": "voicelink", "kind": "did", "label": "<b>x</b>", "expires_on": "2027-01-31", "reason": "Renewal"},
        {"provider": "voicelink", "kind": "did", "label": "x", "expires_on": "2027-01-31", "reason": "no"},
        {"provider": "voicelink", "kind": "did", "label": "x", "expires_on": "2027-01-31", "reason": "Renewal", "extra": 1},
    ]
    for body in bad:
        assert client.put("/v1/admin/provider-expiries", json=body, headers=auth("a_owner")).status_code == 422, body
    assert client.post(f"/v1/admin/provider-expiries/{EID}/remove", json={"reason": ""}, headers=auth("a_owner")).status_code == 422
    assert client.post("/v1/admin/provider-expiries/not-an-id/remove", json={"reason": "Renewal"}, headers=auth("a_owner")).status_code == 422
    assert not [c for c in repo.calls if c[0] in ("set", "remove")]
    repo.owner = False
    ok = {"provider": "voicelink", "kind": "did", "label": "x", "expires_on": "2027-01-31", "reason": "Renewal date"}
    assert client.put("/v1/admin/provider-expiries", json=ok, headers=auth("a_owner")).status_code in (401, 403)
