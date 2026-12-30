"""Business KYC per client (Model B), docs/contracts/business-kyc.md. Off (404) unless KYC_PER_CLIENT is on.

  GET  /v1/tenants/{t}/phone-kyc/business               Owner, Admin   where it stands
  POST .../business/start                                Owner          make the business's VoiceLink client (once)
  POST .../business/details | pan | gst                  Owner          the steps (identity numbers go to VoiceLink and are dropped)
  POST .../business/aadhaar                              Owner          the DigiLocker address to open on the person's own phone
  POST .../business/documents                            Owner          a document (JSON with base64, up to 10 MB)
  POST .../business/live-photo                           Owner          a photo of the person, taken now (JSON with base64, up to 5 MB)
  POST .../business/submit                               Owner          final submit

NOTE: no `from __future__ import annotations` here (request models are attached at registration time)."""

# ruff: noqa: E501

import logging
from typing import Annotated, Any

from fastapi import APIRouter, Depends

from app.auth.deps import Runtime, TenantContext, get_runtime, require_tenant_role
from app.business_kyc import rules
from app.business_kyc.models import (
    AadhaarOut,
    DetailsIn,
    GstIn,
    LivePhotoIn,
    PanIn,
    StartIn,
    StatusOut,
    UploadIn,
)
from app.business_kyc.service import BusinessKycService
from app.errors import ApiError, not_found
from app.hardening import side_reads
from app.tenancy.models import Role

log = logging.getLogger("app.business_kyc")
router = APIRouter(prefix="/v1/tenants/{tenant_id}/phone-kyc/business", tags=["business-kyc"])
RuntimeDep = Annotated[Runtime, Depends(get_runtime)]
Reader = Annotated[TenantContext, Depends(require_tenant_role(Role.OWNER, Role.ADMIN))]
Owner = Annotated[TenantContext, Depends(require_tenant_role(Role.OWNER))]


def _service(runtime: Runtime) -> BusinessKycService:
    if getattr(runtime, "business_kyc", None) is None:
        raise not_found()
    return runtime.business_kyc  # type: ignore[no-any-return]


@router.get("", response_model=StatusOut)
def status(ctx: Reader, runtime: RuntimeDep) -> dict[str, Any]:
    service = _service(runtime)
    # fast-reads (30 Dec 2026): the state, the line reserve and the money for the hold line are read side by side. When the Owner's screen retries a waiting line (that can change the reserve), the
    # reserve is read again AFTER the retry, as before. A failing state or reserve read fails the answer as before; the money reads swallow their own failure as before.
    state_o, reserve_o, money_o = side_reads.together(
        lambda: service.status(ctx.principal.token, ctx.tenant.id),
        lambda: service.reserve_info(ctx.principal.token, ctx.tenant.id),
        lambda: _hold_money(runtime, ctx),
    )
    out = state_o.value()
    if out["state"] == "waiting_for_line" and ctx.role == Role.OWNER:   # a channel may be free by now: the Owner's own screen retries (no worker needed)
        out = _retry(service, ctx, out)
        reserve = service.reserve_info(ctx.principal.token, ctx.tenant.id)
        hold = _hold(runtime, ctx, reserve)
    else:
        reserve = reserve_o.value()
        hold = _hold_from(reserve, money_o.value())
    short = {"can_afford": False} if out.get("can_afford") is False else {}   # the hold itself was refused a moment ago: known, whatever the balance read says
    return {**out, "reserve": reserve, **hold, **short}


def _retry(service: BusinessKycService, ctx: TenantContext, waiting: dict[str, Any]) -> dict[str, Any]:
    """The retry is extra: whatever it answers, the read answers. Too little credit, or an e-mail VoiceLink refuses, is not "a short while": the page shows Start again (with `can_afford`), and Start says why."""
    try:
        return service.retry_waiting(ctx.principal.token, ctx.tenant.id, ctx.principal.email or "", getattr(ctx.tenant, "name", "") or "")
    except ApiError as exc:
        if exc.status_code in (402, 422):
            return {**waiting, "state": "not_started", "reason": None, "words": None, "can_afford": exc.status_code != 402}
        return waiting
    except Exception as exc:  # noqa: BLE001 - only the class is logged; the next read tries again
        log.warning("business_kyc retry_failed %s", exc.__class__.__name__)
        return waiting


def _hold(runtime: Runtime, ctx: TenantContext, reserve: dict[str, Any] | None) -> dict[str, Any]:
    """Audit 22 Dec (item 13): "Starting holds Rs 499 from your credits" is checked against the balance before the press. Display only: nothing is held, charged or changed here."""
    if reserve is None or reserve.get("state") in ("held", "applied"):
        return _hold_from(reserve, (False, None))
    return _hold_from(reserve, _hold_money(runtime, ctx))


