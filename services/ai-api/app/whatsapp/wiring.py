"""Wires the WhatsApp feature from settings (job BR). Everything optional: with nothing set, the routes of a business still work against the database (the account page, templates, the inbox), the
webhook answers 503, and no message leaves (OUTBOX_ADAPTER stays `fake`)."""

from __future__ import annotations

from typing import Any

import httpx

from app.config import Settings
from app.connector_vault import ConnectorVault
from app.outcomes.recorder import OutcomeRecorder
from app.outcomes.repository import PostgrestOutcomesRepository
from app.scheduler.session import PrincipalSession
from app.suppression.keys import KeyRing
from app.whatsapp import webhook
from app.whatsapp.connections import ConnectionService
from app.whatsapp.factory import token_resolver
from app.whatsapp.graph import GraphClient
from app.whatsapp.ingest import WhatsAppIngest
from app.whatsapp.registry import build_registry
from app.whatsapp.repository import PostgrestWhatsAppRepository
from app.whatsapp.runtime import WhatsAppRuntime


def build_whatsapp(settings: Settings, config: Any, key_ring: KeyRing | None = None, server_token: Any = None, workspace_secrets: Any = None) -> WhatsAppRuntime:
    repository = PostgrestWhatsAppRepository(config.rest_url, config.anon_key, server_token=server_token)
    tokens = token_resolver(settings)
    ingest = None
    session = None
    if settings.channel_agent_email and settings.channel_agent_password and key_ring is not None:
        session = PrincipalSession(
            f"{config.supabase_url}/auth/v1",
            config.anon_key,
            settings.channel_agent_email,
            settings.channel_agent_password.get_secret_value(),
            client=httpx.Client(timeout=httpx.Timeout(10.0, connect=5.0)),
        )
        ingest = WhatsAppIngest(repository, session, key_ring, OutcomeRecorder(PostgrestOutcomesRepository(config.rest_url, config.anon_key)))
    connections = None
    if settings.wa_providers:   # WA_PROVIDERS (off): provider connections and their own inbound address; each provider has its own switch
        vault = ConnectorVault(workspace_secrets) if workspace_secrets is not None else None
        enabled = frozenset(p for p, on in (("360dialog", settings.wa_provider_360dialog),) if on)
        connections = ConnectionService(repository, session, build_registry(enabled, vault=vault), vault=vault, public_base_url=settings.public_base_url)
    return WhatsAppRuntime(
        repository=repository,
        ingest=ingest,
        connections=connections,
        app_secret=settings.whatsapp_app_secret.get_secret_value() if settings.whatsapp_app_secret else None,
        verify_token=settings.whatsapp_verify_token.get_secret_value() if settings.whatsapp_verify_token else None,
        app_secrets=webhook.parse_app_secrets(settings.whatsapp_app_secrets.get_secret_value() if settings.whatsapp_app_secrets else None),
        graph=GraphClient(settings.whatsapp_api_base, settings.whatsapp_graph_version) if tokens.any() else None,
        tokens=tokens,
        app_id=settings.whatsapp_app_id,
        config_id=settings.whatsapp_embedded_config_id,
        embedded_version="v4" if settings.whatsapp_embedded_version == "v4" else "v5",
        auto_templates=settings.whatsapp_auto_templates,
        confirm_step=settings.confirm_without_authenticator,
        graph_version=settings.whatsapp_graph_version,
    )
