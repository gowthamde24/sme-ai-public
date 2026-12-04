"""Connect with Facebook (docs/contracts/meta-lead-ads.md pieces 5): start, the callback, the Page list, the Page choice, the card and the settings. Fakes only: no network, no database."""

# ruff: noqa: E501

from __future__ import annotations

import logging
import urllib.parse
from typing import Any

import pytest

from app.config import ConfigurationError, Settings
from app.google_calendar.state import StateSigner
from app.lead_sources import cards as cards_mod
from app.lead_sources.meta import MetaError
from app.lead_sources.meta_connect import RETURN_PATH, user_hash
from app.lead_sources.meta_graph import REQUIRED_PERMISSIONS, MetaPageAccess
from app.lead_sources.meta_wiring import build_meta_leads
from app.lead_sources.service import LeadSourcesService
from app.lead_sources.wiring import build_lead_sources
from app.tenancy.repository import TokenRejected
from tests.dr_sources_fakes import FakeLeadSourcesRepository, Receiver
from tests.fakes import TENANT_A, TENANT_B, USERS, auth, make_client
from tests.meta_leads_fakes import APP_SECRET, BASE, VERIFY, WEB, WORKER, World

A = f"/v1/tenants/{TENANT_A.id}/lead-sources"
FINISH = "/v1/integrations/meta-leads/finish"
PAGE = "100000000000001"
RETURN = f"{WEB}/app/tenants/{TENANT_A.id}/lead-sources?meta="


def api(world: World | None, **kw: Any) -> tuple[Any, LeadSourcesService]:
    service = LeadSourcesService(FakeLeadSourcesRepository(), receiver=Receiver(), public_base_url=BASE)
    service.attach_meta_leads(world.service if world is not None else None)
    client, _ = make_client(lead_sources=service, **kw)
    return client, service


def owner(who: str = "a_owner") -> dict[str, str]:
    return auth(who, aal="aal2")


def returned(client: Any, state: str, **query: str) -> str:
    r = client.post(FINISH, json={"state": state, **query}, headers=owner())   # the web's return page, with the person's own session
    assert r.status_code == 200 and r.headers["cache-control"] == "no-store", r.text
    got = r.json()
    page = f"/app/tenants/{got['tenant_id']}/lead-sources" if got["tenant_id"] else "/app"
    return f"{WEB}{page}?meta={got['result']}"   # where the web goes next


def card_of(client: Any) -> dict[str, Any]:
    return next(c for c in client.get(f"{A}/cards", headers=owner()).json()["items"] if c["kind"] == "meta")


# ============================================================================ the flag
ROUTES = [("post", f"{A}/meta/connect"), ("get", f"{A}/meta/pages"), ("post", f"{A}/meta/pages/{PAGE}/select"), ("post", FINISH)]


@pytest.mark.parametrize(("method", "path"), ROUTES)
def test_with_the_flag_off_every_route_answers_404(method: str, path: str) -> None:
    client, _ = api(None)
    r = getattr(client, method)(path, headers=owner(), **({"json": {"state": "x"}} if path == FINISH else {}))
    assert r.status_code == 404 and r.json()["error"]["code"] == "not_found"


def test_the_flag_is_off_by_default_and_builds_nothing() -> None:
    settings = Settings(_env_file=None, api_env="development")  # type: ignore[call-arg]
    assert settings.meta_leads_connect == "off" and build_meta_leads(settings, "http://rest", "http://auth", "anon") is None


