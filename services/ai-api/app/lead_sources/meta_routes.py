"""Connect with Facebook (docs/contracts/meta-lead-ads.md). Every route answers 404 while META_LEADS_CONNECT is off.

  POST /v1/tenants/{tenant_id}/lead-sources/meta/connect              Owner, Admin (the code when they turned the authenticator on): {authorize_url}; with JOBS on the body carries consent_confirmed
  GET  /v1/tenants/{tenant_id}/lead-sources/meta/pages                Owner, Admin: {items: [{id, name, selected}]}
  POST /v1/tenants/{tenant_id}/lead-sources/meta/pages/{page_id}/select   Owner, Admin (second factor as for connect): {id, name, selected}
  POST /v1/tenants/{tenant_id}/lead-sources/meta/fetch-recent         Owner, Admin (second factor as for connect): the connected Page's leads since the connection -> {forms, found, added, already}; they never start a call or message
  GET  /v1/tenants/{tenant_id}/lead-sources/meta/fetch-recent         Owner, Admin: what became of the queued leads {outcome: {queued, pending, stored, skipped: {no_contact, invalid, other}, summary, reason, plain} | null}
  POST /v1/tenants/{tenant_id}/lead-sources/meta/disconnect           Owner, Admin: the Facebook card (leads already received stay)
  POST /v1/integrations/meta-leads/finish                             signed in (who started the sign-in): the web's return page hands over {state, code, error} -> {tenant_id, result}
  GET  /v1/webhooks/meta-leads                                        PUBLIC: Meta's handshake (META_LEADS_VERIFY_TOKEN)
  POST /v1/webhooks/meta-leads                                        PUBLIC: the ONE webhook of the app for every Page, signed with the app secret; the lead ids are kept, then 200; 503 if they cannot be
  POST /v1/webhooks/meta-leads/deauthorize                            PUBLIC: Meta's "this person removed the app" (form field signed_request)
  POST /v1/webhooks/meta-leads/data-deletion                          PUBLIC: Meta's data-deletion request (signed_request): {url, confirmation_code}
  GET  /v1/webhooks/meta-leads/data-deletion/{code}                   PUBLIC: how far that deletion is (the code is the credential)

NOTE: no `from __future__ import annotations` here (the dependencies are attached to the endpoint signatures at registration time)."""

import asyncio
import json
import logging
import uuid
from typing import Annotated, Any, Literal
from urllib.parse import parse_qsl

from fastapi import APIRouter, Depends, Header, Query, Request
from fastapi.responses import PlainTextResponse, Response
from pydantic import BaseModel, ConfigDict, Field

from app.auth.deps import Runtime, TenantContext, get_principal, get_runtime, require_tenant_role
from app.auth.jwt import Principal
from app.errors import ApiError, not_found
from app.hardening.clientip import request_address
from app.integrations.ratelimit import SlidingWindow
from app.lead_sources import consent_tick
from app.lead_sources.meta_connect import MetaLeadsService
from app.lead_sources.models import Card
from app.tenancy.models import Role
from app.tenancy.repository import TokenRejected

logger = logging.getLogger("app.lead_sources.meta_routes")

member_router = APIRouter(prefix="/v1/tenants/{tenant_id}/lead-sources/meta", tags=["lead-sources"])
callback_router = APIRouter(prefix="/v1/integrations/meta-leads", tags=["lead-sources"])
connect_router = APIRouter(prefix="/v1/tenants/{tenant_id}/meta-connect", tags=["lead-sources"])
Member = Annotated[TenantContext, Depends(require_tenant_role())]
RuntimeDep = Annotated[Runtime, Depends(get_runtime)]
Manager = Annotated[TenantContext, Depends(require_tenant_role(Role.OWNER, Role.ADMIN))]
ManagerStrong = Annotated[TenantContext, Depends(require_tenant_role(Role.OWNER, Role.ADMIN, strong=True))]
webhook_router = APIRouter(prefix="/v1/webhooks/meta-leads", tags=["webhooks"])
MAX_DELIVERY = 1_048_576   # Meta batches up to 1,000 updates in one delivery
_NO_STORE = {"Cache-Control": "no-store", "Referrer-Policy": "no-referrer", "X-Robots-Tag": "noindex, nofollow"}
SWEEPS = SlidingWindow(10, 60)   # the worker asks once a minute
FORM_LISTS = SlidingWindow(12, 600)   # the form list of the "Pick your form" step: twelve reads in ten minutes for one workspace
FETCHES = SlidingWindow(3, 600)   # "fetch recent leads": three presses in ten minutes for one workspace (per API process)


