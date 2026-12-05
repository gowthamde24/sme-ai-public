"""What the routes and the worker pass share: the repository, the adapters, the place the keys live (Secret Manager through the workspace-secrets store: `sme-ws-<workspace>-crm-<connection>`, ONE JSON value of the keys)
and the guarded client (injectable, for the tests)."""

# ruff: noqa: E501

from __future__ import annotations

import json
import logging
import uuid
from typing import TYPE_CHECKING, Any

from app.crm_push.adapters.base import Adapter
from app.crm_push.repository import CrmPushRepository
from app.crm_push.transport import GuardedHttp, Http
from app.workspace_secrets import SecretStore, SecretStoreError

logger = logging.getLogger("app.crm_push")

if TYPE_CHECKING:
    from app.crm_push.oauth_connect import OAuthConnect


def secret_name(tenant_id: uuid.UUID, connection_id: uuid.UUID) -> str:
    return f"sme-ws-{tenant_id}-crm-{connection_id}"


def read_creds(store: SecretStore, tenant_id: uuid.UUID, connection_id: uuid.UUID) -> dict[str, str] | None:
    """The keys of one connection, or None (not there, or unreadable). Never logged."""
    try:
        raw = store.access(secret_name(tenant_id, connection_id))
    except SecretStoreError:
        return None
    if not raw:
        return None
    try:
        data = json.loads(raw)
    except ValueError:
        return None
    return {str(k): str(v) for k, v in data.items()} if isinstance(data, dict) else None


def save_rotated(store: SecretStore, tenant_id: uuid.UUID, connection_id: uuid.UUID, before: dict[str, str], after: dict[str, str]) -> bool:
    """A vendor that rotates refresh tokens (Salesforce) answered a refresh with a NEW one and the old one is now dead: write the changed keys back as the secret's next version (the old version stays
    in the store until this one is saved). True when something was written. A failure is logged by class name only and never raised: the new token is still in memory for this run."""
    if after == before:
        return False
    try:
        store.put(secret_name(tenant_id, connection_id), json.dumps(after))
    except SecretStoreError as exc:
        logger.error("crm push: a rotated token could not be saved (%s)", exc.__class__.__name__)
        return False
    return True


class CrmPush:
    def __init__(self, repo: CrmPushRepository, store: SecretStore | None, adapters: dict[str, Adapter], *, http: Http | None = None) -> None:
        self.repo = repo
        self.store = store
        self.adapters = adapters
        self.http: Http = http or GuardedHttp()
        self.pull_repo: Any = None   # the lead pull's database calls (app/crm_push/pull_repository.py); None unless CRM_PULL=on
        self.oauth: OAuthConnect | None = None   # the browser flow of the OAuth tools (Zoho); None until our client is registered and the pieces it needs are there

    def __repr__(self) -> str:
        return "CrmPush(<store>)"
