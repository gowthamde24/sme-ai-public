"""HubSpot and Pipedrive "sign in and allow" next to their key way (app/crm_push/oauth_connect.py, oauth_tokens.py, the dual adapters): the card contract, the consent address (HubSpot's EU host, Pipedrive's Basic-auth exchange),
the grant that is parked and saved with a ticket and NO settings, a refresh that rotates (written back), a dead grant is the closed reason `auth`, and the key way is unchanged. A fake of each tool; no network.
(PROVIDER-WAITING: neither app is registered yet; every answer below is the documented one.)"""

# ruff: noqa: E501

from __future__ import annotations

import base64
import json
import uuid
from typing import Any
from urllib.parse import parse_qs, urlsplit

from pydantic import SecretStr

from app.config import Settings
from app.crm_push.adapters.base import Outcome
from app.crm_push.adapters.hubspot import HubSpot
from app.crm_push.adapters.pipedrive import Pipedrive
from app.crm_push.oauth_connect import HubSpotProvider, OAuthConnect, PipedriveProvider, Signer
from app.crm_push.registry import build_registry, describe
from app.crm_push.service import CrmPush, read_creds, secret_name
from app.crm_push.transport import Answer
from app.workspace_secrets import FakeSecretStore
from tests.fakes import TENANT_A, auth, make_client
from tests.test_crm_oauth_connect import KEY, WEB, Clock
from tests.test_crm_push import BASE, MAPS, FakeHttp, FakeRepo, call_record, lead_record, ok

HS_REFRESH = "eu1-aaaa-bbbb-cccc-dddd-eeeeeeeeeeee"
HS_GRANT = {"token_type": "bearer", "refresh_token": HS_REFRESH, "access_token": "CJ-access", "hub_id": 20122068, "scopes": ["oauth", "crm.objects.contacts.write", "crm.objects.contacts.read"], "expires_in": 1800}
PD_REFRESH = "v1u:refresh-token-0123456789abcdef"
PD_GRANT = {"access_token": "v1u:access", "token_type": "bearer", "refresh_token": PD_REFRESH, "scope": "base contacts:full", "expires_in": 3600, "api_domain": "https://acme.pipedrive.com"}
HS = ("hs-client-id-0123", "hs-client-secret-0123456789")
PD = ("pd-client-id-0123", "pd-client-secret-0123456789")


def world(kind: str, http: FakeHttp) -> tuple[Any, FakeRepo, FakeSecretStore, OAuthConnect]:
    clock = Clock()
    repo, store = FakeRepo(), FakeSecretStore()
    settings = Settings(crm_push_hubspot_client_id=HS[0], crm_push_hubspot_client_secret=SecretStr(HS[1]), crm_push_pipedrive_client_id=PD[0], crm_push_pipedrive_client_secret=SecretStr(PD[1]))
    service = CrmPush(repo, store, build_registry(settings), http=http)
    providers = {"hubspot": HubSpotProvider(*HS), "pipedrive": PipedriveProvider(*PD)}
    oauth = OAuthConnect(store, Signer(KEY, clock=clock), providers, http, redirect_base="https://api.example.test", web_base=WEB, clock=clock)  # type: ignore[arg-type]
    service.oauth = oauth
    client, _ = make_client(crm_push=service)
    return client, repo, store, oauth


def go(client: Any, kind: str, body: Any = None) -> tuple[str, dict[str, str]]:
    got = client.post(f"{BASE}/{kind}/connect/start", json=body, headers=auth("a_owner")) if body is not None else client.post(f"{BASE}/{kind}/connect/start", headers=auth("a_owner"))
    assert got.status_code == 200, got.text
    url = urlsplit(got.json()["authorize_url"])
    return url.netloc + url.path, {k: v[0] for k, v in parse_qs(url.query).items()}


# ============================================================================ the card
def test_the_card_offers_the_sign_in_button_only_when_our_app_is_registered_and_keeps_the_key_form() -> None:
    plain = build_registry(Settings())
    for kind in ("hubspot", "pipedrive"):
        card = describe(plain[kind], None)
        assert card["state"] == "not_connected" and "oauth" not in card and card["credentials"], kind
    settings = Settings(crm_push_hubspot_client_id=HS[0], crm_push_hubspot_client_secret=SecretStr(HS[1]), crm_push_pipedrive_client_id=PD[0], crm_push_pipedrive_client_secret=SecretStr(PD[1]))
    registry = build_registry(settings)
    hub, pipe = describe(registry["hubspot"], None), describe(registry["pipedrive"], None)
    assert hub["oauth"] == {"start": True, "variants": ["eu"]} and pipe["oauth"] == {"start": True, "variants": []}
    assert hub["credentials"] and pipe["credentials"] and pipe["settings"], "the key way is still on the card (use a key instead)"
    assert HS[1] not in json.dumps(hub) and PD[1] not in json.dumps(pipe)