def _hold_money(runtime: Runtime, ctx: TenantContext) -> tuple[bool, int | None]:
    """(billing exempt, balance in paise or None) for the hold line; each read swallows its own failure (exempt: as GET /billing/access reads it; balance: None)."""
    from app.pricing.routes import _billing_exempt

    exempt = _billing_exempt(runtime, ctx.principal.token, ctx.tenant.id)
    if exempt:
        return True, None
    pricing = getattr(runtime, "pricing", None)
    try:
        balance = pricing.balance(ctx.principal.token, ctx.tenant.id, exempt=False).balance_paise if pricing is not None else None
    except Exception:  # noqa: BLE001 - the screen never fails for this line
        balance = None
    return False, balance


def _hold_from(reserve: dict[str, Any] | None, money: tuple[bool, int | None]) -> dict[str, Any]:
    if reserve is None:
        return {}
    if reserve.get("state") in ("held", "applied"):   # Start already took the first month (or it became the number fee): nothing more will be held, so nothing is short
        return {"hold_paise": 0, "can_afford": True}
    exempt, balance = money
    hold = 0 if exempt else int(reserve.get("price_paise") or 0)
    if exempt or hold == 0:
        return {"hold_paise": hold, "can_afford": True}
    return {"hold_paise": hold, "can_afford": True if balance is None else int(balance) >= hold}


@router.post("/start", response_model=StatusOut, status_code=201)
def start(ctx: Owner, runtime: RuntimeDep, body: StartIn | None = None) -> dict[str, Any]:
    account_type = body.account_type if body is not None else None
    bad = rules.check_account_type(account_type)
    if bad:
        raise rules.refuse(bad)
    p = ctx.principal
    service = _service(runtime)
    out = service.start(p.token, ctx.tenant.id, p.email or "", getattr(ctx.tenant, "name", "") or "", None, account_type=account_type)
    reserve = service.reserve_info(p.token, ctx.tenant.id)
    return {**out, "reserve": reserve, **_hold(runtime, ctx, reserve)}


@router.post("/cancel", response_model=StatusOut)
def cancel(ctx: Owner, runtime: RuntimeDep) -> dict[str, Any]:
    """Stop before the number is bought: the first month is refunded and the business can start again (with the same VoiceLink client: see service.cancel). Not for a verified business."""
    service = _service(runtime)
    out = service.cancel(ctx.principal.token, ctx.tenant.id)
    return {**out, "reserve": service.reserve_info(ctx.principal.token, ctx.tenant.id)}


@router.post("/details", response_model=StatusOut)
def details(body: DetailsIn, ctx: Owner, runtime: RuntimeDep) -> dict[str, Any]:
    clean, bad = rules.check_details(body.model_dump())
    if bad:
        raise rules.refuse(bad)
    return _service(runtime).details(ctx.principal.token, ctx.tenant.id, clean)


@router.post("/pan", response_model=StatusOut)
def pan(body: PanIn, ctx: Owner, runtime: RuntimeDep) -> dict[str, Any]:
    pan_number, holder, dob, bad = rules.check_pan(body.model_dump())
    if bad:
        raise rules.refuse(bad)
    return _service(runtime).pan(ctx.principal.token, ctx.tenant.id, pan_number, holder, dob)


@router.post("/gst", response_model=StatusOut)
def gst(body: GstIn, ctx: Owner, runtime: RuntimeDep) -> dict[str, Any]:
    service = _service(runtime)
    gstin, bad = rules.check_gstin(body.model_dump(), service.status(ctx.principal.token, ctx.tenant.id).get("account_type"))
    if bad:
        raise rules.refuse(bad)
    return service.gst(ctx.principal.token, ctx.tenant.id, gstin)


@router.post("/aadhaar", response_model=AadhaarOut)
def aadhaar(ctx: Owner, runtime: RuntimeDep) -> dict[str, Any]:
    return _service(runtime).aadhaar_start(ctx.principal.token, ctx.tenant.id)


@router.post("/documents", response_model=StatusOut)
def documents(body: UploadIn, ctx: Owner, runtime: RuntimeDep) -> dict[str, Any]:
    bad = rules.check_document(body.model_dump())
    if bad:
        raise rules.refuse(bad)
    return _service(runtime).upload(ctx.principal.token, ctx.tenant.id, str(body.document_type), str(body.content_type), body.content_base64)


@router.post("/live-photo", response_model=StatusOut)
def live_photo(body: LivePhotoIn, ctx: Owner, runtime: RuntimeDep) -> dict[str, Any]:
    bad = rules.check_photo(body.content_type)
    if bad:
        raise rules.refuse(bad)
    return _service(runtime).upload(ctx.principal.token, ctx.tenant.id, rules.LIVE_PHOTO, str(body.content_type), body.content_base64)


@router.post("/submit", response_model=StatusOut)
def submit(ctx: Owner, runtime: RuntimeDep) -> dict[str, Any]:
    return _service(runtime).submit(ctx.principal.token, ctx.tenant.id)
