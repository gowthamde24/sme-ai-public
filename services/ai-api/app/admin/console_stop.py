# ruff: noqa: E501
"""Staff console P1, PR-7 "Stop and revoke" (19 Dec 2026; reports/staff-console-p1p2-spec-19dec.md; migration 20261231998460). Behind ADMIN_ACTIONS (off = 404), like app/admin/plus.py:

  POST /v1/admin/businesses/{t}/calls/{call_id}/hang-up          owner, support, a reason: end a live call (never a whisper, never a take-over)
  POST /v1/admin/businesses/{t}/developer/keys/{key_id}/revoke    owner, confirm = REVOKE, a fresh code
  POST /v1/admin/businesses/{t}/calendar-feed/{user_id}/revoke    owner, confirm = REVOKE: that member's calendar feed link
  POST /v1/admin/businesses/{t}/people/{user_id}/sign-out         owner, support, a reason: every session of a member of that business (never a staff login); the two-step stays
  GET  /v1/admin/businesses/{t}/access-items?access_id=           owner, support, under the business access (a reason): the developer keys (display hints only) and each member's calendar link

The DATABASE proves the staff row, role, second factor, session, reason, typed word and the business; each writes one staff-log row the shop sees. This file only shapes requests and answers.
Hang-up: the call is read through a staff read first (404 for another business's call). If THIS process holds the call's line it ends it itself (after the log row); else the instance that holds it
is asked through the database (a hang-up command made by the staff member) and its answer is awaited for a moment, as the shop's own hang-up does. Our own outgoing call that is still RINGING is not
cancelled here: the shop's route cancels it at the provider with the shop's own access, which a staff login does not have; it answers 409 call_not_here.
NOTE: no `from __future__ import annotations` (request objects are attached at registration time)."""

import asyncio
import time
import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Path, Query

from app.admin.plus import ActionIn, AdminPlusService, _actions, _guard, _reason
from app.auth.deps import PrincipalDep, Runtime, get_runtime
from app.errors import ApiError

router = APIRouter(prefix="/v1/admin", tags=["admin-plus"])
RuntimeDep = Annotated[Runtime, Depends(get_runtime)]
Tenant = Annotated[uuid.UUID, Path()]
Id = Annotated[uuid.UUID, Path()]

WAIT_S = 2.5    # how long the request waits for the instance that holds the call (app/telephony/cross.py)
POLL_S = 0.4


def _call(service: AdminPlusService, token: str, function: str, args: dict[str, Any]) -> dict[str, Any]:
    return service._repo.call(token, function, args)


def _not_here() -> ApiError:
    return ApiError(409, "call_not_here", "That call is not on this server, or it has already ended.")


@router.post("/businesses/{tenant_id}/calls/{call_id}/hang-up", status_code=202)
async def call_hang_up(tenant_id: Tenant, call_id: Id, body: ActionIn, principal: PrincipalDep, runtime: RuntimeDep) -> dict[str, str]:
    """End a live call of this business (owner, support, a reason; one staff-log row the shop sees). 409 call_not_here when it is not live, or is ringing, or nobody holding it answered in time."""
    service = _actions(runtime)
    live = getattr(runtime, "live_calls", None)
    if live is None:
        raise ApiError(503, "calls_unavailable", "Calls are not available right now.")
    token, t, c = principal.token, str(tenant_id), str(call_id)

    def push(held_here: bool) -> dict[str, Any]:
        return _call(service, token, "admin_call_command_push", {"p_tenant_id": t, "p_call_id": c, **_reason(body), "p_held_here": held_here})

    prep = await asyncio.to_thread(_guard, lambda: _call(service, token, "admin_call_hangup_prepare", {"p_tenant_id": t, "p_call_id": c}))
    if live.line_of(tenant_id, call_id) is not None:   # this process holds the line: the log row first, then end it here
        await asyncio.to_thread(_guard, lambda: push(True))
        if await live.hang_up(tenant_id, call_id):
            return {"status": "ending"}
        raise _not_here()
    if getattr(runtime, "call_commands", None) is None or not prep.get("live") or prep.get("state") != "in_progress":
        raise _not_here()   # one instance only, ended, or still ringing (see the module note)
    pushed = await asyncio.to_thread(_guard, lambda: push(False))
    raw = pushed.get("id")
    if not pushed.get("queued") or not isinstance(raw, str):
        raise _not_here()
    deadline = time.monotonic() + WAIT_S
    while time.monotonic() < deadline:
        await asyncio.sleep(POLL_S)
        state = await asyncio.to_thread(_guard, lambda: _call(service, token, "admin_call_command_status", {"p_tenant_id": t, "p_id": raw}))
        if state.get("done"):
            if state.get("ok"):
                return {"status": "ending"}
            break
    raise _not_here()


@router.post("/businesses/{tenant_id}/developer/keys/{key_id}/revoke")
def developer_key_revoke(tenant_id: Tenant, key_id: Id, body: ActionIn, principal: PrincipalDep, runtime: RuntimeDep) -> dict[str, Any]:
    """Revoke one developer API key of this business (owner; confirm = REVOKE; fresh code). 404 for another business's key, 409 already when it is revoked."""
    service = _actions(runtime)
    return _guard(lambda: _call(service, principal.token, "admin_developer_key_revoke", {"p_tenant_id": str(tenant_id), "p_key_id": str(key_id), **_reason(body), "p_confirm": body.confirm}))


@router.post("/businesses/{tenant_id}/calendar-feed/{user_id}/revoke")
def calendar_feed_revoke(tenant_id: Tenant, user_id: Id, body: ActionIn, principal: PrincipalDep, runtime: RuntimeDep) -> dict[str, Any]:
    """Revoke one member's calendar feed link in this business (owner; confirm = REVOKE). 409 already when the person has no active link."""
    service = _actions(runtime)
    return _guard(lambda: _call(service, principal.token, "admin_calendar_feed_revoke", {"p_tenant_id": str(tenant_id), "p_user_id": str(user_id), **_reason(body), "p_confirm": body.confirm}))


@router.post("/businesses/{tenant_id}/people/{user_id}/sign-out")
def sign_out_everywhere(tenant_id: Tenant, user_id: Id, body: ActionIn, principal: PrincipalDep, runtime: RuntimeDep) -> dict[str, Any]:
    """End every session of a member of this business (owner, support; a reason). Their two-step sign-in stays. Never a staff login (409 not_allowed_target)."""
    service = _actions(runtime)
    return _guard(lambda: _call(service, principal.token, "admin_sessions_end", {"p_tenant_id": str(tenant_id), "p_user_id": str(user_id), **_reason(body)}))


@router.get("/businesses/{tenant_id}/access-items")
def access_items(tenant_id: Tenant, access_id: Annotated[uuid.UUID, Query()], principal: PrincipalDep, runtime: RuntimeDep) -> dict[str, Any]:
    """What there is to revoke, for the screens (owner, support; needs the business access with a reason: 403 access_required; one read row the shop does not see):
    `{developer_keys: [{id, name, mode, prefix, last4, created_at, last_used_at, revoked_at}], calendar_links: [{user_id, email (masked), active, created_at, last_used_at}]}`. Never a key, its hash or a token."""
    service = _actions(runtime)
    return _guard(lambda: _call(service, principal.token, "admin_business_access_items", {"p_tenant_id": str(tenant_id), "p_access_id": str(access_id)}))
