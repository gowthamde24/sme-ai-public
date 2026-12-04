"""The two tokens of "Connect Instagram", both ONLY in the secret store (one secret per workspace and kind), never in the database, a log, an error or an answer:
  instagram         the Page token of the Page the account is linked to, with the Page's id (a token is only ever used for the Page it was stored for)
  instagram_signin  the signed-in person's token, kept while they choose an account: at most an hour. With it, the hash of who that person is and which member of the workspace signed in"""

# ruff: noqa: E501

from __future__ import annotations

import uuid

from app.connector_vault import ConnectorVault

PAGE_KIND = "instagram"
SIGNIN_KIND = "instagram_signin"


class InstagramSecrets:
    def __init__(self, vault: ConnectorVault) -> None:
        self._vault = vault

    def __repr__(self) -> str:
        return "InstagramSecrets(<store>)"

    def put_page(self, tenant_id: uuid.UUID, page_id: str, page_token: str) -> None:
        self._vault.put(tenant_id, PAGE_KIND, {"page_id": page_id, "token": page_token})

    def page_token(self, tenant_id: uuid.UUID, page_id: str) -> str | None:
        """The token stored for THIS Page, or None. SecretStoreError: the store could not be asked."""
        value = self._vault.read(tenant_id, PAGE_KIND)
        token = value.get("token") if value and value.get("page_id") == page_id else None
        return token if isinstance(token, str) and token else None

    def delete_page(self, tenant_id: uuid.UUID) -> None:
        self._vault.delete(tenant_id, PAGE_KIND)

    def put_signin(self, tenant_id: uuid.UUID, user_token: str, who: str, by: uuid.UUID) -> None:
        self._vault.put(tenant_id, SIGNIN_KIND, {"token": user_token, "who": who, "by": str(by)})

    def signin_record(self, tenant_id: uuid.UUID) -> tuple[str, str, str] | None:
        """(token, the person's hash, the member who signed in); None when there is no whole record."""
        value = self._vault.read(tenant_id, SIGNIN_KIND) or {}
        token, who, by = value.get("token"), value.get("who"), value.get("by")
        return (token, who, by) if isinstance(token, str) and token and isinstance(who, str) and who and isinstance(by, str) and by else None

    def signin_token(self, tenant_id: uuid.UUID) -> str | None:
        value = self._vault.read(tenant_id, SIGNIN_KIND)
        token = value.get("token") if value else None
        return token if isinstance(token, str) and token else None

    def delete_signin(self, tenant_id: uuid.UUID) -> None:
        self._vault.delete(tenant_id, SIGNIN_KIND)
