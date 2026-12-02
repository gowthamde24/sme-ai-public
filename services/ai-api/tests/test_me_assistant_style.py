"""How the assistant talks to ME (docs/contracts/voice-styles.md setting B): any member, their own value, the seven words or null."""

# ruff: noqa: E501

from __future__ import annotations

import uuid
from typing import Any

from tests.fakes import TENANT_A, auth, make_client

URL = f"/v1/tenants/{TENANT_A.id}/me/assistant-style"


class Repo:
    def __init__(self) -> None:
        self.by_token: dict[str, str | None] = {}

    def get(self, token: str, tenant: uuid.UUID) -> str | None:
        return self.by_token.get(token)

    def set(self, token: str, tenant: uuid.UUID, value: str | None) -> str | None:
        self.by_token[token] = value
        return value


def world() -> tuple[Any, Repo]:
    repo = Repo()
    client, _ = make_client(me_style=repo)
    return client, repo


def test_every_member_reads_and_writes_their_own_value_and_nobody_signed_out_does() -> None:
    client, _ = world()
    assert client.get(URL).status_code == 401
    for user in ("a_owner", "a_admin", "a_sales", "a_viewer"):
        first = client.get(URL, headers=auth(user)).json()
        assert first["value"] == "friendly" and first["saved"] is False and len(first["options"]) == 7, user
        saved = client.put(URL, json={"value": "calm_caring"}, headers=auth(user)).json()
        assert saved["value"] == "calm_caring" and saved["saved"] is True
    assert client.get(URL, headers=auth("b_owner")).status_code in (403, 404)


def test_the_seven_words_null_and_nothing_else() -> None:
    client, _ = world()
    for word in ("friendly", "respectful", "quick", "professional", "calm_caring", "cheerful", "confident"):
        assert client.put(URL, json={"value": word}, headers=auth("a_owner")).json()["value"] == word
    for bad in ({"value": "casual"}, {"value": "shouty"}, {"value": 5}, {}, {"value": "friendly", "x": 1}):
        assert client.put(URL, json=bad, headers=auth("a_owner")).status_code == 422, bad
    cleared = client.put(URL, json={"value": None}, headers=auth("a_owner")).json()
    assert cleared["value"] == "friendly" and cleared["saved"] is False


def test_the_options_are_the_seven_style_objects_with_words_in_every_language() -> None:
    client, _ = world()
    options = client.get(URL, headers=auth("a_owner")).json()["options"]
    assert [o["id"] for o in options] == ["friendly", "respectful", "quick", "professional", "calm_caring", "cheerful", "confident"]
    assert all({"en", "te", "hi", "kn"} <= set(o["label"]) for o in options)


def test_with_no_repository_it_is_404() -> None:
    client, _ = make_client()
    assert client.get(URL, headers=auth("a_owner")).status_code == 404
