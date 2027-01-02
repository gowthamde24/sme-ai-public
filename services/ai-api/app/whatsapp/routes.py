"""WhatsApp under /v1 (job BR, ADR 0076).

  PUBLIC (Meta calls these; no sign-in)
    GET  /v1/webhooks/whatsapp     the verification handshake: hub.mode, hub.verify_token, hub.challenge -> 200 with the challenge
    POST /v1/webhooks/whatsapp     a notification; X-Hub-Signature-256 must match the app secret -> 200 {"received": n, ...counts}

  A BUSINESS
    GET  /v1/tenants/{t}/whatsapp/account                        Owner/Admin     -> {configured, status, waba_id, phone_number_id, display_phone, coexistence, token_ref, token_available, disconnect_reason}
    PUT  /v1/tenants/{t}/whatsapp/account                        Owner + 2FA     {waba_id, phone_number_id, display_phone?, coexistence, token_ref}   (what Embedded Signup returns)
    POST /v1/tenants/{t}/whatsapp/account/activate | disable     Owner + 2FA
    GET  /v1/tenants/{t}/whatsapp/templates                      Owner/Admin
    GET  /v1/tenants/{t}/whatsapp/templates/new-versions         Owner/Admin    messages of ours with new words, and what WhatsApp says to each language
    POST /v1/tenants/{t}/whatsapp/templates/new-versions/submit  Owner/Admin    send those (only those) for review; pressing twice sends once
    PUT  /v1/tenants/{t}/whatsapp/templates/{id}                 Owner/Admin    {name, language, category, purpose, body}  (a draft; editing resets to draft)
    POST /v1/tenants/{t}/whatsapp/templates/{id}/status          Owner/Admin    {status}   what Meta decided (or "submitted")
    POST /v1/tenants/{t}/whatsapp/templates/{id}/submit          Owner/Admin    ask Meta to review it (needs the token)
    GET  /v1/tenants/{t}/conversations?limit=&before=            Owner/Admin/Sales  the chat inbox
    GET  /v1/tenants/{t}/conversations/{lead_id}?limit=&before=  the thread
    POST /v1/tenants/{t}/conversations/{lead_id}/read            mark it read
    GET | PATCH /v1/tenants/{t}/conversations/{lead_id}/settings the settings for this one customer (PATCH: Owner/Admin)
    GET  /v1/tenants/{t}/conversations/{lead_id}/media?limit=&cursor=  the photos we sent in this chat
  A REPLY is the existing POST /v1/tenants/{t}/outbox/messages with category "reply_to_inbound" (the policy, the approval and the blocks are the outbox's).
"""

from __future__ import annotations

import logging
import re
import uuid
from collections.abc import Collection
from datetime import UTC, datetime, timedelta
from typing import Annotated, Any

from fastapi import APIRouter, BackgroundTasks, Depends, Query, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse, PlainTextResponse
from pydantic import BaseModel, ConfigDict

from app import paging
from app.auth.deps import Runtime, TenantContext, get_runtime, require_tenant_role
from app.catalogue import service as catalogue_service
from app.config import get_settings
from app.crm.models import parse_uuid
from app.display_name import NO_NAME, person_title, real_name
from app.errors import ApiError, not_found
from app.hardening.clientip import request_address
from app.integrations.ratelimit import SlidingWindow
from app.outbox import service as outbox_service
from app.suppression import service as suppression
from app.tenancy.models import Role
from app.tenancy.repository import InvalidInput, RepositoryError
from app.whatsapp import first_templates, not_sent, webhook
from app.whatsapp.models import (
    AccountIn,
    ChatAssistantIn,
    ChatDoneIn,
    ConnectIn,
    CustomerSettingsIn,
    NumberUseIn,
    RequestIdIn,
    TemplateIn,
    TemplateStatusIn,
)
from app.whatsapp.register import already_registered, register_number
from app.whatsapp.runtime import WhatsAppRuntime

logger = logging.getLogger("app.whatsapp.routes")

public_router = APIRouter(prefix="/v1/webhooks", tags=["whatsapp"])
router = APIRouter(prefix="/v1/tenants/{tenant_id}", tags=["whatsapp"])
RuntimeDep = Annotated[Runtime, Depends(get_runtime)]
OwnerStrong = Annotated[TenantContext, Depends(require_tenant_role(Role.OWNER, strong=True))]
OwnerAdmin = Annotated[TenantContext, Depends(require_tenant_role(Role.OWNER, Role.ADMIN))]
OwnerAdminStrong = Annotated[TenantContext, Depends(require_tenant_role(Role.OWNER, Role.ADMIN, strong=True))]   # sending words to Meta for review is outward-facing: the second factor (where the person turned it on) applies
SalesPlus = Annotated[TenantContext, Depends(require_tenant_role(Role.OWNER, Role.ADMIN, Role.SALES))]
OwnerOnly = Annotated[TenantContext, Depends(require_tenant_role(Role.OWNER))]   # "Not a customer" (no second factor asked here: the database asks it of a person who has one)

# the webhook is public: a generous allowance for Meta (it may batch and retry), a stingy one for anything that fails the signature
PER_ADDRESS = SlidingWindow(1200, 60)
BAD_PER_ADDRESS = SlidingWindow(20, 60)


def _wa(runtime: Runtime) -> WhatsAppRuntime:
    if runtime.whatsapp is None:
        raise ApiError(503, "whatsapp_unavailable", "WhatsApp is not available on this system.")
    return runtime.whatsapp


def _id(raw: str) -> uuid.UUID:
    parsed = parse_uuid(raw)
    if parsed is None:
        raise not_found()
    return parsed


# ------------------------------------------------------------------------------------------------ the webhook
@public_router.get("/whatsapp", response_class=PlainTextResponse)
def verify(
    runtime: RuntimeDep,
    request: Request,
    mode: Annotated[str | None, Query(alias="hub.mode")] = None,
    token: Annotated[str | None, Query(alias="hub.verify_token")] = None,
    challenge: Annotated[str | None, Query(alias="hub.challenge")] = None,
) -> PlainTextResponse:
    wa = runtime.whatsapp
    if wa is None or not wa.verify_token:
        raise ApiError(503, "whatsapp_unavailable", "WhatsApp is not available on this system.")
    if not BAD_PER_ADDRESS.allow("verify:" + request_address(request)):
        raise ApiError(429, "rate_limited", "Too many requests.")
    answer = webhook.verify_challenge(mode, token, challenge, wa.verify_token)
    if answer is None:
        raise ApiError(403, "forbidden", "Not allowed.")
    return PlainTextResponse(answer)


