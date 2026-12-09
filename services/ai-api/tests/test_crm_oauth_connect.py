"""Connect with Zoho (app/crm_push/oauth_connect.py): the signed state, the consent address, the callback that parks the grant, the ticket that saves it, and every way it can fail, with a FAKE Zoho. Nothing
here touches the real Zoho (PROVIDER-WAITING: our client is not registered)."""

# ruff: noqa: E501

from __future__ import annotations

import json
import uuid
from typing import Any
from urllib.parse import parse_qs, urlsplit

import pytest
from pydantic import SecretStr

from app.config import Settings
from app.crm_push.adapters.base import Outcome
from app.crm_push.adapters.oauth import ZohoCrm
from app.crm_push.oauth_connect import OAuthConnect, SalesforceProvider, Signer, ZohoProvider
from app.crm_push.registry import build_registry, describe
from app.crm_push.service import CrmPush, read_creds
from app.crm_push.wiring import _oauth
from app.google_calendar.state import StateSigner
from app.workspace_secrets import FakeSecretStore
from tests.fakes import TENANT_A, auth, make_client
from tests.test_crm_push import BASE, FakeHttp, FakeRepo, call_record, ok

KEY = b"k" * 32
REDIRECT = "https://api.example.test/v1/integrations/crm/zoho_crm/callback"
WEB = "https://app.example.test"
REFRESH = "1000.refresh-token-0123456789abcdef.0123456789"
GRANT = {"access_token": "1000.access", "refresh_token": REFRESH, "api_domain": "https://www.zohoapis.in", "token_type": "Bearer", "expires_in": 3600}


class Clock:
    def __init__(self) -> None:
        self.now = 1_800_000_000.0

    def __call__(self) -> float:
        return self.now


def world(*, registered: bool = True, grant: Any = None, clock: Clock | None = None) -> tuple[Any, FakeRepo, FakeSecretStore, FakeHttp, OAuthConnect | None, Clock]:
    clock = clock or Clock()
    repo, store = FakeRepo(), FakeSecretStore()
    http = FakeHttp((r"POST https://accounts\.zoho\.in/oauth/v2/token", ok(GRANT if grant is None else grant)), (r"POST https://accounts\.zoho\.com/oauth/v2/token", ok(GRANT)))
    settings = Settings(crm_push_zoho_client_id="1000.CLIENTID" if registered else None, crm_push_zoho_client_secret=SecretStr("client-secret-0123456789") if registered else None)
    service = CrmPush(repo, store, build_registry(settings), http=http)
    oauth = OAuthConnect(store, Signer(KEY, clock=clock), {"zoho_crm": ZohoProvider("1000.CLIENTID", "client-secret-0123456789")}, http, redirect_base="https://api.example.test", web_base=WEB, clock=clock) if registered else None
    service.oauth = oauth
    client, _ = make_client(crm_push=service)
    return client, repo, store, http, oauth, clock


def start(client: Any, user: str = "a_owner") -> Any:
    return client.post(f"{BASE}/zoho_crm/connect/start", headers=auth(user))


def state_of(response: Any) -> str:
    return str(parse_qs(urlsplit(response.json()["authorize_url"]).query)["state"][0])


def callback(client: Any, **params: str) -> Any:
    return client.get("/v1/integrations/crm/zoho_crm/callback", params=params, follow_redirects=False)


def where(response: Any) -> tuple[str, dict[str, str]]:
    parts = urlsplit(response.headers["location"])
    return parts.scheme + "://" + parts.netloc + parts.path, {k: v[0] for k, v in parse_qs(parts.query).items()}


# ============================================================================ the card
def test_the_card_needs_setup_by_us_until_our_client_is_registered_and_then_offers_connect_without_any_secret() -> None:
    plain = build_registry(Settings())["zoho_crm"]
    assert describe(plain, None)["state"] == "needs_setup" and "oauth" not in describe(plain, None)
    registered = build_registry(Settings(crm_push_zoho_client_id="1000.CLIENTID", crm_push_zoho_client_secret=SecretStr("client-secret-0123456789")))["zoho_crm"]
    card = describe(registered, None)
    assert card["state"] == "not_connected" and card["oauth"] == {"start": True, "variants": []} and card["credentials"] == []
    assert "client-secret" not in json.dumps(card) and "CLIENTID" not in json.dumps(card)
    assert describe(build_registry(Settings())["salesforce"], None)["state"] == "needs_setup", "Salesforce is not part of this step"


