# ruff: noqa: E501
"""Another assistant like the main one (25 Dec 2026; contract docs/contracts/employees.md, "A copy of the main assistant"). Behind EMPLOYEE_COPY and EMPLOYEES (404 while either is off).
  GET  /v1/tenants/{t}/employees/copy              Owner/Admin: what the one short form starts with: the main assistant, suggested names and voices, the rules the shop has not set yet
  POST /v1/tenants/{t}/employees/copy              Owner/Admin: {id, name, gender, voice_id?, job?, never_say?, rules?, phone_number_id?} -> 201, on at once (the same id again is a retry)
  PUT  /v1/tenants/{t}/employees/{id}/copy         Owner/Admin: {name, gender, voice_id?, job?, never_say?, rules?} all of it together
  GET  /v1/tenants/{t}/employees/lines             any member: {lines: [{id, number, employee_id|null, answering, calls_on}], calls_at_once}; null = the main assistant
  PUT  /v1/tenants/{t}/employees/lines/{number_id} Owner/Admin: {employee_id|null} who answers this number from the next call on
On, off and removing go through the route every employee has (POST /employees/{id}/status). Nothing here buys a number.
NOTE: no `from __future__ import annotations` (request models are attached to the endpoint signatures at registration time)."""

import uuid
from typing import Annotated, Any, Literal

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.auth.deps import AnyMember, Runtime, TenantContext
from app.employees import copies
from app.employees.repository import EmployeeRefused
from app.employees.routes import (
    OwnerAdmin,
    OwnerAdminStrong,
    RuntimeDep,
    _json,
    _refused,
    _repo,
    _run,
)
from app.errors import ApiError, not_found
from app.hardening import side_reads
from app.plain_label import plain
from app.workspace.other_type import GENERIC_PACK

router = APIRouter(prefix="/v1/tenants/{tenant_id}/employees", tags=["employees"])
Gender = Literal["female", "male"]
Rule = Literal["prices", "discounts", "refunds"]
NAMES: dict[str, tuple[str, ...]] = {"male": ("Arjun", "Kiran", "Ravi", "Rahul", "Suresh"), "female": ("Anjali", "Priya", "Lakshmi", "Meera", "Kavya")}


class CopyPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: Annotated[str, StringConstraints(min_length=1, max_length=60)]
    gender: Gender
    voice_id: Annotated[str, StringConstraints(pattern=r"^[a-z]{2}-[a-z0-9_]{1,40}$")] | None = None   # one voice, of the language it speaks; the other languages get that gender's usual voice
    job: Annotated[str, StringConstraints(max_length=500)] | None = None
    never_say: Annotated[list[Annotated[str, StringConstraints(min_length=1, max_length=60)]], Field(max_length=30)] = []
    rules: Annotated[list[Rule], Field(max_length=3)] = []


class CopyIn(CopyPatch):
    id: uuid.UUID
    phone_number_id: uuid.UUID | None = None


class AnsweredByIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    employee_id: uuid.UUID | None


def _on(runtime: Runtime) -> Any:
    if not getattr(runtime, "employee_copy", False):
        raise not_found()
    return _repo(runtime)


def _own(body: CopyPatch) -> dict[str, Any]:
    """The checked values of a copy: a voice of the catalogue and of the chosen gender, no call for codes or bank details in the job, and a rule the owner wrote in words becomes a rule of the code."""
    from app.conversation.voices import default_config
    from app.outgoing import goal as goal_rules

    voices: dict[str, str] = {}
    if body.voice_id is not None:
        voice = default_config().catalogue.get(body.voice_id)
        if voice is None or voice.gender != body.gender or not voice.listed:
            raise _refused(EmployeeRefused("22023"))
        voices[voice.language] = voice.id
    job = plain(body.job) if body.job is not None else None
    never = [w for w in dict.fromkeys(plain(w) for w in body.never_say) if w]
    if any(goal_rules.asks_for_credentials(text) for text in (job,) if text):
        raise ApiError(422, "instructions_not_allowed", "An employee may not be told to ask for an OTP, an ID or bank details, or to threaten anyone.", extra={"reason": "not_allowed", "fields": ["job"]})
    written = copies.rules_in([job or "", *never])
    return {"name": plain(body.name), "gender": body.gender, "voices": voices, "job": job or None, "never_say": never, "rules": [r for r in copies.RULES if r in body.rules or r in written]}


