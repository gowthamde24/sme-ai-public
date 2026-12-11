"""A workspace's own provider connection under /v1/tenants/{tenant_id}/wa-connections (docs/contracts/wa-providers.md). Behind WA_PROVIDERS (404 while off); a provider has its own switch (WA_PROVIDER_360DIALOG).

  GET  ""                          Owner, Admin: the connection's state (never a key, a secret or a hash)
  PUT  /360dialog                  Owner, second factor: the key and the account and number it belongs to; checked with 360dialog, bound for THIS workspace, the key kept in the workspace secrets store
  POST /360dialog/disconnect       Owner, second factor: switches the number off and removes the key
The number is switched on with the existing `POST /whatsapp/account/activate`. Inbound events arrive at `POST /v1/webhooks/wa/{connection_id}` (routes.py).
NOTE: no `from __future__ import annotations` here (request models are attached to the endpoint signatures at registration time)."""

# ruff: noqa: E501

from typing import Annotated, Any

from fastapi import APIRouter, Depends
from pydantic import Field, StringConstraints

from app.auth.deps import Runtime, TenantContext, get_runtime, require_tenant_role
from app.crm.models import _Strict
from app.errors import ApiError, not_found
from app.tenancy.models import Role
from app.whatsapp.connections import ConnectionService, Refused

router = APIRouter(prefix="/v1/tenants/{tenant_id}/wa-connections", tags=["whatsapp"])
RuntimeDep = Annotated[Runtime, Depends(get_runtime)]
OwnerAdmin = Annotated[TenantContext, Depends(require_tenant_role(Role.OWNER, Role.ADMIN))]
OwnerStrong = Annotated[TenantContext, Depends(require_tenant_role(Role.OWNER, strong=True))]

_MESSAGES = {
    "provider_not_available": (409, "provider_not_available", "This connection is not available yet."),
    "provider_not_connected": (409, "provider_not_connected", "Connect it first."),
    "provider_credentials_rejected": (422, "provider_credentials_rejected", "That key or setting does not look right."),
    "provider_rate_limited": (429, "provider_rate_limited", "The provider asked us to wait. Try again in a minute."),
    "provider_unavailable": (503, "provider_unavailable", "We could not reach the provider. Try again in a minute."),
    "wa_connection_exists": (409, "wa_connection_exists", "This workspace already has a WhatsApp account connected another way. Disconnect it first."),
}


class Connect360In(_Strict):
    api_key: Annotated[str, StringConstraints(pattern=r"^[\x21-\x7e]{8,400}$"), Field(repr=False)]
    waba_id: Annotated[str, StringConstraints(pattern=r"^[0-9]{5,30}$")]
    phone_number_id: Annotated[str, StringConstraints(pattern=r"^[0-9]{5,30}$")]
    display_phone: Annotated[str, StringConstraints(strip_whitespace=True, min_length=5, max_length=24)] | None = None
    coexistence: bool = False   # the shop keeps using the WhatsApp Business app on this number (360dialog: "coexistence")


def _service(runtime: Runtime) -> ConnectionService:
    wa = runtime.whatsapp
    service = getattr(wa, "connections", None) if wa is not None else None
    if service is None:
        raise not_found()
    return service  # type: ignore[no-any-return]


def _refused(exc: Refused) -> ApiError:
    status, code, text = _MESSAGES.get(exc.code, (exc.status, exc.code, "Not possible."))
    return ApiError(status, code, text)


@router.get("")
def get_connection(ctx: OwnerAdmin, runtime: RuntimeDep) -> dict[str, Any]:
    return _service(runtime).state(ctx.principal.token, ctx.tenant.id)


@router.put("/360dialog")
def connect_360dialog(body: Connect360In, ctx: OwnerStrong, runtime: RuntimeDep) -> dict[str, Any]:
    service = _service(runtime)
    try:
        return service.connect_360dialog(
            ctx.principal.token, ctx.tenant.id, api_key=body.api_key, waba_id=body.waba_id, phone_number_id=body.phone_number_id, display_phone=body.display_phone, coexistence=body.coexistence
        )
    except Refused as exc:
        raise _refused(exc) from None


@router.post("/360dialog/disconnect")
def disconnect_360dialog(ctx: OwnerStrong, runtime: RuntimeDep) -> dict[str, Any]:
    service = _service(runtime)
    try:
        return service.disconnect(ctx.principal.token, ctx.tenant.id)
    except Refused as exc:
        raise _refused(exc) from None