# ============================================================================ start
def test_start_gives_zohos_consent_address_with_a_signed_state_for_this_workspace_and_person() -> None:
    client, _, _, _, oauth, clock = world()
    got = start(client)
    assert got.status_code == 200
    url = urlsplit(got.json()["authorize_url"])
    q = {k: v[0] for k, v in parse_qs(url.query).items()}
    assert (url.scheme, url.netloc, url.path) == ("https", "accounts.zoho.com", "/oauth/v2/auth")
    assert q["client_id"] == "1000.CLIENTID" and q["response_type"] == "code" and q["access_type"] == "offline" and q["redirect_uri"] == REDIRECT
    assert q["scope"] == ZohoProvider.SCOPES and "client-secret" not in got.text, "the client secret never leaves the server"
    assert oauth is not None and (parsed := oauth.signer.verify(q["state"])) is not None and parsed.tenant_id == TENANT_A.id and parsed.kind == "zoho_crm"
    assert got.json()["expires_at"] == int(clock.now) + 600


def test_start_is_for_the_owner_or_an_admin_only_refuses_before_registration_and_is_rate_limited() -> None:
    client, _, _, _, _, _ = world()
    for user in ("a_sales", "a_viewer", "b_owner", "outsider"):
        assert start(client, user).status_code in (403, 404), user
    assert client.post(f"{BASE}/zoho_crm/connect/start").status_code == 401
    assert client.post(f"{BASE}/hubspot/connect/start", headers=auth("a_owner")).status_code == 404, "a key tool has no browser flow"
    assert start(client, "a_admin").status_code == 200
    statuses = [start(client).status_code for _ in range(8)]
    assert statuses.count(429) >= 1 and 200 in statuses
    early, _, _, _, _, _ = world(registered=False)
    refused = start(early)
    assert refused.status_code == 409 and refused.json()["error"]["code"] == "needs_setup_by_us"


# ============================================================================ the callback
def test_the_callback_exchanges_the_code_parks_the_grant_and_sends_the_browser_back_with_a_ticket_and_no_secret_in_the_address() -> None:
    client, _, store, http, oauth, _ = world()
    state = state_of(start(client))
    got = callback(client, code="1000.the-grant-code", state=state, **{"accounts-server": "https://accounts.zoho.in", "location": "in"})
    assert got.status_code == 303
    page, q = where(got)
    assert page == f"{WEB}/app/tenants/{TENANT_A.id}/connectors" and q["crm"] == "zoho_crm" and q["result"] == "ready" and uuid.UUID(q["ticket"])
    assert REFRESH not in got.headers["location"] and "client-secret" not in got.headers["location"] and got.headers["cache-control"] == "no-store"
    token_call = http.seen("accounts.zoho.in/oauth/v2/token")[0]
    assert token_call["form"] == {"grant_type": "authorization_code", "client_id": "1000.CLIENTID", "client_secret": "client-secret-0123456789", "redirect_uri": REDIRECT, "code": "1000.the-grant-code"}
    assert oauth is not None and store.access(oauth.pending_name(TENANT_A.id, uuid.UUID(q["ticket"]))) is not None, "the grant is parked in the secret store"


def test_the_ticket_saves_the_connection_once_for_the_same_person_in_the_same_workspace_and_the_parked_grant_is_gone() -> None:
    client, repo, store, _, oauth, _ = world()
    q = where(callback(client, code="c", state=state_of(start(client)), **{"accounts-server": "https://accounts.zoho.in"}))[1]
    assert oauth is not None
    saved = client.put(f"{BASE}/zoho_crm", json={"credentials": {"ticket": q["ticket"]}}, headers=auth("a_owner"))
    assert saved.status_code == 200 and REFRESH not in saved.text
    assert REFRESH not in json.dumps(list(repo.conns.values()), default=str), "the grant is in the secret store, never in the database"
    conn = repo.conns["zoho_crm"]
    assert read_creds(store, TENANT_A.id, uuid.UUID(str(conn["id"]))) == {"refresh_token": REFRESH, "accounts_server": "accounts.zoho.in", "api_domain": "https://www.zohoapis.in"}
    assert store.access(oauth.pending_name(TENANT_A.id, uuid.UUID(q["ticket"]))) is None, "used up"
    again = client.put(f"{BASE}/zoho_crm", json={"credentials": {"ticket": q["ticket"]}}, headers=auth("a_owner"))
    assert again.status_code == 422 and again.json()["error"]["code"] == "ticket_invalid"


