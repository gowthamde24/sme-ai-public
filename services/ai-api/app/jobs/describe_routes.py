"""POST /v1/tenants/{t}/jobs/describe (Owner, Admin; behind JOBS): docs/contracts/jobs-describe.md. The sentence is data, a draft comes back, nothing is created.

NOTE: no `from __future__ import annotations` here (request models are attached at registration time)."""

# ruff: noqa: E501

import logging
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, StringConstraints

from app.assistant.routes import _refusal
from app.auth.deps import OwnerOrAdmin, Runtime, get_runtime
from app.errors import ApiError
from app.jobs import packdata, templates
from app.jobs.describe import (
    DAILY_LIMIT,
    FEATURE,
    MAX_TEXT,
    Describer,
    DescribeRefused,
    catalogue_facts,
)
from app.jobs.plain_words import kind_of
from app.jobs.routes import JobsDep

logger = logging.getLogger("app.jobs.describe")
router = APIRouter(prefix="/v1/tenants/{tenant_id}/jobs", tags=["jobs"])   # JOBS is checked by the `jobs` parameter AFTER the role (a read-only workspace is refused first)
RuntimeDep = Annotated[Runtime, Depends(get_runtime)]


class DescribeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=MAX_TEXT)]
    language: Literal["en", "te", "hi", "kn"] = "en"
    source: Literal["typed", "voice"] = "typed"


class FieldOut(BaseModel):
    model_config = ConfigDict(extra="forbid")
    key: str
    value: str | bool
    words: str


class DescribeOut(BaseModel):
    model_config = ConfigDict(extra="forbid")
    understood: bool
    template_id: str | None
    kind: str | None
    goal: str | None
    fields: list[FieldOut]
    unclear: list[str]
    nearest: list[str]
    unclear_words: str | None = None   # one neutral line when the model left something open


def read_sentence(runtime: Runtime, ctx: Any, jobs: Any, text: str) -> dict[str, Any]:
    """The owner's sentence as a draft (one model call, 30 a day, never stored): what POST /jobs/describe and POST /jobs/plan both ask."""
    if runtime.packs is None:
        raise ApiError(503, "packs_unavailable", "Business types are not available on this system.")
    token, tenant_id = ctx.principal.token, ctx.tenant.id
    row = runtime.packs.workspace_pack(token, tenant_id)
    own = packdata.for_pack(str(row["pack_id"]), jobs.directory)
    shown = templates.pack_jobs_out(own, get_paid=jobs.get_paid).templates if own is not None else []
    later = bool(jobs.qualification)   # the 1 and 5 minute choices are offered only with QUALIFICATION on
    items, kinds = catalogue_facts(list(shown), later=later)
    cap_rpc = getattr(runtime, "daily_cap", None)

    def cap(tok: str, tid: Any) -> bool:
        if cap_rpc is None:
            return True
        return bool(cap_rpc(tok, tid, FEATURE, DAILY_LIMIT))

    plain = kind_of(text)   # the safety net under the model: the plain ways of saying each helper (app/jobs/plain_words.py)
    by_words: dict[str, Any] = {"understood": True, "template_id": next((i["id"] for i in items if i["kind"] == plain), None), "kind": plain, "goal": next((i["goal"] for i in items if i["kind"] == plain), None), "fields": [], "unclear": [], "nearest": []}
    try:
        draft = Describer(runtime, cap, _refusal).describe(token, tenant_id, text, items, kinds, later=later)
        return by_words if plain is not None and not draft["understood"] else draft
    except DescribeRefused as refused:
        if plain is not None:   # no model today, or it failed: a plain sentence is still understood
            logger.info("describe_by_words reason=%s", refused.reason)
            return by_words
        if refused.reason == "ai_limit":
            raise ApiError(429, "ai_limit", "That is enough describing for today. Try again tomorrow.", extra={"reason": "ai_limit"}) from None
        raise ApiError(503, "describe_unavailable", "We could not read that just now. Please try again.") from None


@router.post("/describe", response_model=DescribeOut)
def describe(body: DescribeIn, ctx: OwnerOrAdmin, runtime: RuntimeDep, jobs: JobsDep) -> dict[str, Any]:
    draft = read_sentence(runtime, ctx, jobs, body.text)
    if draft["understood"] and draft["template_id"] is None:   # this answer names an idea: without one it is the honest "not understood"
        draft = {**draft, "understood": False, "kind": None, "goal": None, "fields": [], "unclear": []}
    if draft["unclear"]:
        draft["unclear_words"] = "A few things were not clear from what you said: " + ", ".join(k.replace("_", " ") for k in draft["unclear"]) + ". Please choose them yourself."
    return draft