@public_router.post("/whatsapp")
async def receive(request: Request, runtime: RuntimeDep) -> JSONResponse:
    wa = runtime.whatsapp
    if wa is None or not (wa.app_secret or wa.app_secrets) or wa.ingest is None:
        raise ApiError(503, "whatsapp_unavailable", "WhatsApp is not available on this system.")
    address = request_address(request)
    if not PER_ADDRESS.allow(address):
        raise ApiError(429, "rate_limited", "Too many requests.")
    declared = request.headers.get("content-length")
    if declared is not None and declared.isdigit() and int(declared) > webhook.MAX_BODY_BYTES:
        raise ApiError(413, "payload_too_large", "Too large.")
    body = await request.body()
    if len(body) > webhook.MAX_BODY_BYTES:
        raise ApiError(413, "payload_too_large", "Too large.")
    signed = request.headers.get("x-hub-signature-256")
    # ours first; a business's OWN app (its secret listed for its account in WHATSAPP_APP_SECRETS) only when every account the body names is listed
    ours = webhook.signature_ok(body, signed, wa.app_secret)
    if not (ours or webhook.signature_ok_for_accounts(body, signed, wa.app_secrets)):
        if not BAD_PER_ADDRESS.allow("post:" + address):
            raise ApiError(429, "rate_limited", "Too many requests.")
        logger.warning("whatsapp webhook: bad signature")
        raise ApiError(401, "unauthorized", "Invalid or missing credentials.")
    try:
        import json

        payload = json.loads(body)
    except ValueError:
        raise ApiError(400, "bad_request", "Not valid JSON.") from None
    events = webhook.parse(payload)
    if not ours:   # a business's own app speaks for its own accounts only
        events = webhook.bound_to_signer(events)
    result = await run_in_threadpool(wa.ingest.handle, events)
    return JSONResponse(
        {"received": len(events), "stored": result.stored, "optouts": result.optouts, "statuses": result.statuses, "duplicates": result.duplicates, "ignored": result.ignored}
    )


# ------------------------------------------------------------------------------------------------ the account
@router.get("/whatsapp/account")
def get_account(ctx: OwnerAdmin, runtime: RuntimeDep) -> dict[str, Any]:
    wa = _wa(runtime)
    account = wa.repository.account_get(ctx.principal.token, ctx.tenant.id)
    if account.get("configured"):
        account["token_available"] = wa.tokens.get(str(account.get("token_ref"))) is not None
    return account


@router.put("/whatsapp/account")
def save_account(body: AccountIn, ctx: OwnerStrong, runtime: RuntimeDep) -> dict[str, Any]:
    wa = _wa(runtime)
    if not getattr(runtime, "whatsapp_manual_account", False):
        raise not_found()   # the ids are never taken on the person's word: Connect WhatsApp asks Meta whose number it is
    # typed ids are checked with Meta once, with the very token named: the token must reach this number AND the number must sit on this account. Nothing is saved on a guess.
    # the name must be THIS workspace's own (`ws_<workspace id without dashes>` and anything after it) and must be listed by name: a shared platform token is never reachable from a typed name
    if not body.token_ref.startswith(f"ws_{ctx.tenant.id.hex}"):
        raise ApiError(409, "whatsapp_no_access", "That access name does not belong to this workspace.")
    token = wa.tokens.named(body.token_ref)
    if wa.graph is None or token is None:
        raise ApiError(409, "whatsapp_not_configured", "Connecting WhatsApp is not available right now.")
    phone = wa.graph.phone_details(body.phone_number_id, token)
    held = wa.graph.waba_phone_numbers(body.waba_id, token) if phone.ok else None
    if not phone.ok or held is None or body.phone_number_id not in held:
        raise ApiError(409, "whatsapp_no_access", "That number is not on that WhatsApp account, or the access given cannot reach it.")
    shown = phone.body.get("display_phone_number")
    display = shown[:24] if isinstance(shown, str) and len(shown) >= 5 else body.display_phone   # Meta's own form of the number wins over the typed one
    saved = wa.repository.account_save(
        ctx.principal.token,
        ctx.tenant.id,
        {
            "p_waba_id": body.waba_id,
            "p_phone_number_id": body.phone_number_id,
            "p_display_phone": display,
            "p_coexistence": body.coexistence,
            "p_token_ref": body.token_ref,
        },
    )
    saved["token_available"] = wa.tokens.get(body.token_ref) is not None
    return saved


def _launch_extras(version: str, coexistence: bool = True) -> dict[str, Any]:
    """The `extras` the browser gives FB.login, for the Embedded Signup version of the owner's configuration. v5: coexistence is ON by default, `sessionInfoVersion` is ignored, `version: "v5"` names it. v4: coexistence is
    an opt-in (`featureType`) and the session info is version 3."""
    if version == "v4":
        return {"setup": {}, "featureType": "whatsapp_business_app_onboarding", "sessionInfoVersion": "3"} if coexistence else {"setup": {}, "sessionInfoVersion": "3"}
    if coexistence:
        return {"setup": {}, "version": "v5"}
    # v5 offers the phone app by itself, and finishing that unlinks the shop's other devices: while the switch is off Meta's window must not offer it (POST /whatsapp/connect refuses such a connection as well)
    return {"setup": {}, "version": "v5", "features": [{"name": "whatsapp_business_app_onboarding", "enabled": False}]}


@router.get("/whatsapp/connect/config")
def connect_config(ctx: OwnerAdmin, runtime: RuntimeDep) -> dict[str, Any]:
    """What the browser needs to open Meta's Embedded Signup: our public app id and the signup configuration id. `available` is false until both are set."""
    wa = _wa(runtime)
    missing = [name for name, ok in (("app_id", bool(wa.app_id)), ("config_id", bool(wa.config_id)), ("app_secret", wa.app_secret is not None), ("platform_token", wa.tokens.get("default") is not None), ("graph", wa.graph is not None)) if not ok]
    return {"available": not missing, "app_id": wa.app_id, "config_id": wa.config_id, "graph_version": wa.graph_version, "missing": missing, "onboarding_types": ["cloud_api", "coexistence"] if wa.coexistence else ["cloud_api"],
            "embedded_version": wa.embedded_version, "launch_extras": _launch_extras(wa.embedded_version, wa.coexistence)}


def _coexistence_off() -> ApiError:
    return ApiError(409, "whatsapp_coexistence_off", "Keeping the WhatsApp Business app on this number is not supported yet. Disconnect it in the app (Settings, Account, Business Platform), then connect a number that is not in the app.")


