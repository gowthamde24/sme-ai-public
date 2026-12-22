"""The plan card of "New team member" and Start (docs/contracts/jobs-plan.md). All under /v1/tenants/{t}/jobs; 404 while JOBS is off (after the workspace door).

  POST  /jobs/plan                     Owner, Admin: {text, language} | {kind, language} | {template_id, language} -> the Plan. Starts nothing. A sentence that was not understood is a 200 with the blocker `unclear_who`.
                                       {as: "whatsapp", plan_id} is refused (409 job_not_set_up): sending a list a WhatsApp from a card has nothing behind it, and no card offers it (`alternatives` is always empty).
  PATCH /jobs/plan/{id}                Owner, Admin: {search: {area?, results?, fit_bar?}} -> the Plan (a Lead Finder card only)
  POST  /jobs/plan/{id}/start          Owner, Admin: -> {job_id}, or 409 approval_needed {approval {id, kind}} (app/jobs/plans.py says what each kind does)
  POST  /jobs/plan/{id}/test-call      Owner only, like "Place a test call": the phone in the caller's own profile, never another number -> {placed, minutes_used}; 409 quiet_hours | test_not_available
  POST  /jobs/plan/{id}/test-message   Owner only: 409 test_not_available (nothing in the platform sends a test message to a person's own phone yet)
  POST  /jobs                          Owner, Admin: {kind}: a suggested job in one tap; the same answers as /start
  GET   /jobs/suggestions              Owner, Admin: {items, heading: null}

NOTE: no `from __future__ import annotations` here (request models are attached at registration time). Registered BEFORE app/jobs/detail_routes.py: a word path must win over `/{job_id}`."""

# ruff: noqa: E501

import uuid
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.auth.deps import OwnerOrAdmin, Runtime, TenantContext, get_runtime, require_tenant_role
from app.crm.models import parse_uuid
from app.errors import ApiError, not_found
from app.jobs import catalogue, listing, plans, templates
from app.jobs.describe_routes import read_sentence
from app.jobs.routes import JobsDep
from app.tenancy.models import Role

router = APIRouter(prefix="/v1/tenants/{tenant_id}/jobs", tags=["jobs"])   # JOBS is checked by the `jobs` parameter AFTER the role (a read-only workspace is refused first)
RuntimeDep = Annotated[Runtime, Depends(get_runtime)]
OwnerOnly = Annotated[TenantContext, Depends(require_tenant_role(Role.OWNER))]
Language = Literal["en", "te", "hi", "kn"]
Kind = Literal["speed_to_lead", "answer_calls", "followups", "store_visits", "offers", "researcher"]


class PlanIn(BaseModel):
    """Exactly one of `text`, `kind`, `template_id`, or `as` with `plan_id`."""

    model_config = ConfigDict(extra="forbid", populate_by_name=True)
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=500)] | None = None
    kind: str | None = Field(default=None, max_length=40)
    template_id: Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]{0,79}$")] | None = None
    as_: Literal["whatsapp"] | None = Field(default=None, alias="as")
    plan_id: str | None = Field(default=None, max_length=80)
    language: Language = "en"

    @model_validator(mode="after")
    def _one(self) -> "PlanIn":
        if sum(v is not None for v in (self.text, self.kind, self.template_id, self.as_)) != 1 or (self.as_ is not None) != (self.plan_id is not None):
            raise ValueError("give a sentence, a kind, a template, or a plan to change")
        return self


class SearchIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    area: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=plans.AREA_MAX)] | None = None
    results: Literal[5, 10, 20] | None = None
    fit_bar: Literal[60, 70, 80, 90] | None = None

    @model_validator(mode="after")
    def _something(self) -> "SearchIn":
        if self.area is None and self.results is None and self.fit_bar is None:
            raise ValueError("say what changes")
        return self


class PlanPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    search: SearchIn


class StartIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: str = Field(max_length=40)


class StartedOut(BaseModel):
    model_config = ConfigDict(extra="forbid")
    job_id: uuid.UUID


class TestedOut(BaseModel):
    model_config = ConfigDict(extra="forbid")
    placed: bool
    minutes_used: int


def _ready(jobs: Any) -> None:
    if jobs.plans is None:
        raise ApiError(503, "jobs_unavailable", "Jobs are not available on this system.")


def _kind(kind: str) -> str:
    if kind not in listing.KINDS:
        raise ApiError(422, "job_unknown_kind", "This kind of job does not exist.")
    return kind


def _env(runtime: Runtime, ctx: TenantContext) -> catalogue.Env:
    return catalogue.Env(runtime=runtime, ctx=ctx)


def _card(plan_id: str, runtime: Runtime, ctx: TenantContext, jobs: Any) -> plans.Card:
    _ready(jobs)
    parsed = parse_uuid(plan_id)
    if parsed is None:
        raise not_found()
    token, tenant_id = ctx.principal.token, ctx.tenant.id
    return plans.card_of(jobs.plans.get(token, tenant_id, parsed), plans.pack_of(runtime, jobs, token, tenant_id))


def _item(runtime: Runtime, ctx: TenantContext) -> str | None:
    return templates.first_item_name(runtime.catalogue, ctx.principal.token, ctx.tenant.id)