def meta_leads(runtime: Runtime) -> MetaLeadsService:
    service = runtime.lead_sources.meta_leads if runtime.lead_sources is not None else None
    if service is None:
        raise not_found()   # the flag is off: there is no such address
    return service  # type: ignore[no-any-return]


def meta_leads_here(runtime: Runtime, tenant_id: uuid.UUID) -> MetaLeadsService:
    """For a workspace's own routes: a workspace that META_CONNECT_TENANTS does not name gets the same 404 as with the flag off."""
    service = meta_leads(runtime)
    if not service.allows(tenant_id):
        raise not_found()
    return service


@member_router.post("/connect")
async def meta_connect(request: Request, ctx: ManagerStrong, runtime: RuntimeDep, response: Response) -> dict[str, Any]:
    """Start connecting Facebook: the address of Facebook's own screen. With JOBS on the body must carry `consent_confirmed: true` (422 `consent_required`: nothing is started)."""
    service = meta_leads_here(runtime, ctx.tenant.id)
    body: Any = None
    if runtime.jobs is not None:
        try:
            body = await request.json()
        except ValueError:
            body = None
    ticked = consent_tick.required(runtime, body)
    response.headers["Cache-Control"] = "no-store"
    return await asyncio.to_thread(service.connect, ctx.principal.token, ctx.tenant.id, consent_tick.text_version("meta") if ticked else None)


@member_router.get("/pages")
def meta_pages(ctx: Manager, runtime: RuntimeDep, response: Response) -> dict[str, Any]:
    """The Facebook Pages to choose from, and which one is chosen."""
    response.headers["Cache-Control"] = "no-store"
    return meta_leads_here(runtime, ctx.tenant.id).pages(ctx.principal.token, ctx.tenant.id, ctx.principal.user_id)


@member_router.post("/pages/{page_id}/select")
def meta_select(page_id: str, ctx: ManagerStrong, runtime: RuntimeDep) -> dict[str, Any]:
    """Connect this Page: its new leads arrive by themselves. One Page per business, one business per Page."""
    return meta_leads_here(runtime, ctx.tenant.id).select(ctx.principal.token, ctx.tenant.id, ctx.principal.user_id, page_id)


class Skipped(BaseModel):
    model_config = ConfigDict(extra="forbid")
    no_contact: int
    invalid: int
    other: int


class FetchOutcome(BaseModel):
    """What became of the queued leads (3 Dec 2026). `added` of the press means QUEUED; this says what the worker did with them."""

    model_config = ConfigDict(extra="forbid")
    queued: int
    pending: int
    stored: int
    skipped: Skipped
    summary: Literal["nothing", "waiting", "all_stored", "some_stored", "none_stored"]
    reason: Literal["no_contact", "invalid", "other"] | None
    plain: str


class FetchRecentOut(BaseModel):
    model_config = ConfigDict(extra="forbid")
    forms: int
    found: int
    added: int
    already: int
    outcome: FetchOutcome | None = None


class FetchOutcomeOut(BaseModel):
    model_config = ConfigDict(extra="forbid")
    outcome: FetchOutcome | None


