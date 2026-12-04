"""Two rules of 1 Dec 2026 (planner), tested against fakes (no network, no database, no secret store):
  * META_CONNECT_TENANTS: only the named workspaces get Connect with Facebook. Every other workspace (the one Meta's reviewer signs in to among them) sees exactly what it saw with the feature off.
  * the sweep: the worker may read the secret store and not delete from it, so it asks the API to; only the registered worker account is answered, and the answer says nothing about any business."""

# ruff: noqa: E501

from __future__ import annotations

import logging
import uuid
from typing import Any

import httpx
import pytest

from app.config import ConfigurationError, Settings
from app.hardening import ratelimit
from app.integrations.ratelimit import SlidingWindow
from app.lead_sources import meta_gate, meta_routes
from app.lead_sources.meta import FakeMetaFetcher
from app.lead_sources.meta_connect import SWEEP_PATH
from app.lead_sources.meta_wiring import _sweep_through_the_api, build_meta_leads
from app.lead_sources.service import LeadSourcesService
from app.lead_sources.wiring import build_lead_sources
from tests.dr_sources_fakes import FakeLeadSourcesRepository, Receiver
from tests.fakes import TENANT_A, TENANT_B, auth, make_client
from tests.meta_leads_fakes import BASE, WORKER, World
from tests.test_meta_leads_connect import FULL

A, B = f"/v1/tenants/{TENANT_A.id}", f"/v1/tenants/{TENANT_B.id}"
PAGE = "100000000000001"