@router.post("/plan")
def make_plan(body: PlanIn, ctx: OwnerOrAdmin, runtime: RuntimeDep, jobs: JobsDep) -> dict[str, Any]:
    _ready(jobs)
    token, tenant_id = ctx.principal.token, ctx.tenant.id
    if body.as_ is not None:
        _card(str(body.plan_id), runtime, ctx, jobs)   # a card that is not there, or has expired, says that first
        raise ApiError(409, "job_not_set_up", "Sending these people a WhatsApp from a plan is not available yet.")
    pack = plans.pack_of(runtime, jobs, token, tenant_id)
    env = _env(runtime, ctx)
    said: str | None = None
    if body.text is not None:
        draft = read_sentence(runtime, ctx, jobs, body.text)
        if not draft["understood"]:
            return plans.unclear()
        said, template = body.text, next((t for t in plans.shown(pack, jobs) if t.id == draft["template_id"]), None)
        if template is None and draft["kind"] in listing.KINDS:   # the helper is clear and this business type has no idea of it
            card = plans.new_card(env, jobs, kind=draft["kind"], template=None, language=body.language, said=said)
            return plans.build(env, jobs, card, item=_item(runtime, ctx))
    elif body.template_id is not None:
        template = next((t for t in plans.shown(pack, jobs) if t.id == body.template_id), None)
    else:
        kind = _kind(str(body.kind))
        card = plans.new_card(env, jobs, kind=kind, template=plans.template_of_kind(pack, jobs, kind), language=body.language)
        return plans.build(env, jobs, card, item=_item(runtime, ctx))
    if template is None or template.kind not in listing.KINDS:   # an idea of kind `custom` (an order is ready, a payment is due) has no job behind it: said plainly, never a pretend card
        raise plans.unknown_template()
    card = plans.new_card(env, jobs, kind=template.kind, template=template, language=body.language, said=said)
    return plans.build(env, jobs, card, item=_item(runtime, ctx))


@router.get("/plan/{plan_id}")
def read_plan(plan_id: str, ctx: OwnerOrAdmin, runtime: RuntimeDep, jobs: JobsDep) -> dict[str, Any]:
    """The same card again while it lasts (30 minutes): the page where the Owner gives the OK is filled in from it."""
    return plans.build(_env(runtime, ctx), jobs, _card(plan_id, runtime, ctx, jobs), item=_item(runtime, ctx))


@router.patch("/plan/{plan_id}")
def change_plan(plan_id: str, body: PlanPatch, ctx: OwnerOrAdmin, runtime: RuntimeDep, jobs: JobsDep) -> dict[str, Any]:
    card = _card(plan_id, runtime, ctx, jobs)
    if card.kind != "researcher":
        raise ApiError(422, "setting_invalid", "That choice is not one of the options.", extra={"fields": ["search"]})
    token, tenant_id = ctx.principal.token, ctx.tenant.id
    row = jobs.plans.search_set(token, tenant_id, card.id, area=body.search.area, results=body.search.results, fit_bar=body.search.fit_bar)
    return plans.build(_env(runtime, ctx), jobs, plans.card_of(row, plans.pack_of(runtime, jobs, token, tenant_id)), item=None)


@router.post("/plan/{plan_id}/start", response_model=StartedOut)
def start_plan(plan_id: str, ctx: OwnerOrAdmin, runtime: RuntimeDep, jobs: JobsDep) -> StartedOut:
    card = _card(plan_id, runtime, ctx, jobs)
    jobs.plans.mark_started(ctx.principal.token, ctx.tenant.id, card.id)
    return StartedOut(job_id=plans.start(_env(runtime, ctx), jobs, card))


@router.post("/plan/{plan_id}/test-call", response_model=TestedOut)
def test_plan_call(plan_id: str, ctx: OwnerOnly, runtime: RuntimeDep, jobs: JobsDep) -> TestedOut:
    card = _card(plan_id, runtime, ctx, jobs)
    return TestedOut(placed=True, minutes_used=plans.test_call(_env(runtime, ctx), jobs, card))


@router.post("/plan/{plan_id}/test-message", response_model=TestedOut)
def test_plan_message(plan_id: str, ctx: OwnerOnly, runtime: RuntimeDep, jobs: JobsDep) -> TestedOut:
    _card(plan_id, runtime, ctx, jobs)
    raise plans.test_not_available()


@router.post("", response_model=StartedOut)
def start_job(body: StartIn, ctx: OwnerOrAdmin, runtime: RuntimeDep, jobs: JobsDep) -> StartedOut:
    """A suggested job in one tap: a card is made and started at once, so it passes the same checks."""
    _ready(jobs)
    kind = _kind(body.kind)
    pack = plans.pack_of(runtime, jobs, ctx.principal.token, ctx.tenant.id)
    env = _env(runtime, ctx)
    draft = plans.waiting_offer(env) if kind == "offers" else None
    if draft is not None:
        raise plans.approval_needed(draft, "offer")
    card = plans.new_card(env, jobs, kind=kind, template=plans.template_of_kind(pack, jobs, kind), language="en")
    jobs.plans.mark_started(ctx.principal.token, ctx.tenant.id, card.id)
    return StartedOut(job_id=plans.start(env, jobs, card))


@router.get("/suggestions")
def get_suggestions(ctx: OwnerOrAdmin, runtime: RuntimeDep, jobs: JobsDep, language: Annotated[Language, Query()] = "en") -> dict[str, Any]:
    _ready(jobs)
    pack = plans.pack_of(runtime, jobs, ctx.principal.token, ctx.tenant.id)
    return {"items": plans.suggestions(_env(runtime, ctx), jobs, pack, language=language, item=_item(runtime, ctx)), "heading": None}
