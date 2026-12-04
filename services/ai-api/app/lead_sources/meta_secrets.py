"""The two Facebook tokens a business can have, both ONLY in the secret store (app/connector_vault.py: one secret per workspace and kind), never in the database, a log, an error or an answer:
  meta_leads         the Page token of the connected Page, with the Page's id (a token is only ever used for the Page it was stored for)
  meta_leads_signin  the signed-in person's token, kept while they choose a Page: at most an hour. With it, the hash of who that person is (never the id itself) and which member of the workspace signed in"""

# ruff: noqa: E501

from __future__ import annotations

import uuid

from app.connector_vault import ConnectorVault

PAGE_KIND = "meta_leads"
SIGNIN_KIND = "meta_leads_signin"


class MetaLeadsSecrets:
    def __init__(self, vault: ConnectorVault) -> None:
        self._vault = vault

    def __repr__(self) -> str:
        return "MetaLeadsSecrets(<store>)"

    def put_page(self, tenant_id: uuid.UUID, page_id: str, page_token: str) -> None:
        self._vault.put(tenant_id, PAGE_KIND, {"page_id": page_id, "token": page_token})

    def page_token(self, tenant_id: uuid.UUID, page_id: str) -> str | None:
        """The token stored for THIS Page, or None when there is none (a token stored for another Page is none). SecretStoreError: the store could not be asked."""
        value = self._vault.read(tenant_id, PAGE_KIND)
        token = value.get("token") if value and value.get("page_id") == page_id else None
        return token if isinstance(token, str) and token else None

    def delete_page(self, tenant_id: uuid.UUID) -> None:
        self._vault.delete(tenant_id, PAGE_KIND)

    def put_signin(self, tenant_id: uuid.UUID, user_token: str, who: str | None = None, by: uuid.UUID | None = None) -> None:
        self._vault.put(tenant_id, SIGNIN_KIND, {"token": user_token, **({"who": who} if who else {}), **({"by": str(by)} if by else {})})

    def signin_by(self, tenant_id: uuid.UUID) -> str | None:
        """The member of the workspace whose sign-in is kept; None when there is none."""
        value = self._vault.read(tenant_id, SIGNIN_KIND)
        by = value.get("by") if value else None
        return by if isinstance(by, str) and by else None

    def signin_who(self, tenant_id: uuid.UUID) -> str | None:
        """The hash of the person whose sign-in token is kept; None when there is none."""
        value = self._vault.read(tenant_id, SIGNIN_KIND)
        who = value.get("who") if value else None
        return who if isinstance(who, str) and who else None

    def signin_token(self, tenant_id: uuid.UUID) -> str | None:
        value = self._vault.read(tenant_id, SIGNIN_KIND)
        token = value.get("token") if value else None
        return token if isinstance(token, str) and token else None

    def delete_signin(self, tenant_id: uuid.UUID) -> None:
        self._vault.delete(tenant_id, SIGNIN_KIND)