def test_on_without_what_it_needs_the_process_does_not_start() -> None:
    def built(**kw: Any) -> Any:
        return build_meta_leads(Settings(_env_file=None, api_env=kw.pop("api_env", "development"), meta_leads_connect="on", **kw), "http://rest", "http://auth", "anon", for_api=kw.get("for_api", True))  # type: ignore[call-arg]

    with pytest.raises(ConfigurationError, match="META_LEAD_PROVIDER"):
        built()
    with pytest.raises(ConfigurationError, match="development only"):
        built(api_env="staging", meta_lead_provider="fake")
    with pytest.raises(ConfigurationError) as caught:
        built(meta_lead_provider="graph")
    for name in ("META_LEADS_APP_ID", "META_LEADS_APP_SECRET", "META_LEADS_CONFIG_ID", "META_LEADS_VERIFY_TOKEN", "WORKSPACE_SECRETS", "SCHEDULER_EMAIL", "PUBLIC_BASE_URL"):
        assert name in str(caught.value), name


FULL: dict[str, Any] = dict(meta_leads_connect="on", meta_lead_provider="graph", meta_leads_app_id="1111", meta_leads_app_secret="leads-secret-value", meta_leads_config_id="2222", meta_leads_verify_token="leads-verify-value",
                            workspace_secrets="fake", scheduler_email="worker@example.test", scheduler_password="not-a-real-password", public_base_url=BASE, public_web_base_url=WEB)


def built_with(**kw: Any) -> Any:
    for_api = kw.pop("for_api", True)
    return build_meta_leads(Settings(_env_file=None, api_env="development", **{**FULL, **kw}), "http://rest", "http://auth", "anon", for_api=for_api)  # type: ignore[call-arg]


def test_it_builds_with_its_own_settings_and_the_worker_needs_fewer() -> None:
    service = built_with()
    assert service is not None and service.redirect_uri == WEB + RETURN_PATH and "leads-secret-value" not in repr(service)
    assert built_with(for_api=False, meta_leads_config_id=None, meta_leads_verify_token=None, public_base_url=None, public_web_base_url=None) is not None


@pytest.mark.parametrize(("mine", "theirs"), [("meta_leads_app_id", "whatsapp_app_id"), ("meta_leads_app_secret", "whatsapp_app_secret"), ("meta_leads_config_id", "whatsapp_embedded_config_id"), ("meta_leads_verify_token", "whatsapp_verify_token")])
def test_a_whatsapp_setting_is_never_accepted_as_a_lead_ads_setting(mine: str, theirs: str) -> None:
    with pytest.raises(ConfigurationError, match=mine.upper()):
        built_with(**{theirs: FULL[mine]})


def test_with_connect_on_the_single_page_webhook_settings_are_not_needed_and_that_path_is_closed() -> None:
    settings = Settings(_env_file=None, api_env="development", meta_leads_connect="on", meta_lead_provider="graph")  # type: ignore[call-arg]
    service = build_lead_sources(settings, "http://rest", "http://auth", "anon", None)
    assert service.meta is None, "no installation-wide Page token"
    client, _ = make_client(lead_sources=service)
    assert client.post("/v1/lead-intake/meta/" + "a" * 32, json={}).status_code == 503
    with pytest.raises(ConfigurationError, match="META_PAGE_TOKEN"):
        build_lead_sources(Settings(_env_file=None, api_env="development", meta_lead_provider="graph"), "http://rest", "http://auth", "anon", None)  # type: ignore[call-arg]


# ============================================================================ start
@pytest.mark.parametrize("who", ["a_owner", "a_admin"])
def test_an_owner_or_admin_gets_facebooks_address_with_a_signed_state(who: str) -> None:
    world = World()
    client, _ = api(world)
    r = client.post(f"{A}/meta/connect", headers=owner(who), json={})
    assert r.status_code == 200 and set(r.json()) == {"authorize_url"} and r.headers["cache-control"] == "no-store"
    query = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(r.json()["authorize_url"]).query))
    assert query["redirect_uri"] == WEB + RETURN_PATH and world.service.signer.verify(query["state"]) is not None
    assert StateSigner(APP_SECRET.encode()).verify(query["state"]) is None, "a key of its own: the calendar's signer with the same secret does not accept it"


