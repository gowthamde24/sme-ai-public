"""The real-data door, option A (14 Dec 2026; migration 20261231998110; contract docs/contracts/real-data-door.md).

  GET  /v1/tenants/{t}/real-data-door          any member   {open, available, statements_version, accepted_version, accepted_at, needs_special_review, can_accept}
  POST /v1/tenants/{t}/real-data-door/accept   Owner        {version, ticks: [true, true, true, true]}  -> the same answer; the door is open

The four statements' words live in the web (te/hi/kn/en); the database holds the version they must carry. Refusals (closed words):
  409 door_unavailable        the operator has not recorded Stack19's own references yet
  409 door_review_required    the workspace has student (children's) records: it opens only after the special review
  409 door_words_changed      `version` is not the version in force: read the four statements again
  422 validation_error        not all four ticks
The ad-measurement tick of a sign-up is here too (the same people, the same moment): POST /v1/signup/ad-measurement is in app/signup/routes.py.

NOTE: no `from __future__ import annotations` here (request objects are attached at registration time)."""

# ruff: noqa: E501

from typing import Annotated, Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field

from app.auth.deps import AnyMember, Runtime, get_runtime, require_tenant_role
from app.crm.repository import DoorReviewRequired, DoorUnavailable, InvalidValueError
from app.errors import ApiError
from app.tenancy.models import Role

router = APIRouter(prefix="/v1/tenants/{tenant_id}/real-data-door", tags=["real-data-door"])
RuntimeDep = Annotated[Runtime, Depends(get_runtime)]
OwnerOnly = Annotated[Any, Depends(require_tenant_role(Role.OWNER))]


class AcceptIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: str = Field(min_length=1, max_length=30, pattern=r"^[a-z0-9][a-z0-9.-]{0,29}$")
    ticks: list[bool] = Field(min_length=4, max_length=4)


def _today(runtime: Runtime) -> Any:
    if runtime.today is None:
        raise ApiError(503, "door_unavailable", "This is not available right now.")
    return runtime.today


@router.get("")
def status(ctx: AnyMember, runtime: RuntimeDep) -> dict[str, Any]:
    out = _today(runtime).door_status(ctx.principal.token, ctx.tenant.id)
    return dict(out) if isinstance(out, dict) else {}


@router.post("/accept")
def accept(body: AcceptIn, ctx: OwnerOnly, runtime: RuntimeDep) -> dict[str, Any]:
    if not all(body.ticks):
        raise ApiError(422, "validation_error", "Please tick all four statements.", extra={"fields": ["ticks"]})
    try:
        out = _today(runtime).door_accept(ctx.principal.token, ctx.tenant.id, body.version, body.ticks)
    except DoorUnavailable:
        raise ApiError(409, "door_unavailable", "This is not open yet. We will tell you when it is.") from None
    except DoorReviewRequired:
        raise ApiError(409, "door_review_required", "A workspace with students' records opens only after a special review. Please write to us.") from None
    except InvalidValueError:
        raise ApiError(409, "door_words_changed", "The statements have changed. Please read them again.") from None
    return dict(out) if isinstance(out, dict) else {}


__all__ = ["router"]
