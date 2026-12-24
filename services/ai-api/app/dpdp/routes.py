"""The DPDP routes (job DQ part 4, ADR 0104). The contract is docs/contracts/dpdp.md.

  PUBLIC (no sign-in)
    GET  /v1/privacy/notice          {privacy_version, terms_version, contact, grievance, retention, purposes}
    GET  /v1/privacy/subprocessors   {version, updated_on, wording, subprocessors: [...]}   the partners that process personal data, by kind (never a supplier's name), as data
    POST /v1/privacy/grievance       {grievance_id?, name, contact, kind, details, language?, captcha_token?}   -> 201 {reference, status, received_at, answer_due_on, answer_within_days}
    POST /v1/public/turnstile/verify {token, ip?}   -> 200 {ok} (or {ok:false, unreachable:true} when Cloudflare could not be asked)   the web's check box (Cloudflare Turnstile): ONE check of a single-use token; ok false for a bad token; 429 past 60 a minute for one address; the token is never logged
    POST /v1/public/waitlist         {name, business_type, city, phone?, email?, language, marketing_opt_in, notice_version, captcha_token?, ad_measurement?}   -> 201 {status: joined} | 200 {status: already_joined}
  A SIGNED-IN PERSON
    GET  /v1/me/consents             the state of each purpose and the history
    PUT  /v1/me/consents/marketing   {given, via?}   give and withdraw are the same call
    GET  /v1/me/profile  ·  PUT /v1/me/profile {display_name}

No `from __future__ import annotations` here (request models are attached to the endpoint signatures at registration time)."""

import json
import logging
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Any

from fastapi import APIRouter, BackgroundTasks, Depends, Request
from fastapi.responses import JSONResponse

from app.auth.deps import PrincipalDep, Runtime, get_principal, get_runtime
from app.dpdp.ad_lead import NOTICE_VERSION_WITH_ADS, parse_ad
from app.dpdp.models import (
    ContactIn,
    MarketingConsentIn,
    ProfileIn,
    PublicGrievanceIn,
    TurnstileVerifyIn,
    WaitlistIn,
)
from app.dpdp.runtime import ANSWER_WITHIN_DAYS, SECURITY_LOG_DAYS, DpdpRuntime
from app.errors import ApiError, not_found
from app.hardening.clientip import request_address
from app.logging_safety import one_line

logger = logging.getLogger("app.dpdp")
DATA = Path(__file__).resolve().parent / "data" / "subprocessors.json"

public_router = APIRouter(prefix="/v1", tags=["dpdp"])
me_router = APIRouter(prefix="/v1/me", tags=["dpdp"])
RuntimeDep = Annotated[Runtime, Depends(get_runtime)]


@lru_cache(maxsize=1)
def subprocessors_document() -> dict[str, Any]:
    """The INTERNAL list, with the real names. Never an answer of a public route: see `public_subprocessors`."""
    loaded: dict[str, Any] = json.loads(DATA.read_text(encoding="utf-8"))
    return loaded


@lru_cache(maxsize=1)
def public_subprocessors() -> dict[str, Any]:
    """What anyone may read: each partner by its KIND, with the purpose, the country and the data. Built field by field, so a new internal field is never published, and a row with no public name stops here (KeyError)."""
    internal = subprocessors_document()
    rows = []
    for row in internal["subprocessors"]:
        public = row["public"]
        rows.append({
            "id": public["id"],
            "name": public["name"],
            "purpose": row["purpose"],
            "country": public.get("country", row["country"]),
            "data": public.get("data", row["data"]),
            "link": public.get("link"),   # a supplier's own address would name it: only a row that keeps its name (Meta, Cashfree) has one
        })
    return {"version": internal["version"], "updated_on": internal["updated_on"], "wording": internal["wording"], "subprocessors": rows}


def _dpdp(runtime: Runtime) -> DpdpRuntime:
    if runtime.dpdp is None:
        raise ApiError(503, "privacy_unavailable", "This is not available on this system.")
    return runtime.dpdp


def _versions(runtime: Runtime) -> tuple[str, str]:
    if runtime.policies is None:
        raise ApiError(503, "privacy_unavailable", "This is not available on this system.")
    current = runtime.policies.current()
    return current["privacy"]["version"], current["terms"]["version"]