@pytest.mark.parametrize("who", ["a_sales", "a_viewer"])
def test_sales_and_viewers_get_nothing(who: str) -> None:
    world = World()
    client, _ = api(world)
    for method, path in ROUTES[:3]:
        assert getattr(client, method)(path, headers=owner(who)).status_code == 403
    assert world.repo.calls == []


def test_another_business_gets_the_same_404_as_an_unknown_one() -> None:
    client, _ = api(World())
    assert client.post(f"{A}/meta/connect", headers=owner("b_owner"), json={}).status_code == 404


def test_the_second_factor_is_asked_for_connect_and_choose_where_it_is_on() -> None:
    client, _ = api(World())   # no way to ask whether the factor is on: fail closed
    for path in (f"{A}/meta/connect", f"{A}/meta/pages/{PAGE}/select"):
        assert client.post(path, headers=auth("a_owner", aal="aal1"), json={}).json()["error"]["code"] == "mfa_required"
    assert client.get(f"{A}/meta/pages", headers=auth("a_owner", aal="aal1")).status_code == 409, "reading the list asks for no code"


def test_with_jobs_on_the_consent_tick_is_required_and_its_wording_travels() -> None:
    world = World()
    client, _ = api(world, jobs=object())
    for body in ({}, {"consent_confirmed": False}, {"consent_confirmed": "true"}):
        r = client.post(f"{A}/meta/connect", headers=owner(), json=body)
        assert r.status_code == 422 and r.json()["error"]["code"] == "consent_required"
    assert world.repo.states == {}, "nothing is started without the tick"
    assert client.post(f"{A}/meta/connect", headers=owner(), json={"consent_confirmed": True}).status_code == 200
    assert [s["version"] for s in world.repo.states.values()] == ["lead-tick-1"]


def test_too_many_open_sign_ins_are_told_to_wait() -> None:
    client, _ = api(World())
    codes = [client.post(f"{A}/meta/connect", headers=owner(), json={}).status_code for _ in range(6)]
    assert codes == [200] * 5 + [429]


# ============================================================================ the callback
@pytest.mark.parametrize("state", ["", "junk", "a.b", None])
def test_a_state_that_is_not_ours_is_expired_and_names_no_business(state: str | None) -> None:
    world = World()
    client, _ = api(world)
    assert returned(client, state or "", code="c") == f"{WEB}/app?meta=expired"
    assert world.graph.calls == [] and world.repo.calls == []


def test_a_changed_or_old_state_is_expired() -> None:
    world = World()
    client, _ = api(world)
    state = world.state()
    assert returned(client, state[:-2] + ("aa" if state[-2:] != "aa" else "bb"), code="c") == f"{WEB}/app?meta=expired"
    world.service.signer._clock = lambda: 4_000_000_000.0   # noqa: SLF001 - ten minutes and more later
    assert returned(client, state, code="c") == f"{WEB}/app?meta=expired" and "exchange_code" not in world.graph.calls


def test_somebody_else_cannot_finish_a_sign_in_and_it_stays_unused() -> None:
    world = World()
    client, _ = api(world)
    state = world.state()
    for other in ("a_admin", "b_owner", "outsider"):
        got = client.post(FINISH, json={"state": state, "code": "c"}, headers=auth(other, aal="aal2"))
        assert got.status_code == 200 and got.json() == {"tenant_id": None, "result": "error"}, (other, got.text)
    assert "exchange_code" not in world.graph.calls and "state_use" not in world.repo.calls, "nothing was used up and the code was not touched"
    assert returned(client, state, code="c") == RETURN + "connected", "who started it still can"


def test_finishing_needs_a_signed_in_person_and_the_old_public_callback_is_gone() -> None:
    world = World()
    client, _ = api(world)
    assert client.post(FINISH, json={"state": world.state(), "code": "c"}).status_code == 401
    assert client.get("/v1/integrations/meta-leads/callback", params={"state": "x"}).status_code in (404, 405)