@member_router.post("/fetch-recent", response_model=FetchRecentOut)
def meta_fetch_recent(ctx: ManagerStrong, runtime: RuntimeDep) -> dict[str, Any]:
    """Fetch the connected Page's leads made since the connection (for when Meta has not sent them). They are stored like any lead and never start an automatic call or message. No body."""
    service = meta_leads_here(runtime, ctx.tenant.id)
    key = str(ctx.tenant.id)
    if not FETCHES.allow(key):
        raise ApiError(429, "meta_try_later", "Too many connection attempts. Try again in a few minutes.", retry_after=int(FETCHES.retry_after(key)))
    return service.fetch_recent(ctx.principal.token, ctx.tenant.id)


@member_router.get("/fetch-recent", response_model=FetchOutcomeOut)
def meta_fetch_outcome(ctx: Manager, runtime: RuntimeDep, response: Response) -> dict[str, Any]:
    """What became of the leads the last 'Fetch recent leads' presses queued (the last 24 hours): stored, still waiting, or skipped by a closed word. Poll it after a press until `summary` is not `waiting`."""
    response.headers["Cache-Control"] = "no-store"
    return {"outcome": meta_leads_here(runtime, ctx.tenant.id).fetch_outcome(ctx.principal.token, ctx.tenant.id)}


class FormItem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    name: str
    waiting: int | None


class FormsOut(BaseModel):
    model_config = ConfigDict(extra="forbid")
    forms: list[FormItem]


@member_router.get("/forms", response_model=FormsOut)
def meta_forms(ctx: Manager, runtime: RuntimeDep, response: Response) -> dict[str, Any]:
    """The connected Page's lead forms by name, for the "Pick your form" step. Read only; no lead is read. Limited like Fetch recent leads."""
    response.headers["Cache-Control"] = "no-store"
    service = meta_leads_here(runtime, ctx.tenant.id)
    key = str(ctx.tenant.id)
    if not FORM_LISTS.allow(key):
        raise ApiError(429, "meta_try_later", "Too many connection attempts. Try again in a few minutes.", retry_after=int(FORM_LISTS.retry_after(key)))
    return service.forms(ctx.principal.token, ctx.tenant.id)


@member_router.post("/disconnect", response_model=Card)
def meta_disconnect(ctx: Manager, runtime: RuntimeDep) -> dict[str, Any]:
    """Disconnect Facebook: the Page stops sending its leads and its token is deleted; the leads already received stay. The Facebook card."""
    service = meta_leads(runtime)
    if not service.allows(ctx.tenant.id) and not service.holds(ctx.principal.token, ctx.tenant.id):
        raise not_found()   # off the list and holding nothing: as if the feature did not exist. A workspace that holds a connection can always give it up
    assert runtime.lead_sources is not None  # noqa: S101 - meta_leads() proved it
    return runtime.lead_sources.card_disconnect(ctx.principal.token, ctx.tenant.id, "meta")


class MetaFinishIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    state: Annotated[str, Field(max_length=2000)]
    code: Annotated[str | None, Field(max_length=2000)] = None
    error: Annotated[str | None, Field(max_length=300)] = None


class MetaFinishOut(BaseModel):
    model_config = ConfigDict(extra="forbid")
    tenant_id: uuid.UUID | None
    result: Literal["connected", "denied", "missing_permission", "expired", "error"]


@callback_router.post("/finish", response_model=MetaFinishOut)
def meta_finish(body: MetaFinishIn, runtime: RuntimeDep, principal: Annotated[Principal, Depends(get_principal)], response: Response) -> dict[str, Any]:
    """The web page Facebook sent the browser back to hands over what it was given, with the signed-in person's own session (docs/contracts/meta-lead-ads.md)."""
    service = meta_leads(runtime)
    response.headers["Cache-Control"] = "no-store"
    try:
        tenant_id, result = service.finish(principal.user_id, body.code, body.state, body.error)
    except TokenRejected:
        service.scheduler.invalidate()   # the shared worker sign-in is made again on the next request
        return {"tenant_id": None, "result": "error"}
    return {"tenant_id": tenant_id, "result": result}


