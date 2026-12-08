"""Builds the Connectors service and the worker's runner from the settings. None unless CRM_PUSH=on (the kill switch: every route answers 404 and the worker pushes nothing). The keys live in the workspace-secrets store
(WORKSPACE_SECRETS=gcp in production, fake in development); without it the routes answer 503 crm_push_unavailable and the worker does nothing."""

# ruff: noqa: E501

from __future__ import annotations

import logging
from typing import Any

from app.config import Settings
from app.crm_push.oauth_connect import (
    HubSpotProvider,
    OAuthConnect,
    PipedriveProvider,
    Provider,
    SalesforceProvider,
    Signer,
    ZohoProvider,
)
from app.crm_push.pull_repository import PostgrestCrmPullRepository
from app.crm_push.puller import CrmPullRunner
from app.crm_push.registry import build_registry
from app.crm_push.repository import PostgrestCrmPushRepository
from app.crm_push.runner import CrmPushRunner
from app.crm_push.service import CrmPush
from app.crm_push.transport import GuardedHttp
from app.suppression.wiring import build_key_ring
from app.webhooks_out.wiring import _store

logger = logging.getLogger("app.crm_push.wiring")


def build_crm_push(settings: Settings, rest_url: str, anon_key: str, workspace_secrets: Any = None) -> CrmPush | None:
    if settings.crm_push != "on":
        return None
    store = _store(settings, workspace_secrets)
    if store is None:
        logger.warning("CRM_PUSH is on but there is no secret store (WORKSPACE_SECRETS): the routes answer 503 crm_push_unavailable")
    service = CrmPush(PostgrestCrmPushRepository(rest_url, anon_key), store, build_registry(settings))
    service.oauth = _oauth(settings, store, service.http)
    if settings.crm_pull == "on":
        service.pull_repo = PostgrestCrmPullRepository(rest_url, anon_key)
    return service


def _oauth(settings: Settings, store: Any, http: Any) -> OAuthConnect | None:
    """The browser flow of the OAuth tools. Only with everything it needs: the secret store, our address (PUBLIC_BASE_URL: where the tool sends the browser), the web's address and a key for the state; and only for a tool whose client WE registered."""
    from app.google_calendar.wiring import _web_base

    base = (settings.public_base_url or "").strip().rstrip("/")
    key = settings.suppression_hmac_key.get_secret_value().encode("utf-8") if settings.suppression_hmac_key else b""
    web = _web_base(settings)
    if store is None or not base.startswith("https://") or len(key) < 16 or not web:
        return None
    providers: dict[str, Provider] = {}
    zoho_id = (settings.crm_push_zoho_client_id or "").strip()
    zoho_secret = settings.crm_push_zoho_client_secret.get_secret_value().strip() if settings.crm_push_zoho_client_secret is not None else ""
    if zoho_id and zoho_secret:
        providers["zoho_crm"] = ZohoProvider(zoho_id, zoho_secret)
    sf_id = (settings.crm_push_salesforce_client_id or "").strip()
    sf_secret = settings.crm_push_salesforce_client_secret.get_secret_value().strip() if settings.crm_push_salesforce_client_secret is not None else ""
    if sf_id and sf_secret:
        providers["salesforce"] = SalesforceProvider(sf_id, sf_secret)
    hs_id = (settings.crm_push_hubspot_client_id or "").strip()
    hs_secret = settings.crm_push_hubspot_client_secret.get_secret_value().strip() if settings.crm_push_hubspot_client_secret is not None else ""
    if hs_id and hs_secret:
        providers["hubspot"] = HubSpotProvider(hs_id, hs_secret)
    pd_id = (settings.crm_push_pipedrive_client_id or "").strip()
    pd_secret = settings.crm_push_pipedrive_client_secret.get_secret_value().strip() if settings.crm_push_pipedrive_client_secret is not None else ""
    if pd_id and pd_secret:
        providers["pipedrive"] = PipedriveProvider(pd_id, pd_secret)
    return OAuthConnect(store, Signer(key), providers, http or GuardedHttp(), redirect_base=base, web_base=web) if providers else None


def build_crm_push_runner(settings: Settings, rest_url: str, anon_key: str, workspace_secrets: Any = None) -> CrmPushRunner | None:
    if settings.crm_push != "on":
        return None
    store = _store(settings, workspace_secrets)
    if store is None:
        logger.warning("CRM_PUSH is on but there is no secret store (WORKSPACE_SECRETS): the worker pushes nothing")
        return None
    return CrmPushRunner(PostgrestCrmPushRepository(rest_url, anon_key), store, build_registry(settings))


def build_crm_pull_runner(settings: Settings, rest_url: str, anon_key: str, workspace_secrets: Any = None) -> CrmPullRunner | None:
    """The worker's lead pull: only with CRM_PUSH=on AND CRM_PULL=on AND the secret store."""
    if settings.crm_push != "on" or settings.crm_pull != "on":
        return None
    store = _store(settings, workspace_secrets)
    if store is None:
        logger.warning("CRM_PULL is on but there is no secret store (WORKSPACE_SECRETS): the worker brings nothing in")
        return None
    return CrmPullRunner(PostgrestCrmPullRepository(rest_url, anon_key), store, build_registry(settings), ring=build_key_ring(settings))
