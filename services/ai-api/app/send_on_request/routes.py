"""Send on request under /v1/tenants/{tenant_id}/send-on-request (docs/contracts/send-on-request.md). Behind SEND_ON_REQUEST: 404 while off.

  GET  ""      the switches, the daily limit and whether sending is connected. Owner, Admin.
  PUT  ""      a patch of the switches / the limit. Owner, with a second factor.
  GET  /log    what was sent, held or refused, newest first (cursor). Owner, Admin, Sales.

NOTE: no `from __future__ import annotations` here (request models are attached to the endpoint signatures at registration time)."""

# ruff: noqa: E501

import base64
import binascii
import json
import uuid
from datetime import datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query

from app.auth.deps import Runtime, TenantContext, get_runtime, require_tenant_role
from app.errors import ApiError, not_found
from app.send_on_request.models import (
    LogItemOut,
    LogOut,
    OnCallOut,
    SendingOut,
    SettingsOut,
    SettingsPatch,
    TypeOn,
    TypesOut,
)
from app.tenancy.models import Role

router = APIRouter(prefix="/v1/tenants/{tenant_id}/send-on-request", tags=["send-on-request"])
RuntimeDep = Annotated[Runtime, Depends(get_runtime)]
OwnerAdmin = Annotated[TenantContext, Depends(require_tenant_role(Role.OWNER, Role.ADMIN))]
OwnerStrong = Annotated[TenantContext, Depends(require_tenant_role(Role.OWNER, strong=True))]
OwnerAdminSales = Annotated[TenantContext, Depends(require_tenant_role(Role.OWNER, Role.ADMIN, Role.SALES))]


def _repo(runtime: Runtime) -> Any:
    repo = getattr(runtime, "send_on_request", None)
    if repo is None:
        raise not_found()   # the flag is off
    return repo


def settings_out(raw: dict[str, Any], connected: bool, call_samples: bool = False) -> SettingsOut:
    types = raw.get("types") or {}
    on = {k: bool((types.get(k) or {}).get("on")) for k in ("photos", "catalogue", "booking_details", "quote")}
    any_on = any(on.values())
    reason: Literal["whatsapp_not_connected", "sending_off"] | None = None if connected and any_on else ("whatsapp_not_connected" if not connected else "sending_off")
    return SettingsOut(
        types=TypesOut(**{k: TypeOn(on=v) for k, v in on.items()}),
        daily_limit_per_customer=int(raw.get("daily_limit_per_customer") or 5),
        sending=SendingOut(connected=connected and any_on, reason=reason),
        on_call=OnCallOut(**raw["on_call"]) if call_samples and isinstance(raw.get("on_call"), dict) else None,
    )


def _cursor(at: str, row_id: str) -> str:
    return base64.urlsafe_b64encode(json.dumps({"at": at, "id": row_id}).encode()).decode().rstrip("=")


def _decode(cursor: str) -> tuple[datetime, uuid.UUID]:
    try:
        raw = json.loads(base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4)))
        return datetime.fromisoformat(str(raw["at"])), uuid.UUID(str(raw["id"]))
    except (ValueError, KeyError, TypeError, binascii.Error):
        raise ApiError(422, "invalid_cursor", "Invalid pagination cursor.") from None


@router.get("", response_model=SettingsOut)
def get_settings(ctx: OwnerAdmin, runtime: RuntimeDep) -> SettingsOut:
    repo = _repo(runtime)
    return settings_out(repo.get(ctx.principal.token, ctx.tenant.id), repo.whatsapp_connected(ctx.principal.token, ctx.tenant.id), runtime.call_samples)


@router.put("", response_model=SettingsOut)
def put_settings(body: SettingsPatch, ctx: OwnerStrong, runtime: RuntimeDep) -> SettingsOut:
    repo = _repo(runtime)
    if body.on_call is not None and not runtime.call_samples:
        raise ApiError(422, "call_samples_off", "Photos on WhatsApp during a call are not available here yet.")
    patch = body.model_dump(exclude_none=True)
    return settings_out(repo.save(ctx.principal.token, ctx.tenant.id, patch), repo.whatsapp_connected(ctx.principal.token, ctx.tenant.id), runtime.call_samples)


@router.get("/log", response_model=LogOut)
def get_log(ctx: OwnerAdminSales, runtime: RuntimeDep, cursor: Annotated[str | None, Query(max_length=300)] = None, limit: Annotated[int, Query(ge=1, le=100)] = 25) -> LogOut:
    repo = _repo(runtime)
    raw = repo.log(ctx.principal.token, ctx.tenant.id, limit, _decode(cursor) if cursor else None)
    nxt = raw.get("next")
    return LogOut(
        items=[LogItemOut(**{k: i.get(k) for k in ("id", "at", "lead_id", "name", "type", "what", "outcome", "reason")}) for i in raw.get("items") or []],
        next_cursor=_cursor(str(nxt["at"]), str(nxt["id"])) if isinstance(nxt, dict) else None,
    )
