# ruff: noqa: E501
"""The "assistant is away" reply under /v1/tenants/{tenant_id}/ai-assistant (docs/contracts/away-reply.md):

  GET /away-reply    any member   -> {enabled, texts, defaults, changed_at, sent_today, daily_limit}
  PUT /away-reply    Owner + second factor   {enabled: bool, texts: {<language>: <text up to 500 characters>}}   (an Owner's change is audited)

OFF unless the Owner switches it on. `texts` are the Owner's own words per language; a language left out uses the built-in sentence in `defaults` (English when there is none)."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field, StrictBool, field_validator

from app.auth.deps import Runtime, TenantContext, get_runtime, require_tenant_role
from app.awayreply.repository import AwayReplyRepository
from app.awayreply.texts import DEFAULTS, LANGUAGES, MAX_CHARS
from app.errors import ApiError
from app.tenancy.models import Role

router = APIRouter(prefix="/v1/tenants/{tenant_id}/ai-assistant", tags=["away-reply"])
RuntimeDep = Annotated[Runtime, Depends(get_runtime)]
AnyMember = Annotated[TenantContext, Depends(require_tenant_role())]
OwnerStrong = Annotated[TenantContext, Depends(require_tenant_role(Role.OWNER, strong=True))]


class AwayReplyIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enabled: StrictBool
    texts: dict[str, Annotated[str, Field(min_length=1, max_length=MAX_CHARS)]] = Field(default_factory=dict)

    @field_validator("texts")
    @classmethod
    def _languages(cls, value: dict[str, str]) -> dict[str, str]:
        bad = [k for k in value if k not in LANGUAGES]
        if bad:
            raise ValueError("an unknown language")
        return {k: v.strip() for k, v in value.items()}


def _repo(runtime: Runtime) -> AwayReplyRepository:
    if runtime.away_reply is None:
        raise ApiError(503, "away_reply_unavailable", "This is not available on this system.")
    return runtime.away_reply  # type: ignore[no-any-return]


def _out(row: dict[str, Any]) -> dict[str, Any]:
    return {**row, "defaults": dict(DEFAULTS)}


@router.get("/away-reply")
def get_away_reply(ctx: AnyMember, runtime: RuntimeDep) -> dict[str, Any]:
    return _out(_repo(runtime).get(ctx.principal.token, ctx.tenant.id))


@router.put("/away-reply")
def put_away_reply(body: AwayReplyIn, ctx: OwnerStrong, runtime: RuntimeDep) -> dict[str, Any]:
    return _out(_repo(runtime).set(ctx.principal.token, ctx.tenant.id, body.enabled, body.texts))
