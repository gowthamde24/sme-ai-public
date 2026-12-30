"""Chat marks (30 Dec 2026, migration 20261231998892): GET /conversations/mark and /conversations/{lead_id}/mark. What makes a mark move is decided in the database
(pgTAP 526); here: the route, the rights, the exact call, and that the answer carries nothing but the mark."""

# ruff: noqa: E501

from __future__ import annotations

import json
from typing import Any

import httpx
import pytest

from app.logging_safety import ROUTE_WORDS
from app.tenancy.repository import UpstreamError
from app.whatsapp.repository import PostgrestWhatsAppRepository
from tests.fakes import TENANT_A
from tests.test_whatsapp_routes import LEAD, T, World

ONE = T + f"/conversations/{LEAD}/mark"
LIST = T + "/conversations/mark"


@pytest.fixture
def w() -> World:
    return World()


def test_owner_admin_and_sales_get_the_mark_of_one_chat_and_nothing_else(w: World) -> None:
    w.repo.marks[LEAD] = "a1b2c3d4e5f6a7b8c9d0"
    for user in ("a_owner", "a_admin", "a_sales"):
        r = w.call("GET", ONE, user)
        assert r.status_code == 200 and r.json() == {"mark": "a1b2c3d4e5f6a7b8c9d0"}, user
    assert w.repo.calls[-1] == ("conversation_mark", (str(TENANT_A.id), LEAD))
    assert not any(c[0] == "conversation_thread" for c in w.repo.calls), "the chat itself is not read"


def test_the_list_mark_is_its_own_route_and_never_taken_for_a_chat(w: World) -> None:
    w.repo.marks["list"] = "00ff00ff00ff00ff00ff"
    r = w.call("GET", LIST, "a_sales")
    assert r.status_code == 200 and r.json() == {"mark": "00ff00ff00ff00ff00ff"}
    assert [c[0] for c in w.repo.calls] == ["conversation_list_mark"] and w.repo.calls[0][1] == str(TENANT_A.id)


@pytest.mark.parametrize("url", [ONE, LIST])
def test_a_viewer_and_someone_of_another_business_are_refused_as_for_the_chat(w: World, url: str) -> None:
    chat = T + f"/conversations/{LEAD}" if url == ONE else T + "/conversations"
    for user, status in (("a_viewer", 403), ("outsider", 404)):
        assert w.call("GET", url, user).status_code == status == w.call("GET", chat, user).status_code, user
    assert w.repo.calls == [], "the database is not even asked"


def test_a_chat_id_that_is_not_one_is_refused_as_for_the_chat(w: World) -> None:
    assert w.call("GET", T + "/conversations/nope/mark", "a_owner").status_code == w.call("GET", T + "/conversations/nope", "a_owner").status_code == 404


def test_the_route_word_is_kept_in_logs() -> None:
    assert "mark" in ROUTE_WORDS


def _repo(answer: Any, seen: list[tuple[str, dict[str, Any]]]) -> PostgrestWhatsAppRepository:
    def handle(request: httpx.Request) -> httpx.Response:
        seen.append((request.url.path, json.loads(request.content)))
        return httpx.Response(200, json=answer)
    return PostgrestWhatsAppRepository("https://db.example.test", "anon", client=httpx.Client(base_url="https://db.example.test", transport=httpx.MockTransport(handle)))


def test_the_repository_asks_the_two_functions_with_the_callers_token() -> None:
    seen: list[tuple[str, dict[str, Any]]] = []
    repo = _repo("abcdefabcdefabcdefab", seen)
    lead = TENANT_A.id   # any uuid
    assert repo.conversation_mark("tok", TENANT_A.id, lead) == "abcdefabcdefabcdefab"
    assert repo.conversation_list_mark("tok", TENANT_A.id) == "abcdefabcdefabcdefab"
    assert seen == [("/rpc/conversation_mark", {"p_tenant_id": str(TENANT_A.id), "p_lead_id": str(lead)}), ("/rpc/conversation_list_mark", {"p_tenant_id": str(TENANT_A.id)})]


@pytest.mark.parametrize("answer", [None, "", {"mark": "x"}, 12])
def test_anything_but_a_string_from_the_database_is_an_upstream_error(answer: Any) -> None:
    with pytest.raises(UpstreamError):
        _repo(answer, []).conversation_list_mark("tok", TENANT_A.id)