@router.post("/whatsapp/connect")
def connect_whatsapp(body: ConnectIn, ctx: OwnerStrong, runtime: RuntimeDep, background: BackgroundTasks) -> dict[str, Any]:
    """"Connect WhatsApp": the shop finished Meta's Embedded Signup and the browser sends us the account and the number. We (1) check that the signup (the `code`, required) was made in OUR app and shared THIS account, (2) check that our
    token can reach the number, (3) register the number with Meta (register.py; not for a number that stays in the phone app, and not again), (4) subscribe our app to the account's webhooks, (5) record the account for THIS business only and activate it. Nothing is recorded unless every step worked. Owner, second factor."""
    wa = _wa(runtime)
    token = wa.tokens.get("default")
    if wa.graph is None or token is None or wa.app_secret is None or not (wa.app_id and wa.config_id):
        raise ApiError(409, "whatsapp_not_configured", "Connecting WhatsApp is not available right now.")
    if not wa.coexistence and (body.coexistence or body.is_on_biz_app is True):   # we would not see what the shop sends from its phone, and the assistant could answer on top of it
        raise _coexistence_off()
    # the signup must be OURS and must have shared THIS account (18 Nov 2026): without the code, or with an account the signup did not share, anyone could claim a number our platform token happens to reach
    exchanged = wa.graph.exchange_code(wa.app_id, wa.app_secret, body.code)
    business_token = exchanged.body.get("access_token") if exchanged.ok else None
    if not isinstance(business_token, str) or not business_token:
        raise ApiError(409, "whatsapp_signup_invalid", "That sign-up could not be checked. Connect again.")
    inspected = wa.graph.debug_token(wa.app_id, wa.app_secret, business_token)
    data = inspected.body.get("data") if inspected.ok else None
    data = data if isinstance(data, dict) else {}
    scopes = data.get("granular_scopes")
    shared: set[str] = set()
    for sc in scopes if isinstance(scopes, list) else []:
        ids = sc.get("target_ids") if isinstance(sc, dict) and sc.get("scope") == "whatsapp_business_management" else None
        shared |= {str(t) for t in ids} if isinstance(ids, list) else set()
    # version 4 names the account `waba_id`, version 5 `messaging_account_ids`: the first one the signup really shared is the account
    waba = next((i for i in [*([body.waba_id] if body.waba_id else []), *(body.messaging_account_ids or [])] if i in shared), None)
    if data.get("is_valid") is not True or str(data.get("app_id")) != str(wa.app_id) or waba is None:
        raise ApiError(409, "whatsapp_signup_invalid", "That sign-up could not be checked. Connect again.")
    phone_number_id = body.phone_number_id
    if phone_number_id is None:   # version 5 may not name the number: take it when the account holds exactly one
        only = wa.graph.waba_phone_numbers(waba, token)
        if only is None or len(only) != 1:
            raise ApiError(409, "whatsapp_no_access", "We cannot tell which number you picked. Finish the sign-up in Meta's window and try again.")
        phone_number_id = next(iter(only))
    phone = wa.graph.phone_details(phone_number_id, token)
    if not phone.ok:
        raise ApiError(409, "whatsapp_no_access", "We cannot reach that number yet. Finish the sign-up in Meta's window and try again.")
    held = wa.graph.waba_phone_numbers(waba, token)   # the number must belong to the account that signup shared: the shared account proves nothing about ANOTHER business's number our platform token also reaches
    if held is None or phone_number_id not in held:
        raise ApiError(409, "whatsapp_no_access", "That number is not on the account you signed up with. Finish the sign-up in Meta's window and try again.")
    previous = wa.repository.account_get(ctx.principal.token, ctx.tenant.id)
    on_app = body.coexistence or body.is_on_biz_app is True or phone.body.get("is_on_biz_app") is True   # Meta's own word counts too, not only what the browser passed on
    if on_app and not wa.coexistence:
        raise _coexistence_off()
    if on_app and phone.body.get("platform_type") not in (None, "CLOUD_API"):   # the link with the phone app was not finished (Meta then says ON_PREMISE)
        raise ApiError(409, "whatsapp_no_access", "We cannot reach that number yet. Finish the sign-up in Meta's window and try again.")
    if not on_app and not already_registered(phone.body):   # before the subscription: a number Meta does not take is never shown as connected
        register_number(wa.graph, wa.vault, ctx.tenant.id, phone_number_id, token)
    already_subscribed = bool(previous.get("configured")) and str(previous.get("waba_id")) == waba
    if not wa.graph.subscribe_app(waba, token).ok:
        raise ApiError(502, "whatsapp_connect_refused", "WhatsApp did not accept the connection. Try again in a minute.")
    display = phone.body.get("display_phone_number")
    try:
        saved = wa.repository.account_save(
            ctx.principal.token,
            ctx.tenant.id,
            {"p_waba_id": waba, "p_phone_number_id": phone_number_id, "p_display_phone": display[:24] if isinstance(display, str) and len(display) >= 5 else None, "p_coexistence": on_app, "p_token_ref": "default"},
        )
    except Exception:
        # subscribed but not recorded: take the subscription back (nothing stays half done), but never while this workspace or ANOTHER one receives through this account (a refused
        # connect, e.g. a number another workspace uses, must not cut that workspace's messages: review of #1715, 23 Dec 2026)
        if not already_subscribed and not _waba_used_elsewhere(wa, ctx, waba):
            wa.graph.unsubscribe_app(waba, token)
        raise
    active = wa.repository.account_set_status(ctx.principal.token, ctx.tenant.id, "active")
    # once switched on, subscribe again: another workspace that disconnected from the same Meta account between our save and now may have taken the subscription away (review of #1715)
    if not wa.graph.subscribe_app(waba, token).ok:
        logger.warning("whatsapp: the subscription after switching on was not confirmed (workspace %s)", ctx.tenant.id)
    if wa.auto_templates:   # the owner's standing OK (19 Nov 2026): our templates go to THIS account for review as soon as it is connected, after the answer (a slow Meta never slows the connect)
        background.add_task(_templates_after_connect, wa, ctx)
    verified = phone.body.get("verified_name")
    return {"connected": True, "display_phone": saved.get("display_phone"), "verified_name": verified[:100] if isinstance(verified, str) else None, "status": active.get("status")}


AUTO_LANGUAGES = ("en", "te")   # only the languages a native reader has checked go to Meta by themselves; Hindi and Kannada wait for their review and the owner's own press


def _templates_after_connect(wa: Any, ctx: TenantContext) -> None:
    """After "Connect WhatsApp" worked: make the catalogue's drafts this workspace does not have yet and send EVERY draft of it to the connected account for review (the owner's standing OK, 19 Nov 2026: who pressed
    Connect and when is in the log line and in each template's own audit record). Nothing here can fail the connect: a stop is logged by its class only and the owner can press "Send drafts to WhatsApp for review"."""
    try:
        made = _seed_drafts(wa, ctx, AUTO_LANGUAGES)
        out = _submit_all_drafts(wa, ctx, AUTO_LANGUAGES)
        new = first_templates.new_versions()   # the visit messages' spoken words: Hindi and Kannada too (owner, 27 Dec 2026)
        made += _seed_drafts(wa, ctx, first_templates.LANGUAGES, only=new)
        more = _submit_all_drafts(wa, ctx, tuple(x for x in first_templates.LANGUAGES if x not in AUTO_LANGUAGES), only=new)
        out = {"submitted": out["submitted"] + more["submitted"], "refused": out["refused"] + more["refused"], "renamed": out["renamed"] + more["renamed"]}
        logger.info("whatsapp: after Connect, %d drafts made, %d templates sent for review, %d refused, %d renamed (by user %s, workspace %s)", made, out["submitted"], out["refused"], len(out["renamed"]), ctx.principal.user_id, ctx.tenant.id)
    except Exception as exc:  # noqa: BLE001 - only the class is logged; the owner presses the button himself
        logger.error("whatsapp: sending the templates after Connect stopped: %s", exc.__class__.__name__)