def test_a_ticket_is_no_use_to_another_person_another_workspace_a_later_time_or_a_made_up_id() -> None:
    client, _, store, _, oauth, clock = world()
    assert oauth is not None

    def fresh() -> str:
        return where(callback(client, code="c", state=state_of(start(client, "a_owner")), **{"accounts-server": "https://accounts.zoho.in"}))[1]["ticket"]

    ticket = fresh()
    other_person = client.put(f"{BASE}/zoho_crm", json={"credentials": {"ticket": ticket}}, headers=auth("a_admin"))
    assert other_person.status_code == 422 and other_person.json()["error"]["code"] == "ticket_invalid"
    assert store.access(oauth.pending_name(TENANT_A.id, uuid.UUID(ticket))) is None, "a wrong person burns it: the grant is not left lying around"
    ticket = fresh()
    assert client.put(f"{BASE}/zoho_crm", json={"credentials": {"ticket": ticket}}, headers=auth("b_owner")).status_code in (403, 404)
    ticket = fresh()
    clock.now += 601
    late = client.put(f"{BASE}/zoho_crm", json={"credentials": {"ticket": ticket}}, headers=auth("a_owner"))
    assert late.status_code == 422 and late.json()["error"]["code"] == "ticket_invalid"
    for junk in ("not-a-uuid", str(uuid.uuid4()), ""):
        assert client.put(f"{BASE}/zoho_crm", json={"credentials": {"ticket": junk}}, headers=auth("a_owner")).status_code == 422
    assert client.put(f"{BASE}/zoho_crm", json={"credentials": {"refresh_token": REFRESH, "accounts_server": "accounts.zoho.in", "api_domain": "https://www.zohoapis.in"}}, headers=auth("a_owner")).status_code == 422, "a grant cannot be pasted: only a ticket from the callback"


@pytest.mark.parametrize(("make_params", "result"), [
    (lambda s: {"code": "c", "state": "garbage", "accounts-server": "https://accounts.zoho.in"}, "invalid"),
    (lambda s: {"code": "c", "state": s + "x", "accounts-server": "https://accounts.zoho.in"}, "invalid"),
    (lambda s: {"state": s, "error": "access_denied"}, "denied"),
    (lambda s: {"state": s}, "denied"),
    (lambda s: {"code": "c", "state": s, "accounts-server": "https://evil.example.com"}, "error"),
    (lambda s: {"code": "c", "state": s}, "error"),
])
def test_every_way_the_callback_can_go_wrong_ends_in_one_closed_word_and_no_grant(make_params: Any, result: str) -> None:
    client, _, store, http, _, _ = world()
    got = callback(client, **make_params(state_of(start(client))))
    assert got.status_code == 303 and where(got)[1]["result"] == result and "ticket" not in where(got)[1]
    assert not http.seen("evil.example.com") and not store.secrets, "nothing was asked of a foreign address and nothing is parked"


def test_a_token_answer_without_a_refresh_token_or_with_a_foreign_api_domain_is_an_error_even_when_zoho_says_200() -> None:
    for grant in ({"error": "invalid_code"}, {"access_token": "x", "api_domain": "https://www.zohoapis.in"}, {"refresh_token": REFRESH, "api_domain": "https://evil.example.com"}, {"refresh_token": REFRESH}):
        client, _, store, _, _, _ = world(grant=grant)
        got = callback(client, code="c", state=state_of(start(client)), **{"accounts-server": "https://accounts.zoho.in"})
        assert where(got)[1]["result"] == "error" and not store.secrets, grant


def test_a_state_is_good_once_and_only_for_its_own_connector_and_for_ten_minutes() -> None:
    client, _, _, _, oauth, clock = world()
    state = state_of(start(client))
    first = callback(client, code="c", state=state, **{"accounts-server": "https://accounts.zoho.in"})
    assert where(first)[1]["result"] == "ready"
    replay = callback(client, code="c2", state=state, **{"accounts-server": "https://accounts.zoho.in"})
    assert where(replay)[1]["result"] == "expired", "the same state again finds the parked grant: refused"
    assert oauth is not None
    foreign = oauth.signer.sign(TENANT_A.id, uuid.uuid4(), uuid.uuid4(), "salesforce")
    assert where(callback(client, code="c", state=foreign, **{"accounts-server": "https://accounts.zoho.in"}))[1]["result"] == "invalid"
    old = state_of(start(client))
    clock.now += 601
    assert where(callback(client, code="c", state=old, **{"accounts-server": "https://accounts.zoho.in"}))[1]["result"] == "invalid"