def test_a_state_is_used_once() -> None:
    world = World()
    client, _ = api(world)
    state = world.state()
    assert returned(client, state, code="c") == RETURN + "connected"
    assert returned(client, state, code="c") == RETURN + "expired" and world.graph.calls.count("exchange_code") == 1


def test_a_person_who_says_no_on_facebook_is_denied_and_nothing_is_kept() -> None:
    world = World()
    client, _ = api(world)
    assert returned(client, world.state(), error="access_denied") == RETURN + "denied"
    assert returned(client, world.state()) == RETURN + "denied"
    assert world.stored() == "" and "authorized" not in world.repo.calls and "exchange_code" not in world.graph.calls


@pytest.mark.parametrize("missing", REQUIRED_PERMISSIONS)
def test_each_missing_permission_keeps_nothing(missing: str) -> None:
    world = World()
    world.graph.scopes.discard(missing)
    client, _ = api(world)
    assert returned(client, world.state(), code="c") == RETURN + "missing_permission"
    assert world.stored() == "" and "authorized" not in world.repo.calls and world.repo.rows == {} and "pages" not in world.graph.calls


@pytest.mark.parametrize(("change", "result"), [({"token_app_id": "someone-elses-app"}, "error"), ({"token_valid": False}, "error"), ({"user_id": ""}, "error")])
def test_a_token_that_is_not_of_our_app_keeps_nothing(change: dict[str, Any], result: str) -> None:
    world = World()
    for key, value in change.items():
        setattr(world.graph, key, value)
    client, _ = api(world)
    assert returned(client, world.state(), code="c") == RETURN + result
    assert world.stored() == "" and world.repo.rows == {}


@pytest.mark.parametrize(("step", "reason", "result"), [("exchange_code", "refused", "error"), ("long_lived_token", "unreachable", "error"), ("inspect_token", "refused", "error"), ("pages", "permission", "missing_permission"), ("pages", "unreachable", "error")])
def test_a_refusal_from_meta_keeps_nothing(step: str, reason: str, result: str) -> None:
    world = World()
    world.graph.fail[step] = MetaError(reason)
    client, _ = api(world)
    assert returned(client, world.state(), code="c") == RETURN + result and world.stored() == "" and world.repo.rows == {}


def test_a_secret_store_that_fails_gives_error_and_the_sign_in_is_marked_to_be_cleared_within_the_hour() -> None:
    world = World()
    world.store.broken.add("put")
    client, _ = api(world)
    assert returned(client, world.state(), code="c") == RETURN + "error" and world.stored() == ""
    assert world.repo.rows[TENANT_A.id]["signin_at"] is None and card_of(client)["status"] == "not_connected", "no Page list is offered for a token that was not kept"


def test_a_good_sign_in_keeps_the_token_only_in_the_secret_store_and_ties_no_page_yet() -> None:
    world = World()
    client, _ = api(world)
    assert returned(client, world.state(), code="c") == RETURN + "connected"
    assert world.stored() == f'sme-ws-{TENANT_A.id}-conn-meta-leads-signin={{"token":"long-fake-user-token-for-c","who":"{user_hash("9000000000001")}","by":"{USERS["a_owner"]}"}}'
    assert world.repo.rows[TENANT_A.id]["status"] == "pending" and "claim_page" not in world.repo.calls and world.graph.subscribed == set()
    assert "9000000000001" not in str(world.repo.rows), "the person is kept as a hash"
    assert {who for method, who in world.repo.tokens if method in ("state_use", "authorized", "connection")} == {"worker"}


# ============================================================================ the Page list and the choice
def signed_in(world: World | None = None) -> tuple[Any, World]:
    world = world or World()
    client, _ = api(world)
    assert returned(client, world.state(), code="c") == RETURN + "connected"
    return client, world