@router.post("/whatsapp/disconnect")
def disconnect_whatsapp(ctx: OwnerStrong, runtime: RuntimeDep) -> dict[str, Any]:
    """Stop: the account is disabled first (nothing more is sent), then our app is unsubscribed from its webhooks (best effort)."""
    wa = _wa(runtime)
    done = wa.repository.account_set_status(ctx.principal.token, ctx.tenant.id, "disabled")
    # what the switch-off returned decides (not a read made before it: a takeover may have come in between): never for a number that moved to another workspace, nor while another
    # workspace receives through (or is connecting to) the same Meta account (review of #1715, 23 Dec 2026)
    token = wa.tokens.get(str(done.get("token_ref"))) if done.get("configured") else None
    if wa.graph is not None and token is not None and done.get("waba_id") and done.get("number_moved") is not True and not _waba_used_elsewhere(wa, ctx, str(done["waba_id"])):
        wa.graph.unsubscribe_app(str(done["waba_id"]), token)
    return {"connected": False, "status": done.get("status")}


def _waba_used_elsewhere(wa: Any, ctx: TenantContext, waba: str) -> bool:
    """Whether another workspace receives through this Meta account now. When the answer cannot be had, it counts as yes: an unsubscribe is never risked on a guess."""
    try:
        return bool(wa.repository.waba_in_use_elsewhere(ctx.principal.token, ctx.tenant.id, waba))
    except Exception as exc:  # noqa: BLE001 - only the class is logged
        logger.warning("whatsapp: could not tell whether the account is used elsewhere: %s", exc.__class__.__name__)
        return True


@router.post("/whatsapp/account/activate")
def activate(ctx: OwnerStrong, runtime: RuntimeDep) -> dict[str, Any]:
    """"Switch on" (after a Disconnect): our app is subscribed to the account's webhooks FIRST (Disconnect took the subscription away), then the account is switched on, so it never
    shows active while it receives nothing; a refused subscription changes nothing (502), and an account that is on stays on (review, 23 Dec 2026)."""
    wa = _wa(runtime)
    account = wa.repository.account_get(ctx.principal.token, ctx.tenant.id)
    token = wa.tokens.get(str(account.get("token_ref"))) if account.get("configured") else None
    if wa.graph is None or token is None or not account.get("waba_id") or account.get("number_moved") is True:
        raise ApiError(409, "whatsapp_not_configured", "Set up the WhatsApp number and its token first.")
    if not wa.graph.subscribe_app(str(account["waba_id"]), token).ok:
        raise ApiError(502, "whatsapp_connect_refused", "WhatsApp did not accept the connection. Try again in a minute.")
    return _wa(runtime).repository.account_set_status(ctx.principal.token, ctx.tenant.id, "active")


@router.post("/whatsapp/account/disable")
def disable(ctx: OwnerStrong, runtime: RuntimeDep) -> dict[str, Any]:
    return _wa(runtime).repository.account_set_status(ctx.principal.token, ctx.tenant.id, "disabled")


# ------------------------------------------------------------------------------------------------ templates
def _shop_templates(wa: Any, ctx: TenantContext) -> list[dict[str, Any]]:
    """The business's own and our shop templates as the Templates page gets them: school templates (institution/school-templates) are never in these answers (the web replaces its list with them)."""
    return [t for t in wa.repository.template_list(ctx.principal.token, ctx.tenant.id) if t.get("purpose") != "school"]


@router.get("/whatsapp/templates")
def list_templates(ctx: OwnerAdmin, runtime: RuntimeDep) -> dict[str, Any]:
    """The business's own and our shop templates. School templates live on their own page (institution/school-templates) and are left out here."""
    return {"templates": _shop_templates(_wa(runtime), ctx)}


@router.put("/whatsapp/templates/{template_id}")
def save_template(template_id: str, body: TemplateIn, ctx: OwnerAdmin, runtime: RuntimeDep) -> dict[str, Any]:
    saved = _wa(runtime).repository.template_save(
        ctx.principal.token,
        {
            "p_id": str(_id(template_id)),
            "p_tenant_id": str(ctx.tenant.id),
            "p_name": body.name,
            "p_language": body.language,
            "p_category": body.category,
            "p_purpose": body.purpose,
            "p_body": body.body,
        },
    )
    return {"template": saved}


@router.post("/whatsapp/templates/{template_id}/status")
def set_template_status(template_id: str, body: TemplateStatusIn, ctx: OwnerAdmin, runtime: RuntimeDep) -> dict[str, Any]:
    wa = _wa(runtime)
    parsed = _id(template_id)
    if not any(t.get("id") == str(parsed) for t in _shop_templates(wa, ctx)):   # a school template's status comes only from Meta
        raise not_found()
    return {"template": wa.repository.template_set_status(ctx.principal.token, ctx.tenant.id, parsed, body.status)}


def _meta_account(wa: Any, ctx: TenantContext) -> tuple[dict[str, Any], str]:
    account = wa.repository.account_get(ctx.principal.token, ctx.tenant.id)
    if not account.get("configured") or wa.graph is None or account.get("number_moved") is True:   # a number that moved to another workspace: its Meta account is not ours to use
        raise ApiError(409, "whatsapp_not_configured", "Set up the WhatsApp number and its token first.")
    token = wa.tokens.get(str(account["token_ref"]))
    if token is None:
        raise ApiError(409, "whatsapp_not_configured", "Set up the WhatsApp number and its token first.")
    return account, token


def refusal(result: Any) -> dict[str, Any]:
    """Why Meta did not take a template, in one closed word and one fixed sentence (Meta's own short text is kept beside it: it is about the template, never about a person)."""
    code, sub, status = result.error_code, result.error_subcode, result.status
    detail = result.detail or ""
    if sub == 2388024 or "already exist" in detail.lower() or "already has" in detail.lower():
        word, text = "name_exists", "WhatsApp already has a template with this name in this language. Give this one a new name; the old one stays as it is."
    elif status == 429 or code in (4, 17, 32, 613, 80008, 130429, 131056):
        word, text = "rate_limited", "WhatsApp is getting too many requests. Wait a few minutes and try again."
    elif code in (10, 190, 200, 102, 104) or status in (401, 403):
        word, text = "not_allowed", "The WhatsApp access of this business is not allowed to make templates. Check the connection."
    elif status == 0 or status >= 500:
        word, text = "unavailable", "WhatsApp did not answer. Try again in a minute."
    elif code == 100:
        word, text = "invalid_content", "WhatsApp did not accept the words or settings of this template."
    else:
        word, text = "refused", "WhatsApp did not accept this template."
    return {"code": word, "reason": text, "meta_code": code, "meta_subcode": sub, "meta_message": detail or None}


_SUFFIX = re.compile(r"_v\d{1,2}$")
MAX_RENAMES = 5   # _v2 .. _v6


