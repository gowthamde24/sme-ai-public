"""The Connectors page over HTTP (docs/contracts/crm-push.md). Owner or Admin, signed in (the second factor for changes). Off unless CRM_PUSH=on: every route answers 404.

  GET    /v1/tenants/{tenant_id}/connectors/crm                          the cards (state Connected / Not connected / Needs setup by us), the events, the connection of each (never its keys)
  PUT    /v1/tenants/{tenant_id}/connectors/crm/{type}                   {credentials, settings?, mapping?, events?} -> {connection}: the keys go to Secret Manager and are never shown again
  PATCH  /v1/tenants/{tenant_id}/connectors/crm/{type}                   {mapping?, events?, active?} -> {connection}
  PATCH  /v1/tenants/{tenant_id}/connectors/crm/{type}/send              {which: all|sources|consented, sources?: [source words]} -> {connection}: WHICH leads this tool receives (second factor)
  DELETE /v1/tenants/{tenant_id}/connectors/crm/{type}                   -> {deleted: true}: the connection, its log and its keys go
  POST   /v1/tenants/{tenant_id}/connectors/crm/{type}/test              -> {ok, reason}: a harmless read of the other tool (nothing is written there)
  GET    /v1/tenants/{tenant_id}/connectors/crm/{type}/deliveries        ?before=&limit= -> {items, next_before}: the last 30 days (status, tries, a closed word; never a body)
  POST   /v1/tenants/{tenant_id}/connectors/crm/{type}/retry             -> {requeued}: the dead pushes of the last 7 days are queued once more

A key is never logged, put in an error, returned or put in the database. NOTE: no `from __future__ import annotations` here (FastAPI reads the endpoint signatures at registration)."""

# ruff: noqa: E501

import base64
import binascii
import json
import logging
import re
import uuid
from datetime import datetime
from typing import Annotated, Any, Literal, Self

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, ConfigDict, Field, StrictBool, model_validator

from app.auth.deps import Runtime, TenantContext, get_runtime, require_tenant_role
from app.connector_words import localize
from app.connectors_overview.mapping import crm_reason
from app.crm_push.fields import EVENTS, clean_mapping
from app.crm_push.oauth_connect import my_domain_variant
from app.crm_push.pull_repository import PullNotAllowed, PullWait
from app.crm_push.registry import EVENT_WORDS, describe
from app.crm_push.service import CrmPush, read_creds, save_rotated, secret_name
from app.errors import ApiError, not_found
from app.tenancy.models import Role
from app.workspace_secrets import SecretStoreError

logger = logging.getLogger("app.crm_push")

router = APIRouter(prefix="/v1/tenants/{tenant_id}/connectors/crm", tags=["connectors"])
public_router = APIRouter(prefix="/v1/integrations/crm", tags=["connectors"])   # the vendors' browser callbacks (no sign-in: the signed state is the credential)
RuntimeDep = Annotated[Runtime, Depends(get_runtime)]
Manager = Annotated[TenantContext, Depends(require_tenant_role(Role.OWNER, Role.ADMIN))]
# connecting a tool stores its key: a person who turned the second step on has entered it
ConnectManager = Annotated[TenantContext, Depends(require_tenant_role(Role.OWNER, Role.ADMIN, strong=True))]
DEFAULT_EVENTS = ["call.completed", "call.missed", "lead.created", "job.outcome"]
_KEY = re.compile(r"[a-z_]{1,30}")
_SECRET = re.compile(r"[\x21-\x7e]{1,600}")
_PLAIN = re.compile(r"[A-Za-z0-9._:/@ -]{1,200}")
CHECK_WORDS = {
    "config": "One of the settings does not look right. Check it against what the other tool shows.",
}
UNAVAILABLE = "Connectors are not available right now. Try again in a minute."


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ConnectIn(_Strict):
    credentials: dict[str, str] = Field(default_factory=dict, max_length=6)
    settings: dict[str, str] = Field(default_factory=dict, max_length=6)
    mapping: dict[str, str] | None = Field(default=None, max_length=20)
    events: list[str] | None = Field(default=None, max_length=5)


class ChangeIn(_Strict):
    mapping: dict[str, str] | None = Field(default=None, max_length=20)
    events: list[str] | None = Field(default=None, max_length=5)
    active: bool | None = None


