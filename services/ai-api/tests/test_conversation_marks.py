"""Chat mark (30 Dec 2026, migration 20261231998892): GET /conversations/{lead_id}/mark. What makes the mark move is decided in the database (pgTAP 526); here: the route,
the rights, the exact call, and that the answer carries nothing but the mark. There is no list mark: the list keeps its own reads (hashing a whole workspace was too slow)."""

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


def test_a_viewer_and_someone_of_another_business_are_refused_as_for_the_chat(w: World) -> None:
    for user, status in (("a_viewer", 403), ("outsider", 404)):
        assert w.call("GET", ONE, user).status_code == status == w.call("GET", T + f"/conversations/{LEAD}", user).status_code, user
    assert w.repo.calls == [], "the database is not even asked"


def test_a_chat_id_that_is_not_one_is_refused_as_for_the_chat(w: World) -> None:
    assert w.call("GET", T + "/conversations/nope/mark", "a_owner").status_code == w.call("GET", T + "/conversations/nope", "a_owner").status_code == 404


def test_there_is_no_list_mark(w: World) -> None:
    assert w.call("GET", T + "/conversations/mark", "a_owner").status_code == 404   # taken as the chat "mark", which is not a chat id
    assert not any("list_mark" in c[0] for c in w.repo.calls)


def test_the_route_word_is_kept_in_logs() -> None:
    assert "mark" in ROUTE_WORDS


def _repo(answer: Any, seen: list[tuple[str, dict[str, Any]]]) -> PostgrestWhatsAppRepository:
    def handle(request: httpx.Request) -> httpx.Response:
        seen.append((request.url.path, json.loads(request.content)))
        return httpx.Response(200, json=answer)
    return PostgrestWhatsAppRepository("https://db.example.test", "anon", client=httpx.Client(base_url="https://db.example.test", transport=httpx.MockTransport(handle)))


def test_the_repository_asks_the_function_with_the_callers_token() -> None:
    seen: list[tuple[str, dict[str, Any]]] = []
    lead = TENANT_A.id   # any uuid
    assert _repo("abcdefabcdefabcdefab", seen).conversation_mark("tok", TENANT_A.id, lead) == "abcdefabcdefabcdefab"
    assert seen == [("/rpc/conversation_mark", {"p_tenant_id": str(TENANT_A.id), "p_lead_id": str(lead)})]


@pytest.mark.parametrize("answer", [None, "", {"mark": "x"}, 12])
def test_anything_but_a_string_from_the_database_is_an_upstream_error(answer: Any) -> None:
    with pytest.raises(UpstreamError):
        _repo(answer, []).conversation_mark("tok", TENANT_A.id, TENANT_A.id)