def _to_meta(wa: Any, ctx: TenantContext, account: dict[str, Any], token: str, template: dict[str, Any]) -> tuple[dict[str, Any] | None, str | None]:
    """Ask Meta to review one template: (None, renamed_to) when Meta took it, else (why it did not, None). Meta knows a template by its `meta_name` when it has one. When Meta says the name is TAKEN in that language
    the name gets the next suffix (_v2, _v3, ...) and is tried again (owner, 16 Nov 2026: not a manual database step); the name that was accepted is kept on the template and returned as `renamed_to`.
    One of our NEW VERSIONS (first_templates.new_versions) whose name is taken by the very same words is already there: an earlier press whose answer was lost, two presses at once, or the same WhatsApp account connected
    again. It is taken as submitted and never sent a second time under another name."""
    base = _SUFFIX.sub("", str(template.get("meta_name") or template["name"]))
    tried = str(template.get("meta_name") or template["name"])
    candidates = [tried] + [f"{base}_v{n}" for n in range(2, 2 + MAX_RENAMES) if f"{base}_v{n}" != tried and (n > 2 or tried == base)]
    last: dict[str, Any] | None = None
    for name in candidates:
        result = wa.graph.create_template(
            str(account["waba_id"]),
            token,
            {"name": name, "category": str(template["category"]).upper(), "language": template["language"], "components": first_templates.meta_components(template)},
        )
        why = None if result.ok else refusal(result)
        if why is not None and why["code"] == "name_exists" and (template["name"] in first_templates.new_versions() or template.get("purpose") == "school"):
            answered, words = wa.graph.template_body(str(account["waba_id"]), token, name, str(template["language"]), exact=template.get("purpose") == "school")
            if not answered:
                return {**why, "code": "unavailable", "reason": "WhatsApp did not answer. Try again in a minute."}, None
            if words is not None and words.strip() == str(template["body"]).strip():
                why = None
        if why is None:
            said = (result.body or {}).get("category") if result.ok else None
            if template.get("purpose") == "school" and isinstance(said, str) and said.lower() in ("utility", "marketing", "authentication") and said.lower() != "utility":
                wa.repository.school_template_set_category(ctx.principal.token, ctx.tenant.id, uuid.UUID(str(template["id"])), said.lower())   # Meta made it marketing at once
            renamed = name if name != (template.get("meta_name") or template["name"]) else None
            if name != template["name"] and name != template.get("meta_name") and template.get("purpose") == "school":
                wa.repository.school_template_set_meta_name(ctx.principal.token, ctx.tenant.id, uuid.UUID(str(template["id"])), name)
            elif name != template["name"] and name != template.get("meta_name"):
                wa.repository.template_save(
                    ctx.principal.token,
                    {"p_id": str(template["id"]), "p_tenant_id": str(ctx.tenant.id), "p_name": template["name"], "p_language": template["language"], "p_category": template["category"], "p_purpose": template["purpose"],
                     "p_body": template["body"], "p_meta_name": name, **({"p_opt_out_label": template["opt_out_label"]} if template.get("opt_out_label") else {})},
                )
            wa.repository.template_set_status(ctx.principal.token, ctx.tenant.id, uuid.UUID(str(template["id"])), "submitted")
            return None, renamed
        last = why
        if last["code"] != "name_exists":
            return last, None
    return {**(last or {"code": "name_exists", "reason": "", "meta_code": None, "meta_subcode": None, "meta_message": None}), "reason": (last or {}).get("reason", "") + f" Tried {candidates[0]} to {candidates[-1]}."}, None


def _seed_drafts(wa: Any, ctx: TenantContext, wanted: tuple[str, ...], *, only: Collection[str] | None = None) -> int:
    """Create the catalogue's drafts that this workspace does not have yet (any status counts as "has"), of these names when given; returns how many were made."""
    have = {(t["name"], t["language"]) for t in wa.repository.template_list(ctx.principal.token, ctx.tenant.id)}
    created = 0
    for d in first_templates.drafts(wanted):
        if (d["name"], d["language"]) in have or (only is not None and d["name"] not in only):
            continue
        wa.repository.template_save(
            ctx.principal.token,
            {"p_id": str(first_templates.template_id(ctx.tenant.id, d["name"], d["language"])), "p_tenant_id": str(ctx.tenant.id), "p_name": d["name"], "p_language": d["language"],
             "p_category": d["category"], "p_purpose": d["purpose"], "p_body": d["body"], **({"p_opt_out_label": d["opt_out_label"]} if d["opt_out_label"] else {}), **({"p_meta_name": d["meta_name"]} if d["meta_name"] else {})},
        )
        created += 1
    return created


@router.post("/whatsapp/templates/first")
def seed_first_templates(ctx: OwnerAdmin, runtime: RuntimeDep, languages: Annotated[str, Query(pattern=r"^[a-z]{2}(,[a-z]{2}){0,3}$")] = "en,te,hi,kn") -> dict[str, Any]:
    """Create the first templates (visit reminder, visit confirmation, follow-up nudge, catalogue share, "we tried to call you") as DRAFTS in te / hi / kn / en for this workspace. Drafts only, nothing goes to Meta.
    Safe to repeat: a template that already exists (any status) is left as it is. The words are drafts for native review; the Owner can edit each before it is submitted."""
    wa = _wa(runtime)
    wanted = tuple(x for x in languages.split(",") if x in first_templates.LANGUAGES)
    created = _seed_drafts(wa, ctx, wanted)
    return {"created": created, "templates": _shop_templates(wa, ctx)}


def _submit_all_drafts(wa: Any, ctx: TenantContext, languages: tuple[str, ...] | None = None, *, only: Collection[str] | None = None) -> dict[str, Any]:
    """Send every DRAFT template of this workspace (of these languages, of these names, when given) to Meta, one call each: how many Meta took, how many it refused, which were taken under a new name."""
    account, token = _meta_account(wa, ctx)
    sent = 0
    failed: list[dict[str, Any]] = []
    renamed: list[dict[str, Any]] = []   # templates Meta took under a new name because the name was taken
    for t in wa.repository.template_list(ctx.principal.token, ctx.tenant.id):
        if t.get("status") != "draft" or (t.get("purpose") == "school" and only is None) or (languages is not None and t.get("language") not in languages) or (only is not None and t.get("name") not in only):
            continue
        why, renamed_to = _to_meta(wa, ctx, account, token, t)
        if why is None:
            sent += 1
            if renamed_to is not None:
                renamed.append({"id": t["id"], "name": t["name"], "language": t["language"], "meta_name": renamed_to})
        else:
            failed.append({"id": t["id"], "name": t["name"], "language": t["language"], **why})
    return {"submitted": sent, "refused": len(failed), "failed": failed, "renamed": renamed, "templates": _shop_templates(wa, ctx)}


class ConfirmIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    confirm: bool = False


def _confirmed(wa: Any, ctx: TenantContext, body: ConfirmIn | None) -> None:
    """The step that stands in for the second factor (owner, 21 Nov 2026: the authenticator is optional). A person WHO HAS it already entered the code (the strong gate refused otherwise: this session is aal2);
    a person WITHOUT it must say `confirm: true` (the web's Confirm button) before words go to Meta. Off (CONFIRM_WITHOUT_AUTHENTICATOR) until the web sends it. The confirmed call is in the request log with the member's id (no content)."""
    if not getattr(wa, "confirm_step", False) or ctx.principal.aal == "aal2":
        return
    if body is None or not body.confirm:
        raise ApiError(422, "confirm_required", "Press Confirm to send this to WhatsApp for review.")
    logging.getLogger("app.whatsapp").info("template submit confirmed without authenticator tenant=%s member=%s", ctx.tenant.id, ctx.principal.user_id)


@router.post("/whatsapp/templates/submit-drafts")
def submit_drafts(ctx: OwnerAdminStrong, runtime: RuntimeDep, body: ConfirmIn | None = None) -> dict[str, Any]:
    """Send every DRAFT template of this workspace to Meta for review (one call each). Answers how many Meta took and how many it refused. Without the authenticator: `{"confirm": true}` (422 confirm_required)."""
    wa = _wa(runtime)
    _confirmed(wa, ctx, body)
    return _submit_all_drafts(wa, ctx)