def test_the_callback_is_a_404_when_connectors_are_off_the_tool_is_unknown_or_our_client_is_not_registered() -> None:
    off, _, _, _, _, _ = make_client(crm_push=None)[0], None, None, None, None, None
    assert off.get("/v1/integrations/crm/zoho_crm/callback", follow_redirects=False).status_code == 404
    client, _, _, _, _, _ = world()
    assert client.get("/v1/integrations/crm/hubspot/callback", follow_redirects=False).status_code == 404
    assert client.get("/v1/integrations/crm/Not%20A%20Tool/callback", follow_redirects=False).status_code == 404
    early, _, _, _, _, _ = world(registered=False)
    assert early.get("/v1/integrations/crm/zoho_crm/callback", follow_redirects=False).status_code == 404


# ============================================================================ the state and the pieces
def test_the_state_is_ours_only_and_a_google_calendar_state_cannot_stand_in_for_it() -> None:
    a, b = Signer(KEY), Signer(b"j" * 32)
    t, m, n = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    state = a.sign(t, m, n, "zoho_crm")
    assert (p := a.verify(state)) is not None and (p.tenant_id, p.member_id, p.nonce, p.kind) == (t, m, n, "zoho_crm")
    altered = state[:-2] + ("AB" if state.endswith("AA") else "AA")   # never the real one (about 1 run in 1000 it ended in AA)
    assert b.verify(state) is None and a.verify(altered) is None and a.verify("") is None and a.verify("a.b.c") is None
    assert a.verify(StateSigner(KEY).sign(t, m, n)) is None and StateSigner(KEY).verify(state) is None
    with pytest.raises(ValueError):
        Signer(b"short")
    assert "k" * 32 not in repr(a) and "redacted" in repr(ZohoProvider("id", "secret")) and "secret" not in repr(ZohoProvider("id", "secret")).replace("redacted", "")


def test_the_flow_exists_only_with_everything_it_needs() -> None:
    store, http = FakeSecretStore(), FakeHttp()
    full: dict[str, Any] = {"crm_push_zoho_client_id": "1000.CLIENTID", "crm_push_zoho_client_secret": SecretStr("client-secret-0123456789"), "public_base_url": "https://api.example.test", "suppression_hmac_key": SecretStr("h" * 32), "public_web_base_url": WEB}
    assert _oauth(Settings(**full), store, http) is not None
    for missing in ("crm_push_zoho_client_id", "crm_push_zoho_client_secret", "public_base_url", "suppression_hmac_key"):
        assert _oauth(Settings(**{k: v for k, v in full.items() if k != missing}), store, http) is None, missing
    assert _oauth(Settings(**{**full, "public_base_url": "http://api.example.test"}), store, http) is None, "https only"
    assert _oauth(Settings(**full), None, http) is None, "no secret store"
    assert _oauth(Settings(**{k: v for k, v in full.items() if k != "public_web_base_url"}), store, http) is not None, "in development the web address falls back to localhost, like Google Calendar"


def test_the_parked_grant_is_what_the_zoho_adapter_expects_and_a_push_works_with_it() -> None:
    client, repo, store, http, _, _ = world()
    q = where(callback(client, code="c", state=state_of(start(client)), **{"accounts-server": "https://accounts.zoho.in"}))[1]
    client.put(f"{BASE}/zoho_crm", json={"credentials": {"ticket": q["ticket"]}}, headers=auth("a_owner"))
    creds = read_creds(store, TENANT_A.id, uuid.UUID(str(repo.conns["zoho_crm"]["id"])))
    assert creds is not None
    zoho = FakeHttp((r"POST https://accounts\.zoho\.in/oauth/v2/token", ok({"access_token": "tok", "expires_in": 3600})),
                    (r"POST https://www\.zohoapis\.in/crm/v6/Leads/upsert", ok({"data": [{"code": "SUCCESS", "action": "insert", "details": {"id": "99"}}]})))
    out = ZohoCrm("1000.CLIENTID", "client-secret-0123456789").push(zoho, creds, {}, {"name": "Last_Name", "phone": "Phone"}, call_record(outcome=""))
    assert isinstance(out, Outcome) and out.ok and out.word in ("created", "noted")


