# ruff: noqa: E501
"""One thing of one AI employee at a time (25 Dec 2026; contract docs/contracts/employees.md, "One thing at a time"). Behind EMPLOYEES (404 while off). What the box "Tell <name> what to change" of its page shows and saves.
  GET /v1/tenants/{t}/employees/{id}/own                         Owner/Admin: {id, name, main, language, by_chat, items: [{part, value, shown, ...}]} what is in force now (a part that cannot be changed yet is left out)
  GET /v1/tenants/{t}/employees/{id}/own/{part}?language=        Owner/Admin: {part, value, restore?, language?, from?, shown, spoken?}
  PUT /v1/tenants/{t}/employees/{id}/own/{part}?language=        Owner/Admin: {value, language?, restore?} -> the same as the GET. `restore` is only sent back by Undo
part: name | voice | greeting | tone | job | never_say. The main assistant's greeting and tone are the Owner's (as in My assistant). Every rule is in own.py.
NOTE: no `from __future__ import annotations` (request models are attached to the endpoint signatures at registration time)."""

import uuid
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Query
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.employees.own import PARTS, Own
from app.employees.routes import OwnerAdmin, OwnerAdminStrong, RuntimeDep, _json

router = APIRouter(prefix="/v1/tenants/{tenant_id}/employees", tags=["employees"])
Part = Literal["name", "voice", "greeting", "tone", "job", "never_say"]
CallLanguage = Annotated[Literal["en", "te", "hi", "kn"] | None, Query()]


class PartIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    value: Annotated[str, StringConstraints(max_length=2000)] | Annotated[list[Annotated[str, StringConstraints(max_length=200)]], Field(max_length=60)] | None
    restore: dict[str, Any] | None = None
    language: Literal["en", "te", "hi", "kn"] | None = None   # as in the address; Undo sends back what the GET said


def by_chat(runtime: Any, ctx: Any) -> bool:
    """May the page offer the box "Tell <name> what to change"? Only where the assistant's plan cards are on (ASSISTANT_WORK_TENANTS)."""
    from app.assistant_work.enabled import enabled

    return getattr(runtime, "assistant_work", None) is not None and getattr(runtime, "agents", None) is not None and enabled(runtime, ctx.tenant.id)


@router.get("/{employee_id}/own")
def own_things(employee_id: uuid.UUID, ctx: OwnerAdmin, runtime: RuntimeDep) -> JSONResponse:
    own = Own(runtime, ctx, employee_id)
    talk = own.is_main or own.emp.get("own_talk") is True
    items = [own.read(part) for part in PARTS if talk or part not in ("greeting", "tone")]
    return _json({"id": str(employee_id), "name": own.emp.get("name"), "main": own.is_main, "language": own.language(), "by_chat": by_chat(runtime, ctx), "items": [{k: v for k, v in i.items() if k != "restore"} for i in items]})


@router.get("/{employee_id}/own/{part}")
def own_part(employee_id: uuid.UUID, part: Part, ctx: OwnerAdmin, runtime: RuntimeDep, language: CallLanguage = None) -> JSONResponse:
    return _json(Own(runtime, ctx, employee_id).read(part, language))


@router.put("/{employee_id}/own/{part}")
def set_own_part(employee_id: uuid.UUID, part: Part, body: PartIn, ctx: OwnerAdminStrong, runtime: RuntimeDep, language: CallLanguage = None) -> JSONResponse:
    return _json(Own(runtime, ctx, employee_id).save(part, body.value, body.language or language, body.restore))
