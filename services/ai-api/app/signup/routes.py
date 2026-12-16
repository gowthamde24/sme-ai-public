"""Opening sign-up (docs/contracts/signup.md). Off (404) unless SIGNUP_OPEN is on; the database's own switch (`signup.settings.open`) decides whether anything is granted.

  GET  /v1/signup/status                          any signed-in person   what is done and what is missing
  POST /v1/signup/consent                         any signed-in person   the terms / privacy version accepted
  POST /v1/signup/phone/start                     any signed-in person   send a 6-digit code to a phone
  POST /v1/signup/phone/verify                    any signed-in person   prove the phone with the code
  POST /v1/tenants/{t}/billing/trial-claim        Owner                  the one-time trial credit (every check is in the database)

NOTE: no `from __future__ import annotations` here (request models are attached at registration time)."""

# ruff: noqa: E501

from typing import Annotated, Any

from fastapi import APIRouter, BackgroundTasks, Depends, Request, Response
from pydantic import BaseModel, ConfigDict, Field

from app.auth.deps import PrincipalDep, Runtime, TenantContext, get_runtime, require_tenant_role
from app.dpdp.ad_lead import NOTICE_VERSION_WITH_ADS, parse_ad
from app.errors import not_found
from app.hardening.clientip import client_ip
from app.signup.models import (
    ConsentIn,
    ConsentOut,
    PhoneStartIn,
    PhoneStartOut,
    PhoneVerifyIn,
    PhoneVerifyOut,
    StatusOut,
    TrialClaimOut,
)
from app.signup.service import SignupService
from app.tenancy.models import Role

router = APIRouter(prefix="/v1/signup", tags=["signup"])
claim_router = APIRouter(prefix="/v1/tenants/{tenant_id}/billing", tags=["signup"])
RuntimeDep = Annotated[Runtime, Depends(get_runtime)]
Owner = Annotated[TenantContext, Depends(require_tenant_role(Role.OWNER))]


def _service(runtime: Runtime) -> SignupService:
    if runtime.signup is None:
        raise not_found()
    return runtime.signup  # type: ignore[no-any-return]


@router.get("/status", response_model=StatusOut)
def status(principal: PrincipalDep, runtime: RuntimeDep) -> dict[str, Any]:
    out = dict(_service(runtime).status(principal.token))
    bounces = getattr(runtime, "signup_bounces", None)
    out["email_delivery"] = bounces.delivery_state(principal.token, principal.email) if bounces is not None and not out.get("email_confirmed") else "unknown"
    return out


class AdTickIn(BaseModel):
    """The optional unticked box at sign-up, sent only when ticked (docs/contracts/ad-measurement.md)."""

    model_config = ConfigDict(extra="forbid")
    event_id: str = Field(min_length=8, max_length=64)
    page_url: str = Field(min_length=8, max_length=2000)
    fbc: str | None = Field(default=None, max_length=600)
    fbp: str | None = Field(default=None, max_length=600)


@router.post("/ad-measurement", status_code=204)
def ad_measurement(body: AdTickIn, request: Request, principal: PrincipalDep, runtime: RuntimeDep, after: BackgroundTasks) -> Response:
    """The person ticked "Tell Meta that I signed up": the tick is stored as proof, then the "Lead" event is sent once (after the answer, never fails the sign-up). 204 whatever the outcome of the send;
    a repeat of the same person is stored once and sent once. Nothing is stored or sent when the event is off, the notice in force does not describe it, or the values are not ours."""
    _service(runtime)
    dpdp = getattr(runtime, "dpdp", None)
    sender = getattr(dpdp, "ad_lead", None)
    policies = getattr(runtime, "policies", None)
    privacy = str(policies.current()["privacy"]["version"]) if policies is not None else ""
    today = getattr(runtime, "today", None)
    if sender is None or today is None or privacy < NOTICE_VERSION_WITH_ADS:
        return Response(status_code=204)
    ad = parse_ad({"consent": True, "event_id": body.event_id, "page_url": body.page_url, "user_agent": request.headers.get("user-agent", ""), "fbc": body.fbc, "fbp": body.fbp}, sender.site_hosts)
    if ad is None:
        return Response(status_code=204)
    stamp = sender.stamp()
    try:
        fresh = bool((today.ad_tick(principal.token, ad.event_id, privacy) or {}).get("fresh"))
    except Exception:  # noqa: BLE001 - measurement never fails a sign-up
        fresh = False
    if fresh:
        after.add_task(sender.send, ad, principal.email, None, stamp)
    return Response(status_code=204)


@router.post("/consent", response_model=ConsentOut)
def consent(body: ConsentIn, principal: PrincipalDep, runtime: RuntimeDep) -> ConsentOut:
    _service(runtime).consent(principal.token, body.kind, body.version)
    return ConsentOut()


@router.post("/phone/start", response_model=PhoneStartOut, response_model_exclude_none=True)
def phone_start(
    body: PhoneStartIn, request: Request, principal: PrincipalDep, runtime: RuntimeDep
) -> dict[str, Any]:
    service = _service(runtime)
    ip = client_ip(request.scope, service.proxy_hops)
    return service.phone_start(
        principal.token, principal.user_id, body.phone, ip if ip != "unknown" else None
    )


@router.post("/phone/verify", response_model=PhoneVerifyOut)
def phone_verify(
    body: PhoneVerifyIn, principal: PrincipalDep, runtime: RuntimeDep
) -> PhoneVerifyOut:
    _service(runtime).phone_verify(principal.token, principal.user_id, body.code)
    return PhoneVerifyOut()


@claim_router.post("/trial-claim", response_model=TrialClaimOut)
def trial_claim(request: Request, ctx: Owner, runtime: RuntimeDep) -> dict[str, Any]:
    service = _service(runtime)
    # No per-address limit on the claim (16 Dec 2026): the web calls this route from ITS server, so the address seen here is the web service's own and ONE for every customer; the database's 3-an-hour limit per address
    # would then refuse the fourth real customer of the hour. What bounds abuse instead: the confirmed e-mail (one claim per person, Gmail dots and tags count as one), the sign-up ticket and Turnstile before the account
    # exists, Supabase's own per-visitor sign-up limit, and the cohort's daily cap. Put the visitor address back here once the web forwards it.
    return service.claim(ctx.principal.token, ctx.tenant.id, None)