# ============================================================================ HubSpot: start, callback, save
def test_hubspot_start_gives_the_consent_address_on_the_right_host() -> None:
    client, _, _, oauth = world("hubspot", FakeHttp())
    for body, host in ((None, "app.hubspot.com"), ({}, "app.hubspot.com"), ({"variant": "eu"}, "app-eu1.hubspot.com")):
        where, q = go(client, "hubspot", body)
        assert where == f"{host}/oauth/authorize" and q["client_id"] == HS[0] and q["scope"] == "oauth crm.objects.contacts.read crm.objects.contacts.write"
        assert q["redirect_uri"] == "https://api.example.test/v1/integrations/crm/hubspot/callback" and "code_challenge" not in q and HS[1] not in str(q)
        assert (parsed := oauth.signer.verify(q["state"])) is not None and parsed.kind == ("hubspot:eu" if body == {"variant": "eu"} else "hubspot")
    assert client.post(f"{BASE}/hubspot/connect/start", json={"variant": "us"}, headers=auth("a_owner")).status_code == 422
    assert client.post(f"{BASE}/hubspot/connect/start", headers=auth("a_sales")).status_code == 403


def test_hubspot_callback_exchanges_at_the_token_address_and_a_ticket_saves_it_without_settings() -> None:
    http = FakeHttp((r"POST https://api\.hubspot\.com/oauth/v3/token", ok(HS_GRANT)))
    client, repo, store, _ = world("hubspot", http)
    _, q = go(client, "hubspot", {"variant": "eu"})
    got = client.get("/v1/integrations/crm/hubspot/callback", params={"code": "eu1-code", "state": q["state"]}, follow_redirects=False)
    assert got.status_code == 303 and HS_REFRESH not in got.headers["location"]
    back = {k: v[0] for k, v in parse_qs(urlsplit(got.headers["location"]).query).items()}
    assert back["crm"] == "hubspot" and back["result"] == "ready"
    form = http.seen("oauth/v3/token")[0]["form"]
    assert form["grant_type"] == "authorization_code" and form["code"] == "eu1-code" and form["client_id"] == HS[0] and form["client_secret"] == HS[1] and form["redirect_uri"].endswith("/crm/hubspot/callback")
    saved = client.put(f"{BASE}/hubspot", json={"credentials": {"ticket": back["ticket"]}}, headers=auth("a_owner"))
    assert saved.status_code == 200 and HS_REFRESH not in saved.text
    assert read_creds(store, TENANT_A.id, uuid.UUID(str(repo.conns["hubspot"]["id"]))) == {"refresh_token": HS_REFRESH, "hub_id": "20122068"}


def test_hubspot_refuses_a_grant_without_both_contact_permissions_or_without_a_refresh_token() -> None:
    for grant in ({**HS_GRANT, "scopes": ["oauth", "crm.objects.contacts.read"]}, {k: v for k, v in HS_GRANT.items() if k != "refresh_token"}, {"error": "invalid_grant"}):
        client, _, store, _ = world("hubspot", FakeHttp((r"POST https://api\.hubspot\.com/oauth/v3/token", ok(grant))))
        _, q = go(client, "hubspot")
        got = client.get("/v1/integrations/crm/hubspot/callback", params={"code": "c", "state": q["state"]}, follow_redirects=False)
        assert "result=error" in got.headers["location"] and not store.secrets, grant