# ---- new words for messages this business already uses (27 Dec 2026)
NEW_STATE = {"submitted": "waiting", "approved": "approved", "rejected": "refused", "paused": "stopped", "disabled": "stopped"}   # no row or a draft: "new"
APPROVED_SHOWN_FOR = timedelta(days=7)   # once every new version is approved the block stays this long


def _lately(at: Any) -> bool:
    try:
        when = datetime.fromisoformat(str(at))
    except ValueError:
        return False
    return when > datetime.now(UTC) - APPROVED_SHOWN_FOR if when.tzinfo is not None else False


def _new_versions(wa: Any, ctx: TenantContext) -> dict[str, Any]:
    """The messages of ours with new words, for a business with a connected number: each language's words, its state and which version customers get now. Empty when there is nothing to send and nothing to wait for:
    a business that connected after the new words has no old ones, and one whose new ones were all approved a week ago is done."""
    account = wa.repository.account_get(ctx.principal.token, ctx.tenant.id)
    if not account.get("configured") or account.get("number_moved") is True or account.get("status") == "disabled":
        return {"to_send": 0, "messages": []}
    rows = {(t["name"], t["language"]): t for t in wa.repository.template_list(ctx.principal.token, ctx.tenant.id)}
    pairs = first_templates.new_versions()
    had_old = any((old, lang) in rows for old in pairs.values() for lang in first_templates.LANGUAGES if lang != "en")
    messages: list[dict[str, Any]] = []
    to_send, settled = 0, True
    for new, old in pairs.items():
        languages: list[dict[str, Any]] = []
        for d in first_templates.drafts():
            if d["name"] != new:
                continue
            row, before = rows.get((new, d["language"])), rows.get((old, d["language"]))
            state = NEW_STATE.get(str((row or {}).get("status")), "new")
            to_send += state == "new"
            settled = settled and state == "approved" and not _lately((row or {}).get("updated_at"))
            in_use = "new" if state == "approved" else "old" if (before or {}).get("status") == "approved" else None
            languages.append({"language": d["language"], "text": (row or d)["body"], "state": state, "reject_code": (row or {}).get("reject_code") if state in ("refused", "stopped") else None, "in_use": in_use})
        messages.append({"name": new, "replaces": old, "languages": languages})
    if to_send == 0 and (settled or not had_old):
        return {"to_send": 0, "messages": []}
    return {"to_send": to_send, "messages": messages}


@router.get("/whatsapp/templates/new-versions")
def list_new_versions(ctx: OwnerAdmin, runtime: RuntimeDep) -> dict[str, Any]:
    """Our own messages that got new words: `{to_send, messages: [{name, replaces, languages: [{language, text, state: new | waiting | approved | refused | stopped, reject_code, in_use: new | old | null}]}]}`.
    The approved old version stays in use until the new one is approved in that language. No messages = nothing to show."""
    return _new_versions(_wa(runtime), ctx)


@router.post("/whatsapp/templates/new-versions/submit")
def submit_new_versions(ctx: OwnerAdminStrong, runtime: RuntimeDep, body: ConfirmIn | None = None) -> dict[str, Any]:
    """Send the new versions (only those: never another draft, never a message already sent or approved) to Meta for review. Pressing again sends only what Meta has not taken yet. Without the authenticator:
    `{"confirm": true}` (422 confirm_required)."""
    wa = _wa(runtime)
    _confirmed(wa, ctx, body)
    _meta_account(wa, ctx)   # 409 before a draft is made
    names = first_templates.new_versions()
    _seed_drafts(wa, ctx, first_templates.LANGUAGES, only=names)
    out = _submit_all_drafts(wa, ctx, only=names)
    return {"submitted": out["submitted"], "refused": out["refused"], "failed": out["failed"], "templates": out["templates"], **_new_versions(wa, ctx)}


@router.post("/whatsapp/templates/sync")
def sync_template_status(ctx: OwnerAdmin, runtime: RuntimeDep) -> dict[str, Any]:
    """Read Meta's decision on every template of the account and record it (approved, rejected, paused, disabled, still in review). Meta's own word wins. 502 when Meta does not answer: nothing changes."""
    wa = _wa(runtime)
    account, token = _meta_account(wa, ctx)
    theirs = wa.graph.list_templates(str(account["waba_id"]), token) if wa.graph is not None else None
    if theirs is None:
        raise ApiError(502, "whatsapp_unavailable", "WhatsApp did not answer. Try again in a minute.")
    exact = {(t["name"], str(t["language"])): t for t in theirs}
    loose = {(t["name"], str(t["language"])[:2]): t for t in theirs}
    changed = 0
    for t in wa.repository.template_list(ctx.principal.token, ctx.tenant.id):
        key = (t.get("meta_name") or t["name"], t["language"])
        found = exact.get(key) or (None if t.get("purpose") == "school" else loose.get(key))   # a school template only by its exact language (en_US is not our en)
        said = str((found or {}).get("category") or "").lower()
        if t.get("purpose") == "school" and said in ("utility", "marketing", "authentication") and said != t.get("category"):
            wa.repository.school_template_set_category(ctx.principal.token, ctx.tenant.id, uuid.UUID(str(t["id"])), said)
        status = first_templates.META_STATUS.get(str(found["status"]).upper()) if found else None
        if status is not None and status != t.get("status") and t.get("status") != "draft":
            wa.repository.template_set_status(ctx.principal.token, ctx.tenant.id, uuid.UUID(str(t["id"])), status)
            changed += 1
    return {"changed": changed, "templates": _shop_templates(wa, ctx)}


@router.post("/whatsapp/templates/{template_id}/submit")
def submit_template(template_id: str, ctx: OwnerAdminStrong, runtime: RuntimeDep, body: ConfirmIn | None = None) -> dict[str, Any]:
    """Ask Meta to review a draft template. On Meta's yes the template becomes `submitted`; Meta's decision is then set with /status (or read in WhatsApp Manager). Without the authenticator: `{"confirm": true}` (422 confirm_required)."""
    wa = _wa(runtime)
    _confirmed(wa, ctx, body)
    parsed = _id(template_id)
    templates = wa.repository.template_list(ctx.principal.token, ctx.tenant.id)
    template = next((t for t in templates if t.get("id") == str(parsed)), None)
    if template is None or template.get("purpose") == "school":   # a school template goes only through institution/school-templates/submit (its demo and language checks)
        raise not_found()
    account, token = _meta_account(wa, ctx)   # 409 for a number that moved to another workspace too
    if template.get("status") != "draft":
        raise ApiError(409, "whatsapp_template_state", "Only a draft goes to Meta for review.")
    why, _renamed = _to_meta(wa, ctx, account, token, template)
    if why is not None:
        raise ApiError(502, "whatsapp_refused", why["reason"] + (f" (WhatsApp says: {why['meta_message']})" if why["meta_message"] else ""))
    return {"template": next(t for t in wa.repository.template_list(ctx.principal.token, ctx.tenant.id) if t.get("id") == str(parsed))}


