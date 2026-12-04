"""A granted Page that Facebook's list leaves out (1 Dec 2026, staging: one Page ticked, "signed in, pages=0"). It is read by its id, and ONLY by an id that debug_token names for this very token, after
the token is checked to be our app's, valid and the same person's. A browser's id is never read. Invented values; no network."""

# ruff: noqa: E501
from __future__ import annotations

import json
import logging
from typing import Any

import httpx
import pytest

from app.lead_sources.meta import MetaError
from app.lead_sources.meta_connect import MAX_BY_ID, user_hash
from app.lead_sources.meta_graph import MetaLeadsGraph, MetaPageAccess, granted_page_ids
from tests.fakes import TENANT_A, TENANT_B, USERS
from tests.meta_leads_fakes import APP_SECRET, World
from tests.test_meta_leads_connect import PAGE, RETURN, A, api, code_of, owner, returned, select

OTHER = "200000000000002"


def unlisted_world(*, granted: set[str] | None = None) -> World:
    world = World()
    world.graph.unlisted = {PAGE}
    world.graph.granted_page_ids = {PAGE} if granted is None else granted
    return world


def signed_in(world: World) -> Any:
    client, _ = api(world)
    assert returned(client, world.state(), code="c") == RETURN + "connected"
    return client


def test_a_granted_page_the_list_leaves_out_is_offered_chosen_and_connected(caplog: pytest.LogCaptureFixture) -> None:
    world = unlisted_world()
    with caplog.at_level(logging.INFO, logger="app.lead_sources.meta_connect"):
        client = signed_in(world)
    assert "pages listed=0 granted=1 read_by_id=1 may_read_leads=1" in caplog.text and PAGE not in caplog.text and "fake-page-token" not in caplog.text
    assert client.get(f"{A}/meta/pages", headers=owner()).json() == {"items": [{"id": PAGE, "name": "Invented Sample Page", "selected": False}]}
    assert select(client).status_code == 200
    assert world.graph.subscribed == {PAGE} and world.repo.rows[TENANT_A.id]["status"] == "connected"
    assert world.stored() == f'sme-ws-{TENANT_A.id}-conn-meta-leads={{"page_id":"{PAGE}","token":"fake-page-token-1"}}', "the sign-in token and the person's hash are gone"


def test_without_a_grant_naming_it_nothing_is_read_by_id() -> None:
    world = unlisted_world(granted=set())
    client = signed_in(world)
    assert client.get(f"{A}/meta/pages", headers=owner()).json() == {"items": []}
    assert "page_by_id" not in world.graph.calls and code_of(select(client)) == (409, "meta_page_unavailable") and world.graph.subscribed == set()


def test_an_id_from_the_browser_is_never_read_only_the_granted_ones() -> None:
    world = unlisted_world()
    world.graph.my_pages.append(MetaPageAccess(OTHER, "Somebody Else's Invented Page", "fake-page-token-2"))
    world.graph.unlisted.add(OTHER)   # the token could read it by id, but this sign-in was not granted it
    client = signed_in(world)
    asked: list[str] = []
    real = world.graph.page_by_id
    world.graph.page_by_id = lambda page_id, token: (asked.append(page_id), real(page_id, token))[1]  # type: ignore[assignment,func-returns-value,method-assign]
    assert code_of(select(client, OTHER)) == (409, "meta_page_unavailable")
    assert asked == [PAGE] and world.graph.subscribed == set()


@pytest.mark.parametrize("wrong", ["app", "invalid", "person", "no_person"])
def test_a_kept_token_that_does_not_check_out_reads_no_page_by_id(wrong: str) -> None:
    world = unlisted_world()
    client = signed_in(world)
    if wrong == "app":
        world.graph.token_app_id = "999"
    elif wrong == "invalid":
        world.graph.token_valid = False
    elif wrong == "person":
        world.graph.user_id = "9000000000002"
    else:
        world.graph.user_id = ""
    world.graph.calls.clear()
    assert client.get(f"{A}/meta/pages", headers=owner()).json() == {"items": []}
    assert "page_by_id" not in world.graph.calls
    assert code_of(select(client)) == (409, "meta_page_unavailable") and world.graph.subscribed == set()


