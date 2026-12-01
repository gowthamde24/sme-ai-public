"""WhatsApp provider connections under /v1/tenants/{tenant_id}/wa-providers (docs/contracts/wa-provider-connectors.md). Behind WA_PROVIDERS (404 while off); a provider whose own switch is off is listed as not available.

  GET  ""                     Owner, Admin: the five providers with their state (never a key: the last four characters only)
  PUT  /{provider}            Owner, second factor: the key (and the Interakt webhook secret, the AiSensy campaigns); stored, not verified
  DELETE /{provider}          Owner, second factor: removes the stored key
  PUT  /{provider}/checklist  Owner, Admin: tick "I turned the provider's own auto-replies off" / "I pasted the webhook address"
  POST /{provider}/test       Owner, second factor: 409 test_number_missing (the owner's own verified number is not stored anywhere yet)
NOT built: the inbound receiver, the rotate-token route and the sending path through a connection (the outbox still sends only through the workspace's Meta account).
NOTE: no `from __future__ import annotations` here (request models are attached to the endpoint signatures at registration time)."""

# ruff: noqa: E501

from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field

from app.auth.deps import Runtime, TenantContext, get_runtime, require_tenant_role
from app.errors import ApiError, not_found
from app.tenancy.models import Role
from app.wa_providers.service import Refused

router = APIRouter(prefix="/v1/tenants/{tenant_id}/wa-providers", tags=["wa-providers"])
RuntimeDep = Annotated[Runtime, Depends(get_runtime)]
OwnerAdmin = Annotated[TenantContext, Depends(require_tenant_role(Role.OWNER, Role.ADMIN))]
OwnerStrong = Annotated[TenantContext, Depends(require_tenant_role(Role.OWNER, strong=True))]
Provider = Literal["interakt", "aisensy", "wati", "gupshup", "other"]
_MESSAGES = {
    "provider_not_available": (409, "This connection is not available yet."),
    "provider_not_connected": (409, "Connect it first."),
    "provider_credentials_rejected": (422, "That key or setting does not look right."),
    "invalid_checklist_item": (422, "Unknown step."),
    "test_number_missing": (409, "Your own phone number is not saved yet, so a test message cannot be sent."),
}


class Campaign(BaseModel):
    model_config = ConfigDict(extra="forbid")
    template: Annotated[str, Field(min_length=1, max_length=512)]
    campaign_name: Annotated[str, Field(min_length=1, max_length=100)]


class PutIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    api_key: Annotated[str, Field(min_length=8, max_length=2000, repr=False)]
    webhook_secret: Annotated[str | None, Field(default=None, max_length=200, repr=False)] = None
    campaigns: list[Campaign] | None = None


class TickIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: Annotated[str, Field(min_length=1, max_length=40)]
    done: bool


def _service(runtime: Runtime) -> Any:
    s = getattr(runtime, "wa_providers", None)
    if s is None:
        raise not_found()
    return s


def _refused(exc: Refused) -> ApiError:
    status, text = _MESSAGES.get(exc.code, (exc.status, "Not possible."))
    return ApiError(status, exc.code, text)


@router.get("")
def list_providers(ctx: OwnerAdmin, runtime: RuntimeDep) -> dict[str, Any]:
    return {"providers": _service(runtime).all(ctx.tenant.id)}


@router.put("/{provider}/checklist")
def tick(provider: Provider, body: TickIn, ctx: OwnerAdmin, runtime: RuntimeDep) -> dict[str, Any]:
    try:
        return {"provider": _service(runtime).tick(ctx.tenant.id, provider, body.id, body.done)}
    except Refused as exc:
        raise _refused(exc) from None


@router.post("/{provider}/test")
def test_send(provider: Provider, ctx: OwnerStrong, runtime: RuntimeDep) -> dict[str, Any]:
    _service(runtime)
    raise _refused(Refused("test_number_missing"))


@router.put("/{provider}")
def put_provider(provider: Provider, body: PutIn, ctx: OwnerStrong, runtime: RuntimeDep) -> dict[str, Any]:
    try:
        campaigns = [c.model_dump() for c in body.campaigns] if body.campaigns is not None else None
        return {"provider": _service(runtime).put(ctx.tenant.id, provider, body.api_key, body.webhook_secret, campaigns)}
    except Refused as exc:
        raise _refused(exc) from None


@router.delete("/{provider}")
def delete_provider(provider: Provider, ctx: OwnerStrong, runtime: RuntimeDep) -> dict[str, Any]:
    try:
        _service(runtime).delete(ctx.tenant.id, provider)
    except Refused as exc:
        raise _refused(exc) from None
    return {"ok": True}