# ------------------------------------------------------------------------------------------------ conversations
def _named(row: dict[str, Any]) -> dict[str, Any]:
    """`display_name`: the customer's name, else "Customer ending 123", else "New enquiry". The company of a customer who gave no name is an id ("WhatsApp customer 84407a"): it is never shown."""
    out = dict(row)
    out["display_name"] = person_title(row.get("name"), phone=row.get("phone")) or NO_NAME
    if "company" in out:
        out["company"] = real_name(out["company"])
    return out


def _auto_reply_available() -> bool:
    """`auto_reply_available` (23 Dec 2026, chat screen): whether automatic replies can be sent at all here, so the web never claims "the assistant answers by itself" when it cannot.
    It is the AUTO_REPLY_ENABLED this API runs with (the worker, which sends them, runs with the same value: docs/contracts/whatsapp-coexistence.md); unset means false."""
    return bool(getattr(get_settings(), "auto_reply_enabled", False))


def _thread_photos(runtime: Runtime, ctx: TenantContext, items: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    """The catalogue photos of our own messages in a thread (message id -> photos), with short-lived signed URLs made with the CALLER's token: the storage rules decide, as for the catalogue and the
    outbox. A photo is an extra: when they cannot be read the thread is answered without them (the count `photos` is still there)."""
    ids = [parsed for i in items if i.get("direction") == "out" and i.get("photos") and (parsed := parse_uuid(str(i.get("id")))) is not None]
    if not ids or runtime.outbox is None:
        return {}
    try:
        rows = runtime.outbox.message_media(ctx.principal.token, ctx.tenant.id, ids)
    except RepositoryError as exc:
        logger.warning("whatsapp: the photos of a thread could not be read: %s", exc.__class__.__name__)
        return {}
    photos = [r["photo"] for r in rows if isinstance(r.get("photo"), dict)]
    return outbox_service.thread_media(rows, catalogue_service.sign_urls(runtime.catalogue_storage, ctx.principal.token, photos))


def _customer_photos(runtime: Runtime, ctx: TenantContext, items: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """The photos the customer sent (message id -> {state, thumb_url, url, width, height}; CUSTOMER_PHOTOS), signed with the CALLER's token as ours are. State: `waiting` (it comes any moment), `stored`,
    `gone` (it could not be fetched: the chat keeps its line) or `expired` (kept 90 days). An extra: when they cannot be read the thread is answered without them."""
    if not get_settings().customer_photos:
        return {}
    ids = [parsed for i in items if i.get("direction") == "in" and (parsed := parse_uuid(str(i.get("id")))) is not None]
    if not ids:
        return {}
    try:
        rows = _wa(runtime).repository.customer_photos(ctx.principal.token, ctx.tenant.id, ids)
    except RepositoryError as exc:
        logger.warning("whatsapp: the customer's photos of a thread could not be read: %s", exc.__class__.__name__)
        return {}
    urls = catalogue_service.sign_urls(runtime.catalogue_storage, ctx.principal.token, [r for r in rows if r.get("state") == "stored"])
    found: dict[str, dict[str, Any]] = {}
    for r in rows:
        url, thumb = urls.get(str(r.get("path"))), urls.get(str(r.get("thumb_path")))
        shown = r.get("state") != "stored" or bool(url and thumb)   # storage did not answer: the line, as for a photo that is not here
        found[str(r["message_id"])] = {"state": r["state"] if shown else "gone", "thumb_url": thumb, "url": url, "width": r.get("width"), "height": r.get("height")}
    return found


@router.get("/conversations/{lead_id}/mark")
def conversation_mark(lead_id: str, ctx: SalesPlus, runtime: RuntimeDep) -> dict[str, str]:
    """One chat's mark (30 Dec 2026): changes whenever GET /conversations/{lead_id} would show something new: a message in or out (also from the phone or Instagram), a
    delivery status, the waiting reply (made, edited, approved, declined, sent), a customer's photo, the assistant switch, done, "Is this a customer?", the customer's
    settings and name, and the 24 hour window. Reading the chat does not move it. The same rights and refusals as the chat; no text, name or number in it."""
    return {"mark": _wa(runtime).repository.conversation_mark(ctx.principal.token, ctx.tenant.id, _id(lead_id))}


@router.get("/conversations")
def list_conversations(ctx: SalesPlus, runtime: RuntimeDep, limit: Annotated[int, Query(ge=1, le=100)] = 50, before: datetime | None = None) -> dict[str, Any]:
    found, more = paging.cut(_wa(runtime).repository.conversation_list(ctx.principal.token, ctx.tenant.id, paging.ask(limit, 100), before), limit, 100)
    rows = [_named(r) for r in found]
    return {"conversations": rows, "next_before": rows[-1]["last_at"] if rows and more else None, "auto_reply_available": _auto_reply_available()}


@router.get("/conversations/{lead_id}")
def get_conversation(lead_id: str, ctx: SalesPlus, runtime: RuntimeDep, limit: Annotated[int, Query(ge=1, le=100)] = 50, before: datetime | None = None) -> dict[str, Any]:
    thread = _wa(runtime).repository.conversation_thread(ctx.principal.token, ctx.tenant.id, _id(lead_id), limit, before)
    thread = _named(thread)
    items = thread.get("items") or []
    for item in items:   # a message that did not go says why and what to try next (owner, 16 Nov 2026)
        # the reasons and next steps are WhatsApp's; an Instagram reply says its own status and reason (docs/contracts/instagram-dm.md)
        item["not_sent"] = None if item.get("channel") == "instagram" else not_sent.explain(item)
    photos = _thread_photos(runtime, ctx, items)
    for item in items:
        if item.get("direction") == "out" and str(item.get("id")) in photos:
            item["media"] = photos[str(item["id"])]
    theirs = _customer_photos(runtime, ctx, items)
    for item in items:
        if item.get("direction") == "in" and str(item.get("id")) in theirs:
            item["customer_photo"] = theirs[str(item["id"])]
    thread["next_before"] = items[-1]["at"] if len(items) == limit else None
    thread["auto_reply_available"] = _auto_reply_available()
    return thread


# ------------------------------------------------------------------------------------------------ "Is this a customer?" and "Not a customer" (23 Dec 2026, migration 20261231998730)
@router.put("/whatsapp/number-use")
def set_number_use(body: NumberUseIn, ctx: OwnerAdmin, runtime: RuntimeDep) -> dict[str, Any]:
    """Whether the connected number is only for the business ("business_only": chats work as before) or also for private chats ("shared": a new chat is asked "Is this a customer?"
    and nothing automatic goes to that person until a member answers). Owner or Admin. A change affects new chats only."""
    return dict(_wa(runtime).repository.number_use_set(ctx.principal.token, ctx.tenant.id, body.use))


@router.post("/conversations/{lead_id}/customer")
def confirm_customer(lead_id: str, ctx: SalesPlus, runtime: RuntimeDep) -> dict[str, Any]:
    """"Yes, a customer": the question disappears for everyone and automatic messages may go again. Records the answer only, no consent."""
    return dict(_wa(runtime).repository.customer_check_yes(ctx.principal.token, ctx.tenant.id, _id(lead_id)))


@router.get("/conversations/{lead_id}/not-a-customer")
def not_a_customer_check(lead_id: str, ctx: OwnerOnly, runtime: RuntimeDep) -> dict[str, Any]:
    """What a "Not a customer" press would do, for the confirm text: {can_press, refused (null | "has_business_records" | "no_number"), visits: [{starts_at}] (cancelled by
    the press), other_contacts (more contacts with the same number, removed too)}. Owner only."""
    wa = _wa(runtime)
    lead = _id(lead_id)
    _record_keys_first(wa, runtime, ctx, lead)   # as the press does: a contact whose key was never recorded does not make the confirm screen fail
    return dict(wa.repository.not_a_customer_check(ctx.principal.token, ctx.tenant.id, lead))


@router.post("/conversations/{lead_id}/not-a-customer")
def not_a_customer(lead_id: str, body: RequestIdIn, ctx: OwnerOnly, runtime: RuntimeDep) -> dict[str, Any]:
    """"Not a customer" (Owner only): in one step, every contact with this number is removed (the existing erasure: contact, text, phone messages, notes of earlier calls),
    the number is ignored from now on (nothing from or to it is stored; incoming calls are still answered; we never call it) and their upcoming visits are cancelled.
    Answers {ignored, removed, visits_cancelled: [{starts_at}], can_send_after_undo}; the same request id again answers the same. 409 `has_business_records` (orders,
    quotes, money or school records), 409 `no_number_to_ignore` (Meta gave this person no number) and 409 `erasure_key_missing` (a key could not be recorded): nothing happened."""
    wa = _wa(runtime)
    lead = _id(lead_id)
    _record_keys_first(wa, runtime, ctx, lead)
    return dict(wa.repository.not_a_customer(ctx.principal.token, ctx.tenant.id, lead, body.request_id))


def _record_keys_first(wa: Any, runtime: Runtime, ctx: TenantContext, lead: uuid.UUID) -> None:
    """ADR 0020, as the erasure route does: the suppression keys of EVERY contact with this number are recorded FIRST (idempotent), so none is left behind and the
    erasure is not refused for a missing key; a key that cannot be recorded makes the database refuse (SM221: 409 `erasure_key_missing`), nothing done."""
    for person in wa.repository.not_a_customer_people(ctx.principal.token, ctx.tenant.id, lead):
        suppression.record_for_contact(
            runtime.suppression, runtime.key_ring, ctx.principal.token, uuid.UUID(str(person["id"])), person.get("email"), person.get("phone")
        )


@router.get("/ignored-numbers")
def list_ignored_numbers(ctx: OwnerOnly, runtime: RuntimeDep) -> dict[str, Any]:
    """The people marked "Not a customer", by the last three digits and the day: [{id, last3, created_at}]. Owner only."""
    return {"ignored_numbers": _wa(runtime).repository.ignored_list(ctx.principal.token, ctx.tenant.id)}


@router.delete("/ignored-numbers/{ignored_id}")
def undo_ignored_number(ignored_id: str, ctx: OwnerOnly, runtime: RuntimeDep) -> dict[str, Any]:
    """Undo "Not a customer": the person's messages are stored again (a new message makes a new contact; old text stays gone). `can_send`: whether Stack19 may write to them again
    (false when the number was stopped before the press, or after it: an opt-out, a do-not-call entry, an erasure request)."""
    return dict(_wa(runtime).repository.ignored_undo(ctx.principal.token, ctx.tenant.id, _id(ignored_id)))


@router.post("/conversations/{lead_id}/assistant")
def set_chat_assistant(lead_id: str, body: ChatAssistantIn, ctx: SalesPlus, runtime: RuntimeDep) -> dict[str, Any]:
    """The assistant on or off for ONE chat (Owner, Admin, Sales). Off: it does not answer this customer's messages on its own and a person does; the inbox says `handled_by: needs_you` while the customer waits."""
    return dict(_wa(runtime).repository.conversation_set_assistant(ctx.principal.token, ctx.tenant.id, _id(lead_id), body.enabled))


@router.get("/conversations/{lead_id}/settings")
def get_customer_settings(lead_id: str, ctx: SalesPlus, runtime: RuntimeDep) -> dict[str, Any]:
    """The settings for this one customer beside the shop's usual (docs/contracts/customer-chat-settings.md)."""
    return dict(_wa(runtime).repository.customer_settings_get(ctx.principal.token, ctx.tenant.id, _id(lead_id)))


@router.patch("/conversations/{lead_id}/settings")
def set_customer_settings(lead_id: str, body: CustomerSettingsIn, ctx: OwnerAdmin, runtime: RuntimeDep) -> dict[str, Any]:
    """Automatic replies off for this customer, or their own number of messages a day. Owner or Admin; audited. STOP, consent, quiet hours and the guard of 100 automatic messages a day are not touched."""
    limit = body.daily_limit
    return dict(_wa(runtime).repository.customer_settings_set(ctx.principal.token, ctx.tenant.id, _id(lead_id), body.assistant, limit.mode if limit else None, limit.value if limit else None))


@router.get("/conversations/{lead_id}/media")
def list_chat_media(lead_id: str, ctx: SalesPlus, runtime: RuntimeDep, limit: Annotated[int, Query(ge=1, le=100)] = 30, cursor: Annotated[str | None, Query(max_length=60)] = None) -> dict[str, Any]:
    """The photos this business sent in one chat, newest first, with short-lived addresses signed with the caller's own token. What a customer sent is shown in the chat only (CUSTOMER_PHOTOS), not in this list."""
    lead, after = _id(lead_id), parse_uuid(cursor) if cursor is not None else None
    if cursor is not None and after is None:
        raise ApiError(422, "invalid_cursor", "That page marker is not valid.")
    try:
        rows = _wa(runtime).repository.conversation_media(ctx.principal.token, ctx.tenant.id, lead, after, limit + 1)
    except InvalidInput:
        raise ApiError(422, "invalid_cursor", "That page marker is not valid.") from None   # everything else was checked here: the marker is of another chat
    page = rows[:limit]
    urls = catalogue_service.sign_urls(runtime.catalogue_storage, ctx.principal.token, [r for r in page if not r.get("removed")])
    items = [{"id": r["id"], "kind": "photo", "message_id": r["message_id"], "at": r["at"], "status": r["status"], "name": r.get("name"),
              "thumb_url": urls.get(str(r.get("thumb_path"))), "url": urls.get(str(r.get("path")))} for r in page]
    return {"items": items, "next_cursor": items[-1]["id"] if len(rows) > limit else None}


@router.post("/conversations/{lead_id}/done")
def set_chat_done(lead_id: str, body: ChatDoneIn, ctx: SalesPlus, runtime: RuntimeDep) -> dict[str, Any]:
    """Mark a chat done (`handled_by: done` until something newer happens) or open it again."""
    return dict(_wa(runtime).repository.conversation_set_done(ctx.principal.token, ctx.tenant.id, _id(lead_id), body.done))


@router.post("/conversations/{lead_id}/read", status_code=204)
def mark_read(lead_id: str, ctx: SalesPlus, runtime: RuntimeDep) -> None:
    _wa(runtime).repository.conversation_mark_read(ctx.principal.token, ctx.tenant.id, _id(lead_id))