def test_a_token_kept_without_its_persons_hash_reads_no_page_by_id() -> None:
    world = unlisted_world()
    client = signed_in(world)
    world.secrets.put_signin(TENANT_A.id, "long-fake-user-token-for-c", by=USERS["a_owner"])
    world.graph.calls.clear()
    assert client.get(f"{A}/meta/pages", headers=owner()).json() == {"items": []}
    assert "page_by_id" not in world.graph.calls, "connect again: one press"


def test_the_sign_in_of_one_business_reads_nothing_for_another() -> None:
    world = unlisted_world()
    signed_in(world)
    assert world.secrets.signin_who(TENANT_B.id) is None and world.secrets.signin_token(TENANT_B.id) is None
    assert world.secrets.signin_who(TENANT_A.id) == user_hash(world.graph.user_id)


def test_a_listed_page_is_not_read_again_and_listed_and_granted_ones_come_together() -> None:
    world = World()
    world.graph.my_pages.append(MetaPageAccess(OTHER, "Second Invented Page", "fake-page-token-2"))
    world.graph.unlisted = {OTHER}
    world.graph.granted_page_ids = {PAGE, OTHER}
    client = signed_in(world)
    world.graph.calls.clear()
    assert [p["id"] for p in client.get(f"{A}/meta/pages", headers=owner()).json()["items"]] == [PAGE, OTHER]
    assert world.graph.calls.count("page_by_id") == 1


@pytest.mark.parametrize("step", ["page_by_id", "lead_forms_readable"])
def test_anything_that_goes_wrong_is_said_as_such_and_never_part_of_a_list(step: str) -> None:
    world = unlisted_world()
    client = signed_in(world)
    world.graph.fail[step] = MetaError("unreachable")
    assert code_of(client.get(f"{A}/meta/pages", headers=owner())) == (502, "meta_unavailable")
    world.graph.fail[step] = MetaError("rate")
    assert code_of(select(client)) == (502, "meta_unavailable") and world.graph.subscribed == set()
    broken = unlisted_world()
    broken.graph.fail[step] = MetaError("unreachable")
    other, _ = api(broken)
    assert returned(other, broken.state(), code="c") == RETURN + "error" and broken.stored() == "", "nothing is kept"


def test_a_page_by_id_whose_lead_forms_meta_refuses_is_listed_and_can_never_be_chosen() -> None:
    world = unlisted_world()
    world.graph.no_lead_access = {PAGE}
    client = signed_in(world)
    assert [p["id"] for p in client.get(f"{A}/meta/pages", headers=owner()).json()["items"]] == [PAGE]
    assert code_of(select(client)) == (409, "meta_page_no_advertise") and world.graph.subscribed == set() and "claim_page" not in world.repo.calls


def test_a_kept_token_that_no_longer_has_every_permission_reads_no_page_by_id() -> None:
    world = unlisted_world()
    client = signed_in(world)
    world.graph.scopes.discard("leads_retrieval")
    world.graph.calls.clear()
    assert client.get(f"{A}/meta/pages", headers=owner()).json() == {"items": []}
    assert "page_by_id" not in world.graph.calls


def test_one_permissions_targets_never_cover_anothers() -> None:
    def granular(**named: list[str] | None) -> list[dict[str, Any]]:
        return [{"scope": scope, **({} if ids is None else {"target_ids": ids})} for scope, ids in named.items()]

    assert granted_page_ids(granular(pages_show_list=[PAGE, OTHER], pages_manage_metadata=[PAGE], leads_retrieval=None)) == {PAGE}
    for scope in ("pages_read_engagement", "pages_manage_metadata", "pages_manage_ads", "leads_retrieval"):
        assert granted_page_ids(granular(pages_show_list=[PAGE], **{scope: [OTHER]})) == frozenset(), scope
        assert granted_page_ids(granular(pages_show_list=[PAGE], **{scope: []})) == frozenset(), scope
    assert granted_page_ids(granular(pages_show_list=None, pages_manage_metadata=[PAGE])) == frozenset(), "no targets for the list permission means NO page, never any page"
    assert granted_page_ids(granular(pages_show_list=[PAGE], ads_management=["555"])) == {PAGE}


