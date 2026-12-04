"""How the assistant talks to ME (docs/contracts/voice-styles.md section 1, setting B): GET/PUT /v1/tenants/{tenant_id}/me/assistant-style, any member, their own value only (one row a person; migration 20261231995800).
`value` is one of the seven style words, or null (back to the business default). NOTE: no `from __future__ import annotations` (request models are attached at registration time)."""

# ruff: noqa: E501

import uuid
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict

from app.auth.deps import AnyMember, Runtime, get_runtime
from app.errors import not_found
from app.how_speaks import styles
from app.rpc_base import RpcClient

router = APIRouter(prefix="/v1/tenants/{tenant_id}/me", tags=["ai-assistant"])
RuntimeDep = Annotated[Runtime, Depends(get_runtime)]
Style = Literal["friendly", "respectful", "quick", "professional", "calm_caring", "cheerful", "confident"]


class StyleIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    value: Style | None


class MeStyleRepository:
    def __init__(self, rest_url: str, anon_key: str, *, rpc: RpcClient | None = None) -> None:
        self._rpc = rpc or RpcClient(rest_url, anon_key, {})

    def get(self, token: str, tenant: uuid.UUID) -> str | None:
        out = self._rpc.call(token, "me_assistant_style_get", {"p_tenant_id": str(tenant)})
        return out if isinstance(out, str) else None

    def set(self, token: str, tenant: uuid.UUID, value: str | None) -> str | None:
        out = self._rpc.call(token, "me_assistant_style_set", {"p_tenant_id": str(tenant), "p_value": value})
        return out if isinstance(out, str) else None


def _repo(runtime: Runtime) -> Any:
    repo = getattr(runtime, "me_style", None)
    if repo is None:
        raise not_found()
    return repo


def _answer(value: str | None) -> dict[str, Any]:
    return {"value": value or "friendly", "saved": value is not None, "options": styles.options()}


@router.get("/assistant-style")
def get_style(ctx: AnyMember, runtime: RuntimeDep) -> dict[str, Any]:
    return _answer(_repo(runtime).get(ctx.principal.token, ctx.tenant.id))


@router.put("/assistant-style")
def put_style(body: StyleIn, ctx: AnyMember, runtime: RuntimeDep) -> dict[str, Any]:
    return _answer(_repo(runtime).set(ctx.principal.token, ctx.tenant.id, body.value))
