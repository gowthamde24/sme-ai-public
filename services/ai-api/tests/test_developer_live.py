"""Live developer keys, the Python side (docs/developer/sandbox-and-live.md; the database side is migrations 997200, 997300 and pgTAP 333/334): the two kill switches, the live-access routes
(Owner enables with all seven promises, Admin may only look and switch off), a live key's scopes (data only), the mode header on every answer, and the hazard rule: a live key can never store a
lead in the sandbox. A fake repository answers as the database functions do."""

# ruff: noqa: E501

from __future__ import annotations

import uuid
from types import SimpleNamespace
from typing import Any, cast

import pytest

from app.developer_api import keys as K
from app.developer_api import routes as R
from app.developer_api.repository import (
    LiveNoOwnNumber,
    LiveNotAvailable,
    LiveNotVerified,
    LivePromiseMissing,
    LiveSuspended,
)
from app.developer_api.service import DeveloperApi
from tests.fakes import auth, make_client
from tests.test_da_developer_api import (
    SETTINGS,
    WORKER,
    FakeDeveloperRepo,
    lead_body,
    make_key,
    post_lead,
)

PROMISES = {k: True for k in R.PROMISES}
ENABLE = {"contract_version": "2026-12-05", "a2p_declared_on": "2026-12-01", "a2p_operator": "VoiceLink", "hours_end": "20:00", "promises": PROMISES}


