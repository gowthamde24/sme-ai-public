"""Erasing a workspace removes its connected tools and their stored keys (app/erasure/routes.py)."""

# ruff: noqa: E501

from __future__ import annotations

import uuid
from typing import Any

import pytest

from app.crm_push.registry import build_registry
from app.crm_push.service import CrmPush, secret_name
from app.workspace_secrets import FakeSecretStore
from tests.erasure_fakes import FakeErasureRepository
from tests.fakes import TENANT_A, auth, make_client
from tests.test_crm_push import FakeRepo

REQ = uuid.UUID(int=0xE1)
URL = f"/v1/tenants/{TENANT_A.id}/erasure-requests/{REQ}/execute"


def world(scope: str = "tenant") -> tuple[Any, FakeRepo, FakeSecretStore]:
    erasure, repo, store = FakeErasureRepository(), FakeRepo(), FakeSecretStore()
    erasure.seed(TENANT_A.id, REQ, scope=scope, **({"subject_id": None} if scope == "tenant" else {}))
    for type_ in ("hubspot", "zoho_crm"):
        cid = uuid.uuid4()
        repo.conns[type_] = {"tenant": TENANT_A.id, "id": str(cid), "type": type_, "config": {}, "mapping": {}, "events": [], "active": True, "secret_version": 1}
        store.put(secret_name(TENANT_A.id, cid), "{}")
    client, _ = make_client(erasure=erasure, crm_push=CrmPush(repo, store, build_registry()))
    return client, repo, store


def test_a_workspace_erasure_disconnects_every_tool_and_removes_its_key() -> None:
    client, repo, store = world()
    assert client.post(URL, json={}, headers=auth("a_owner")).status_code == 200
    assert not repo.conns and not store.secrets


@pytest.mark.parametrize("scope,body", [("tenant", {"dry_run": True}), ("contact", {})])
def test_a_preview_or_a_single_person_leaves_the_tools_connected(scope: str, body: dict[str, Any]) -> None:
    client, repo, store = world(scope)
    assert client.post(URL, json=body, headers=auth("a_owner")).status_code == 200
    assert len(repo.conns) == 2 and len(store.secrets) == 2


def test_a_tool_that_cannot_be_removed_does_not_undo_the_erasure() -> None:
    client, repo, store = world()
    real = repo.connection_delete

    def broken(token: str, tenant_id: uuid.UUID, type_: str) -> uuid.UUID | None:
        if type_ == "hubspot":
            raise RuntimeError("down")
        return real(token, tenant_id, type_)

    repo.connection_delete = broken  # type: ignore[method-assign]
    assert client.post(URL, json={}, headers=auth("a_owner")).status_code == 200
    assert list(repo.conns) == ["hubspot"]