def _shop(runtime: Runtime, ctx: TenantContext) -> tuple[str, str, list[str]]:
    """(business type, language, the rules the main assistant already has); what cannot be read is left out."""
    service = getattr(runtime, "assistant_settings", None)
    if service is None:
        return GENERIC_PACK, "en", []
    try:
        got = service.get(ctx.principal.token, ctx.tenant.id)
    except Exception:  # noqa: BLE001 - the form still opens: every rule is offered
        return GENERIC_PACK, "en", []
    held = [rule for rule, off in (("prices", got.saved and got.settings.may_answer_prices is False), ("discounts", got.saved and got.settings.max_discount_percent == 0)) if off]
    return str(got.business_type), str(got.settings.main_language or "en"), held


@router.get("/copy")
def copy_form(ctx: OwnerAdmin, runtime: RuntimeDep) -> JSONResponse:
    from app.conversation.picker import voice_state
    from app.conversation.voices import default_config

    repo = _on(runtime)
    # fast-reads (30 Dec 2026): the employees, the shop's settings and the voice choice do not depend on each other: side by side, looked at in the old order
    listed_o, shop_o, voice_o = side_reads.together(
        lambda: _run(repo.employees, ctx.principal.token, ctx.tenant.id),
        lambda: _shop(runtime, ctx),
        lambda: voice_state(runtime, ctx) if runtime.workspace is not None else ({}, "female"),
    )
    listed = listed_o.value().get("employees") or []
    main: dict[str, Any] = next((e for e in listed if e.get("is_default")), {})
    taken = {str(e.get("name") or "").casefold() for e in listed}
    business, language, held = shop_o.value()
    _, gender = voice_o.value()
    config = default_config()
    if not config.has_voices(language):
        language = "en"
    voices = [{"id": v.id, "name": v.name, "gender": v.gender, "language": v.language, "suggested": v.id == config.default_for(language, v.gender).id} for v in config.voices_of(language, listed_only=True)]
    return _json({
        "main": {"id": main.get("id"), "name": main.get("name"), "gender": gender},
        "language": language, "business_type": business,
        "gender": "female" if gender == "male" else "male",   # the other one than the main assistant's: callers hear at once that somebody else answers
        "names": {g: [n for n in names if n.casefold() not in taken][:3] for g, names in NAMES.items()},
        "voices": voices,
        "rules": [r for r in copies.RULES if r not in held],
        "questions": bool(getattr(runtime, "employee_questions", False)),   # may the form ask what the job needs (question_routes.py)?
    })


@router.post("/copy")
def create_copy(body: CopyIn, ctx: OwnerAdminStrong, runtime: RuntimeDep) -> JSONResponse:
    repo = _on(runtime)
    return _json(_run(repo.copy_create, ctx.principal.token, ctx.tenant.id, body.id, _own(body), body.phone_number_id), 201)


@router.put("/{employee_id}/copy")
def update_copy(employee_id: uuid.UUID, body: CopyPatch, ctx: OwnerAdminStrong, runtime: RuntimeDep) -> JSONResponse:
    repo = _on(runtime)
    return _json(_run(repo.copy_update, ctx.principal.token, ctx.tenant.id, employee_id, _own(body)))


@router.get("/lines")
def lines(ctx: AnyMember, runtime: RuntimeDep) -> JSONResponse:
    return _json(_run(_on(runtime).lines, ctx.principal.token, ctx.tenant.id))


@router.put("/lines/{phone_number_id}")
def answered_by(phone_number_id: uuid.UUID, body: AnsweredByIn, ctx: OwnerAdminStrong, runtime: RuntimeDep) -> JSONResponse:
    return _json(_run(_on(runtime).answered_by, ctx.principal.token, ctx.tenant.id, phone_number_id, body.employee_id))