# ============================================================================ Salesforce (the same flow, with PKCE and a sandbox choice)
SF_REFRESH = "5Aep861.sf-refresh-token-0123456789"
SF_GRANT = {"access_token": "00Dxx!AQ.access", "refresh_token": SF_REFRESH, "instance_url": "https://acme.my.salesforce.com", "id": "https://login.salesforce.com/id/00D/005", "token_type": "Bearer", "issued_at": "1800000000000"}
SF_CALLBACK = "/v1/integrations/crm/salesforce/callback"


def sf_world(*, grant: Any = None) -> tuple[Any, FakeRepo, FakeSecretStore, FakeHttp, OAuthConnect, Clock]:
    clock = Clock()
    repo, store = FakeRepo(), FakeSecretStore()
    http = FakeHttp((r"POST https://((login|test)\.salesforce\.com|[a-z0-9.-]+\.my\.salesforce\.com)/services/oauth2/token", ok(SF_GRANT if grant is None else grant)))
    settings = Settings(crm_push_salesforce_client_id="3MVG9.CLIENTID", crm_push_salesforce_client_secret=SecretStr("sf-client-secret-0123456789"))
    service = CrmPush(repo, store, build_registry(settings), http=http)
    oauth = OAuthConnect(store, Signer(KEY, clock=clock), {"salesforce": SalesforceProvider("3MVG9.CLIENTID", "sf-client-secret-0123456789")}, http, redirect_base="https://api.example.test", web_base=WEB, clock=clock)
    service.oauth = oauth
    client, _ = make_client(crm_push=service)
    return client, repo, store, http, oauth, clock


def sf_start(client: Any, body: Any = None) -> Any:
    return client.post(f"{BASE}/salesforce/connect/start", json=body, headers=auth("a_owner")) if body is not None else client.post(f"{BASE}/salesforce/connect/start", headers=auth("a_owner"))


def test_the_salesforce_card_is_connectable_once_our_app_is_registered() -> None:
    assert describe(build_registry(Settings())["salesforce"], None)["state"] == "needs_setup"
    card = describe(build_registry(Settings(crm_push_salesforce_client_id="3MVG9.CLIENTID", crm_push_salesforce_client_secret=SecretStr("sf-client-secret-0123456789")))["salesforce"], None)
    assert card["state"] == "not_connected" and card["oauth"] == {"start": True, "variants": ["sandbox", "my_domain"]} and "sf-client-secret" not in json.dumps(card)


def test_salesforce_start_gives_the_login_address_with_pkce_and_a_sandbox_choice() -> None:
    client, _, _, _, oauth, _ = sf_world()
    for body, host in ((None, "login.salesforce.com"), ({}, "login.salesforce.com"), ({"variant": "sandbox"}, "test.salesforce.com")):
        got = sf_start(client, body)
        assert got.status_code == 200, (body, got.text)
        url = urlsplit(got.json()["authorize_url"])
        q = {k: v[0] for k, v in parse_qs(url.query).items()}
        assert (url.netloc, url.path) == (host, "/services/oauth2/authorize") and q["scope"] == "api refresh_token" and q["prompt"] == "consent" and q["response_type"] == "code" and q["client_id"] == "3MVG9.CLIENTID"
        assert q["code_challenge_method"] == "S256" and len(q["code_challenge"]) == 43 and q["redirect_uri"] == "https://api.example.test/v1/integrations/crm/salesforce/callback" and "sf-client-secret" not in got.text
        assert (parsed := oauth.signer.verify(q["state"])) is not None and parsed.kind == ("salesforce:sandbox" if body == {"variant": "sandbox"} else "salesforce")
    assert sf_start(client, {"variant": "production"}).status_code == 422, "only the offered words"
    assert sf_start(client, {"variant": "Sandbox"}).status_code == 422 and sf_start(client, {"extra": 1}).status_code == 422