def _signed_in(request: Request, runtime: Runtime) -> str | None:
    """The signed-in person's id when the request carries a session token; None when it carries none. A token that does not verify is a 401, as everywhere."""
    if not request.headers.get("authorization"):
        return None
    return str(get_principal(request, runtime).user_id)


# ------------------------------------------------------------------------------------------------ public
@public_router.get("/privacy/notice")
def notice(runtime: RuntimeDep) -> JSONResponse:
    dpdp = _dpdp(runtime)
    privacy, terms = _versions(runtime)
    body = {
        "privacy_version": privacy,
        "terms_version": terms,
        # "in_form": send the check box's token to the form's own route (captcha_token); do not use it up at /public/turnstile/verify first. "none": no check is on
        "form_check": "in_form" if dpdp.forms_check_a_person else "none",
        "contact": {"privacy_email": dpdp.privacy_email, "hello_email": dpdp.hello_email},
        "grievance": {"acknowledged": "at once", "answer_within_days": ANSWER_WITHIN_DAYS},
        "retention": {
            "lapsed_read_only_days": 90,
            "erasure_warning_hours": 48,
            "account_deletion_cancel_days": 7,
            "security_log_days": SECURITY_LOG_DAYS,
        },
        "purposes": [
            {"purpose": "service", "required": True},
            {"purpose": "marketing", "required": False, "default": "off"},
        ],
    }
    # only when the event can be sent (docs/contracts/ad-measurement.md): the web shows its tick and sends `ad_measurement` only then, so either side can be released first
    if dpdp.ad_lead is not None and privacy >= NOTICE_VERSION_WITH_ADS:
        body["ad_measurement"] = "meta"
    return JSONResponse(body, headers={"Cache-Control": "public, max-age=300"})


@public_router.get("/privacy/subprocessors")
def subprocessors() -> JSONResponse:
    return JSONResponse(public_subprocessors(), headers={"Cache-Control": "public, max-age=300"})


@public_router.post("/privacy/grievance")
def grievance(body: PublicGrievanceIn, request: Request, runtime: RuntimeDep) -> JSONResponse:
    dpdp = _dpdp(runtime)
    dpdp.guard(request_address(request), body.contact, body.captcha_token, person=_signed_in(request, runtime), open_without_proof=True)
    args = {
        "p_id": str(body.grievance_id) if body.grievance_id else dpdp.new_id(),
        "p_name": body.name,
        "p_contact": body.contact,
        "p_kind": body.kind,
        "p_details": body.details,
        "p_language": body.language,
    }
    answer = dpdp.repository.grievance_submit(args)
    replayed = bool(answer.pop("replayed", False))
    # never the person's words in a log: the reference and the kind only
    logger.info("grievance received reference=%s kind=%s replayed=%s", one_line(answer.get("reference")), one_line(body.kind), replayed)
    return JSONResponse(answer, status_code=200 if replayed else 201, headers={"Cache-Control": "no-store"})


@public_router.post("/public/turnstile/verify")
def turnstile_verify(body: TurnstileVerifyIn, request: Request, runtime: RuntimeDep) -> JSONResponse:
    """Does this Turnstile token come from a person? `{ok: true}` or `{ok: false}`; never an explanation and never the token in a log. The web asks before it accepts a form or a sign-in after failures (lib/security/turnstile.ts)."""
    dpdp = _dpdp(runtime)
    key = "check:" + (body.ip or request_address(request))
    if not dpdp.by_check.allow(key):
        raise ApiError(429, "rate_limited", "Too many requests. Please try again a little later.", retry_after=int(dpdp.by_check.retry_after(key)))
    check = getattr(dpdp.checker, "check", None)
    outcome = check(body.token, body.ip) if check is not None else ("ok" if dpdp.checker.ok(body.token, body.ip) else "bad")
    answer: dict[str, bool] = {"ok": outcome == "ok"}
    if outcome == "unreachable":
        answer["unreachable"] = True   # Cloudflare could not be asked: the web decides (closed for sign-up, forgot and resend; open and logged for a password sign-in)
    return JSONResponse(answer, headers={"Cache-Control": "no-store"})


