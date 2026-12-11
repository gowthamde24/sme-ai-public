"""/v1/tenants/{t}/support/help: the "Get help" ticket (docs/contracts/help-tickets.md). Owner or Admin. Off unless HELP_TICKETS=on (then every route answers 404).

The words go to the queue staff already work from; our answers are read here. Nothing is e-mailed or messaged. The database is the authority on who may, whose ticket it is and the limits; it never returns an
internal note or a staff member. Words that show an ID or card number or a health word are refused and never echoed. Nothing typed is logged.
NOTE: no `from __future__ import annotations` here (FastAPI reads the endpoint signatures at registration)."""

# ruff: noqa: E501

import uuid
from typing import Annotated, Any, Literal, Protocol

import httpx
from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, StringConstraints

from app.auth.deps import Runtime, TenantContext, get_runtime, require_tenant_role
from app.crm.models import parse_uuid
from app.developer_api.live import sensitive_fields
from app.errors import ApiError, not_found
from app.rpc_base import RpcClient
from app.tenancy.models import Role

router = APIRouter(prefix="/v1/tenants/{tenant_id}/support", tags=["support"])
RuntimeDep = Annotated[Runtime, Depends(get_runtime)]
Manager = Annotated[TenantContext, Depends(require_tenant_role(Role.OWNER, Role.ADMIN))]
Words = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]


class HelpIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    topic: Literal["calls", "messages", "billing", "setup", "other"]
    message: Words


class HelpMessageIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    message: Words


class HelpRepository(Protocol):
    def create(self, token: str, tenant_id: uuid.UUID, topic: str, message: str) -> dict[str, Any]: ...
    def add(self, token: str, tenant_id: uuid.UUID, ticket_id: uuid.UUID, message: str) -> dict[str, Any]: ...
    def list(self, token: str, tenant_id: uuid.UUID) -> list[dict[str, Any]]: ...
    def get(self, token: str, tenant_id: uuid.UUID, ticket_id: uuid.UUID) -> dict[str, Any]: ...


class PostgrestHelpRepository:
    """The four functions of migration 20261231997960, each with the PERSON's token."""

    def __init__(self, rest_url: str, anon_key: str, *, client: httpx.Client | None = None) -> None:
        self._rpc = RpcClient(rest_url, anon_key, client=client)

    def create(self, token: str, tenant_id: uuid.UUID, topic: str, message: str) -> dict[str, Any]:
        return self._rpc.object(token, "help_ticket_create", {"p_tenant_id": str(tenant_id), "p_topic": topic, "p_message": message})

    def add(self, token: str, tenant_id: uuid.UUID, ticket_id: uuid.UUID, message: str) -> dict[str, Any]:
        return self._rpc.object(token, "help_ticket_message", {"p_tenant_id": str(tenant_id), "p_ticket_id": str(ticket_id), "p_message": message})

    def list(self, token: str, tenant_id: uuid.UUID) -> list[dict[str, Any]]:
        return self._rpc.array(token, "help_tickets_list", {"p_tenant_id": str(tenant_id)})

    def get(self, token: str, tenant_id: uuid.UUID, ticket_id: uuid.UUID) -> dict[str, Any]:
        return self._rpc.object(token, "help_ticket_get", {"p_tenant_id": str(tenant_id), "p_ticket_id": str(ticket_id)})


def _repo(runtime: Runtime) -> HelpRepository:
    repo = getattr(runtime, "help_tickets", None)
    if repo is None:   # HELP_TICKETS=off: as if it were not there
        raise not_found()
    return repo  # type: ignore[no-any-return]


def _ticket_id(raw: str) -> uuid.UUID:
    parsed = parse_uuid(raw)
    if parsed is None:
        raise not_found()
    return parsed


def _plain(message: str) -> str:
    if sensitive_fields({"notes": message}):
        raise ApiError(422, "sensitive_field_refused", "Please leave out ID numbers, card numbers and health details. Say what you need in plain words.", extra={"fields": ["message"]})
    return message


def _ticket(got: dict[str, Any]) -> dict[str, Any]:
    """The database's answer as ours: the ticket, or the refusal it names."""
    status = got.get("status")
    if status in ("created", "added", "ok") and isinstance(got.get("ticket"), dict):
        return {"ticket": got["ticket"]}
    if status == "not_found":
        raise not_found()
    if status == "closed":
        raise ApiError(409, "help_closed", "This request is closed. Start a new one.")
    if status == "rate":
        raise ApiError(429, "rate_limited", "You have written many times in the last hour. We have your messages: please wait a little.", retry_after=3600)
    if status == "too_many":
        raise ApiError(409, "too_many_open", "You have ten open requests. Write on one of them instead.")
    raise ApiError(503, "support_requests_unavailable", "We could not take your request just now. Please try again in a minute.", retry_after=60)


@router.post("/help", status_code=201)
def ask_for_help(body: HelpIn, ctx: Manager, runtime: RuntimeDep) -> dict[str, Any]:
    """Write to Stack19's team about a problem."""
    repo = _repo(runtime)
    return _ticket(repo.create(ctx.principal.token, ctx.tenant.id, body.topic, _plain(body.message)))


@router.get("/help")
def list_help(ctx: Manager, runtime: RuntimeDep) -> dict[str, Any]:
    """The workspace's help requests, the one last written on first."""
    return {"items": _repo(runtime).list(ctx.principal.token, ctx.tenant.id)}


@router.get("/help/{ticket_id}")
def read_help(ticket_id: str, ctx: Manager, runtime: RuntimeDep) -> dict[str, Any]:
    """One help request with its messages."""
    repo = _repo(runtime)
    return _ticket(repo.get(ctx.principal.token, ctx.tenant.id, _ticket_id(ticket_id)))


@router.post("/help/{ticket_id}/messages", status_code=201)
def add_help_message(ticket_id: str, body: HelpMessageIn, ctx: Manager, runtime: RuntimeDep) -> dict[str, Any]:
    """Write again on a help request that is not closed."""
    repo = _repo(runtime)
    return _ticket(repo.add(ctx.principal.token, ctx.tenant.id, _ticket_id(ticket_id), _plain(body.message)))
