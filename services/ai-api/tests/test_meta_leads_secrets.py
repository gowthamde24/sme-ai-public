"""Where a connected Page's token lives (docs/contracts/meta-lead-ads.md piece 4): the workspace's own secret, one name per workspace and kind, used only for the Page it was stored for."""

# ruff: noqa: E501

from __future__ import annotations

import uuid

import pytest

from app.connector_vault import ConnectorVault
from app.lead_sources.meta_secrets import MetaLeadsSecrets
from app.workspace_secrets import FakeSecretStore, SecretStoreError

A, B = uuid.UUID(int=1), uuid.UUID(int=2)


def test_the_page_token_is_written_under_the_workspaces_own_name_and_deleted() -> None:
    store = FakeSecretStore()
    secrets = MetaLeadsSecrets(ConnectorVault(store))
    secrets.put_page(A, "100", "page-token-a")
    assert list(store.secrets) == [f"sme-ws-{A}-conn-meta-leads"]
    assert secrets.page_token(A, "100") == "page-token-a" and secrets.page_token(B, "100") is None, "never another workspace's"
    assert secrets.page_token(A, "200") is None, "a token stored for one Page is never used for another"
    assert "page-token-a" not in repr(secrets)
    secrets.delete_page(A)
    assert store.secrets == {} and secrets.page_token(A, "100") is None
    secrets.delete_page(A)   # a second delete is fine


def test_the_sign_in_token_has_a_secret_of_its_own() -> None:
    store = FakeSecretStore()
    secrets = MetaLeadsSecrets(ConnectorVault(store))
    secrets.put_signin(A, "user-token")
    secrets.put_page(A, "100", "page-token")
    assert sorted(store.secrets) == [f"sme-ws-{A}-conn-meta-leads", f"sme-ws-{A}-conn-meta-leads-signin"]
    assert secrets.signin_token(A) == "user-token"
    secrets.delete_signin(A)
    assert secrets.signin_token(A) is None and secrets.page_token(A, "100") == "page-token"


def test_a_store_that_cannot_be_asked_is_not_the_same_as_no_token() -> None:
    class Down(FakeSecretStore):
        def access(self, name: str) -> str | None:
            raise SecretStoreError("unreachable")

    vault = ConnectorVault(Down())
    assert vault.get(A, "meta_leads") is None
    with pytest.raises(SecretStoreError):
        MetaLeadsSecrets(vault).page_token(A, "100")
