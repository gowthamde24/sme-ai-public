"""The Meta client of "Connect with Facebook" (docs/contracts/meta-lead-ads.md piece 3) against a fake transport: what each request looks like, which closed word each refusal becomes, and that no token,
secret, code or name reaches a log line or an error. No network."""

# ruff: noqa: E501

from __future__ import annotations

import hashlib
import hmac
import logging
import urllib.parse
from typing import Any

import httpx
import pytest

from app.lead_sources.meta import LEAD_FIELDS, MetaError
from app.lead_sources.meta_graph import GRAPH_VERSION, MetaLeadsGraph, reason_of

APP, SECRET, CONFIG = "1111111111", "meta-leads-app-secret-value", "2222222222"
USER, PAGE = "user-token-secret-value", "page-token-secret-value"
PROOF = {t: hmac.new(SECRET.encode(), t.encode(), hashlib.sha256).hexdigest() for t in (USER, PAGE)}


def client_of(handler: Any, seen: list[httpx.Request] | None = None) -> MetaLeadsGraph:
    def run(request: httpx.Request) -> httpx.Response:
        if seen is not None:
            seen.append(request)
        out = handler(request)
        return out if isinstance(out, httpx.Response) else httpx.Response(200, json=out)

    return MetaLeadsGraph(APP, SECRET, CONFIG, client=httpx.Client(transport=httpx.MockTransport(run)))


def test_the_sign_in_address_names_our_app_the_configuration_and_the_state_and_carries_no_secret() -> None:
    url = urllib.parse.urlsplit(client_of(lambda r: {}).authorize_url(state="st.ate", redirect_uri="https://api.example.test/v1/integrations/meta-leads/callback"))
    query = dict(urllib.parse.parse_qsl(url.query))
    assert url.scheme == "https" and url.netloc == "www.facebook.com" and url.path == f"/{GRAPH_VERSION}/dialog/oauth"
    assert query == {"client_id": APP, "config_id": CONFIG, "state": "st.ate", "redirect_uri": "https://api.example.test/v1/integrations/meta-leads/callback", "response_type": "code", "override_default_response_type": "true"}
    assert SECRET not in url.query


def test_every_call_with_a_token_sends_it_in_the_header_with_its_proof_and_never_in_the_address() -> None:
    seen: list[httpx.Request] = []

    def graph(request: httpx.Request) -> dict[str, Any]:
        if request.url.path.endswith("/me/accounts"):
            return {"data": [{"id": "5", "name": "A  Page", "access_token": PAGE, "tasks": ["ADVERTISE"]}, {"id": "not-digits", "access_token": "x"}, {"id": "6", "name": "No token"}]}
        if request.method == "GET" and request.url.path.endswith("/subscribed_apps"):
            return {"data": [{"id": APP, "subscribed_fields": ["leadgen"]}]}
        return {"success": True, "id": "9"}

    api = client_of(graph, seen)
    pages = api.pages(USER)
    assert [(p.id, p.name, p.can_advertise) for p in pages] == [("5", "A Page", True)] and PAGE not in repr(pages)
    api.subscribe("5", PAGE)
    assert api.is_subscribed("5", PAGE) is True
    api.unsubscribe("5", PAGE)
    api.lead("77", PAGE)
    api.form("88", PAGE)
    assert [(r.method, r.url.path.removeprefix(f"/{GRAPH_VERSION}/")) for r in seen] == [("GET", "me/accounts"), ("POST", "5/subscribed_apps"), ("GET", "5/subscribed_apps"), ("DELETE", "5/subscribed_apps"), ("GET", "77"), ("GET", "88")]
    for request, token in zip(seen, [USER, PAGE, PAGE, PAGE, PAGE, PAGE], strict=True):
        assert request.headers["authorization"] == f"Bearer {token}" and request.url.params["appsecret_proof"] == PROOF[token]
        assert token not in str(request.url) and SECRET not in str(request.url)
    assert seen[1].url.params["subscribed_fields"] == "leadgen" and seen[4].url.params["fields"] == LEAD_FIELDS and seen[5].url.params["fields"] == "legal_content"
    assert "custom_disclaimer_responses" in LEAD_FIELDS


def test_pages_are_followed_by_cursor_not_by_metas_next_address() -> None:
    seen: list[httpx.Request] = []

    def graph(request: httpx.Request) -> dict[str, Any]:
        if request.url.params.get("after") == "c1":
            return {"data": [{"id": "2", "name": "Two", "access_token": "t2"}], "paging": {"cursors": {"after": "c2"}}}
        return {"data": [{"id": "1", "name": "One", "access_token": "t1", "tasks": ["ANALYZE"]}], "paging": {"cursors": {"after": "c1"}, "next": f"https://evil.example.test/?access_token={USER}"}}

    pages = client_of(graph, seen).pages(USER)
    assert [(p.id, p.can_advertise) for p in pages] == [("1", False), ("2", True)] and len(seen) == 2 and all(r.url.host == "graph.facebook.com" for r in seen)