@pytest.fixture(autouse=True)
def _fresh_sweeps(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(meta_routes, "SWEEPS", SlidingWindow(10, 60))


def system(world: World | None) -> tuple[Any, LeadSourcesService, FakeLeadSourcesRepository]:
    """A system as staging has it: the older per-address Facebook webhook is configured, and Connect with Facebook is on (`world`) or off (None)."""
    repo = FakeLeadSourcesRepository()
    service = LeadSourcesService(repo, receiver=Receiver(), public_base_url=BASE, meta=FakeMetaFetcher(), meta_app_secret="older-app-secret-for-tests")
    service.attach_meta_leads(world.service if world is not None else None)
    client, _ = make_client(lead_sources=service)
    return client, service, repo


def only_a() -> World:
    world = World()
    world.service.allowed = frozenset({TENANT_A.id})
    return world


def b_owner() -> dict[str, str]:
    return auth("b_owner", aal="aal2")


# ------------------------------------------------------------------------------------------------------------------------ the setting
def test_unset_empty_and_none_mean_nobody_and_all_must_be_written() -> None:
    for raw in (None, "", "   ", "none", "NONE"):
        assert meta_gate.parse_allowed(raw) == frozenset(), raw
    assert meta_gate.parse_allowed("all") is None
    one, two = uuid.uuid4(), uuid.uuid4()
    assert meta_gate.parse_allowed(f"{one}; {two}") == {one, two} == meta_gate.parse_allowed(f"{one},{two}")  # type: ignore[comparison-overlap]
    assert meta_gate.allows(None, one) and meta_gate.allows(frozenset({one}), one) and not meta_gate.allows(frozenset({one}), two) and not meta_gate.allows(frozenset(), one)
    for junk in ("everyone", f"all,{one}", "1234", "*"):
        with pytest.raises(ValueError):
            meta_gate.parse_allowed(junk)


def test_switching_connect_on_shows_it_to_nobody_until_a_workspace_is_named() -> None:
    def built(**kw: Any) -> Any:
        return build_meta_leads(Settings(_env_file=None, api_env="development", **{**FULL, **kw}), "http://rest", "http://auth", "anon")  # type: ignore[call-arg]

    assert Settings(_env_file=None, api_env="development").meta_connect_tenants is None  # type: ignore[call-arg]
    assert not built().allows(TENANT_A.id)
    named = built(meta_connect_tenants=str(TENANT_A.id))
    assert named.allows(TENANT_A.id) and not named.allows(TENANT_B.id)
    assert built(meta_connect_tenants="all").allows(TENANT_B.id)
    with pytest.raises(ConfigurationError, match="META_CONNECT_TENANTS"):
        built(meta_connect_tenants="the reviewer one")


def test_the_older_webhook_path_stays_while_the_button_is_for_a_list_and_goes_when_it_is_for_all() -> None:
    older = dict(meta_app_secret="older-app-secret", meta_page_token="older-page-token-value")

    def sources(**kw: Any) -> Any:
        return build_lead_sources(Settings(_env_file=None, api_env="development", meta_lead_provider="graph", **kw), "http://rest", "http://auth", "anon", None)  # type: ignore[call-arg]

    assert sources(**older).meta is not None
    assert sources(meta_leads_connect="on", meta_connect_tenants=str(TENANT_A.id), **older).meta is not None
    assert sources(meta_leads_connect="on", **older).meta is not None, "nobody has the button yet: nobody loses the older way"
    assert sources(meta_leads_connect="on", meta_connect_tenants="all", **older).meta is None
    assert sources(meta_leads_connect="on").meta is None, "a system that never had the older settings still starts"
    with pytest.raises(ConfigurationError, match="META_PAGE_TOKEN"):
        sources()


# ------------------------------------------------------------------------------------------------------------------------ the other workspace sees nothing new
def everything_b_can_see(client: Any) -> list[tuple[str, int, Any]]:
    """What a workspace's screens and doors answer, with the random values taken out."""
    seen: list[tuple[str, int, Any]] = []

    def keep(label: str, r: Any) -> None:
        try:
            body: Any = r.json()
        except ValueError:
            body = r.text
        data = without_randomness(body)
        if isinstance(data, dict) and isinstance(data.get("error"), dict):
            data["error"].pop("request_id", None)
        seen.append((label, r.status_code, data))

    keep("cards", client.get(f"{B}/lead-sources/cards", headers=b_owner()))
    created = client.post(f"{B}/lead-sources", headers=b_owner(), json={"source_id": str(uuid.UUID(int=77)), "kind": "meta_lead_ads", "label": "Meta lead ads"})
    keep("create a Meta source the older way", created)
    keep("sources", client.get(f"{B}/lead-sources", headers=b_owner()))
    keep("cards again", client.get(f"{B}/lead-sources/cards", headers=b_owner()))
    for method, path, body in (("post", "meta/connect", {"consent_confirmed": True}), ("get", "meta/pages", None), ("post", f"meta/pages/{PAGE}/select", None), ("post", "meta/disconnect", None)):
        keep(path, getattr(client, method)(f"{B}/lead-sources/{path}", headers=b_owner(), **({"json": body} if body else {})))
    keep("may connect?", client.get(f"{B}/meta-connect", headers=b_owner()))
    return seen


def without_randomness(value: Any, key: str = "") -> Any:
    """A new secret address is random: its verify word, the address holding it and its last four characters are compared by SHAPE (there, or not there)."""
    if isinstance(value, dict):
        return {k: without_randomness(v, k) for k, v in value.items()}
    if isinstance(value, list):
        return [without_randomness(v, key) for v in value]
    return "<random>" if key in ("token_hint", "meta_verify_token", "meta_callback_url") and value else value


def test_a_workspace_that_is_not_named_sees_exactly_what_it_saw_with_the_feature_off() -> None:
    off, _, off_repo = system(None)
    gated, _, gated_repo = system(only_a())
    before, after = everything_b_can_see(off), everything_b_can_see(gated)
    assert [label for label, _, _ in before] == [label for label, _, _ in after]
    for old, new in zip(before, after, strict=True):
        assert old == new, old[0]
    assert next(status for label, status, _ in after if label == "may connect?") == 404
    made = next(body for label, _, body in after if label == "create a Meta source the older way")
    assert made["secret"]["meta_callback_url"], "the older per-address webhook is still offered to it, as before"


def test_the_named_workspace_gets_the_button_and_the_others_in_the_same_system_do_not() -> None:
    client, _, _ = system(only_a())
    mine = client.get(f"{A}/lead-sources/cards", headers=auth("a_owner", aal="aal2")).json()["items"]
    card = next(c for c in mine if c["kind"] == "meta")
    assert card["action"]["type"] == "oauth"
    assert client.get(f"{A}/meta-connect", headers=auth("a_owner")).json() == {"facebook": True, "instagram": False}
    for member in ("a_admin", "a_sales", "a_viewer"):
        assert client.get(f"{A}/meta-connect", headers=auth(member)).status_code == 200, member
    assert client.get(f"{B}/meta-connect", headers=b_owner()).status_code == 404
    assert client.get(f"{A}/meta-connect").status_code == 401
    assert client.get(f"{B}/meta-connect", headers=auth("a_owner")).status_code == 404, "another business's member"


def test_with_the_flag_off_nobody_may_connect() -> None:
    client, _, _ = system(None)
    assert client.get(f"{A}/meta-connect", headers=auth("a_owner")).status_code == 404


def test_a_sign_in_of_a_workspace_taken_off_the_list_finishes_into_nothing() -> None:
    world = only_a()
    state = world.state()
    calls = len(world.repo.calls)
    world.service.allowed = frozenset()
    client, _, _ = system(world)
    r = client.post("/v1/integrations/meta-leads/finish", json={"state": state, "code": "a-code"}, headers=auth("a_owner", aal="aal2"))
    assert r.status_code == 200 and r.json() == {"tenant_id": None, "result": "error"}
    assert len(world.repo.calls) == calls and world.store.secrets == {}, "the state is not used and nothing is stored"


# ------------------------------------------------------------------------------------------------------------------------ the sweep
def with_something_to_delete() -> tuple[Any, World]:
    world = only_a()
    world.secrets.put_signin(TENANT_A.id, "an-abandoned-sign-in-token")
    world.secrets.put_page(TENANT_B.id, PAGE, "a-removed-page-token")
    world.repo.rows[TENANT_A.id] = {"purge_token": False, "purge_signin": True, "signin_at": None, "status": "disconnected"}
    world.repo.rows[TENANT_B.id] = {"purge_token": True, "purge_signin": False, "signin_at": None, "status": "disconnected"}
    client, _, _ = system(world)
    return client, world


def worker_headers(world: World, monkeypatch: pytest.MonkeyPatch) -> dict[str, str]:
    """A real, verified session whose token the (fake) database knows as the registered worker account."""
    headers = auth("outsider")
    token = headers["Authorization"].split(" ", 1)[1]
    original = world.repo._worker

    def gate(method: str, given: str) -> None:
        original(method, WORKER if given == token else given)

    monkeypatch.setattr(world.repo, "_worker", gate)
    return headers


def test_the_worker_gets_the_api_to_delete_and_hears_only_a_count(monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture) -> None:
    client, world = with_something_to_delete()
    headers = worker_headers(world, monkeypatch)
    with caplog.at_level(logging.INFO):
        r = client.post(SWEEP_PATH, headers=headers)
    assert r.status_code == 200, r.text
    assert r.json() == {"done": 2} and world.store.secrets == {}
    assert str(TENANT_A.id) not in r.text and str(TENANT_B.id) not in r.text and "sign-in-token" not in caplog.text and "page-token" not in caplog.text


@pytest.mark.parametrize("who", ["a_owner", "a_admin", "a_sales", "b_owner", "outsider"])
def test_every_other_sign_in_is_refused_and_nothing_is_read_or_deleted(who: str) -> None:
    client, world = with_something_to_delete()
    kept = dict(world.store.secrets)
    r = client.post(SWEEP_PATH, headers=auth(who, aal="aal2"))
    assert r.status_code == 403, (who, r.text)
    assert world.store.secrets == kept and str(TENANT_A.id) not in r.text and str(TENANT_B.id) not in r.text


@pytest.mark.parametrize("headers", [{}, {"Authorization": "Bearer made-up"}, {"Authorization": "Basic d29ya2VyOnB3"}])
def test_no_sign_in_or_a_bad_one_is_a_401(headers: dict[str, str]) -> None:
    client, world = with_something_to_delete()
    kept = dict(world.store.secrets)
    assert client.post(SWEEP_PATH, headers=headers).status_code == 401 and world.store.secrets == kept
    assert "purges" not in world.repo.calls, "the database is not even asked"


def test_the_sweep_is_rate_limited_per_caller_before_the_database_is_asked() -> None:
    client, world = with_something_to_delete()
    codes = [client.post(SWEEP_PATH, headers=auth("a_owner")).status_code for _ in range(13)]
    assert codes == [403] * 10 + [429] * 3
    assert world.repo.calls.count("purges") == 10


def test_with_the_flag_off_there_is_no_sweep_door() -> None:
    client, _, _ = system(None)
    assert client.post(SWEEP_PATH, headers=auth("outsider")).status_code == 404


def test_the_sweep_route_needs_a_sign_in_so_it_is_not_one_of_the_public_ones() -> None:
    assert ratelimit.public_rule(SWEEP_PATH) is None


# ------------------------------------------------------------------------------------------------------------------------ the worker's side
def test_only_the_worker_is_built_to_ask_and_only_with_an_https_address() -> None:
    def built(for_api: bool, base: str) -> Any:
        return build_meta_leads(Settings(_env_file=None, api_env="development", **{**FULL, "public_base_url": base}), "http://rest", "http://auth", "anon", for_api=for_api)  # type: ignore[call-arg]

    assert built(False, BASE).sweeper is not None
    assert built(True, BASE).sweeper is None, "the API deletes itself"
    assert built(False, "http://localhost:8000").sweeper is None, "development: it deletes itself"


def test_the_workers_tick_asks_the_api_instead_of_deleting() -> None:
    world = World()
    asked: list[str] = []
    world.service.sweeper = asked.append
    world.secrets.put_signin(TENANT_A.id, "an-abandoned-sign-in-token")
    world.repo.rows[TENANT_A.id] = {"purge_token": False, "purge_signin": True, "signin_at": None, "status": "disconnected"}
    world.service.run(WORKER)
    assert asked == [WORKER] and world.store.secrets != {}, "nothing deleted by the worker itself"
    assert "purges" not in world.repo.calls


def test_the_request_goes_to_the_api_with_the_workers_session_and_a_failure_waits_for_the_next_tick(caplog: pytest.LogCaptureFixture) -> None:
    seen: list[httpx.Request] = []
    answers = iter([httpx.Response(200, json={"done": 1}), httpx.Response(403, json={}), httpx.ConnectError("down")])

    def transport(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        answer = next(answers)
        if isinstance(answer, Exception):
            raise answer
        return answer  # type: ignore[return-value]

    sweep = _sweep_through_the_api("https://api.example.test", "origin-value", httpx.Client(transport=httpx.MockTransport(transport)))
    with caplog.at_level(logging.WARNING):
        for _ in range(3):
            sweep("worker-session-token")
    assert str(seen[0].url) == "https://api.example.test" + SWEEP_PATH and seen[0].headers["authorization"] == "Bearer worker-session-token" and seen[0].headers["x-stack19-origin"] == "origin-value"
    assert "http=403" in caplog.text and "ConnectError" in caplog.text and "worker-session-token" not in caplog.text and "origin-value" not in caplog.text


def test_the_staging_worker_starts_with_exactly_what_staging_gives_it_and_agrees_with_the_api() -> None:
    """One wrong or missing setting would stop EVERY worker run at start. The two declared files and the deploy script name the same app and the same one workspace."""
    import sys
    from pathlib import Path

    deploy = Path(__file__).resolve().parents[3] / "deploy"
    sys.path.insert(0, str(deploy))
    import drift  # type: ignore[import-not-found]

    worker = drift.parse_declared((deploy / "settings" / "staging" / "worker.env").read_text(encoding="utf-8"))
    api = drift.parse_declared((deploy / "settings" / "staging" / "api.env").read_text(encoding="utf-8"))
    script = (deploy / "staging.sh").read_text(encoding="utf-8")
    for name in ("META_LEADS_CONNECT", "META_LEADS_APP_ID", "META_CONNECT_TENANTS"):
        assert worker[name] == api[name] and f"{name}={api[name]}" in script, name
    assert worker["META_LEADS_APP_SECRET"].startswith("secret:sme-meta-leads-app-secret:") and "META_LEADS_APP_SECRET=sme-meta-leads-app-secret:latest" in script
    assert len(meta_gate.parse_allowed(api["META_CONNECT_TENANTS"]) or ()) == 1, "staging: the owner's one workspace, never all"
    given = {k.lower(): worker[k] for k in ("META_LEADS_CONNECT", "META_LEAD_PROVIDER", "META_LEADS_APP_ID", "META_CONNECT_TENANTS", "WORKSPACE_SECRETS", "WORKSPACE_SECRETS_PROJECT", "PUBLIC_BASE_URL")}
    settings = Settings(_env_file=None, api_env="production", meta_leads_app_secret="made-up-app-secret", scheduler_email="worker@example.test", scheduler_password="made-up-password", **given)  # type: ignore[arg-type, call-arg]
    sources = build_lead_sources(settings, "https://rest.example.test", "https://auth.example.test", "anon", None)
    built = build_meta_leads(settings, "https://rest.example.test", "https://auth.example.test", "anon", for_api=False)
    assert sources.meta is None, "no older per-address path on the worker: it never had those settings"
    assert built is not None and built.sweeper is not None