def test_the_pages_are_listed_in_the_shape_the_web_reads_and_carry_no_token() -> None:
    client, world = signed_in()
    world.graph.my_pages.append(MetaPageAccess("200000000000002", "Second Invented Page", "fake-page-token-2", frozenset({"ANALYZE"})))
    r = client.get(f"{A}/meta/pages", headers=owner())
    assert r.status_code == 200 and r.headers["cache-control"] == "no-store"
    assert r.json() == {"items": [{"id": PAGE, "name": "Invented Sample Page", "selected": False}, {"id": "200000000000002", "name": "Second Invented Page", "selected": False}]}
    assert "token" not in r.text


def test_choosing_a_page_subscribes_it_ties_it_stores_its_token_and_forgets_the_sign_in() -> None:
    client, world = signed_in()
    r = client.post(f"{A}/meta/pages/{PAGE}/select", headers=owner(), json={})
    assert r.status_code == 200 and r.json() == {"id": PAGE, "name": "Invented Sample Page", "selected": True}
    assert world.graph.subscribed == {PAGE} and world.repo.rows[TENANT_A.id]["status"] == "connected"
    assert world.stored() == f'sme-ws-{TENANT_A.id}-conn-meta-leads={{"page_id":"{PAGE}","token":"fake-page-token-1"}}', "the sign-in token is gone"
    assert ("claim_page", "worker") in world.repo.tokens and world.repo.rows[TENANT_A.id]["signin_at"] is None
    assert client.get(f"{A}/meta/pages", headers=owner()).json() == {"items": [{"id": PAGE, "name": "Invented Sample Page", "selected": True}]}
    assert client.post(f"{A}/meta/pages/{PAGE}/select", headers=owner(), json={}).status_code == 200, "a second press changes nothing"


def code_of(r: Any) -> tuple[int, str]:
    return r.status_code, r.json()["error"]["code"]


def select(client: Any, page_id: str = PAGE, who: str = "a_owner", tenant: str = A) -> Any:
    return client.post(f"{tenant}/meta/pages/{page_id}/select", headers=owner(who), json={})


def test_a_page_facebook_did_not_list_cannot_be_chosen() -> None:
    client, world = signed_in()
    assert code_of(select(client, "300000000000003")) == (409, "meta_page_unavailable") and "claim_page" not in world.repo.calls and world.graph.subscribed == set()
    assert code_of(select(client, "not-digits")) == (404, "not_found")


def test_a_page_the_person_cannot_advertise_on_is_refused() -> None:
    world = World()
    world.graph.my_pages = [MetaPageAccess(PAGE, "Invented Sample Page", "fake-page-token-1", frozenset({"ANALYZE"}))]
    client, world = signed_in(world)
    assert code_of(select(client)) == (409, "meta_page_no_advertise") and "claim_page" not in world.repo.calls


def test_a_page_another_business_holds_is_refused_and_theirs_is_left_alone() -> None:
    client, world = signed_in()
    world.repo.rows[TENANT_B.id] = {"status": "connected", "page_id": PAGE}
    assert code_of(select(client)) == (409, "meta_page_taken")
    assert "subscribe" not in world.graph.calls and "unsubscribe" not in world.graph.calls and world.repo.rows[TENANT_B.id] == {"status": "connected", "page_id": PAGE}


def test_losing_the_race_for_a_page_stores_no_token_and_never_unsubscribes_it() -> None:
    client, world = signed_in()
    world.repo.page_free = lambda *a: True  # type: ignore[method-assign]
    world.repo.rows[TENANT_B.id] = {"status": "connected", "page_id": PAGE}
    assert code_of(select(client)) == (409, "meta_page_taken")
    assert "unsubscribe" not in world.graph.calls and "conn-meta-leads=" not in world.stored()


def test_a_business_with_a_page_disconnects_before_choosing_another() -> None:
    client, world = signed_in()
    assert select(client).status_code == 200
    assert code_of(select(client, "200000000000002")) == (409, "meta_disconnect_first")