def _service(runtime: Runtime) -> CrmPush:
    service = getattr(runtime, "crm_push", None)
    if service is None:   # CRM_PUSH=off: as if it were not there
        raise not_found()
    return service  # type: ignore[no-any-return]


def _store(service: CrmPush) -> Any:
    if service.store is None:
        raise ApiError(503, "crm_push_unavailable", UNAVAILABLE, retry_after=30)
    return service.store


def _adapter(service: CrmPush, type_: str) -> Any:
    adapter = service.adapters.get(type_)
    if adapter is None:
        raise not_found()
    return adapter


def _events(raw: list[str] | None) -> list[str]:
    if raw is None:
        return list(DEFAULT_EVENTS)
    out = sorted(set(raw))
    if not out or any(e not in EVENTS for e in out):
        raise ApiError(422, "validation_error", "Pick at least one of the listed events.")
    return out


def _mapping(adapter: Any, raw: dict[str, str] | None) -> dict[str, str]:
    if raw is None:
        return dict(adapter.spec.default_mapping)
    cleaned = clean_mapping(raw, adapter.spec.our_fields)
    if cleaned is None:
        raise ApiError(422, "mapping_invalid", "One of the field names does not look right. Use the name the other tool shows.")
    return cleaned


def _way(adapter: Any, creds: dict[str, str]) -> str:
    """Which of a tool's two ways these keys are: `shared` (the tool's data is shared with OUR address) or `script`. Only the NAMES of the keys are looked at."""
    return "shared" if set(creds) == {s.key for s in adapter.spec.shared_credentials} else "script"


def _shown(service: CrmPush, adapter: Any, tenant_id: uuid.UUID, connection: dict[str, Any] | None) -> dict[str, Any] | None:
    """The connection as the page gets it. For a tool with two ways, `config.way` says which one is in use. A row saved before the word was stored is worked out from the names of its stored keys (nothing of them is
    returned or logged); when they cannot be read the word is simply absent."""
    if connection is None or not adapter.spec.shared_credentials or service.store is None:
        return connection
    config = dict(connection.get("config") or {})
    if config.get("way") in ("shared", "script"):
        return connection
    creds = read_creds(service.store, tenant_id, uuid.UUID(str(connection["id"])))
    if not creds:
        return connection
    return {**connection, "config": {**config, "way": _way(adapter, creds)}}


@router.get("")
def list_connectors(ctx: Manager, runtime: RuntimeDep, language: Annotated[str, Query(pattern="^(en|te|hi|kn)$")] = "en") -> dict[str, Any]:
    service = _service(runtime)
    by_type = {str(c.get("type")): c for c in service.repo.connections_list(ctx.principal.token, ctx.tenant.id)}
    from app.crm_push.registry import ORDER

    cards = [describe(service.adapters[k], _shown(service, service.adapters[k], ctx.tenant.id, by_type.get(k)), pull=service.pull_repo is not None) for k in ORDER if k in service.adapters]
    for card in cards:   # connectors v2 (docs/contracts/connectors-v2.md): a failing connector says why in the list itself
        card["reason"] = crm_reason(card)
    return localize({"items": cards, "events": [{"event": e, "description": EVENT_WORDS[e]} for e in EVENTS], "available": service.store is not None}, language)   # the sentences in the language asked for (app/connector_words.py)


class StartIn(_Strict):
    variant: str = Field(default="", max_length=20, pattern=r"^[a-z_]{0,20}$")   # a closed word the tool offers (Salesforce: "sandbox", "my_domain"; HubSpot: "eu"); empty = the usual
    host: str | None = Field(default=None, max_length=200)   # only with variant "my_domain": the org's own Salesforce address, pasted as the shop sees it


@router.post("/{type_}/connect/start")
def connect_start(type_: str, ctx: ConnectManager, runtime: RuntimeDep, body: StartIn | None = None) -> dict[str, Any]:
    """Press "Connect with <tool>": the address of the other tool's consent screen (open it in the browser). {authorize_url, expires_at}. 409 needs_setup_by_us until our client is registered."""
    service = _service(runtime)
    adapter = _adapter(service, type_)
    if adapter.spec.kind != "oauth" and not getattr(adapter, "oauth_ready", False):
        raise not_found()
    if adapter.spec.needs_setup or service.oauth is None:
        raise ApiError(409, "needs_setup_by_us", adapter.spec.needs_setup or "We still need to register Stack19 with this tool (one time, by us). Until then it cannot be connected.")
    variant = body.variant if body else ""
    if variant == "my_domain":
        found = my_domain_variant((body.host or "") if body else "") if type_ == "salesforce" else None
        if found is None:
            raise ApiError(422, "validation_error", "Paste the address of your Salesforce, the one that ends in .my.salesforce.com.", extra={"fields": ["host"]})
        variant = found
    elif body and body.host:
        raise ApiError(422, "validation_error", "That choice is not offered for this tool.", extra={"fields": ["host"]})
    return service.oauth.start(ctx.tenant.id, ctx.principal.user_id, type_, variant)