# ============================================================================ Pipedrive: start, callback (Basic auth), save
def test_pipedrive_start_callback_and_save() -> None:
    http = FakeHttp((r"POST https://oauth\.pipedrive\.com/oauth/token", ok(PD_GRANT)))
    client, repo, store, _ = world("pipedrive", http)
    where, q = go(client, "pipedrive")
    assert where == "oauth.pipedrive.com/oauth/authorize" and q["client_id"] == PD[0] and q["redirect_uri"].endswith("/crm/pipedrive/callback") and set(q) == {"client_id", "redirect_uri", "state"}
    got = client.get("/v1/integrations/crm/pipedrive/callback", params={"code": "123.456.abc", "state": q["state"]}, follow_redirects=False)
    back = {k: v[0] for k, v in parse_qs(urlsplit(got.headers["location"]).query).items()}
    assert back["result"] == "ready" and PD_REFRESH not in got.headers["location"]
    call = http.seen("oauth/token")[0]
    assert call["headers"]["Authorization"] == "Basic " + base64.b64encode(f"{PD[0]}:{PD[1]}".encode()).decode() and call["form"] == {"grant_type": "authorization_code", "code": "123.456.abc", "redirect_uri": q["redirect_uri"]}
    saved = client.put(f"{BASE}/pipedrive", json={"credentials": {"ticket": back["ticket"]}}, headers=auth("a_owner"))
    assert saved.status_code == 200
    assert read_creds(store, TENANT_A.id, uuid.UUID(str(repo.conns["pipedrive"]["id"]))) == {"refresh_token": PD_REFRESH, "api_domain": "https://acme.pipedrive.com"}
    assert client.put(f"{BASE}/pipedrive", json={"credentials": {"ticket": back["ticket"]}}, headers=auth("a_owner")).status_code == 422, "a ticket is used once"


def test_pipedrive_refuses_a_foreign_api_address_a_missing_contacts_permission_and_a_missing_refresh_token() -> None:
    for grant in ({**PD_GRANT, "api_domain": "https://evil.example.com"}, {**PD_GRANT, "api_domain": "http://acme.pipedrive.com"}, {**PD_GRANT, "scope": "base"}, {k: v for k, v in PD_GRANT.items() if k != "refresh_token"}):
        client, _, store, _ = world("pipedrive", FakeHttp((r"POST https://oauth\.pipedrive\.com/oauth/token", ok(grant))))
        _, q = go(client, "pipedrive")
        got = client.get("/v1/integrations/crm/pipedrive/callback", params={"code": "c", "state": q["state"]}, follow_redirects=False)
        assert "result=error" in got.headers["location"] and not store.secrets, grant


def test_the_key_way_still_saves_and_a_ticket_needs_our_app() -> None:
    client, repo, store, _ = world("hubspot", FakeHttp())
    key = client.put(f"{BASE}/hubspot", json={"credentials": {"token": "pat-eu1-0123456789"}}, headers=auth("a_owner"))
    assert key.status_code == 200 and read_creds(store, TENANT_A.id, uuid.UUID(str(repo.conns["hubspot"]["id"]))) == {"token": "pat-eu1-0123456789"}
    plain = CrmPush(FakeRepo(), FakeSecretStore(), build_registry(Settings()), http=FakeHttp())
    client2, _ = make_client(crm_push=plain)
    assert client2.post(f"{BASE}/hubspot/connect/start", headers=auth("a_owner")).status_code == 404, "without our app registered there is no sign-in way"
    assert client2.put(f"{BASE}/hubspot", json={"credentials": {"ticket": str(uuid.uuid4())}}, headers=auth("a_owner")).status_code == 422


# ============================================================================ the adapters
HS_MAP = MAPS["hubspot"]


def hs_http(token_answer: Answer) -> FakeHttp:
    return FakeHttp((r"POST https://api\.hubspot\.com/oauth/v3/token", token_answer), (r"POST .*/contacts/search", ok({"results": []})), (r"POST .*/objects/contacts$", ok({"id": "5"}, 201)), (r"POST .*/notes", ok({"id": "1"}, 201)),
                    (r"GET .*/contacts", ok({"results": []})))


def test_hubspot_with_a_refresh_token_asks_for_an_access_token_and_uses_it() -> None:
    a = HubSpot(*HS, clock=lambda: 10.0)
    creds = {"refresh_token": "eu1-" + uuid.uuid4().hex, "hub_id": "1"}
    http = hs_http(ok({"access_token": "AT-1", "expires_in": 1800}))
    out = a.push(http, creds, {}, HS_MAP, call_record())
    assert out.ok and out.word == "noted"
    assert http.seen("contacts/search")[0]["headers"] == {"Authorization": "Bearer AT-1"} and http.seen("oauth/v3/token")[0]["form"]["grant_type"] == "refresh_token"
    assert a.test(http, creds, {}, {}).ok and len(http.seen("oauth/v3/token")) == 1, "the access token is kept for its life"