@pytest.mark.parametrize(("reason", "expected"), [("permission", (409, "meta_permission_missing")), ("token", (409, "meta_signin_expired")), ("unreachable", (502, "meta_unavailable"))])
def test_a_refused_subscription_changes_nothing(reason: str, expected: tuple[int, str]) -> None:
    client, world = signed_in()
    world.graph.fail["subscribe"] = MetaError(reason)
    assert code_of(select(client)) == expected and "claim_page" not in world.repo.calls and "conn-meta-leads=" not in world.stored()


def test_our_own_refused_worker_sign_in_never_signs_the_person_out() -> None:
    client, world = signed_in()

    def refused(*args: Any) -> bool:
        raise TokenRejected("PGRST301")

    world.repo.page_free = refused  # type: ignore[method-assign, assignment]
    assert code_of(select(client)) == (503, "meta_receiving_unavailable") and world.scheduler.invalidated == 1


def test_a_token_that_cannot_be_stored_leaves_a_connection_that_says_connect_again() -> None:
    client, world = signed_in()
    world.store.broken.add("put")
    assert code_of(select(client)) == (503, "meta_secret_unavailable")
    assert (world.repo.rows[TENANT_A.id]["status"], world.repo.rows[TENANT_A.id]["problem"]) == ("needs_attention", "token")


def test_without_a_sign_in_there_is_nothing_to_list_or_choose() -> None:
    client, _ = api(World())
    assert code_of(client.get(f"{A}/meta/pages", headers=owner())) == (409, "not_connected")
    assert code_of(select(client)) == (409, "meta_signin_expired")


def test_a_sign_in_whose_token_is_gone_has_run_out() -> None:
    client, world = signed_in()
    world.store.secrets.clear()
    assert code_of(client.get(f"{A}/meta/pages", headers=owner())) == (409, "meta_signin_expired") and code_of(select(client)) == (409, "meta_signin_expired")


# ============================================================================ connecting again
def test_connecting_again_renews_the_held_page_without_asking() -> None:
    client, world = signed_in()
    assert select(client).status_code == 200
    world.repo.rows[TENANT_A.id].update(status="needs_attention", problem="token")
    world.graph.my_pages = [MetaPageAccess(PAGE, "Invented Sample Page", "fake-page-token-new", frozenset({"ADVERTISE"}))]
    assert returned(client, world.state(), code="again") == RETURN + "connected"
    assert world.repo.rows[TENANT_A.id]["status"] == "connected" and "fake-page-token-new" in world.stored() and "signin" not in world.stored()


@pytest.mark.parametrize("pages", [[], [MetaPageAccess("200000000000002", "Other", "t2", frozenset({"ADVERTISE"}))], [MetaPageAccess(PAGE, "Same, no advertiser", "t1", frozenset({"ANALYZE"}))]])
def test_connecting_again_without_the_held_page_keeps_nothing_and_changes_nothing(pages: list[MetaPageAccess]) -> None:
    client, world = signed_in()
    assert select(client).status_code == 200
    before, stored = dict(world.repo.rows[TENANT_A.id]), world.stored()
    world.graph.my_pages = pages
    assert returned(client, world.state(), code="again") == RETURN + "missing_permission"
    assert world.repo.rows[TENANT_A.id] == before and world.stored() == stored


def test_connecting_again_records_nothing_when_the_page_cannot_be_subscribed() -> None:
    client, world = signed_in()
    assert select(client).status_code == 200
    before = dict(world.repo.rows[TENANT_A.id])
    world.graph.fail["subscribe"] = MetaError("permission")
    assert returned(client, world.state(), code="again") == RETURN + "missing_permission"
    assert world.repo.rows[TENANT_A.id] == before