def test_the_code_exchange_and_the_inspection_use_metas_own_parameters() -> None:
    seen: list[httpx.Request] = []

    def graph(request: httpx.Request) -> dict[str, Any]:
        if request.url.path.endswith("/debug_token"):
            return {"data": {"is_valid": True, "app_id": APP, "user_id": "42", "scopes": ["leads_retrieval"], "expires_at": 1}}
        return {"access_token": "long-token" if request.url.params.get("grant_type") else "short-token"}

    api = client_of(graph, seen)
    assert api.exchange_code("the-code", "https://api.example.test/cb") == "short-token"
    assert dict(seen[0].url.params) == {"client_id": APP, "client_secret": SECRET, "redirect_uri": "https://api.example.test/cb", "code": "the-code"} and "authorization" not in seen[0].headers
    info = api.inspect_token("short-token")
    assert (info.valid, info.app_id, info.user_id, info.scopes) == (True, APP, "42", frozenset({"leads_retrieval"})) and "42" not in repr(info)
    assert seen[1].headers["authorization"] == f"Bearer {APP}|{SECRET}" and seen[1].url.params["input_token"] == "short-token" and "appsecret_proof" not in seen[1].url.params
    assert api.long_lived_token("short-token") == "long-token" and seen[-1].url.params["fb_exchange_token"] == "short-token"


def test_a_token_that_already_lasts_is_not_exchanged_again() -> None:
    seen: list[httpx.Request] = []
    api = client_of(lambda r: {"data": {"is_valid": True, "app_id": APP, "user_id": "42", "scopes": [], "expires_at": 0}}, seen)
    assert api.long_lived_token("already-long") == "already-long" and len(seen) == 1


@pytest.mark.parametrize(("status", "error", "word"), [
    (400, {"code": 190, "error_subcode": 463}, "token"), (400, {"code": 102}, "token"), (403, {"code": 200}, "permission"), (400, {"code": 10}, "permission"), (400, {"code": 299}, "permission"),
    (400, {"code": 4}, "rate"), (400, {"code": 80004}, "rate"), (429, {}, "rate"), (500, {}, "unreachable"), (400, {"code": 2}, "unreachable"), (400, {"code": 100, "is_transient": True}, "unreachable"), (400, {"code": 100}, "refused"), (404, {}, "refused"),
])
def test_each_refusal_is_a_closed_word(status: int, error: dict[str, Any], word: str) -> None:
    assert reason_of(status, error) == word


def test_a_refusal_names_numbers_only_and_nothing_secret_reaches_a_log_or_an_error(caplog: pytest.LogCaptureFixture) -> None:
    said = f"Invalid token {PAGE} for Priya Test +00 99999 71236"
    api = client_of(lambda r: httpx.Response(400, json={"error": {"code": 190, "error_subcode": 463, "message": said}}))
    with caplog.at_level(logging.DEBUG, logger="app.lead_sources.meta_graph"), pytest.raises(MetaError) as caught:
        api.lead("77", PAGE)
    assert (caught.value.reason, caught.value.detail) == ("token", "http=400 code=190 error_subcode=463")
    text = caplog.text + str(caught.value) + repr(api)
    for hidden in (PAGE, SECRET, "Priya", "99999", PROOF[PAGE]):
        assert hidden not in text, hidden


def test_nothing_that_is_not_digits_becomes_part_of_an_address() -> None:
    seen: list[httpx.Request] = []
    api = client_of(lambda r: {}, seen)
    for call in (api.lead, api.form, api.subscribe, api.unsubscribe):
        with pytest.raises(MetaError):
            call("../me", PAGE)
    assert seen == []


def test_no_network_trouble_and_no_odd_answer_is_a_success() -> None:
    def dead(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("no route", request=request)

    with pytest.raises(MetaError) as caught:
        client_of(dead).pages(USER)
    assert caught.value.reason == "unreachable"
    with pytest.raises(MetaError):
        client_of(lambda r: httpx.Response(200, text="<html>")).lead("1", PAGE)
    with pytest.raises(MetaError):
        client_of(lambda r: {"success": False}).subscribe("1", PAGE)
    with pytest.raises(MetaError):
        client_of(lambda r: {}).exchange_code("c", "https://api.example.test/cb")


def test_connect_with_facebook_never_needs_or_reads_pages_messaging_only_the_instagram_connection_does() -> None:
    """Instagram is paused: a Page that has the four Facebook permissions is granted exactly as on staging build 573ba966, whatever a token says about `pages_messaging`."""
    from app.lead_sources.instagram_graph import InstagramGraph
    from app.lead_sources.meta_graph import _PAGE_SCOPES, REQUIRED_PERMISSIONS

    assert "pages_messaging" not in _PAGE_SCOPES and "pages_messaging" not in REQUIRED_PERMISSIONS and len(_PAGE_SCOPES) == 4

    def granular(**named: list[str] | None) -> list[dict[str, Any]]:
        return [{"scope": scope, **({} if ids is None else {"target_ids": ids})} for scope, ids in named.items()]

    four = {"pages_show_list": ["5", "6"], "pages_read_engagement": ["5", "6"], "pages_manage_metadata": ["5", "6"], "pages_manage_ads": ["5", "6"], "leads_retrieval": ["5", "6"]}
    for extra, facebook_gets, instagram_gets in (({}, {"5", "6"}, {"5", "6"}), ({"pages_messaging": ["5"]}, {"5", "6"}, {"5"}), ({"pages_messaging": []}, {"5", "6"}, set())):
        def debug(request: httpx.Request, extra: dict[str, list[str] | None] = extra) -> dict[str, Any]:  # type: ignore[assignment]
            return {"data": {"is_valid": True, "app_id": APP, "user_id": "77", "type": "USER", "scopes": list(REQUIRED_PERMISSIONS), "granular_scopes": granular(**four, **extra)}}

        def build(cls: Any) -> Any:
            return cls(APP, SECRET, CONFIG, client=httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(200, json=debug(r)))))

        assert build(MetaLeadsGraph).inspect_token(USER).page_ids == frozenset(facebook_gets), extra
        assert build(InstagramGraph).inspect_token(USER).page_ids == frozenset(instagram_gets), extra