class PullIn(_Strict):
    on: StrictBool
    back_days: int = Field(default=0, ge=0, le=30)   # the shop's own tick 'also the last N days'; 0 = from now on
    every_min: Literal[1, 5, 15, 60] | None = None   # how often to read; none = keep. 1 ('Fast') only where we allowed it; changing it while on keeps the start and the cursor


@router.patch("/{type_}/pull")
def set_pull(type_: str, body: PullIn, ctx: Manager, runtime: RuntimeDep) -> dict[str, Any]:
    """'Also bring new leads from <tool>': Owner or Admin, second factor. The leads arrive with no consent and no proof of enquiry (source crm_import). 404 unless CRM_PULL=on and the tool can be read."""
    service = _service(runtime)
    adapter = _adapter(service, type_)
    if service.pull_repo is None or not adapter.can_pull:
        raise not_found()
    try:
        got = service.pull_repo.pull_set(ctx.principal.token, ctx.tenant.id, type_, body.on, body.back_days, body.every_min)
    except PullNotAllowed:
        raise ApiError(409, "pull_fast_not_allowed", "Reading every minute is not switched on for your workspace. Choose 5, 15 or 60 minutes, or ask us.") from None
    if got is None:
        raise not_found()   # no connection of that tool yet
    return {"connection": got}


@router.post("/{type_}/pull/read-now")
def pull_read_now(type_: str, ctx: Manager, runtime: RuntimeDep) -> dict[str, Any]:
    """'Read now': Owner or Admin (no second factor: it only reads). The next worker tick reads this connection. One press a minute. 404 unless CRM_PULL=on and a connection of the tool exists."""
    service = _service(runtime)
    adapter = _adapter(service, type_)
    if service.pull_repo is None or not adapter.can_pull:
        raise not_found()
    try:
        got = service.pull_repo.pull_read_now(ctx.principal.token, ctx.tenant.id, type_)
    except PullNotAllowed:
        raise ApiError(409, "pull_off", "Bringing in new leads is switched off for this tool. Switch it on first.") from None
    except PullWait:
        raise ApiError(429, "pull_read_now_wait", "A read was just asked for. Try again in a minute.", retry_after=60) from None
    if got is None:
        raise not_found()
    return {"connection": got}


class SendIn(_Strict):
    which: Literal["all", "sources", "consented"]
    sources: list[Literal["manual", "website_form", "meta_lead_ads", "indiamart", "justdial", "excel_upload", "google_sheet", "pasted_list", "vcard", "walk_in", "whatsapp", "phone_call", "developer_api", "developer_api_unproven", "crm_import"]] = Field(default_factory=list, max_length=8)

    @model_validator(mode="after")
    def _which_and_sources_agree(self) -> Self:
        if (self.which == "sources") != bool(self.sources):
            raise ValueError("sources are given if and only if which is 'sources'")
        return self


@router.patch("/{type_}/send")
def set_send(type_: str, body: SendIn, ctx: Manager, runtime: RuntimeDep) -> dict[str, Any]:
    """'Which leads to send to <tool>': Owner or Admin, second factor. all (default) | sources (only leads from the listed source words; `crm_import` listed lets leads pulled from ANOTHER tool come here, never back to the tool they came from) | consented (only people who had already agreed when the lead arrived: judged when the delivery is claimed and final). What the choice leaves out is recorded as `skipped` in the deliveries log. Calls and outcomes follow their lead. 404 when there is no connection of that tool."""
    service = _service(runtime)
    adapter = _adapter(service, type_)
    got = service.repo.send_set(ctx.principal.token, ctx.tenant.id, type_, body.which, sorted(set(body.sources)))
    if got is None:
        raise not_found()
    return {"connection": _shown(service, adapter, ctx.tenant.id, got)}