# ------------------------------------------------------------------------------------------------------------------ A1: one member's sign-in is nobody else's
def test_another_admin_cannot_list_or_choose_from_someone_elses_facebook_sign_in() -> None:
    world = World()
    client = signed_in(world)
    listed = client.get(f"{A}/meta/pages", headers=owner("a_admin"))
    assert code_of(listed) == (409, "meta_signin_expired") and "Invented Sample Page" not in listed.text
    assert code_of(select(client, who="a_admin")) == (409, "meta_signin_expired")
    assert world.graph.subscribed == set() and "claim_page" not in world.repo.calls
    assert [p["id"] for p in client.get(f"{A}/meta/pages", headers=owner()).json()["items"]] == [PAGE], "the person who signed in goes on"
    assert select(client).status_code == 200


def test_with_a_page_held_another_admin_sees_only_that_page() -> None:
    world = World()
    world.graph.my_pages.append(MetaPageAccess(OTHER, "Second Invented Page", "fake-page-token-2", frozenset({"ADVERTISE"})))
    client = signed_in(world)
    assert select(client).status_code == 200
    assert returned(client, world.state(), code="again") == RETURN + "connected"   # the owner signs in again while the Page is held
    assert client.get(f"{A}/meta/pages", headers=owner("a_admin")).json() == {"items": [{"id": PAGE, "name": "Invented Sample Page", "selected": True}]}


def test_a_sign_in_kept_without_its_member_is_nobodys() -> None:
    world = World()
    client = signed_in(world)
    world.secrets.put_signin(TENANT_A.id, "long-fake-user-token-for-c", user_hash("9000000000001"))   # as kept by the version before this one
    assert code_of(client.get(f"{A}/meta/pages", headers=owner())) == (409, "meta_signin_expired")


def test_at_most_a_few_pages_are_read_one_by_one() -> None:
    world = unlisted_world(granted={str(300000000000000 + i) for i in range(MAX_BY_ID + 10)})
    signed_in(world)
    assert world.graph.calls.count("page_by_id") == MAX_BY_ID


def test_only_the_page_list_permission_names_pages_and_only_digits_pass() -> None:
    granular = [{"scope": "ads_management", "target_ids": ["555"]}, {"scope": "pages_show_list", "target_ids": [PAGE, 123, "12/../x", True, None, "a"]}, {"scope": "leads_retrieval"}, "x"]
    assert granted_page_ids(granular) == {PAGE, "123"}
    for nothing in (None, {}, [], [{"scope": "pages_show_list"}], [{"scope": "pages_show_list", "target_ids": "123"}]):  # type: ignore[var-annotated]
        assert granted_page_ids(nothing) == frozenset()


def test_the_real_client_reads_one_page_by_id_with_the_persons_token_and_the_proof() -> None:
    seen: list[tuple[str, dict[str, str], str]] = []

    def answer(request: httpx.Request) -> httpx.Response:
        seen.append((request.url.path, dict(request.url.params), request.headers.get("authorization", "")))
        if request.url.path.endswith("/debug_token"):
            return httpx.Response(200, json={"data": {"is_valid": True, "app_id": "1", "user_id": "2", "scopes": ["pages_show_list"], "granular_scopes": [{"scope": "pages_show_list", "target_ids": [PAGE]}]}})
        body = {"id": PAGE, "name": " Invented   Page ", "access_token": "page-token"} if request.url.path.endswith(PAGE) else {"id": "7", "access_token": "x"}
        return httpx.Response(200, content=json.dumps(body))

    graph = MetaLeadsGraph("1", APP_SECRET, "3", client=httpx.Client(transport=httpx.MockTransport(answer)))
    assert graph.inspect_token("user-token").page_ids == {PAGE}
    page = graph.page_by_id(PAGE, "user-token")
    assert page is not None and (page.id, page.name, page.token, page.can_advertise) == (PAGE, "Invented Page", "page-token", True) and "page-token" not in repr(page)
    path, params, authorization = seen[-1]
    assert path == f"/v25.0/{PAGE}" and params["fields"] == "id,name,access_token" and "appsecret_proof" in params and authorization == "Bearer user-token" and "access_token" not in params
    assert graph.page_by_id(OTHER, "user-token") is None, "an answer about another Page is nothing"
    with pytest.raises(MetaError):
        graph.page_by_id("12/me", "user-token")