class LiveRepo(FakeDeveloperRepo):
    def __init__(self) -> None:
        super().__init__()
        self.live: dict[str, Any] = {"status": "off"}
        self.verified, self.own_number, self.db_switch = True, True, True
        self.created_modes: list[str] = []

    def live_get(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        self._manager(token)
        return {**self.live, "kyc_verified": self.verified, "has_own_number": self.own_number, "available": self.db_switch}

    def live_enable(self, token: str, tenant_id: uuid.UUID, contract_version: str, a2p_declared_on: str, a2p_operator: str, hours_end: str, promises: dict[str, bool]) -> dict[str, Any]:
        from app.tenancy.repository import Forbidden
        if self._who(token) != "a_owner":
            raise Forbidden("42501")
        if not self.db_switch:
            raise LiveNotAvailable("DL001")
        if self.live.get("status") == "suspended":
            raise LiveSuspended("DL004")
        if not self.verified:
            raise LiveNotVerified("DL003")
        if not all(promises.get(k) is True for k in R.PROMISES):
            raise LivePromiseMissing("DL002")
        if not self.own_number:
            raise LiveNoOwnNumber("DL005")
        self.live = {"status": "enabled", "contract_version": contract_version, "a2p_operator": a2p_operator, "hours_end": hours_end}
        return self.live_get(token, tenant_id)

    @staticmethod
    def _who(token: str) -> str:
        from tests.aw_fakes import _uid
        return str(_uid(token))

    def live_disable(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        self._manager(token)
        self.live = {"status": "off"}
        for k in self.keys.values():
            if k["mode"] == "live":
                k["revoked_at"] = "now"
        return self.live_get(token, tenant_id)

    def key_create(self, token: str, tenant_id: uuid.UUID, name: str, scopes: list[str], ip_allow: list[str], key_hash: str, prefix: str, last4: str, mode: str = "test") -> dict[str, Any] | None:
        if mode == "live" and (not self.db_switch or self.live.get("status") != "enabled"):
            raise LiveNotAvailable("DL001")
        made = super().key_create(token, tenant_id, name, scopes, ip_allow, key_hash, prefix, last4)
        assert made is not None
        self.keys[key_hash]["mode"] = mode
        self.created_modes.append(mode)
        return {**made, "mode": mode}

    def auth(self, worker: str, key_hash: str, scope: str | None, ip: str | None) -> dict[str, Any]:
        got = super().auth(worker, key_hash, scope, ip)
        k = self.keys.get(key_hash)
        if got.get("ok") and k is not None:
            if k["mode"] == "live":
                if self.live.get("status") == "suspended":
                    return {"ok": False, "code": "live_suspended"}
                if self.live.get("status") != "enabled":
                    return {"ok": False, "code": "live_not_available"}
            got["mode"] = k["mode"]
        return got


def world(live_setting: bool = True, ready: bool = True, monkeypatch: pytest.MonkeyPatch | None = None) -> tuple[Any, LiveRepo]:
    repo = LiveRepo()
    api = DeveloperApi(cast(Any, repo), SimpleNamespace(token=lambda: WORKER), live=live_setting)
    client, _ = make_client(developer_api=api)
    if monkeypatch is not None:
        monkeypatch.setattr(R, "LIVE_LEADS_READY", ready)
    return client, repo


def enable(client: Any, user: str = "a_owner", **over: Any) -> Any:
    return client.post(f"{SETTINGS}/live/enable", json={**ENABLE, **over}, headers=auth(user))


def live_key(client: Any, scopes: list[str] | None = None) -> dict[str, Any]:
    got = client.post(f"{SETTINGS}/keys", json={"name": "Site", "scopes": scopes or ["leads:write", "leads:read"], "mode": "live"}, headers=auth("a_owner"))
    assert got.status_code == 201, got.text
    return dict(got.json())


# ------------------------------------------------------------------------------------------------ keys
def test_a_live_key_has_its_own_prefix_and_looks_like_a_key() -> None:
    new = K.new_key("live")
    assert new.secret.startswith("sk_live_") and new.prefix == new.secret[:12] and K.looks_like_key(new.secret) and K.mode_of(new.secret) == "live"
    assert K.new_key().secret.startswith("sk_test_") and K.mode_of(K.new_key().secret) == "test"
    assert K.bearer(f"Bearer {new.secret}") == new.secret
    assert K.LIVE_SCOPES == ("leads:write", "leads:read", "calls:read", "usage:read") and "calls:write" not in K.LIVE_SCOPES


# ------------------------------------------------------------------------------------------------ the kill switch
def test_with_the_setting_off_every_live_door_says_not_available(monkeypatch: pytest.MonkeyPatch) -> None:
    client, repo = world(live_setting=False, monkeypatch=monkeypatch)
    assert client.get(f"{SETTINGS}/live", headers=auth("a_owner")).json() == {"status": "off", "available": False}
    for path in ("/live/enable", "/live/disable"):
        got = client.post(SETTINGS + path, json=ENABLE if path.endswith("enable") else None, headers=auth("a_owner"))
        assert got.status_code == 422 and got.json()["error"]["code"] == "live_not_available", path
    made = client.post(f"{SETTINGS}/keys", json={"name": "X", "scopes": ["leads:read"], "mode": "live"}, headers=auth("a_owner"))
    assert made.status_code == 422 and made.json()["error"]["code"] == "live_not_available" and "live" not in repo.created_modes
    key = make_key(client)["secret"]
    got = client.get("/api/v1/usage", headers={"Authorization": "Bearer sk_live_" + "d" * 40})
    assert got.status_code == 422 and got.headers["Stack19-Mode"] == "live" and repo.calls == [], "a live-looking key is refused before anything is looked up or counted"
    assert client.get("/api/v1/usage", headers={"Authorization": f"Bearer {key}"}).status_code == 200, "test keys are not touched"


def test_creating_a_live_key_stays_off_until_the_lead_intake_exists(monkeypatch: pytest.MonkeyPatch) -> None:
    client, repo = world(ready=False, monkeypatch=monkeypatch)
    repo.live = {"status": "enabled"}
    got = client.post(f"{SETTINGS}/keys", json={"name": "X", "scopes": ["leads:read"], "mode": "live"}, headers=auth("a_owner"))
    assert got.status_code == 422 and got.json()["error"]["code"] == "live_not_available" and repo.created_modes == []


# ------------------------------------------------------------------------------------------------ the live access routes
def test_the_owner_enables_live_access_with_every_promise(monkeypatch: pytest.MonkeyPatch) -> None:
    client, repo = world(monkeypatch=monkeypatch)
    assert client.get(f"{SETTINGS}/live", headers=auth("a_admin")).json()["status"] == "off"
    assert client.get(f"{SETTINGS}/live", headers=auth("a_sales")).status_code == 403
    for who in ("a_admin", "a_sales", "a_viewer"):
        assert enable(client, who).status_code == 403, who
    short = {**PROMISES, "keys_secret": False}
    got = enable(client, promises=short)
    assert got.status_code == 422 and got.json()["error"]["code"] == "live_promise_missing" and got.json()["error"]["missing"] == ["keys_secret"] and repo.live["status"] == "off"
    assert enable(client, promises={k: v for k, v in PROMISES.items() if k != "authorised"}).status_code == 422
    for bad in ({"hours_end": "22:30"}, {"a2p_operator": "x"}, {"contract_version": "bad version"}, {"a2p_declared_on": "tomorrow"}, {"extra": 1}):
        assert enable(client, **bad).status_code in (422,), bad
    ok = enable(client)
    assert ok.status_code == 200 and ok.json()["status"] == "enabled" and repo.live["hours_end"] == "20:00"


@pytest.mark.parametrize(("setup", "status", "code"), [
    ({"verified": False}, 409, "live_not_verified"),
    ({"own_number": False}, 409, "no_own_number"),
    ({"db_switch": False}, 422, "live_not_available"),
])
def test_what_stops_enabling_is_said_in_plain_codes(monkeypatch: pytest.MonkeyPatch, setup: dict[str, bool], status: int, code: str) -> None:
    client, repo = world(monkeypatch=monkeypatch)
    for k, v in setup.items():
        setattr(repo, k, v)
    got = enable(client)
    assert got.status_code == status and got.json()["error"]["code"] == code and repo.live["status"] == "off"


def test_a_suspended_workspace_cannot_switch_itself_on(monkeypatch: pytest.MonkeyPatch) -> None:
    client, repo = world(monkeypatch=monkeypatch)
    repo.live = {"status": "suspended"}
    got = enable(client)
    assert got.status_code == 409 and got.json()["error"]["code"] == "live_suspended"


def test_an_admin_may_switch_it_off_and_every_live_key_stops(monkeypatch: pytest.MonkeyPatch) -> None:
    client, repo = world(monkeypatch=monkeypatch)
    enable(client)
    secret = live_key(client)["secret"]
    assert client.get("/api/v1/usage", headers={"Authorization": f"Bearer {secret}"}).status_code in (200, 403), "scope"
    off = client.post(f"{SETTINGS}/live/disable", headers=auth("a_admin"))
    assert off.status_code == 200 and off.json()["status"] == "off"
    assert client.post(f"{SETTINGS}/live/disable", headers=auth("a_sales")).status_code == 403
    after = client.get("/api/v1/leads", headers={"Authorization": f"Bearer {secret}"})
    assert after.status_code == 401 and after.json()["error"]["code"] == "invalid_key", "the key was revoked"


# ------------------------------------------------------------------------------------------------ a live key at the program's door
def test_a_live_key_is_data_only_and_every_answer_says_live(monkeypatch: pytest.MonkeyPatch) -> None:
    client, repo = world(monkeypatch=monkeypatch)
    enable(client)
    for scopes in (["calls:write"], ["campaigns:write"], ["leads:read", "calls:write"], ["webhooks"]):
        got = client.post(f"{SETTINGS}/keys", json={"name": "X", "scopes": scopes, "mode": "live"}, headers=auth("a_owner"))
        assert got.status_code == 422 and got.json()["error"]["code"] == "live_scope_not_allowed" and "calls:read" in got.json()["error"]["allowed"], scopes
    made = live_key(client, ["leads:read", "usage:read"])
    assert made["secret"].startswith("sk_live_") and made["key"]["mode"] == "live" and repo.created_modes == ["live"]
    ok = client.get("/api/v1/usage", headers={"Authorization": f"Bearer {made['secret']}"})
    assert ok.status_code == 200 and ok.headers["Stack19-Mode"] == "live"
    refused = client.get("/api/v1/leads/" + str(uuid.uuid4()) + "x", headers={"Authorization": f"Bearer {made['secret']}"})
    assert refused.headers.get("Stack19-Mode") == "live"
    nope = client.post("/api/v1/calls", json={"lead_id": str(uuid.uuid4())}, headers={"Authorization": f"Bearer {made['secret']}", "Idempotency-Key": "c1"})
    assert nope.status_code == 403 and nope.json()["error"]["code"] == "missing_scope" and nope.headers["Stack19-Mode"] == "live"


def test_a_live_key_can_never_store_a_lead_in_the_sandbox(monkeypatch: pytest.MonkeyPatch) -> None:
    client, repo = world(monkeypatch=monkeypatch)
    enable(client)
    secret = live_key(client)["secret"]
    got = post_lead(client, secret, lead_body())
    assert got.status_code == 503 and got.json()["error"]["code"] == "live_leads_unavailable" and got.headers["Stack19-Mode"] == "live" and repo.leads == [], "nothing reached the sandbox"
    test_key = make_key(client)["secret"]
    assert post_lead(client, test_key, lead_body(), idem="t1").status_code == 201 and len(repo.leads) == 1, "test keys still use the sandbox"


def test_suspended_live_access_answers_403_for_every_live_key(monkeypatch: pytest.MonkeyPatch) -> None:
    client, repo = world(monkeypatch=monkeypatch)
    enable(client)
    secret = live_key(client, ["usage:read"])["secret"]
    repo.live = {"status": "suspended"}
    got = client.get("/api/v1/usage", headers={"Authorization": f"Bearer {secret}"})
    assert got.status_code == 403 and got.json()["error"]["code"] == "live_suspended" and got.headers["Stack19-Mode"] == "live"
