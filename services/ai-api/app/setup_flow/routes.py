"""The one easy setup flow under /v1/tenants/{tenant_id}/setup-flows (docs/contracts/setup-flow.md). Behind SETUP_FLOW (404 while off).

  POST ""                  Owner, Admin: {sentence, channel?, employee_id?} -> 201 SetupFlow (the model drafts the questions; 503 planner_unavailable, nothing saved)
  GET "" and GET /{id}     Owner, Admin
  PUT /{id}/plan           Owner, Admin: {questions?, photo_ids?, person_ids? | remove_person_ids?} while the flow is drafted or being reviewed
  GET /{id}/people         Owner, Admin: the people of the flow, paged (the call list of its employee, minus those taken off)
  POST /{id}/approve       Owner, second factor
  POST /{id}/run           Owner, second factor: 409 not_approved, else 409 outbound_off (no dialer for chosen people is wired; nothing runs)
  POST /{id}/cancel        Owner, second factor
  GET /{id}/results        Owner, Admin: the totals and each person's result
The PEOPLE are the people on the call list of the flow's employee (each has an agreement and a number that may be called); a flow never adds a person.
NOTE: no `from __future__ import annotations` (request models are attached to the endpoint signatures at registration time)."""

# ruff: noqa: E501

import base64
import binascii
import json
import uuid
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.auth.deps import Runtime, TenantContext, get_runtime, require_tenant_role
from app.crm.repository import NotFoundError
from app.errors import ApiError, not_found
from app.integrations.ratelimit import SlidingWindow
from app.outgoing import goal as goal_rules
from app.outgoing.routes import _person
from app.plain_label import plain
from app.setup_flow.planner import clean_questions
from app.setup_flow.repository import FlowRefused
from app.tenancy.models import Role

router = APIRouter(prefix="/v1/tenants/{tenant_id}/setup-flows", tags=["setup-flows"])
_PLAN_CAP = SlidingWindow(10, 3600.0)   # 10 new plans an hour per workspace (each is a paid model call); kept in this process, so with N API instances up to N times that
RuntimeDep = Annotated[Runtime, Depends(get_runtime)]
OwnerAdmin = Annotated[TenantContext, Depends(require_tenant_role(Role.OWNER, Role.ADMIN))]
OwnerStrong = Annotated[TenantContext, Depends(require_tenant_role(Role.OWNER, strong=True))]
PREVIEW = 20


class FlowIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: uuid.UUID | None = None
    sentence: Annotated[str, StringConstraints(min_length=5, max_length=400)]
    channel: Literal["call", "whatsapp", "either"] = "call"
    employee_id: uuid.UUID | None = None


class PlanIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    questions: Annotated[list[Annotated[str, StringConstraints(min_length=3, max_length=200)]], Field(min_length=1, max_length=8)] | None = None
    photo_ids: Annotated[list[uuid.UUID], Field(max_length=4)] | None = None
    person_ids: list[uuid.UUID] | None = None
    remove_person_ids: list[uuid.UUID] | None = None


def _service(runtime: Runtime) -> Any:
    s = getattr(runtime, "setup_flow", None)
    if s is None:
        raise not_found()
    return s


def _json(body: Any, status: int = 200) -> JSONResponse:
    return JSONResponse(body, status_code=status, headers={"Cache-Control": "no-store"})


def _refused(exc: FlowRefused) -> ApiError:
    if exc.reason == "not_editable":
        return ApiError(409, "not_editable", "This plan can no longer be changed.", extra={"reason": "not_editable"})
    return ApiError(422, "invalid", "That is not valid. Please check it.", extra={"reason": "invalid"})


def _people(svc: Any, ctx: TenantContext, flow: dict[str, Any]) -> list[dict[str, Any]]:
    removed = {str(x) for x in flow.get("removed_person_ids") or []}
    rows = svc.outgoing.repo.people(ctx.principal.token, ctx.tenant.id, uuid.UUID(str(flow["employee_id"])))
    return [_person(p) for p in rows if str(p.get("id")) not in removed]


def _flow_out(svc: Any, ctx: TenantContext, flow: dict[str, Any]) -> dict[str, Any]:
    people = _people(svc, ctx, flow)
    not_ready: dict[str, int] = {}
    for p in people:
        if not p["ready"]:
            not_ready[p["blocked"]] = not_ready.get(p["blocked"], 0) + 1
    out = {k: flow.get(k) for k in ("id", "state", "sentence", "channel", "created_at", "approved_at")}
    out["plan"] = {
        "people": {"count": len(people), "ready": sum(1 for p in people if p["ready"]), "not_ready": not_ready, "preview": [{k: p[k] for k in ("id", "name", "phone_hint", "ready", "blocked")} for p in people[:PREVIEW]], "filter": None},
        "questions": flow.get("questions") or [],
        "photos": [{"photo_id": p, "item_name": None, "thumb_url": None} for p in flow.get("photo_ids") or []],
    }
    out["run"] = {"started_at": flow.get("started_at"), "finished_at": flow.get("finished_at")} if flow.get("started_at") else None
    if flow.get("needs"):
        out["needs"] = flow["needs"]
    return out


