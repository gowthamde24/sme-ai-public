"""The call list of an employee that calls people the owner chose (docs/contracts/outgoing-employee.md section 3), under /v1/tenants/{tenant_id}/employees/{employee_id}/call-list. Behind EMPLOYEES (404 while off).

  GET  ""            Owner, Admin: the people, whether calling is on, the calling hours
  POST /people       Owner, Admin: {contact_id} or {name, phone}, always with the agreement -> 201 Person (only +91 mobiles; at most 50 a list)
  PUT  /people/{id}  Owner, Admin: {agreement}
  DELETE /people/{id} Owner, Admin
  POST /start        Owner, second factor: 409 outbound_off while calling is not switched on (it is OFF), 409 nobody_ready
A person is `ready` only with an agreement (how AND when), a number, and not on the do-not-call list. NOTE: no `from __future__ import annotations` (request models are attached to the endpoint signatures at registration time)."""

# ruff: noqa: E501

import datetime as dt
import uuid
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, StringConstraints, field_validator, model_validator

from app.auth.deps import Runtime, TenantContext, get_runtime, require_tenant_role
from app.crm.repository import NotFoundError
from app.errors import ApiError, not_found
from app.outgoing.repository import OutgoingRefused
from app.plain_label import plain
from app.signup.service import clean_phone
from app.tenancy.models import Role

router = APIRouter(prefix="/v1/tenants/{tenant_id}/employees/{employee_id}/call-list", tags=["employees"])
RuntimeDep = Annotated[Runtime, Depends(get_runtime)]
OwnerAdmin = Annotated[TenantContext, Depends(require_tenant_role(Role.OWNER, Role.ADMIN))]
OwnerStrong = Annotated[TenantContext, Depends(require_tenant_role(Role.OWNER, strong=True))]
HOURS = {"from": "10:00", "to": "21:00", "zone": "India time"}
_INDIAN_MOBILE = r"^\+91[6-9][0-9]{9}$"
_TEXT = {
    "too_many_people": (422, "A call list holds at most 50 people."),
    "already_on_the_list": (409, "That number is already on this list."),
    "invalid": (422, "That is not valid. Please check it."),
}


AGREEMENT_MAX_AGE_DAYS = 365   # an agreement older than a year must be asked for again


class Agreement(BaseModel):
    model_config = ConfigDict(extra="forbid")
    how: Literal["in_person", "phone", "message", "form"] | None = None
    agreed_on: dt.date | None = None
    words: Annotated[str, StringConstraints(max_length=300)] | None = None

    @field_validator("agreed_on")
    @classmethod
    def _a_real_date(cls, value: dt.date | None) -> dt.date | None:
        if value is not None:
            today = dt.datetime.now(dt.UTC).date()
            if value > today + dt.timedelta(days=1) or value < today - dt.timedelta(days=AGREEMENT_MAX_AGE_DAYS):
                raise ValueError("the agreement date cannot be in the future or older than a year")
        return value


class PersonIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: uuid.UUID | None = None
    contact_id: uuid.UUID | None = None
    name: Annotated[str, StringConstraints(min_length=1, max_length=80)] | None = None
    phone: Annotated[str, StringConstraints(min_length=5, max_length=40)] | None = None
    agreement: Agreement

    @model_validator(mode="after")
    def _one_way(self) -> "PersonIn":
        if (self.contact_id is None) == (self.name is None or self.phone is None):
            raise ValueError("send either contact_id, or name and phone")
        return self


class AgreementIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    agreement: Agreement


def _service(runtime: Runtime) -> Any:
    s = getattr(runtime, "outgoing", None)
    if s is None:
        raise not_found()
    return s


def _refused(exc: OutgoingRefused) -> ApiError:
    status, text = _TEXT.get(exc.reason, _TEXT["invalid"])
    return ApiError(status, exc.reason, text, extra={"reason": exc.reason})


