"""/v1/tenants/{tenant_id}/visit-lists (docs/contracts/visit-lists.md): 404 while VISIT_CALLS is off (after the workspace door: sign-in, role, read-only). NOTE: no `from __future__ import annotations` here (request models are attached at registration time)."""

# ruff: noqa: E501

import uuid
from datetime import date
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict, Field, StrictBool, StringConstraints

from app.auth.deps import Runtime, TenantContext, get_runtime, require_tenant_role
from app.errors import ApiError, not_found
from app.tasks.models import TaskOut
from app.tenancy.models import Role
from app.visit_lists.service import VisitLists

RuntimeDep = Annotated[Runtime, Depends(get_runtime)]
Uploader = Annotated[TenantContext, Depends(require_tenant_role(Role.OWNER, Role.ADMIN, Role.SALES))]
Language = Literal["en", "te", "hi", "kn", "ta", "ml", "mr"]


def _on(runtime: RuntimeDep) -> VisitLists:
    lists = getattr(runtime, "visit_lists", None)
    if lists is None:
        raise not_found()
    return lists  # type: ignore[no-any-return]


Lists = Annotated[VisitLists, Depends(_on)]   # asked AFTER the workspace door (sign-in, role, read-only), as the job routes do: the parameter stands behind `ctx`
router = APIRouter(prefix="/v1/tenants/{tenant_id}/visit-lists", tags=["tasks"])


class PersonIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
    phone: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=32)]
    visited_on: date
    asked_about: Annotated[str, StringConstraints(strip_whitespace=True, max_length=120)] = ""


class ListIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    list_id: uuid.UUID
    confirmed: StrictBool = False
    statement_version: str = Field(max_length=32)
    statement_language: Language = "en"
    people: list[PersonIn] = Field(min_length=1, max_length=200)


class LeftOut(BaseModel):
    row: int
    reason: str


class ListOut(BaseModel):
    list_id: uuid.UUID
    added: int
    left_out: list[LeftOut]
    call_until: date | None


class SettingsOut(BaseModel):
    statement: str
    statement_version: str
    statement_language: str
    max_people: int
    days: int


class PlanBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    language: Language = "en"


@router.get("/settings", response_model=SettingsOut)
def settings(ctx: Uploader, lists: Lists, language: Annotated[Language, Query()] = "en") -> dict[str, Any]:
    return lists.settings()   # English for every language until the owner has approved the translations


@router.post("", response_model=ListOut, status_code=201)
def add(body: ListIn, ctx: Uploader, lists: Lists) -> dict[str, Any]:
    return lists.add(ctx.principal.token, ctx.tenant.id, body.list_id, body.statement_version, body.confirmed, [p.model_dump(mode="json") for p in body.people])


@router.post("/{list_id}/plan", response_model=TaskOut, status_code=201)
def plan(list_id: uuid.UUID, body: PlanBody, ctx: Uploader, runtime: RuntimeDep, lists: Lists) -> TaskOut:
    if runtime.tasks is None:
        raise ApiError(503, "tasks_unavailable", "Tasks are not available right now.")
    return lists.plan(runtime.tasks, ctx.principal.token, ctx.tenant.id, list_id, body.language)