def test_hubspot_key_way_is_unchanged_and_needs_no_client() -> None:
    http = hs_http(ok({}))
    out = HubSpot().push(http, {"token": "pat-eu1-key"}, {}, HS_MAP, call_record())
    assert out.ok and http.seen("contacts/search")[0]["headers"] == {"Authorization": "Bearer pat-eu1-key"} and not http.seen("oauth")


def test_hubspot_adopts_a_new_refresh_token_and_a_dead_grant_is_auth_and_our_client_missing_is_config() -> None:
    a = HubSpot(*HS, clock=lambda: 10.0)
    creds = {"refresh_token": "eu1-" + uuid.uuid4().hex}
    assert a.test(hs_http(ok({"access_token": "AT-2", "refresh_token": "eu1-NEW"})), creds, {}, {}).ok and creds["refresh_token"] == "eu1-NEW"
    dead = HubSpot(*HS, clock=lambda: 10.0).test(hs_http(Answer(status=400, body={"error": "invalid_grant", "status": "BAD_REFRESH_TOKEN"})), {"refresh_token": "eu1-" + uuid.uuid4().hex}, {}, {})
    assert (dead.ok, dead.word) == (False, "auth")
    assert HubSpot().test(hs_http(ok({})), {"refresh_token": "eu1-x"}, {}, {}) == Outcome(False, "config")
    other = HubSpot(*HS, clock=lambda: 10.0).test(hs_http(Answer(status=500)), {"refresh_token": "eu1-" + uuid.uuid4().hex}, {}, {})
    assert (other.ok, other.word) == (False, "server")


def pd_http(token_answer: Answer, *, found: bool = False) -> FakeHttp:
    return FakeHttp((r"POST https://oauth\.pipedrive\.com/oauth/token", token_answer), (r"GET https://acme\.pipedrive\.com/api/v2/persons/search", ok({"data": {"items": [{"item": {"id": 7}}] if found else []}})),
                    (r"POST https://acme\.pipedrive\.com/api/v2/persons", ok({"data": {"id": 9}}, 201)), (r"PATCH https://acme\.pipedrive\.com/api/v2/persons/7", ok({"data": {"id": 7}})),
                    (r"POST https://acme\.pipedrive\.com/api/v1/notes", ok({"data": {"id": 1}}, 201)), (r"GET https://acme\.pipedrive\.com/api/v1/users/me", ok({"data": {}})))


def test_pipedrive_with_a_refresh_token_uses_the_address_pipedrive_named_and_basic_auth_for_the_refresh() -> None:
    a = Pipedrive(*PD, clock=lambda: 10.0)
    creds = {"refresh_token": "v1u:" + uuid.uuid4().hex, "api_domain": "https://acme.pipedrive.com"}
    http = pd_http(ok({"access_token": "PAT-1", "refresh_token": creds["refresh_token"], "expires_in": 3600, "api_domain": "https://acme.pipedrive.com"}))
    before = dict(creds)
    out = a.push(http, creds, {}, MAPS["pipedrive"], call_record())
    assert out.ok and out.word == "noted" and creds == before, "the same refresh token comes back: nothing to write"
    assert http.seen("persons/search")[0]["headers"] == {"Authorization": "Bearer PAT-1"}
    refresh = http.seen("oauth/token")[0]
    assert refresh["headers"]["Authorization"].startswith("Basic ") and refresh["form"] == {"grant_type": "refresh_token", "refresh_token": before["refresh_token"]}
    assert a.check(creds, {}) is None and a.check({"refresh_token": "x", "api_domain": "https://evil.example.com"}, {}) == "config"


def test_pipedrive_adopts_a_new_refresh_token_and_company_address_and_a_dead_grant_is_auth() -> None:
    a = Pipedrive(*PD, clock=lambda: 10.0)
    creds = {"refresh_token": "v1u:" + uuid.uuid4().hex, "api_domain": "https://old.pipedrive.com"}
    http = pd_http(ok({"access_token": "PAT-2", "refresh_token": "v1u:NEW", "expires_in": 3600, "api_domain": "https://acme.pipedrive.com"}))
    assert a.test(http, creds, {}, {}).ok
    assert creds["refresh_token"] == "v1u:NEW" and creds["api_domain"] == "https://acme.pipedrive.com"
    for answer in (Answer(status=400, body={"error": "invalid_grant"}), Answer(status=401)):
        dead = Pipedrive(*PD, clock=lambda: 10.0).test(pd_http(answer), {"refresh_token": "v1u:" + uuid.uuid4().hex, "api_domain": "https://acme.pipedrive.com"}, {}, {})
        assert (dead.ok, dead.word) == (False, "auth"), answer.status