@router.put("/{type_}")
def connect(type_: str, body: ConnectIn, ctx: ConnectManager, runtime: RuntimeDep) -> dict[str, Any]:
    service = _service(runtime)
    store = _store(service)
    adapter = _adapter(service, type_)
    spec = adapter.spec
    if spec.needs_setup:
        raise ApiError(409, "needs_setup_by_us", spec.needs_setup)
    # The database decides first (role, second step, recent sign-in): a change of nothing, so nothing is taken or stored for a request it would refuse.
    service.repo.connection_update(ctx.principal.token, ctx.tenant.id, type_, None, None, None)
    via_ticket = spec.kind == "oauth" or (set(body.credentials) == {"ticket"} and getattr(adapter, "oauth_ready", False))   # the sign-in way of a tool that also has a key way
    if via_ticket:   # the grant was parked by the callback: this signed-in person takes it with the ticket the page was sent back with
        ticket = body.credentials.get("ticket", "")
        if set(body.credentials) != {"ticket"} or service.oauth is None:
            raise ApiError(422, "credentials_invalid", "Press Connect and sign in to the other tool first.")
        taken = service.oauth.take_ticket(ctx.tenant.id, ctx.principal.user_id, type_, ticket)
        if taken is None:
            raise ApiError(422, "ticket_invalid", "This connection attempt has run out of time or is not yours. Press Connect again.")
        body = body.model_copy(update={"credentials": taken})
    ways = [set(body.credentials)] if via_ticket else [{s.key for s in spec.credentials}]   # an OAuth tool's credentials are the grant the ticket gave: whatever the callback parked
    if spec.shared_credentials and adapter.shared_address() is not None:
        ways.append({s.key for s in spec.shared_credentials})   # the second way exists only while we hold the key it needs
    if set(body.credentials) not in ways or any(not _SECRET.fullmatch(v.strip()) for v in body.credentials.values()):
        raise ApiError(422, "credentials_invalid", "Fill in every key. A key has no spaces.")
    if set(body.settings) != ({s.key for s in spec.settings} if not (via_ticket and spec.kind != "oauth") else set()) or any(not v.strip() or len(v) > 300 or re.search(r"[\x00-\x1f\x7f]", v) for v in body.settings.values()):
        raise ApiError(422, "settings_invalid", "Fill in every setting with the text the other tool shows.")
    tidy = adapter.tidy_settings({k: v.strip() for k, v in body.settings.items()})   # a pasted address becomes the name, host or id we need
    if any(not _PLAIN.fullmatch(v) for v in tidy.values()):
        raise ApiError(422, "settings_invalid", "Fill in every setting with the text the other tool shows.")
    body = body.model_copy(update={"settings": tidy})
    creds = {k: v.strip() for k, v in body.credentials.items()}
    config = {k: v.strip() for k, v in body.settings.items()}
    bad = adapter.check(creds, config)
    if bad:
        raise ApiError(422, "settings_invalid", CHECK_WORDS["config"], extra={"reason": bad})
    if spec.shared_credentials:
        config["way"] = _way(adapter, creds)   # which way this connection uses, for the page (never anything of the keys themselves)
    mapping, events = _mapping(adapter, body.mapping), _events(body.events)
    existing = next((c for c in service.repo.connections_list(ctx.principal.token, ctx.tenant.id) if c.get("type") == type_), None)
    connection_id = uuid.UUID(str(existing["id"])) if existing else uuid.uuid4()
    name = secret_name(ctx.tenant.id, connection_id)
    try:
        store.put(name, json.dumps(creds, separators=(",", ":")))
    except SecretStoreError:
        raise ApiError(503, "crm_push_unavailable", UNAVAILABLE, retry_after=30) from None
    try:
        connection = service.repo.connection_save(ctx.principal.token, ctx.tenant.id, connection_id, type_, config, mapping, events)
    except Exception:
        if existing is None:
            _forget(store, name)
        raise
    return {"connection": connection}


def _forget(store: Any, name: str) -> None:
    try:
        store.delete(name)
    except SecretStoreError:
        logger.warning("a connector key was not removed")


@router.patch("/{type_}")
def change(type_: str, body: ChangeIn, ctx: Manager, runtime: RuntimeDep) -> dict[str, Any]:
    service = _service(runtime)
    adapter = _adapter(service, type_)
    mapping = _mapping(adapter, body.mapping) if body.mapping is not None else None
    events = _events(body.events) if body.events is not None else None
    connection = service.repo.connection_update(ctx.principal.token, ctx.tenant.id, type_, mapping, events, body.active)
    if connection is None:
        raise not_found()
    return {"connection": _shown(service, adapter, ctx.tenant.id, connection)}