# ------------------------------------------------------------------------------------------------------------------ A2: off the list stops the leads, and the way out stays open
def test_a_workspace_taken_off_the_list_fetches_no_lead_and_is_not_checked() -> None:
    from tests.test_meta_leads_receiving import PAGE_A, PAGE_B, Setup, delivery, graph_lead

    s = Setup()
    s.world.service.allowed = frozenset({TENANT_B.id})
    s.world.graph.add_lead(PAGE_A, "1001", graph_lead("Asha Test", "+00 90000 01001"))
    s.world.graph.add_lead(PAGE_B, "2001", graph_lead("Bela Test", "+00 90000 02001"))
    s.world.graph.calls.clear()
    assert s.post(delivery((PAGE_A, ["1001"]), (PAGE_B, ["2001"]))).json() == {"ok": True}
    s.drain()
    assert [str(t) for t, _ in s.repo.applied] == [str(TENANT_B.id)] and s.world.graph.calls.count("lead") == 1, "nothing about the first business's person is read, so no rule can reach them"
    waiting = next(i for i in s.repo.inbox if i["leadgen_id"] == "1001")
    assert (waiting["status"], waiting["reason"], waiting["attempts"]) == ("waiting", "workspace_off", 0)
    asked: list[str] = []
    real = s.world.graph.is_subscribed
    s.world.graph.is_subscribed = lambda page_id, token, *a: (asked.append(page_id), real(page_id, token, *a))[1]  # type: ignore[func-returns-value,method-assign]
    s.world.service.check_health("meta-worker-token")
    assert PAGE_A not in asked
    s.world.service.allowed = frozenset({TENANT_A.id, TENANT_B.id})
    s.repo.due_again()
    s.inbox.process_due("meta-worker-token")
    assert [r["external_id"] for _, r in s.repo.applied] == ["2001", "1001"], "back on the list: the waiting lead is fetched"


def test_off_the_list_the_way_out_stays_open_to_who_holds_a_connection_and_to_nobody_else() -> None:
    world = World()
    client = signed_in(world)
    assert select(client).status_code == 200
    world.service.allowed = frozenset()
    assert client.get(f"{A}/meta/pages", headers=owner()).status_code == 404, "everything else is as if off"
    assert client.post(f"{A}/meta/disconnect", headers=owner("a_sales"), json={}).status_code == 403
    assert client.post(f"{A}/meta/disconnect", headers=owner(), json={}).status_code == 200
    assert world.repo.rows[TENANT_A.id]["status"] == "disconnected" and world.graph.subscribed == set() and world.stored() == ""
    assert client.post(f"{A}/meta/disconnect", headers=owner(), json={}).status_code == 404, "holding nothing now: as if the feature did not exist"


def test_off_the_list_the_card_says_it_can_be_disconnected_only_while_something_is_held() -> None:
    from app.lead_sources.service import LeadSourcesService
    from tests.dr_sources_fakes import FakeLeadSourcesRepository, Receiver
    from tests.fakes import make_client
    from tests.meta_leads_fakes import BASE

    world = World()
    service = LeadSourcesService(FakeLeadSourcesRepository(), receiver=Receiver(), public_base_url=BASE)
    service.attach_meta_leads(world.service)
    client, _ = make_client(lead_sources=service)

    def card(who: str = "a_owner") -> dict[str, Any]:
        got = client.get(f"/v1/tenants/{TENANT_A.id}/lead-sources/cards", headers=owner(who))
        assert got.status_code == 200, got.text
        return next(c for c in got.json()["items"] if c["kind"] == "meta")

    world.service.allowed = frozenset()
    nothing = card()
    assert nothing["can_disconnect"] is False
    world.service.allowed = None
    world.connect_page(TENANT_A.id)
    world.service.allowed = frozenset()
    held = card()
    assert held == {**nothing, "can_disconnect": True}, "everything else is the card of a system without the feature"