def _default_employee(svc: Any, ctx: TenantContext) -> uuid.UUID:
    data = svc.employees.employees(ctx.principal.token, ctx.tenant.id)
    for e in data.get("employees") or []:
        if isinstance(e, dict) and e.get("is_default"):
            return uuid.UUID(str(e["id"]))
    raise not_found()


def _get(svc: Any, ctx: TenantContext, flow_id: uuid.UUID) -> dict[str, Any]:
    try:
        return svc.repo.get(ctx.principal.token, ctx.tenant.id, flow_id)  # type: ignore[no-any-return]
    except NotFoundError:
        raise not_found() from None


@router.post("")
def create(body: FlowIn, ctx: OwnerAdmin, runtime: RuntimeDep) -> JSONResponse:
    svc = _service(runtime)
    sentence = plain(body.sentence)
    why = goal_rules.check(sentence)
    if why is not None:
        raise ApiError(422, "plan_not_allowed", "That is not something the assistant may be asked to say or ask.", extra={"reason": why})
    if body.id is not None:   # the same id again is the same flow: no second model call
        try:
            return _json(_flow_out(svc, ctx, svc.repo.get(ctx.principal.token, ctx.tenant.id, body.id)), 200)
        except NotFoundError:
            pass
    if not _PLAN_CAP.allow(str(ctx.tenant.id)):
        raise ApiError(429, "ai_limit", "That is enough plans for now. Try again in an hour.", extra={"reason": "plan_limit_reached"})
    employee = body.employee_id or _default_employee(svc, ctx)
    draft = svc.planner.plan(sentence) if svc.planner is not None else None
    if draft is None:
        raise ApiError(503, "planner_unavailable", "The assistant could not make a plan just now. Try again in a minute.")
    try:
        flow = svc.repo.create(ctx.principal.token, ctx.tenant.id, body.id or uuid.uuid4(), employee, sentence, body.channel, list(draft.questions), draft.needs)
    except FlowRefused as exc:
        raise _refused(exc) from None
    except NotFoundError:
        raise not_found() from None
    return _json(_flow_out(svc, ctx, flow), 201)


@router.get("")
def list_flows(ctx: OwnerAdmin, runtime: RuntimeDep, limit: Annotated[int, Query(ge=1, le=100)] = 25) -> JSONResponse:
    svc = _service(runtime)
    return _json({"flows": [_flow_out(svc, ctx, f) for f in svc.repo.flows(ctx.principal.token, ctx.tenant.id, limit, None, None)]})


@router.get("/{flow_id}")
def get_flow(flow_id: uuid.UUID, ctx: OwnerAdmin, runtime: RuntimeDep) -> JSONResponse:
    svc = _service(runtime)
    return _json(_flow_out(svc, ctx, _get(svc, ctx, flow_id)))


@router.put("/{flow_id}/plan")
def edit_plan(flow_id: uuid.UUID, body: PlanIn, ctx: OwnerAdmin, runtime: RuntimeDep) -> JSONResponse:
    svc = _service(runtime)
    if body.person_ids is not None and body.remove_person_ids is not None:
        raise ApiError(422, "plan_conflict", "Send either the people to keep or the people to take off, not both.")
    flow = _get(svc, ctx, flow_id)
    questions = None
    if body.questions is not None:
        questions = [plain(q) for q in body.questions]
        if len(clean_questions(questions)) != len(set(q.lower() for q in questions)):
            raise ApiError(422, "plan_not_allowed", "One of the lines is not something the assistant may say or ask.", extra={"reason": "not_allowed"})
    remove = [str(x) for x in body.remove_person_ids] if body.remove_person_ids is not None else None
    if body.person_ids is not None:   # the people to keep: everyone else on the list is taken off
        keep = {str(x) for x in body.person_ids}
        everyone = {str(p.get("id")) for p in svc.outgoing.repo.people(ctx.principal.token, ctx.tenant.id, uuid.UUID(str(flow["employee_id"])))}
        remove = sorted(everyone - keep)
    try:
        flow = svc.repo.plan_set(ctx.principal.token, ctx.tenant.id, flow_id, questions, [str(x) for x in body.photo_ids] if body.photo_ids is not None else None, remove)
        if body.person_ids is not None:
            flow = svc.repo.restore(ctx.principal.token, ctx.tenant.id, flow_id, [str(x) for x in body.person_ids])
    except FlowRefused as exc:
        raise _refused(exc) from None
    return _json(_flow_out(svc, ctx, flow))


