"""Builds "Connect with Facebook" from settings (META_LEADS_CONNECT, off by default: None, so every route answers 404, the card says "coming soon" and the worker does nothing). On, but missing what it
needs, stops the process at start. META_LEAD_PROVIDER stays the master switch: `graph`, or `fake` (an in-memory Meta, development only). The app is the SEPARATE Meta app: a WhatsApp setting given
as one of these is refused."""

# ruff: noqa: E501

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any

import httpx

from app.config import ConfigurationError, Settings
from app.connector_vault import ConnectorVault
from app.lead_sources import meta_gate
from app.lead_sources.instagram_connect import InstagramService
from app.lead_sources.instagram_graph import FakeInstagramGraph, InstagramApi, InstagramGraph
from app.lead_sources.instagram_repository import PostgrestInstagramRepository
from app.lead_sources.instagram_secrets import InstagramSecrets
from app.lead_sources.meta_connect import SWEEP_PATH, MetaLeadsService, user_hash
from app.lead_sources.meta_graph import MetaLeadsApi, MetaLeadsGraph
from app.lead_sources.meta_graph_fake import FAKE_APP_ID, FakeMetaGraph
from app.lead_sources.meta_repository import PostgrestMetaLeadsRepository
from app.lead_sources.meta_secrets import MetaLeadsSecrets
from app.scheduler.session import PrincipalSession
from app.workspace_secrets import FakeSecretStore, GcpSecretStore, SecretStore

logger = logging.getLogger("app.lead_sources.meta_wiring")


def _secret(value: Any) -> str:
    return value.get_secret_value().strip() if value is not None else ""


def _store(settings: Settings, shared: Any) -> SecretStore | None:
    if shared is not None and getattr(shared, "store", None) is not None:
        store: SecretStore = shared.store
        return store
    mode = (settings.workspace_secrets or "off").strip().lower()
    if mode == "fake":
        return FakeSecretStore()
    if mode == "gcp":
        try:
            return GcpSecretStore(settings.workspace_secrets_project or "")
        except ValueError as exc:
            raise ConfigurationError(str(exc)) from None
    return None


def _web_base(settings: Settings) -> str:
    explicit = (settings.public_web_base_url or "").strip().rstrip("/")
    if explicit:
        return explicit
    origins = [o.strip().rstrip("/") for o in (settings.api_cors_origins or "").split(",") if o.strip()]
    return origins[0] if origins else ("http://localhost:3000" if settings.is_development else "")


def _kept_apart(settings: Settings, app_id: str, app_secret: str, config_id: str, verify: str) -> None:
    shared = [name for name, mine, theirs in (
        ("META_LEADS_APP_ID", app_id, (settings.whatsapp_app_id or "").strip()),
        ("META_LEADS_APP_SECRET", app_secret, _secret(settings.whatsapp_app_secret)),
        ("META_LEADS_CONFIG_ID", config_id, (settings.whatsapp_embedded_config_id or "").strip()),
        ("META_LEADS_VERIFY_TOKEN", verify, _secret(settings.whatsapp_verify_token)),
    ) if mine and mine == theirs]
    if shared:
        raise ConfigurationError("Connect with Facebook uses its own Meta app: the same value as the WhatsApp setting in " + ", ".join(shared))


def _sweep_through_the_api(base: str, origin_secret: str, client: httpx.Client | None = None) -> Callable[[str], None]:
    http = client or httpx.Client(timeout=httpx.Timeout(30.0, connect=5.0))

    def sweep(worker_token: str) -> None:
        headers = {"Authorization": f"Bearer {worker_token}", **({"X-Stack19-Origin": origin_secret} if origin_secret else {})}
        try:
            response = http.post(base + SWEEP_PATH, headers=headers)
        except httpx.HTTPError as exc:
            logger.warning("meta: the sweep was not asked (%s); the next tick asks again", exc.__class__.__name__)
            return
        if response.status_code != 200:
            logger.warning("meta: the sweep was refused: http=%d; the next tick asks again", response.status_code)

    return sweep