def test_salesforce_callback_exchanges_with_the_verifier_at_the_right_login_host_and_the_ticket_saves_the_grant() -> None:
    for body, host in ((None, "login.salesforce.com"), ({"variant": "sandbox"}, "test.salesforce.com")):
        client, repo, store, http, oauth, _ = sf_world()
        q = {k: v[0] for k, v in parse_qs(urlsplit(sf_start(client, body).json()["authorize_url"]).query).items()}
        got = client.get(SF_CALLBACK, params={"code": "aPrx.code", "state": q["state"]}, follow_redirects=False)
        assert got.status_code == 303 and SF_REFRESH not in got.headers["location"]
        ticket = {k: v[0] for k, v in parse_qs(urlsplit(got.headers["location"]).query).items()}
        assert ticket["crm"] == "salesforce" and ticket["result"] == "ready"
        call = http.seen("services/oauth2/token")[0]
        assert call["url"] == f"https://{host}/services/oauth2/token" and call["form"]["grant_type"] == "authorization_code" and call["form"]["code"] == "aPrx.code"
        assert (signed := oauth.signer.verify(q["state"])) is not None and call["form"]["code_verifier"] == oauth.signer.code_verifier(signed.nonce), "the PKCE verifier is made again from the state, never stored"
        saved = client.put(f"{BASE}/salesforce", json={"credentials": {"ticket": ticket["ticket"]}}, headers=auth("a_owner"))
        assert saved.status_code == 200 and SF_REFRESH not in saved.text
        assert read_creds(store, TENANT_A.id, uuid.UUID(str(repo.conns["salesforce"]["id"]))) == {"refresh_token": SF_REFRESH, "login_host": host, "instance_url": "https://acme.my.salesforce.com"}


def test_salesforce_refuses_a_foreign_instance_address_a_missing_refresh_token_and_a_zoho_state() -> None:
    for grant in ({**SF_GRANT, "instance_url": "https://evil.example.com"}, {k: v for k, v in SF_GRANT.items() if k != "refresh_token"}, {"error": "invalid_grant"}):
        client, _, store, _, _, _ = sf_world(grant=grant)
        q = {k: v[0] for k, v in parse_qs(urlsplit(sf_start(client).json()["authorize_url"]).query).items()}
        got = client.get(SF_CALLBACK, params={"code": "c", "state": q["state"]}, follow_redirects=False)
        assert "result=error" in got.headers["location"] and not store.secrets, grant
    client, _, store, _, oauth, _ = sf_world()
    foreign = oauth.signer.sign(TENANT_A.id, uuid.uuid4(), uuid.uuid4(), "zoho_crm")
    assert "result=invalid" in client.get(SF_CALLBACK, params={"code": "c", "state": foreign}, follow_redirects=False).headers["location"]
    odd = oauth.signer.sign(TENANT_A.id, uuid.uuid4(), uuid.uuid4(), "salesforce:production")
    assert "result=invalid" in client.get(SF_CALLBACK, params={"code": "c", "state": odd}, follow_redirects=False).headers["location"], "an unknown variant in a signed state is still refused"


def test_the_parked_salesforce_grant_is_what_the_adapter_expects_and_a_push_works_with_it() -> None:
    from app.crm_push.adapters.oauth import Salesforce

    client, repo, store, _, _, _ = sf_world()
    q = {k: v[0] for k, v in parse_qs(urlsplit(sf_start(client).json()["authorize_url"]).query).items()}
    ticket = {k: v[0] for k, v in parse_qs(urlsplit(client.get(SF_CALLBACK, params={"code": "c", "state": q["state"]}, follow_redirects=False).headers["location"]).query).items()}["ticket"]
    client.put(f"{BASE}/salesforce", json={"credentials": {"ticket": ticket}}, headers=auth("a_owner"))
    creds = read_creds(store, TENANT_A.id, uuid.UUID(str(repo.conns["salesforce"]["id"])))
    assert creds is not None
    sf = FakeHttp((r"POST https://login\.salesforce\.com/services/oauth2/token", ok({"access_token": "tok"})), (r"GET https://acme\.my\.salesforce\.com/services/data/.*/query", ok({"records": []})),
                  (r"POST https://acme\.my\.salesforce\.com/services/data/.*/sobjects/Lead", ok({"id": "00Q1", "success": True})))
    out = Salesforce("3MVG9.CLIENTID", "sf-client-secret-0123456789").push(sf, creds, {}, {"name": "LastName", "phone": "Phone"}, call_record(outcome=""))
    assert out.ok and out.word in ("created", "noted")