# ============================================================================ the card
def test_the_card_follows_the_connection() -> None:
    world = World()
    client, _ = api(world)
    card = card_of(client)
    assert (card["status"], card["state"], card["action"]["type"], card["can_disconnect"]) == ("not_connected", "off", "oauth", False)
    assert returned(client, world.state(), code="c") == RETURN + "connected"
    card = card_of(client)
    assert (card["status"], card["state"], card["headline"], card["can_disconnect"]) == ("connected", "needs_attention", "Choose your Page", True), "the web shows the Page list on a connected card; it never reads as working"
    assert select(client).status_code == 200
    card = card_of(client)
    assert (card["status"], card["state"], card["headline"], card["can_disconnect"], card["can_test"]) == ("connected", "waiting", "Connected", True, False)
    for problem in ("token", "permission", "subscription", "removed"):
        world.repo.rows[TENANT_A.id].update(status="needs_attention", problem=problem)
        card = card_of(client)
        assert (card["status"], card["problem"]["code"], card["problem"]["fix"]) == ("needs_attention", f"meta_{problem}", {"type": "oauth", "label": "Connect again"})
        assert card["text"]["problem_message"]["code"] == f"problem.meta_{problem}"
    world.repo.rows[TENANT_A.id].update(status="connected", problem=None, failed=2)
    assert card_of(client)["problem"]["code"] == "meta_leads_waiting"


def test_every_sentence_of_the_facebook_card_has_a_code() -> None:
    states: list[dict[str, Any]] = [{"status": "not_connected"}, {"status": "disconnected"}, {"status": "pending", "signin": True}, {"status": "connected"}, {"status": "connected", "failed": 1}, {"status": "connected", "source_status": "paused"},
                                    *({"status": "needs_attention", "problem": p} for p in cards_mod.META_PROBLEMS)]
    for state in states:
        card = next(c for c in cards_mod.build_cards([], {}, cards_mod.Available(meta=True), meta_state=state) if c["kind"] == "meta")
        for key, ref in card["text"].items():
            assert ref is None or ref["code"] != "unknown", (state, key)


def test_a_lead_source_made_by_hand_does_not_make_the_card_say_connected() -> None:
    sources = [{"kind": "meta_lead_ads", "status": "active"}]
    card = next(c for c in cards_mod.build_cards(sources, {}, cards_mod.Available(meta=True), meta_state={"status": "not_connected"}) if c["kind"] == "meta")
    assert card["status"] == "not_connected"


def test_with_connect_on_a_meta_source_shows_nothing_to_paste_into_meta() -> None:
    client, _ = api(World())
    r = client.post(f"{A}", headers=owner(), json={"source_id": "6f1c0000-0000-4000-8000-000000000001", "kind": "meta_lead_ads", "label": "Meta"})
    assert r.status_code == 201 and r.json()["secret"]["meta_callback_url"] is None and r.json()["secret"]["meta_verify_token"] is None


# ============================================================================ nothing secret leaves
def test_no_token_secret_or_code_reaches_a_response_or_a_log(caplog: pytest.LogCaptureFixture) -> None:
    world = World()
    client, _ = api(world)
    seen: list[str] = []
    with caplog.at_level(logging.DEBUG, logger="app"):
        start = client.post(f"{A}/meta/connect", headers=owner(), json={})
        state = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(start.json()["authorize_url"]).query))["state"]
        seen.append(returned(client, state, code="the-code-value"))
        seen.append(client.get(f"{A}/meta/pages", headers=owner()).text)
        seen.append(select(client).text)
        seen.append(client.get(f"{A}/cards", headers=owner()).text)
        world.graph.fail["subscribe"] = MetaError("unreachable")
        seen.append(returned(client, world.state(), code="the-code-value-2"))
    text = " ".join(seen) + " ".join(r.getMessage() for r in caplog.records if r.name.startswith("app"))
    for hidden in ("fake-page-token", "fake-user-token", "the-code-value", APP_SECRET, VERIFY, WORKER, "9000000000001"):
        assert hidden not in text, hidden
    assert not any("Invented Sample Page" in r.getMessage() for r in caplog.records), "a Page's name is not logged"