def _person(raw: dict[str, Any]) -> dict[str, Any]:
    """The database's row as the contract's Person: `ready` and `blocked` are decided here from the agreement, the number and the do-not-call word."""
    agreement = raw.get("agreement") if isinstance(raw.get("agreement"), dict) else None
    complete = bool(agreement and agreement.get("how") and agreement.get("agreed_on"))
    blocked = "no_phone" if raw.get("no_phone") else "do_not_call" if raw.get("do_not_call") else None if complete else "no_agreement"
    return {
        "id": raw.get("id"), "contact_id": raw.get("contact_id"), "name": raw.get("name"), "phone_hint": raw.get("phone_hint"),
        "agreement": agreement, "ready": blocked is None, "blocked": blocked, "result": raw.get("result"),
    }


def _json(body: Any, status: int = 200) -> JSONResponse:
    return JSONResponse(body, status_code=status, headers={"Cache-Control": "no-store"})


@router.get("")
def call_list(employee_id: uuid.UUID, ctx: OwnerAdmin, runtime: RuntimeDep) -> JSONResponse:
    svc = _service(runtime)
    try:
        people = [_person(p) for p in svc.repo.people(ctx.principal.token, ctx.tenant.id, employee_id)]
    except NotFoundError:
        raise not_found() from None
    return _json({"people": people, "calling": {"on": svc.calling_on, "reason": None if svc.calling_on else "not_switched_on"}, "hours": HOURS})


@router.post("/people")
def add_person(employee_id: uuid.UUID, body: PersonIn, ctx: OwnerAdmin, runtime: RuntimeDep) -> JSONResponse:
    svc = _service(runtime)
    name, raw_phone = body.name, body.phone
    if body.contact_id is not None:
        contact = svc.contact(ctx.principal.token, ctx.tenant.id, body.contact_id)
        if contact is None:
            raise not_found()
        name, raw_phone = contact.get("full_name"), contact.get("phone")
    phone = clean_phone(raw_phone or "")
    if not phone or not name:
        raise ApiError(422, "no_phone", "That person has no phone number.", extra={"reason": "no_phone"})
    import re

    if not re.fullmatch(_INDIAN_MOBILE, phone):
        raise ApiError(422, "not_indian_number", "Only Indian mobile numbers (+91) can be called.", extra={"reason": "not_indian_number"})
    key = svc.phone_key(phone)
    if key is None:
        raise ApiError(503, "calling_check_unavailable", "The do-not-call check is not available right now, so nobody can be added.")
    a = body.agreement
    try:
        row = svc.repo.add(ctx.principal.token, ctx.tenant.id, employee_id, body.id or uuid.uuid4(), body.contact_id, plain(name), phone, key, a.how, a.agreed_on, plain(a.words) if a.words else None)
    except OutgoingRefused as exc:
        raise _refused(exc) from None
    except NotFoundError:
        raise not_found() from None
    return _json(_person(row), 201)


@router.put("/people/{person_id}")
def set_agreement(employee_id: uuid.UUID, person_id: uuid.UUID, body: AgreementIn, ctx: OwnerAdmin, runtime: RuntimeDep) -> JSONResponse:
    a = body.agreement
    try:
        row = _service(runtime).repo.agree(ctx.principal.token, ctx.tenant.id, employee_id, person_id, a.how, a.agreed_on, plain(a.words) if a.words else None)
    except OutgoingRefused as exc:
        raise _refused(exc) from None
    except NotFoundError:
        raise not_found() from None
    return _json(_person(row))


@router.delete("/people/{person_id}")
def remove_person(employee_id: uuid.UUID, person_id: uuid.UUID, ctx: OwnerAdmin, runtime: RuntimeDep) -> JSONResponse:
    if not _service(runtime).repo.remove(ctx.principal.token, ctx.tenant.id, employee_id, person_id):
        raise not_found()
    return _json({"ok": True})


@router.post("/start")
def start(employee_id: uuid.UUID, ctx: OwnerStrong, runtime: RuntimeDep) -> JSONResponse:
    svc = _service(runtime)
    if not svc.calling_on:
        raise ApiError(409, "outbound_off", "Calling is not switched on yet. You can practise, and save your list.")
    people = [_person(p) for p in svc.repo.people(ctx.principal.token, ctx.tenant.id, employee_id)]
    if not any(p["ready"] for p in people):
        raise ApiError(409, "nobody_ready", "Nobody on the list is ready: each person needs an agreement and a number that may be called.")
    raise ApiError(409, "outbound_off", "Calling is not switched on yet. You can practise, and save your list.")   # the dialer for chosen people is not wired: nothing is ever started from here yet