def build_meta_leads(settings: Settings, rest_url: str, auth_url: str, anon_key: str, workspace_secrets: Any = None, *, for_api: bool = True) -> MetaLeadsService | None:
    """`for_api`: the API also needs the sign-in configuration, the webhook's verify token and the two public addresses; the worker (reading leads, deleting tokens) does not."""
    if settings.meta_leads_connect != "on":
        if settings.instagram_connect == "on":
            raise ConfigurationError("INSTAGRAM_CONNECT=on needs META_LEADS_CONNECT=on")
        return None
    provider = settings.meta_lead_provider
    if provider not in ("graph", "fake"):
        raise ConfigurationError("META_LEADS_CONNECT=on needs META_LEAD_PROVIDER=graph (or fake in development)")
    if provider == "fake" and not settings.is_development:
        raise ConfigurationError("META_LEAD_PROVIDER=fake is for development only")
    fake = provider == "fake"
    app_id = (settings.meta_leads_app_id or "").strip() or (FAKE_APP_ID if fake else "")
    app_secret = _secret(settings.meta_leads_app_secret) or ("development-meta-leads-secret" if fake else "")
    config_id = (settings.meta_leads_config_id or "").strip() or ("1" if fake else "")
    verify = _secret(settings.meta_leads_verify_token) or ("development-meta-leads-verify" if fake else "")
    store = _store(settings, workspace_secrets)
    password = _secret(settings.scheduler_password)
    base = (settings.public_base_url or "").strip().rstrip("/")
    web = _web_base(settings)
    needed: list[tuple[str, object]] = [("META_LEADS_APP_ID", app_id), ("META_LEADS_APP_SECRET", app_secret), ("WORKSPACE_SECRETS", store), ("SCHEDULER_EMAIL and SCHEDULER_PASSWORD", settings.scheduler_email and password)]
    if for_api:
        base_ok = base.startswith("https://") or (settings.is_development and base.startswith("http://"))
        needed += [("META_LEADS_CONFIG_ID", config_id), ("META_LEADS_VERIFY_TOKEN", verify), ("PUBLIC_BASE_URL", base_ok), ("PUBLIC_WEB_BASE_URL", web)]
    missing = [name for name, value in needed if not value]
    if missing:
        raise ConfigurationError("META_LEADS_CONNECT=on needs " + ", ".join(missing))
    if not fake:
        _kept_apart(settings, app_id, app_secret, config_id, verify)
    assert store is not None and settings.scheduler_email is not None  # noqa: S101 - checked above
    try:
        allowed = meta_gate.parse_allowed(settings.meta_connect_tenants)
    except ValueError as exc:
        raise ConfigurationError(str(exc)) from None
    # the worker may read the secret store and not delete from it (no IAM beyond reading): it asks the API to sweep. Without an address (development), it deletes itself
    sweeper = _sweep_through_the_api(base, _secret(settings.origin_lock_secret)) if not for_api and base.startswith("https://") else None
    graph: MetaLeadsApi = FakeMetaGraph(app_id) if fake else MetaLeadsGraph(app_id, app_secret, config_id)
    scheduler = PrincipalSession(auth_url, anon_key, settings.scheduler_email, password, client=httpx.Client(timeout=httpx.Timeout(10.0, connect=5.0)))
    service = MetaLeadsService(PostgrestMetaLeadsRepository(rest_url, anon_key), graph, MetaLeadsSecrets(ConnectorVault(store)), scheduler,
                               app_id=app_id, app_secret=app_secret, verify_token=verify or None, public_base_url=base, web_base_url=web, allowed=allowed, sweeper=sweeper)
    if settings.instagram_connect == "on":
        service.instagram = _instagram(settings, rest_url, anon_key, store, scheduler, app_id=app_id, app_secret=app_secret, web=web, allowed=allowed, fake=fake, for_api=for_api, leads_config_id=config_id)
    return service


def _instagram(settings: Settings, rest_url: str, anon_key: str, store: SecretStore, scheduler: PrincipalSession, *, app_id: str, app_secret: str, web: str,
               allowed: Any, fake: bool, for_api: bool, leads_config_id: str) -> InstagramService:
    config_id = (settings.meta_instagram_config_id or "").strip() or ("2" if fake else "")
    if for_api and not config_id:
        raise ConfigurationError("INSTAGRAM_CONNECT=on needs META_INSTAGRAM_CONFIG_ID")
    if for_api and not fake and config_id in (leads_config_id, (settings.whatsapp_embedded_config_id or "").strip()):
        raise ConfigurationError("META_INSTAGRAM_CONFIG_ID is Instagram's own sign-in configuration: not the Facebook leads one and not the WhatsApp one")
    graph: InstagramApi = FakeInstagramGraph(app_id) if fake else InstagramGraph(app_id, app_secret, config_id)
    return InstagramService(PostgrestInstagramRepository(rest_url, anon_key), graph, InstagramSecrets(ConnectorVault(store)), scheduler,
                            app_id=app_id, app_secret=app_secret, web_base_url=web, allowed=allowed, user_hash=user_hash)