@router.delete("/{type_}")
def disconnect(type_: str, ctx: Manager, runtime: RuntimeDep) -> dict[str, Any]:
    service = _service(runtime)
    _adapter(service, type_)
    connection_id = service.repo.connection_delete(ctx.principal.token, ctx.tenant.id, type_)
    if connection_id is None:
        raise not_found()
    if service.store is not None:
        _forget(service.store, secret_name(ctx.tenant.id, connection_id))
    return {"deleted": True}


@router.post("/{type_}/test")
def test_connection(type_: str, ctx: Manager, runtime: RuntimeDep) -> dict[str, Any]:
    service = _service(runtime)
    store = _store(service)
    adapter = _adapter(service, type_)
    connection = next((c for c in service.repo.connections_list(ctx.principal.token, ctx.tenant.id) if c.get("type") == type_), None)
    if connection is None:
        raise not_found()
    reason: str | None
    creds = read_creds(store, ctx.tenant.id, uuid.UUID(str(connection["id"])))
    if creds is None:
        outcome_ok, reason = False, "no_secret"

    else:
        config = {str(k): str(v) for k, v in (connection.get("config") or {}).items()}
        mapping = {str(k): str(v) for k, v in (connection.get("mapping") or {}).items()}
        bad = adapter.check(creds, config)
        if bad:
            outcome_ok, reason = False, bad
        else:
            before = dict(creds)
            result = adapter.test(service.http, creds, config, mapping)
            save_rotated(store, ctx.tenant.id, uuid.UUID(str(connection["id"])), before, creds)   # a rotated refresh token is saved before anything else can use the old one
            outcome_ok, reason = result.ok, (None if result.ok else result.word)
    service.repo.connection_tested(ctx.principal.token, ctx.tenant.id, type_, outcome_ok, reason)
    return {"ok": outcome_ok, "reason": reason}


def _cursor(raw: str | None) -> tuple[datetime | None, uuid.UUID | None]:
    if not raw:
        return None, None
    try:
        at, _, ident = base64.urlsafe_b64decode(raw.encode() + b"=" * (-len(raw) % 4)).decode().partition("|")
        return datetime.fromisoformat(at), uuid.UUID(ident)
    except (ValueError, binascii.Error, UnicodeDecodeError):
        raise ApiError(400, "invalid_cursor", "This `before` value is not one we gave you.") from None


@router.get("/{type_}/deliveries")
def deliveries(type_: str, ctx: Manager, runtime: RuntimeDep, before: Annotated[str | None, Query(max_length=200)] = None, limit: Annotated[int, Query(ge=1, le=100)] = 50) -> dict[str, Any]:
    service = _service(runtime)
    _adapter(service, type_)
    at, ident = _cursor(before)
    rows = service.repo.deliveries_list(ctx.principal.token, ctx.tenant.id, type_, at, ident, limit + 1)
    page = rows[:limit]
    nxt = None
    if len(rows) > limit and page:
        last = page[-1]
        nxt = base64.urlsafe_b64encode(f"{last['created_at']}|{last['id']}".encode()).decode().rstrip("=")
    return {"items": page, "next_before": nxt}


@router.post("/{type_}/retry")
def retry(type_: str, ctx: Manager, runtime: RuntimeDep) -> dict[str, Any]:
    service = _service(runtime)
    _adapter(service, type_)
    got = service.repo.deliveries_retry(ctx.principal.token, ctx.tenant.id, type_)
    if got is None:
        raise not_found()
    return {"requeued": got.get("requeued", 0)}


@public_router.get("/{type_}/callback")
def oauth_callback(type_: str, request: Request, runtime: RuntimeDep) -> RedirectResponse:
    """The other tool sends the browser back here after its consent screen. Never answers with data: a redirect to the Connectors page with a closed result word (ready, denied, expired, error, invalid)."""
    service = runtime.crm_push
    if service is None or service.oauth is None or not _KEY.fullmatch(type_) or type_ not in service.oauth.providers:
        raise not_found()
    params = {k: v for k, v in request.query_params.items() if k in ("code", "state", "error", "accounts-server", "location") and len(v) <= 600}
    return RedirectResponse(service.oauth.callback(type_, params), status_code=303, headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"})