@router.get("/{flow_id}/people")
def people(flow_id: uuid.UUID, ctx: OwnerAdmin, runtime: RuntimeDep, cursor: Annotated[str | None, Query(max_length=100)] = None, limit: Annotated[int, Query(ge=1, le=100)] = 50, ready: bool | None = None) -> JSONResponse:
    svc = _service(runtime)
    rows = [p for p in _people(svc, ctx, _get(svc, ctx, flow_id)) if ready is None or p["ready"] is ready]
    start = 0
    if cursor:
        try:
            start = max(0, int(json.loads(base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4)))["o"]))
        except (ValueError, KeyError, TypeError, binascii.Error):
            raise ApiError(422, "invalid_cursor", "Invalid pagination cursor.") from None
    page = rows[start : start + limit]
    nxt = base64.urlsafe_b64encode(json.dumps({"o": start + limit}).encode()).decode().rstrip("=") if start + limit < len(rows) else None
    return _json({"people": [{k: p[k] for k in ("id", "name", "phone_hint", "ready", "blocked")} for p in page], "next_cursor": nxt})


@router.post("/{flow_id}/approve")
def approve(flow_id: uuid.UUID, ctx: OwnerStrong, runtime: RuntimeDep) -> JSONResponse:
    svc = _service(runtime)
    flow = _get(svc, ctx, flow_id)
    if flow.get("state") not in ("approved",) and not _people_ready(svc, ctx, flow):
        raise ApiError(409, "nobody_ready", "Nobody on the list is ready: each person needs an agreement and a number that may be called.")
    try:
        return _json(_flow_out(svc, ctx, svc.repo.approve(ctx.principal.token, ctx.tenant.id, flow_id)))
    except FlowRefused:
        raise ApiError(409, "not_approvable", "Add at least one question first.") from None


def _people_ready(svc: Any, ctx: TenantContext, flow: dict[str, Any]) -> bool:
    return any(p["ready"] for p in _people(svc, ctx, flow))


@router.post("/{flow_id}/run")
def run(flow_id: uuid.UUID, ctx: OwnerStrong, runtime: RuntimeDep) -> JSONResponse:
    svc = _service(runtime)
    if _get(svc, ctx, flow_id).get("state") != "approved":
        raise ApiError(409, "not_approved", "Approve the plan first.")
    raise ApiError(409, "outbound_off", "Calling is not switched on yet. You can practise, and save your list.")   # no dialer for chosen people is wired: nothing runs


@router.post("/{flow_id}/cancel")
def cancel(flow_id: uuid.UUID, ctx: OwnerStrong, runtime: RuntimeDep) -> JSONResponse:
    svc = _service(runtime)
    try:
        return _json(_flow_out(svc, ctx, svc.repo.cancel(ctx.principal.token, ctx.tenant.id, flow_id)))
    except FlowRefused:
        raise ApiError(409, "not_cancellable", "This plan can no longer be cancelled.") from None


@router.get("/{flow_id}/results")
def results(flow_id: uuid.UUID, ctx: OwnerAdmin, runtime: RuntimeDep) -> JSONResponse:
    svc = _service(runtime)
    people_rows = _people(svc, ctx, _get(svc, ctx, flow_id))
    res = [p.get("result") or {} for p in people_rows]
    totals = {
        "people": len(people_rows), "ready": sum(1 for p in people_rows if p["ready"]), "called": sum(1 for r in res if r.get("state") == "called"),
        "answered": sum(1 for r in res if r.get("reply")), "yes": sum(1 for r in res if r.get("reply") == "yes"), "no": sum(1 for r in res if r.get("reply") == "no"),
        "maybe": sum(1 for r in res if r.get("reply") == "maybe"), "no_answer": sum(1 for r in res if r.get("state") == "no_answer"), "messaged": 0, "not_ready": sum(1 for p in people_rows if not p["ready"]),
    }
    return _json({"totals": totals, "people": [{"person_id": p["id"], "name": p["name"], "phone_hint": p["phone_hint"], "state": (p.get("result") or {}).get("state") or "skipped" if not p["ready"] else (p.get("result") or {}).get("state") or "waiting",
                                                "reply": (p.get("result") or {}).get("reply"), "note": (p.get("result") or {}).get("note"), "blocked": p["blocked"]} for p in people_rows]})
