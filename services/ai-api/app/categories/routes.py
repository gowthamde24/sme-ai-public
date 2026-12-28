# ruff: noqa: E501
"""The shop's own categories of what it sells, one set for every business type (28 Dec 2026; docs/contracts/categories.md). No price is read or changed here; the numbers of items are for the business, never for a customer.
  GET  /v1/tenants/{t}/categories               any member: {items: [{id, name, order, products, entries, list_items}], without_category, limit}
  POST /v1/tenants/{t}/categories               Owner/Admin: {id, name} -> 201 (200: the same id again)
  PUT  /v1/tenants/{t}/categories/order         Owner/Admin: {ids}
  PUT  /v1/tenants/{t}/categories/{id}          Owner/Admin: {name}
  POST /v1/tenants/{t}/categories/{id}/remove   Owner/Admin: {removed, products, entries} (no item is deleted)
  POST /v1/tenants/{t}/categories/assign        Owner/Admin: {to: {id} | {name} | null, items: [{kind, id}]}, all or nothing
  GET  /v1/tenants/{t}/categories/proposals     Owner/Admin: nothing is saved
NOTE: no `from __future__ import annotations` (request models are attached to the endpoint signatures at registration time)."""

import uuid
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.auth.deps import AnyMember, Runtime, TenantContext, get_runtime, require_tenant_role
from app.categories import words
from app.categories.repository import CategoryRefused
from app.errors import ApiError, not_found
from app.tenancy.models import Role

router = APIRouter(prefix="/v1/tenants/{tenant_id}/categories", tags=["categories"])
RuntimeDep = Annotated[Runtime, Depends(get_runtime)]
OwnerAdminStrong = Annotated[TenantContext, Depends(require_tenant_role(Role.OWNER, Role.ADMIN, strong=True))]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]

WORDS = {
    "name_taken": ("That category is already there. Please pick another name.", 409),
    "category_limit": ("You can have at most 60 categories.", 409),
    "order_changed": ("The categories have changed. Please look again and put them in order once more.", 409),
    "name_too_long": ("One of your lists uses this word, and a list's category can have at most 40 characters.", 422),
}


class CreateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: uuid.UUID
    name: Name


class RenameIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: Name


class OrderIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ids: Annotated[list[uuid.UUID], Field(max_length=60)]


class ToIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: uuid.UUID | None = None
    name: Name | None = None

    @model_validator(mode="after")
    def one_of_them(self) -> "ToIn":
        if (self.id is None) == (self.name is None):
            raise ValueError("either id or name")
        return self


class ItemIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: Literal["product", "entry"]
    id: uuid.UUID


class AssignIn(BaseModel):
    """`to` must be sent: null takes the items out of their category, a forgotten field never does."""

    model_config = ConfigDict(extra="forbid")
    to: ToIn | None
    items: Annotated[list[ItemIn], Field(min_length=1, max_length=200)]


def _run(runtime: Runtime, method: str, ctx: TenantContext, *args: Any) -> Any:
    repo = getattr(runtime, "categories", None)
    if repo is None:
        raise not_found()
    try:
        return getattr(repo, method)(ctx.principal.token, ctx.tenant.id, *args)
    except CategoryRefused as exc:
        text, status = WORDS[exc.reason]
        raise ApiError(status, exc.reason, text, extra={"reason": exc.reason}) from None


def _json(body: Any, status: int = 200) -> JSONResponse:
    return JSONResponse(body, status_code=status, headers={"Cache-Control": "no-store"})


@router.get("")
def my_categories(ctx: AnyMember, runtime: RuntimeDep) -> JSONResponse:
    return _json(_run(runtime, "all", ctx))


@router.post("")
def create_category(body: CreateIn, ctx: OwnerAdminStrong, runtime: RuntimeDep) -> JSONResponse:
    out = _run(runtime, "create", ctx, body.id, body.name)
    return _json(out["item"], 201 if out.get("created") else 200)


@router.get("/proposals")
def category_proposals(ctx: OwnerAdminStrong, runtime: RuntimeDep) -> JSONResponse:
    """Words for the items without a category, from the shop's own words, its lists, its fabrics and its business type's starters. A proposal only: nothing is saved."""
    return _json(words.proposals(_run(runtime, "material", ctx)))


@router.post("/assign")
def assign_category(body: AssignIn, ctx: OwnerAdminStrong, runtime: RuntimeDep) -> JSONResponse:
    """The category of 1 to 200 products and entries at once, all or nothing."""
    to = body.to
    out = _run(runtime, "assign", ctx, None if to is None else to.id, None if to is None else to.name, [{"kind": i.kind, "id": str(i.id)} for i in body.items])
    if out.get("refused"):
        raise ApiError(422, "items_not_set", "Nothing was changed: some of these items are not there any more.", extra={"reason": "items_not_set", "rows": out["refused"]})
    return _json(out)


@router.put("/order")
def order_categories(body: OrderIn, ctx: OwnerAdminStrong, runtime: RuntimeDep) -> JSONResponse:
    return _json(_run(runtime, "order", ctx, body.ids))


@router.put("/{category_id}")
def rename_category(category_id: uuid.UUID, body: RenameIn, ctx: OwnerAdminStrong, runtime: RuntimeDep) -> JSONResponse:
    return _json(_run(runtime, "rename", ctx, category_id, body.name))


@router.post("/{category_id}/remove")
def remove_category(category_id: uuid.UUID, ctx: OwnerAdminStrong, runtime: RuntimeDep) -> JSONResponse:
    return _json(_run(runtime, "remove", ctx, category_id))