class MetaSweepOut(BaseModel):
    model_config = ConfigDict(extra="forbid")
    done: int


@callback_router.post("/sweep", response_model=MetaSweepOut)
def meta_sweep(request: Request, runtime: RuntimeDep, principal: Annotated[Principal, Depends(get_principal)]) -> dict[str, int]:
    """The WORKER asks for the clean-up: finished or abandoned sign-in tokens and removed Page tokens leave the secret store. Only the registered worker account: the database gives the list to nobody
    else (403, nothing touched). The answer is a count and nothing about any business."""
    service = meta_leads(runtime)
    address = request_address(request)
    if not SWEEPS.allow(address):
        raise ApiError(429, "rate_limited", "Too many requests.", retry_after=int(SWEEPS.retry_after(address)))
    return {"done": service.sweep_for(principal.token)}


@connect_router.get("")
def meta_connect_here(ctx: Member, runtime: RuntimeDep, response: Response) -> dict[str, bool]:
    """What this workspace may connect: the web draws the new cards only for a 200. 404 for every workspace the feature is not for (as if it did not exist). `instagram`: INSTAGRAM_CONNECT is on."""
    service = meta_leads_here(runtime, ctx.tenant.id)
    response.headers["Cache-Control"] = "no-store"
    return {"facebook": True, "instagram": service.instagram is not None}


async def _bounded(request: Request, limit: int) -> bytes:
    declared = request.headers.get("content-length")
    if declared and declared.isdigit() and int(declared) > limit:
        raise ApiError(413, "too_large", "Too large.")
    data = await request.body()
    if len(data) > limit:
        raise ApiError(413, "too_large", "Too large.")
    return data


@webhook_router.get("")
def meta_webhook_verify(
    runtime: RuntimeDep,
    hub_mode: Annotated[str | None, Query(alias="hub.mode")] = None,
    hub_verify_token: Annotated[str | None, Query(alias="hub.verify_token")] = None,
    hub_challenge: Annotated[str | None, Query(alias="hub.challenge")] = None,
) -> PlainTextResponse:
    return PlainTextResponse(meta_leads(runtime).verify(hub_mode, hub_verify_token, hub_challenge))


@webhook_router.post("")
async def meta_webhook(request: Request, runtime: RuntimeDep, x_hub_signature_256: Annotated[str | None, Header()] = None) -> dict[str, bool]:
    """Every Page's new leads. The database work runs off the event loop; the leads themselves are fetched after the answer."""
    service = meta_leads(runtime)
    raw = await _bounded(request, MAX_DELIVERY)
    try:
        payload: object = json.loads(raw or b"null")
    except ValueError:
        payload = None   # the signature is still checked first
    await asyncio.to_thread(service.receive, raw, x_hub_signature_256, payload)
    return {"ok": True}


MAX_SIGNED_REQUEST = 8192


async def _signed_request(request: Request) -> str | None:
    """The `signed_request` field of Meta's form post."""
    raw = await _bounded(request, MAX_SIGNED_REQUEST)
    try:
        return dict(parse_qsl(raw.decode("ascii"), max_num_fields=10)).get("signed_request")
    except (UnicodeDecodeError, ValueError):
        return None


@webhook_router.post("/deauthorize")
async def meta_deauthorize(request: Request, runtime: RuntimeDep) -> dict[str, bool]:
    service = meta_leads(runtime)
    await asyncio.to_thread(service.deauthorize, await _signed_request(request))
    return {"ok": True}


@webhook_router.post("/data-deletion")
async def meta_data_deletion(request: Request, runtime: RuntimeDep) -> dict[str, str]:
    service = meta_leads(runtime)
    return await asyncio.to_thread(service.delete_data, await _signed_request(request))


@webhook_router.get("/data-deletion/{code}")
def meta_data_deletion_status(code: str, runtime: RuntimeDep, response: Response) -> dict[str, Any]:
    response.headers["Cache-Control"] = "no-store"
    return meta_leads(runtime).deletion_status(code)
