"""Recurring reminders under /v1/tenants/{tenant_id} (docs/contracts/recurring-reminders.md; modules `campaigns`, and `call_list` for call tasks). Behind RECURRING_REMINDERS (404 while off).

  POST   /recurring-reminders                 Owner only, with a second factor (a standing approval, as for a campaign): make a reminder that repeats (the caller's `id` makes a retry safe). 201 when made, 200 for a retry.
  GET    /recurring-reminders?status=&after=&limit   Owner, Admin, Sales: the reminders, newest first (deleted ones only with status=deleted).
  GET    /recurring-reminders/{id}            Owner, Admin, Sales: one reminder with its customers (by name) and its next three due dates.
  POST   /recurring-reminders/{id}/pause      Owner, Admin.     POST /recurring-reminders/{id}/resume   Owner, Admin.     DELETE /recurring-reminders/{id}   Owner, Admin.

Each due date becomes one ordinary reminder campaign (made by the worker, never by these routes); every message goes through the outbox with its own rules (consent, STOP, quiet hours, limits, kill switches).
NOTE: no `from __future__ import annotations` here (request models are attached to the endpoint signatures at registration time)."""

# ruff: noqa: E501

import uuid
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query, Response

from app.auth.deps import Runtime, TenantContext, get_runtime, require_tenant_role
from app.campaigns.routes import decode_cursor, encode_cursor
from app.crm.models import parse_uuid
from app.errors import ApiError, not_found
from app.recurring.errors import NOT_READY_TEXT, ReminderNotReadyError, ReminderStateError
from app.recurring.models import (
    ReminderDetailOut,
    ReminderIn,
    ReminderListOut,
    ReminderOut,
    ReminderSavedOut,
    ReminderStateOut,
)
from app.recurring.repository import RecurringRepository
from app.tenancy.models import Role

router = APIRouter(prefix="/v1/tenants/{tenant_id}", tags=["recurring-reminders"])
RuntimeDep = Annotated[Runtime, Depends(get_runtime)]
Reader = Annotated[TenantContext, Depends(require_tenant_role(Role.OWNER, Role.ADMIN, Role.SALES))]
OwnerAdmin = Annotated[TenantContext, Depends(require_tenant_role(Role.OWNER, Role.ADMIN))]
OwnerStrong = Annotated[TenantContext, Depends(require_tenant_role(Role.OWNER, strong=True))]   # a standing approval: only the Owner, with a second factor (as for approving a campaign)
Limit = Annotated[int, Query(ge=1, le=100)]


def _repo(runtime: Runtime) -> RecurringRepository:
    if runtime.recurring is None:   # RECURRING_REMINDERS is off
        raise not_found()
    repo: RecurringRepository = runtime.recurring
    return repo


def _row_id(raw: str) -> uuid.UUID:
    parsed = parse_uuid(raw)
    if parsed is None:
        raise not_found()
    return parsed


def _refuse(exc: ReminderStateError | ReminderNotReadyError) -> ApiError:
    if isinstance(exc, ReminderStateError):
        return ApiError(409, "reminder_state", "The reminder is not in a state that allows this.")
    reason = exc.detail if exc.detail in NOT_READY_TEXT else None
    if reason is None:
        return ApiError(422, "reminder_not_ready", "The reminder is not ready to be made.")
    return ApiError(422, "reminder_not_ready", NOT_READY_TEXT[reason], extra={"reason": reason})


@router.post("/recurring-reminders", response_model=ReminderSavedOut)
def create_reminder(body: ReminderIn, ctx: OwnerStrong, runtime: RuntimeDep, response: Response) -> ReminderSavedOut:
    repo = _repo(runtime)
    try:
        row = repo.save(
            ctx.principal.token,
            {
                "p_tenant_id": str(ctx.tenant.id),
                "p_reminder_id": str(body.id or uuid.uuid4()),
                "p_name": body.name,
                "p_channel": body.channel,
                "p_language": body.language,
                "p_wa_template_id": str(body.wa_template_id) if body.wa_template_id else None,
                "p_message_text": body.message_text,
                "p_repeat_unit": body.repeat.unit,
                "p_repeat_every": body.repeat.every,
                "p_anchor_date": body.repeat.anchor_date.isoformat(),
                "p_steps": [s.model_dump() for s in body.steps],
                "p_contacts": [c.model_dump(mode="json", exclude_none=True) for c in body.contacts],
            },
        )
    except (ReminderStateError, ReminderNotReadyError) as exc:
        raise _refuse(exc) from None
    out = ReminderSavedOut.model_validate(row)
    response.status_code = 201 if out.created else 200
    return out


@router.get("/recurring-reminders", response_model=ReminderListOut)
def list_reminders(
    ctx: Reader,
    runtime: RuntimeDep,
    status: Literal["active", "paused", "deleted"] | None = None,
    after: str | None = None,
    limit: Limit = 50,
) -> ReminderListOut:
    rows = _repo(runtime).list_reminders(ctx.principal.token, ctx.tenant.id, status, limit, decode_cursor(after))
    items = [ReminderOut.model_validate(r) for r in rows]
    cursor = encode_cursor(items[-1].created_at, items[-1].id) if len(items) >= limit else None
    return ReminderListOut(items=items, next_cursor=cursor)


@router.get("/recurring-reminders/{reminder_id}", response_model=ReminderDetailOut)
def get_reminder(reminder_id: str, ctx: Reader, runtime: RuntimeDep) -> ReminderDetailOut:
    return ReminderDetailOut.model_validate(_repo(runtime).get(ctx.principal.token, ctx.tenant.id, _row_id(reminder_id)))


def _state(reminder_id: str, ctx: TenantContext, runtime: Runtime, action: str) -> ReminderStateOut:
    repo = _repo(runtime)
    try:
        row: dict[str, Any] = repo.set_state(ctx.principal.token, ctx.tenant.id, _row_id(reminder_id), action)
    except ReminderStateError as exc:
        raise _refuse(exc) from None
    return ReminderStateOut.model_validate(row)


@router.post("/recurring-reminders/{reminder_id}/pause", response_model=ReminderStateOut)
def pause_reminder(reminder_id: str, ctx: OwnerAdmin, runtime: RuntimeDep) -> ReminderStateOut:
    return _state(reminder_id, ctx, runtime, "pause")


@router.post("/recurring-reminders/{reminder_id}/resume", response_model=ReminderStateOut)
def resume_reminder(reminder_id: str, ctx: OwnerAdmin, runtime: RuntimeDep) -> ReminderStateOut:
    return _state(reminder_id, ctx, runtime, "resume")


@router.delete("/recurring-reminders/{reminder_id}", response_model=ReminderStateOut)
def delete_reminder(reminder_id: str, ctx: OwnerAdmin, runtime: RuntimeDep) -> ReminderStateOut:
    """Stops the reminder for good: its customers' list is emptied, the open campaigns of earlier due dates are cancelled, nothing more is made. The row stays (marked deleted) for the record."""
    return _state(reminder_id, ctx, runtime, "delete")
