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
from tests.suppression_fakes import RING
from tests.test_da_developer_api import (
    SETTINGS,
    WORKER,
    FakeDeveloperRepo,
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
        self.live_leads: dict[str, dict[str, Any]] = {}
        self.live_idem: dict[tuple[str, str], tuple[str, str]] = {}
        self.log: list[dict[str, Any]] = []
        self.gate_open = True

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

    def live_lead_create(self, worker: str, key_hash: str, idem_key: str, body_sha: str, lead: dict[str, Any]) -> dict[str, Any]:
        k = self.keys[key_hash]
        assert k["mode"] == "live", "a test key never reaches the live intake"
        prior = self.live_idem.get((k["id"], idem_key))
        if prior is not None:
            return {"status": "replayed", "lead": self.live_leads[prior[1]]} if prior[0] == body_sha else {"status": "conflict"}
        if not self.gate_open:
            return {"status": "blocked", "reason": "real_data_gate"}
        enq = lead.get("enquiry_at")
        consent = lead.get("consent") or {}
        has_consent = consent.get("given") is True and bool(consent.get("at")) and bool(consent.get("text") or consent.get("text_version")) and "phone" in (consent.get("channels") or [])
        reason = None if (enq and has_consent) else ("no_consent" if not has_consent else "no_enquiry_time")
        out = {"id": str(uuid.uuid4()), "mode": "live", "name": lead["name"], "phone": lead.get("phone"), "email": lead.get("email"), "source": "developer_api" if enq else "developer_api_unproven",
               "status": "new", "enquiry_at": enq, "callable": reason is None, "callable_reason": reason, "created_at": "2026-12-05T10:00:00+00:00", "updated_at": "2026-12-05T10:00:00+00:00"}
        self.live_leads[out["id"]] = out
        self.live_idem[(k["id"], idem_key)] = (body_sha, out["id"])
        return {"status": "created", "lead": out}

    def live_lead_get(self, worker: str, key_hash: str, lead_id: uuid.UUID) -> dict[str, Any] | None:
        assert self.keys[key_hash]["mode"] == "live"
        return self.live_leads.get(str(lead_id))

    def live_leads_list(self, worker: str, key_hash: str, updated_since: Any, after_at: Any, after_id: Any, limit: int) -> list[dict[str, Any]]:
        assert self.keys[key_hash]["mode"] == "live"
        return list(self.live_leads.values())[:limit]

    def live_log_add(self, worker: str, key_hash: str, action: str, gate_result: str, consent_version: str | None, number_hash: str | None) -> bool:
        self.log.append({"action": action, "gate": gate_result, "version": consent_version, "hash": number_hash})
        return True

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


def world(live_setting: bool = True, monkeypatch: pytest.MonkeyPatch | None = None) -> tuple[Any, LiveRepo]:
    repo = LiveRepo()
    api = DeveloperApi(cast(Any, repo), SimpleNamespace(token=lambda: WORKER), live=live_setting, hash_key=b"k" * 32)
    client, _ = make_client(developer_api=api, key_ring=RING)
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
    client, repo = world(live_setting=False)
    assert client.get(f"{SETTINGS}/live", headers=auth("a_owner")).json() == {"status": "off", "available": False, "current_contract_version": "2026-12-05", "promise_ids": ["authorised", "contract_read", "leads_asked", "operator_told", "no_bad_data", "keys_secret", "hours_and_stop"]}
    for path in ("/live/enable", "/live/disable"):
        got = client.post(SETTINGS + path, json=ENABLE if path.endswith("enable") else None, headers=auth("a_owner"))
        assert got.status_code == 422 and got.json()["error"]["code"] == "live_not_available", path
    made = client.post(f"{SETTINGS}/keys", json={"name": "X", "scopes": ["leads:read"], "mode": "live"}, headers=auth("a_owner"))
    assert made.status_code == 422 and made.json()["error"]["code"] == "live_not_available" and "live" not in repo.created_modes
    key = make_key(client)["secret"]
    got = client.get("/api/v1/usage", headers={"Authorization": "Bearer sk_live_" + "d" * 40})
    assert got.status_code == 422 and got.headers["Stack19-Mode"] == "live" and repo.calls == [], "a live-looking key is refused before anything is looked up or counted"
    assert client.get("/api/v1/usage", headers={"Authorization": f"Bearer {key}"}).status_code == 200, "test keys are not touched"


# ------------------------------------------------------------------------------------------------ the live access routes
def test_the_owner_enables_live_access_with_every_promise(monkeypatch: pytest.MonkeyPatch) -> None:
    client, repo = world()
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
    client, repo = world()
    for k, v in setup.items():
        setattr(repo, k, v)
    got = enable(client)
    assert got.status_code == status and got.json()["error"]["code"] == code and repo.live["status"] == "off"


def test_a_suspended_workspace_cannot_switch_itself_on(monkeypatch: pytest.MonkeyPatch) -> None:
    client, repo = world()
    repo.live = {"status": "suspended"}
    got = enable(client)
    assert got.status_code == 409 and got.json()["error"]["code"] == "live_suspended"


def test_an_admin_may_switch_it_off_and_every_live_key_stops(monkeypatch: pytest.MonkeyPatch) -> None:
    client, repo = world()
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
    client, repo = world()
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


def test_suspended_live_access_answers_403_for_every_live_key(monkeypatch: pytest.MonkeyPatch) -> None:
    client, repo = world()
    enable(client)
    secret = live_key(client, ["usage:read"])["secret"]
    repo.live = {"status": "suspended"}
    got = client.get("/api/v1/usage", headers={"Authorization": f"Bearer {secret}"})
    assert got.status_code == 403 and got.json()["error"]["code"] == "live_suspended" and got.headers["Stack19-Mode"] == "live"


# ------------------------------------------------------------------------------------------------ the live lead door
def live_body(**over: Any) -> dict[str, Any]:
    return {"name": "Ravi Kumar", "phone": "+919800000001", "source": "my-site", "source_ref": "form-77", "language": "te", "notes": "Wants 40 sarees for a wedding", "enquiry_at": "2026-12-05T08:00:00Z",
            "consent": {"given": True, "text": "I agree that Acme may call me about my enquiry", "text_version": "v3", "at": "2026-12-05T08:00:00Z", "method": "web_form", "language": "en", "notice_url": "https://acme.example.com/privacy", "channels": ["phone", "whatsapp"]}, **over}


def ready(monkeypatch: pytest.MonkeyPatch | None = None) -> tuple[Any, LiveRepo, str]:
    client, repo = world()
    enable(client)
    return client, repo, live_key(client, ["leads:write", "leads:read", "calls:read", "usage:read"])["secret"]


def test_a_live_lead_goes_to_the_live_intake_with_its_proof_and_is_logged_without_its_data() -> None:
    client, repo, secret = ready()
    got = post_lead(client, secret, live_body())
    assert got.status_code == 201 and got.headers["Stack19-Mode"] == "live" and got.json()["mode"] == "live" and got.json()["source"] == "developer_api" and got.json()["callable"] is True and got.json()["duplicate"] is False
    assert repo.leads == [] and len(repo.live_leads) == 1, "nothing reached the sandbox"
    log = repo.log[-1]
    assert log["action"] == "lead_received" and log["gate"] == "ok" and log["version"] == "v3" and log["hash"] and len(log["hash"]) == 64 and "9800000001" not in str(log)
    assert repo.log[-1]["hash"] != K.key_hash("+919800000001"), "keyed, not a bare hash"


def test_no_enquiry_time_or_no_consent_is_stored_but_not_callable() -> None:
    client, repo, secret = ready()
    body = live_body()
    del body["enquiry_at"]
    got = post_lead(client, secret, body, idem="a")
    assert got.status_code == 201 and got.json()["source"] == "developer_api_unproven" and got.json()["callable"] is False and got.json()["callable_reason"] == "no_enquiry_time"
    assert repo.log[-1]["action"] == "lead_not_callable" and repo.log[-1]["gate"] == "no_enquiry_time"
    other = live_body(phone="+919800000002")
    del other["consent"]
    got = post_lead(client, secret, other, idem="b")
    assert got.status_code == 201 and got.json()["callable"] is False and got.json()["callable_reason"] == "no_consent"


def test_consent_without_channels_grants_nothing_and_the_channels_are_a_closed_list() -> None:
    client, repo, secret = ready()
    body = live_body()
    body["consent"] = {k: v for k, v in body["consent"].items() if k != "channels"}
    got = post_lead(client, secret, body, idem="nochan")
    assert got.status_code == 201 and got.json()["callable"] is False and got.json()["callable_reason"] == "no_consent"


def test_a_retry_replays_and_another_body_is_a_conflict() -> None:
    client, repo, secret = ready()
    first = post_lead(client, secret, live_body(), idem="same")
    again = post_lead(client, secret, live_body(), idem="same")
    assert again.status_code == 200 and again.headers["Idempotent-Replayed"] == "true" and again.json()["id"] == first.json()["id"] and len(repo.live_leads) == 1
    clash = post_lead(client, secret, live_body(name="Someone Else"), idem="same")
    assert clash.status_code == 409 and clash.json()["error"]["code"] == "idempotency_conflict" and clash.headers["Stack19-Mode"] == "live"
    assert post_lead(client, secret, live_body(), idem=None).status_code == 400


def test_health_id_card_birth_date_and_children_are_refused_by_name_never_by_value() -> None:
    client, repo, secret = ready()
    for extra, field in (({"date_of_birth": "2001-01-01"}, "date_of_birth"), ({"custom": {"Aadhaar": "x"}}, "custom.Aadhaar"), ({"notes": "my aadhaar is 2345 6789 0123"}, "notes"), ({"notes": "pan ABCDE1234F"}, "notes"),
                         ({"notes": "card 4111 1111 1111 1111"}, "notes"), ({"notes": "diagnosis: diabetes"}, "notes"), ({"notes": "she is under 18"}, "notes"), ({"age": 15}, "age"), ({"notes": "my DOB is 1/1/2001"}, "notes")):
        got = post_lead(client, secret, live_body(**extra), idem=field + str(len(repo.log)))
        assert got.status_code == 422 and got.json()["error"]["code"] == "sensitive_field_refused" and field in got.json()["error"]["fields"], extra
        assert "2345" not in got.text and "4111" not in got.text and "ABCDE" not in got.text and "diabetes" not in got.text, "the value is never echoed"
    assert repo.live_leads == {} and all(e["action"] == "lead_refused" and e["gate"] == "sensitive_field" for e in repo.log)
    assert post_lead(client, secret, live_body(notes="Call after 5 pm, wedding on 12 Dec, 40 sarees"), idem="fine").status_code == 201, "an ordinary note passes"


def test_a_bad_body_is_a_plain_422_with_the_field_names() -> None:
    client, repo, secret = ready()
    for bad in ({"phone": "9800000001"}, {"consent": {"given": True, "method": "carrier pigeon"}}, {"consent": {"given": True, "channels": ["email"]}}, {"consent": {"given": True, "channels": ["phone", "phone"]}}, {"consent": {"given": True, "notice_url": "http://x"}}, {"enquiry_at": "yesterday"}, {"mystery": 1}):
        got = post_lead(client, secret, live_body(**bad), idem=str(bad)[:60])
        assert got.status_code == 422 and got.json()["error"]["code"] == "invalid_lead" and got.headers["Stack19-Mode"] == "live", bad
    no_way = live_body()
    del no_way["phone"]
    assert post_lead(client, secret, no_way, idem="noway").status_code == 422
    assert repo.live_leads == {}


def test_a_workspace_that_may_not_take_real_data_yet_says_so() -> None:
    client, repo, secret = ready()
    repo.gate_open = False
    got = post_lead(client, secret, live_body())
    assert got.status_code == 409 and got.json()["error"]["code"] == "workspace_not_ready" and repo.log[-1]["gate"] == "workspace_not_ready"


def test_a_live_key_reads_back_only_live_leads_and_never_the_sandbox_calls() -> None:
    client, repo, secret = ready()
    made = post_lead(client, secret, live_body()).json()
    one = client.get(f"/api/v1/leads/{made['id']}", headers={"Authorization": f"Bearer {secret}"})
    assert one.status_code == 200 and one.json()["id"] == made["id"] and one.headers["Stack19-Mode"] == "live"
    assert client.get(f"/api/v1/leads/{uuid.uuid4()}", headers={"Authorization": f"Bearer {secret}"}).status_code == 404
    listed = client.get("/api/v1/leads", headers={"Authorization": f"Bearer {secret}"}).json()
    assert [x["id"] for x in listed["items"]] == [made["id"]]
    assert client.get("/api/v1/calls", headers={"Authorization": f"Bearer {secret}"}).json() == {"items": [], "next_after": None}
    assert client.get(f"/api/v1/calls/{uuid.uuid4()}", headers={"Authorization": f"Bearer {secret}"}).status_code == 404
    test_key = make_key(client)["secret"]
    assert client.get("/api/v1/leads", headers={"Authorization": f"Bearer {test_key}"}).json()["items"] == [], "a test key still reads the sandbox"


def test_the_closed_list_and_the_keyed_hash_are_stable() -> None:
    from app.developer_api.live import number_hash, sensitive_fields
    assert sensitive_fields({"name": "A", "phone": "+919800000001", "notes": "Needs 12 metres of cotton by 15 Dec"}) == []
    assert sensitive_fields({"consent": {"text": "I agree, my date of birth is 1/1/2000"}}) == [], "the consent record is stored verbatim and is not scanned"
    assert sensitive_fields({"Date-Of-Birth": "x", "a": {"CVV": "1"}}) == ["Date-Of-Birth", "a.CVV"]
    assert number_hash(None, "+919800000001") is None and number_hash(b"k", None) is None
    assert number_hash(b"k" * 32, "+91 98000 00001") == number_hash(b"k" * 32, "+919800000001") and number_hash(b"k" * 32, "+919800000001") != number_hash(b"j" * 32, "+919800000001")


def test_when_the_data_layer_is_unreachable_a_live_lead_says_try_again_and_stores_nothing() -> None:
    from app.tenancy.repository import UpstreamError
    client, repo, secret = ready()

    def down(*args: Any, **kwargs: Any) -> Any:
        raise UpstreamError("down")

    repo.live_lead_create = down  # type: ignore[method-assign]
    got = post_lead(client, secret, live_body())
    assert got.status_code == 503 and got.json()["error"]["code"] == "live_leads_unavailable" and got.headers["Stack19-Mode"] == "live" and got.headers["Retry-After"] == "60" and repo.live_leads == {}


def test_the_live_card_always_carries_the_current_contract_version_to_accept() -> None:
    from app.developer_api.routes import LIVE_CONTRACT_VERSION

    client, _ = world()
    got = client.get(f"{SETTINGS}/live", headers=auth("a_owner")).json()
    assert got["current_contract_version"] == LIVE_CONTRACT_VERSION and got.get("contract_version") != LIVE_CONTRACT_VERSION, "the version to accept is separate from the accepted one (null until the Owner accepts)"