@public_router.post("/public/contact")
def contact(body: ContactIn, request: Request, runtime: RuntimeDep) -> JSONResponse:
    """\"Talk to us\" (docs/contracts/contact-form.md). 404 unless CONTACT_FORM is on. The captcha and the per-address and per-contact limits are the waitlist's."""
    if not getattr(runtime, "contact_form", False):
        raise not_found()
    dpdp = _dpdp(runtime)
    privacy, terms = _versions(runtime)
    if body.notice_version != privacy or body.terms_version != terms:
        raise ApiError(409, "policy_version_outdated", "The terms or the privacy notice have changed. Please read them again and send the form again.")
    dpdp.guard(address=request_address(request), contact=body.email or body.phone or "", token=body.captcha_token)
    answer = dpdp.repository.contact_submit({"p_name": body.name, "p_phone": body.phone, "p_email": body.email, "p_business_kind": body.business_kind, "p_good_time": body.good_time, "p_sells": body.sells, "p_call_ok": body.call_ok, "p_terms_version": body.terms_version, "p_notice_version": body.notice_version})
    if answer.get("status") == "busy":
        raise ApiError(503, "busy", "We are getting many messages right now. Please try again a little later.")
    logger.info("contact status=%s", one_line(answer.get("status")))
    return JSONResponse(answer, status_code=201 if answer.get("status") == "received" else 200, headers={"Cache-Control": "no-store"})


@public_router.post("/public/waitlist")
def waitlist(body: WaitlistIn, request: Request, runtime: RuntimeDep, after: BackgroundTasks) -> JSONResponse:
    dpdp = _dpdp(runtime)
    privacy, _ = _versions(runtime)
    if body.notice_version != privacy:
        raise ApiError(409, "policy_version_outdated", "The privacy notice has changed. Please read it again and send the form again.")
    dpdp.guard(address=request_address(request), contact=body.email or body.phone or "", token=body.captcha_token)
    ad = parse_ad(body.ad_measurement, dpdp.ad_lead.site_hosts) if dpdp.ad_lead is not None and privacy >= NOTICE_VERSION_WITH_ADS else None
    answer = dpdp.repository.waitlist_join(
        {
            "p_name": body.name,
            "p_business_type": body.business_type,
            "p_city": body.city,
            "p_phone": body.phone,
            "p_email": body.email,
            "p_language": body.language,
            "p_marketing_opt_in": body.marketing_opt_in,
            "p_notice_version": body.notice_version,
            # the tick is kept with the entry as proof (migration 998040); sent only when it counts, so a database without it is served as before
            **({"p_ad_measurement": True} if ad is not None else {}),
        }
    )
    logger.info("waitlist status=%s marketing=%s", one_line(answer.get("status")), one_line(body.marketing_opt_in))
    # after the entry is saved and the answer is sent; a repeat is not a new lead
    if dpdp.ad_lead is not None and ad is not None and answer.get("status") == "joined":
        after.add_task(dpdp.ad_lead.send, ad, body.email, body.phone, dpdp.ad_lead.stamp())   # the time of the sign-up, not of the send
    return JSONResponse(answer, status_code=201 if answer.get("status") == "joined" else 200, headers={"Cache-Control": "no-store"})


# ------------------------------------------------------------------------------------------------ the person
def _with_version(runtime: Runtime, answer: dict[str, Any]) -> dict[str, Any]:
    privacy, _ = _versions(runtime)
    return {"notice_version": privacy, **answer}


@me_router.get("/consents")
def consents(principal: PrincipalDep, runtime: RuntimeDep) -> JSONResponse:
    answer = _dpdp(runtime).repository.consents(principal.token)
    return JSONResponse(_with_version(runtime, answer), headers={"Cache-Control": "no-store"})


@me_router.put("/consents/marketing")
def set_marketing(body: MarketingConsentIn, principal: PrincipalDep, runtime: RuntimeDep) -> JSONResponse:
    privacy, _ = _versions(runtime)
    answer = _dpdp(runtime).repository.set_marketing(principal.token, body.given, body.via, privacy)
    return JSONResponse(_with_version(runtime, answer), headers={"Cache-Control": "no-store"})


@me_router.get("/profile")
def profile(principal: PrincipalDep, runtime: RuntimeDep) -> JSONResponse:
    return JSONResponse(_dpdp(runtime).repository.profile_get(principal.token), headers={"Cache-Control": "no-store"})


@me_router.put("/profile")
def set_profile(body: ProfileIn, principal: PrincipalDep, runtime: RuntimeDep) -> JSONResponse:
    return JSONResponse(_dpdp(runtime).repository.profile_set(principal.token, body.display_name), headers={"Cache-Control": "no-store"})
