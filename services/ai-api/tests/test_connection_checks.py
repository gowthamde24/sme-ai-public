"""A connected tool's stored key and its sign-in are touched only for a request the account may make (app/crm_push/routes.py)."""

# ruff: noqa: E501

from __future__ import annotations

import json
import uuid
from typing import Any

import pytest

from app.crm_push.routes import secret_name
from app.crm_push.service import CrmPush
from app.rpc_base import MfaRequired
from tests.fakes import TENANT_A, auth, make_client
from tests.test_crm_push import BASE, KEY, FakeRepo, FakeSecretStore, build_registry, connect


class Security:
    def __init__(self, on: bool) -> None:
        self.on = on

    def account_security(self, token: str) -> dict[str, Any]:
        return {"second_factor_on": self.on}


class CheckedRepo(FakeRepo):
    """The database refuses a save or a change when the sign-in is not enough (app.require_aal2)."""

    refuse = False

    def connection_save(self, *args: Any, **kwargs: Any) -> Any:
        if self.refuse:
            raise MfaRequired("SM306")
        return super().connection_save(*args, **kwargs)

    def connection_update(self, *args: Any, **kwargs: Any) -> Any:
        if self.refuse:
            raise MfaRequired("SM306")
        return super().connection_update(*args, **kwargs)


def world(*, second_factor: bool = False) -> tuple[Any, CheckedRepo, FakeSecretStore]:
    repo, store = CheckedRepo(), FakeSecretStore()
    client, _ = make_client(crm_push=CrmPush(repo, store, build_registry()), workspace=Security(second_factor))
    return client, repo, store


def stored(store: FakeSecretStore, repo: CheckedRepo) -> dict[str, str]:
    return json.loads(store.access(secret_name(TENANT_A.id, uuid.UUID(repo.conns["hubspot"]["id"]))) or "{}")


def test_a_refused_change_leaves_the_stored_key_as_it_was() -> None:
    client, repo, store = world()
    assert connect(client).status_code == 200
    repo.refuse = True
    r = client.put(f"{BASE}/hubspot", json={"credentials": {"token": KEY + "other"}}, headers=auth("a_owner"))
    assert r.status_code == 403 and r.json()["error"]["code"] == "mfa_required"
    assert stored(store, repo) == {"token": KEY}


def test_a_refused_first_connection_stores_nothing() -> None:
    client, repo, store = world()
    repo.refuse = True
    assert connect(client).status_code == 403
    assert not repo.conns and not store.secrets


@pytest.mark.parametrize("method,path,body", [("put", "/hubspot", {"credentials": {"token": KEY}}), ("post", "/zoho_crm/connect/start", None)])
def test_a_session_without_the_second_step_is_asked_for_it_first(method: str, path: str, body: Any) -> None:
    client, repo, store = world(second_factor=True)
    r = getattr(client, method)(f"{BASE}{path}", **({"json": body} if body else {}), headers=auth("a_owner", aal="aal1"))
    assert r.status_code == 403 and r.json()["error"]["code"] == "mfa_required", r.text
    assert not repo.conns and not store.secrets
    r = getattr(client, method)(f"{BASE}{path}", **({"json": body} if body else {}), headers=auth("a_owner", aal="aal2"))
    assert r.status_code != 403, r.text