# ============================================================================ Salesforce: the org's own domain ("My Salesforce address is different")
def test_salesforce_my_domain_goes_to_the_orgs_own_host_for_the_sign_in_and_the_exchange_and_refuses_anything_else() -> None:
    mine = "orgfarm-f5a2e0562a-dev-ed.develop.my.salesforce.com"
    for pasted in (f"https://{mine}", f"https://{mine}/lightning/page/home", mine.upper(), f"  {mine}  "):
        client, repo, store, http, oauth, _ = sf_world()
        got = sf_start(client, {"variant": "my_domain", "host": pasted})
        assert got.status_code == 200, (pasted, got.text)
        url = urlsplit(got.json()["authorize_url"])
        q = {k: v[0] for k, v in parse_qs(url.query).items()}
        assert (url.netloc, url.path) == (mine, "/services/oauth2/authorize") and q["prompt"] == "consent" and q["code_challenge_method"] == "S256"
        assert oauth.signer.verify(q["state"]).kind == f"salesforce:my_domain:{mine}"   # type: ignore[union-attr]
        back = client.get(SF_CALLBACK, params={"code": "c", "state": q["state"]}, follow_redirects=False)
        ticket = {k: v[0] for k, v in parse_qs(urlsplit(back.headers["location"]).query).items()}
        assert ticket["result"] == "ready" and http.seen("services/oauth2/token")[0]["url"] == f"https://{mine}/services/oauth2/token"
        client.put(f"{BASE}/salesforce", json={"credentials": {"ticket": ticket["ticket"]}}, headers=auth("a_owner"))
        assert read_creds(store, TENANT_A.id, uuid.UUID(str(repo.conns["salesforce"]["id"])))["login_host"] == mine  # type: ignore[index]
    client, *_ = sf_world()
    for bad in (None, "", "login.salesforce.com", "evil.example.com", "acme.my.salesforce.com.evil.com", "https://evil.com/acme.my.salesforce.com", "acme.salesforce.com", "http://", "x" * 250):
        got = sf_start(client, {"variant": "my_domain", **({} if bad is None else {"host": bad})})
        assert got.status_code == 422, bad
    assert sf_start(client, {"variant": "sandbox", "host": "acme.my.salesforce.com"}).status_code in (200, 422)
    zoho = client.post(f"{BASE}/zoho_crm/connect/start", json={"host": "acme.my.salesforce.com"}, headers=auth("a_owner"))
    assert zoho.status_code in (409, 422), "a host is for Salesforce's own domain choice only"


def test_a_signed_my_domain_state_with_a_foreign_host_is_refused_at_the_callback() -> None:
    client, _, store, _, oauth, _ = sf_world()
    foreign = oauth.signer.sign(TENANT_A.id, uuid.uuid4(), uuid.uuid4(), "salesforce:my_domain:evil.example.com")
    assert "result=invalid" in client.get(SF_CALLBACK, params={"code": "c", "state": foreign}, follow_redirects=False).headers["location"] or not store.secrets
    assert not store.secrets


def test_a_parked_grant_is_made_with_a_lifetime_so_an_untaken_one_removes_itself() -> None:
    client, _, store, _, _, _ = world()
    back = client.get("/v1/integrations/crm/zoho_crm/callback", params={"code": "1000.code", "state": state_of(start(client)), "accounts-server": "https://accounts.zoho.in"}, follow_redirects=False)
    ticket = {k: v[0] for k, v in parse_qs(urlsplit(back.headers["location"]).query).items()}["ticket"]
    name = OAuthConnect.pending_name(TENANT_A.id, uuid.UUID(ticket))
    assert store.ttls[name] == 3600 and name in store.secrets


def test_the_google_secret_store_asks_secret_manager_for_the_lifetime_only_when_given() -> None:
    import httpx

    from app.workspace_secrets import GcpSecretStore

    seen: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if "metadata" in str(request.url):
            return httpx.Response(200, json={"access_token": "t", "expires_in": 3000})
        if request.method == "POST" and request.url.path.endswith("/secrets"):
            seen.append(json.loads(request.content))
            return httpx.Response(200, json={})
        if request.url.path.endswith(":addVersion"):
            return httpx.Response(200, json={"name": "projects/p/secrets/x/versions/1"})
        return httpx.Response(200, json={"versions": []})

    store = GcpSecretStore("project-abc12", client=httpx.Client(transport=httpx.MockTransport(handler)))
    store.put("one", "v", ttl_s=3600)
    store.put("two", "v")
    assert seen[0]["ttl"] == "3600s" and "ttl" not in seen[1]
