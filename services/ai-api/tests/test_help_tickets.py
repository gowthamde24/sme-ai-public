"""The "Get help" routes (docs/contracts/help-tickets.md) against an in-memory repository. The database's own rules are in supabase/tests/database/369_help_tickets.test.sql."""

# ruff: noqa: E501

from __future__ import annotations

import logging
import uuid
from typing import Any

import pytest

from tests.fakes import TENANT_A, auth, make_client

URL = f"/v1/tenants/{TENANT_A.id}/support/help"
TICKET = {"id": str(uuid.UUID(int=5)), "topic": "calls", "state": "open", "created_at": "2026-12-11T10:00:00+00:00", "last_message_at": "2026-12-11T10:00:00+00:00", "messages": []}


class FakeHelp:
    def __init__(self, status: str = "") -> None:
        self.status, self.calls = status, []  # type: ignore[var-annotated]

    def create(self, token: str, tenant_id: uuid.UUID, topic: str, message: str) -> dict[str, Any]:
        self.calls.append(("create", topic, message))
        return {"status": self.status or "created", "ticket": TICKET}

    def add(self, token: str, tenant_id: uuid.UUID, ticket_id: uuid.UUID, message: str) -> dict[str, Any]:
        self.calls.append(("add", ticket_id, message))
        return {"status": self.status or "added", "ticket": TICKET}

    def list(self, token: str, tenant_id: uuid.UUID) -> list[dict[str, Any]]:
        self.calls.append(("list",))
        return [{k: v for k, v in TICKET.items() if k != "messages"}]

    def get(self, token: str, tenant_id: uuid.UUID, ticket_id: uuid.UUID) -> dict[str, Any]:
        self.calls.append(("get", ticket_id))
        return {"status": self.status or "ok", "ticket": TICKET}


def world(repo: FakeHelp | None) -> Any:
    client, _ = make_client(help_tickets=repo)
    return client


def _all(client: Any, user: str = "a_owner") -> list[Any]:
    one = f"{URL}/{TICKET['id']}"
    return [client.post(URL, json={"topic": "calls", "message": "Calls do not ring"}, headers=auth(user)), client.get(URL, headers=auth(user)), client.get(one, headers=auth(user)),
            client.post(f"{one}/messages", json={"message": "Still the same"}, headers=auth(user))]


def test_off_by_default_every_route_is_not_there() -> None:
    assert [r.status_code for r in _all(world(None))] == [404, 404, 404, 404]


def test_an_owner_or_admin_writes_and_reads_and_nobody_else() -> None:
    repo = FakeHelp()
    client = world(repo)
    assert [r.status_code for r in _all(client)] == [201, 200, 200, 201]
    assert [c[0] for c in repo.calls] == ["create", "list", "get", "add"]
    assert [r.status_code for r in _all(client, "a_admin")] == [201, 200, 200, 201]
    repo.calls.clear()
    for user in ("a_sales", "a_viewer", "b_owner"):
        assert {r.status_code for r in _all(client, user)} <= {403, 404}, user
    assert repo.calls == []


@pytest.mark.parametrize("body", [{"topic": "sales", "message": "x"}, {"topic": "calls", "message": "   "}, {"topic": "calls", "message": "x" * 1001}, {"topic": "calls"}, {"topic": "calls", "message": "x", "priority": "urgent"}])
def test_a_bad_request_never_reaches_the_database(body: dict[str, Any]) -> None:
    repo = FakeHelp()
    assert world(repo).post(URL, json=body, headers=auth("a_owner")).status_code == 422 and repo.calls == []


def test_a_card_number_is_refused_and_never_echoed_or_logged(caplog: pytest.LogCaptureFixture) -> None:
    repo = FakeHelp()
    client = world(repo)
    with caplog.at_level(logging.DEBUG):
        got = client.post(URL, json={"topic": "billing", "message": "my card 4111 1111 1111 1111"}, headers=auth("a_owner"))
    assert got.status_code == 422 and got.json()["error"]["code"] == "sensitive_field_refused" and repo.calls == []
    assert "4111" not in got.text and "4111" not in caplog.text


@pytest.mark.parametrize(("status", "code", "name"), [("rate", 429, "rate_limited"), ("closed", 409, "help_closed"), ("too_many", 409, "too_many_open"), ("not_found", 404, "not_found"), ("odd", 503, "support_requests_unavailable")])
def test_the_databases_refusals_become_the_apis(status: str, code: int, name: str) -> None:
    got = world(FakeHelp(status)).post(f"{URL}/{TICKET['id']}/messages", json={"message": "hello"}, headers=auth("a_owner"))
    assert got.status_code == code and got.json()["error"]["code"] == name


def test_an_id_that_is_not_an_id_is_a_404() -> None:
    repo = FakeHelp()
    assert world(repo).get(f"{URL}/abc", headers=auth("a_owner")).status_code == 404 and repo.calls == []


@pytest.mark.parametrize("message", ["The OTP is not coming to my phone", "I cannot reset my password", "There is a minor problem with calls", "We sell children clothes, add that", "Calls to +919876543210 are failing",
                                     "Order id 202612110001 shows wrong", "Our clinic's medical history form is missing", "Ring me on 98765 43210", "WhatsApp +91 98765 43210 or 919876543210", "919000011111", "+44 7911 123456 is my other number"])
def test_ordinary_words_and_phone_numbers_are_accepted(message: str) -> None:
    assert world(FakeHelp()).post(URL, json={"topic": "other", "message": message}, headers=auth("a_owner")).status_code == 201


@pytest.mark.parametrize("message", ["my card 4111 1111 1111 1111", "card 4111-1111-1111-1111", "PAN ABCDE1234F", "aadhaar 2341 2341 2346", "234123412346 is my number", "+234123412346", "card +4111111111111111 (16 digits, so not a phone)"])
def test_card_pan_and_aadhaar_numbers_are_refused(message: str) -> None:
    repo = FakeHelp()
    got = world(repo).post(URL, json={"topic": "other", "message": message}, headers=auth("a_owner"))
    assert got.status_code == 422 and got.json()["error"]["code"] == "sensitive_field_refused" and repo.calls == []