def test_pipedrive_key_way_is_unchanged() -> None:
    http = pd_http(ok({}), found=True)
    out = Pipedrive().push(http, {"api_token": "tok"}, {"domain": "acme"}, MAPS["pipedrive"], lead_record())
    assert out.ok and out.word == "updated" and http.seen("persons/search")[0]["headers"] == {"x-api-token": "tok"} and not http.seen("oauth")
    assert Pipedrive().check({"api_token": "tok"}, {"domain": "acme"}) is None and Pipedrive().check({"api_token": "tok"}, {}) == "config"


def test_the_worker_writes_a_rotated_hubspot_token_back() -> None:
    from tests.test_crm_push import runner_world

    http = hs_http(ok({"access_token": "AT", "refresh_token": "eu1-NEW-W"}))
    runner, repo, store, _, _ = runner_world(http)
    runner._adapters["hubspot"] = HubSpot(*HS, clock=lambda: 10.0)
    conn = repo.conns["hubspot"]
    store.put(secret_name(TENANT_A.id, uuid.UUID(conn["id"])), json.dumps({"refresh_token": "eu1-" + uuid.uuid4().hex, "hub_id": "1"}))
    repo.queue()
    assert runner.run("worker-token") == 1 and repo.recorded[0][1] is True
    assert json.loads(store.access(secret_name(TENANT_A.id, uuid.UUID(conn["id"]))) or "{}")["refresh_token"] == "eu1-NEW-W"


def test_audit_22dec_card_words_follow_the_sign_in_and_hold_no_internal_notes() -> None:
    """Audit 22 Dec (item 23 + planner): HubSpot shows only "press Connect, sign in, say yes" when the sign-in is configured; the key words never carry our own notes; Pipedrive's
    token way is in plain words and no card says a word about signing in while the sign-in is not configured; Sheets says whether the shared way exists and sends no address without the key."""
    from app.crm_push.adapters.hubspot import HubSpot as Hs
    from app.crm_push.adapters.pipedrive import Pipedrive as Pd
    from app.crm_push.registry import build_registry as build
    from app.crm_push.registry import describe as card_of

    for adapter in build(None).values():
        card = card_of(adapter, None)
        words = " ".join([*card["setup_steps"], *(c["help"] for c in card["credentials"])])
        assert "NOT tried" not in words and "not yet tried" not in words and "Stack19 on a real" not in words, adapter.spec.key
        assert "oauth" not in card and "sign in" not in words.lower().replace("sign in to the zoho", "").replace("sign in to the salesforce", "") or adapter.spec.key in ("zoho_crm", "salesforce"), adapter.spec.key
    hs_off, pd_off = card_of(Hs(), None), card_of(Pd(), None)
    assert "oauth" not in hs_off and "oauth" not in pd_off
    assert any("Personal preferences" in s and "API" in s for s in pd_off["setup_steps"]) and pd_off["setup_steps"][-1] == "Press Save and connect."
    assert not any("Connect with" in s for s in [*hs_off["setup_steps"], *pd_off["setup_steps"]])
    hs_on, pd_on = card_of(Hs("id", "secret"), None), card_of(Pd("id", "secret"), None)
    assert hs_on["oauth"]["start"] and hs_on["setup_steps"] == ["Press Connect with HubSpot, sign in to your HubSpot account and say yes when it asks."]
    assert pd_on["oauth"]["start"] and pd_on["setup_steps"] == ["Press Connect with Pipedrive, sign in to your Pipedrive account and say yes when it asks."]
    assert hs_on["credentials"] == hs_off["credentials"], "the key way stays under 'use a key instead'"
    sheets = card_of(build(None)["google_sheets"], None)
    assert sheets["share_available"] is False and "shared" not in sheets and "Apps Script" in sheets["setup_steps"][0]
    assert "share_available" not in hs_off
