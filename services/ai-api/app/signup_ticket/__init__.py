"""The sign-up ticket (15 Dec 2026; migration 20261231998160). Supabase's own captcha is OFF (it also blocked the scheduler's password sign-in), so the check that a person is behind a sign-up lives here:

  POST /v1/public/signup-ticket {token, email, ip?}   -> 200 {ticket, expires_at}
                                                         200 {ok:false}                    a bad, used, expired or foreign-host Turnstile token
                                                         200 {ok:false, unreachable:true}  Cloudflare could not be asked (the web refuses the sign-up)
                                                         429                               too many checks from one address

The route checks the Turnstile token ITSELF (one single-use check), asks the database for a one-time ticket for that address with the server's own (scheduler) sign-in, and returns it. The web puts it in
the sign-up call (options.data.signup_ticket); a Supabase "Before User Created" hook refuses an e-mail sign-up without a valid ticket. Nothing here logs a token, a ticket or an address."""

# ruff: noqa: E501

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from app.auth.deps import Runtime, get_runtime
from app.errors import ApiError
from app.hardening.clientip import request_address
from app.rpc_base import RpcClient

logger = logging.getLogger("app.signup_ticket")
RuntimeDep = Annotated[Runtime, Depends(get_runtime)]
public_router = APIRouter(prefix="/v1/public", tags=["signup"])


class TicketIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    token: str = Field(min_length=1, max_length=4096)
    email: str = Field(min_length=5, max_length=254)
    ip: str | None = Field(default=None, max_length=64)


class SignupTicketService:
    def __init__(self, rpc: RpcClient, server_token: Callable[[], str]) -> None:
        self._rpc, self._token = rpc, server_token

    def issue(self, email: str) -> dict[str, Any]:
        return self._rpc.object(self._token(), "signup_ticket_issue", {"p_email": email})


@public_router.post("/signup-ticket")
def signup_ticket(body: TicketIn, request: Request, runtime: RuntimeDep) -> JSONResponse:
    service = getattr(runtime, "signup_ticket", None)
    dpdp = getattr(runtime, "dpdp", None)
    if service is None or dpdp is None:
        raise ApiError(503, "signup_ticket_unavailable", "This is not available right now.")
    key = "ticket:" + (body.ip or request_address(request))
    if not dpdp.by_check.allow(key):
        raise ApiError(429, "rate_limited", "Too many requests. Please try again a little later.", retry_after=int(dpdp.by_check.retry_after(key)))
    check = getattr(dpdp.checker, "check", None)
    outcome = check(body.token, body.ip) if check is not None else ("ok" if dpdp.checker.ok(body.token, body.ip) else "bad")
    if outcome == "unreachable":
        return JSONResponse({"ok": False, "unreachable": True}, headers={"Cache-Control": "no-store"})
    if outcome != "ok":
        return JSONResponse({"ok": False}, headers={"Cache-Control": "no-store"})
    try:
        made = service.issue(body.email.strip().lower())
    except Exception as exc:  # noqa: BLE001 - a refusal of the database (a malformed address) or an outage must not leak anything
        logger.warning("signup ticket could not be issued: %s", exc.__class__.__name__)
        return JSONResponse({"ok": False}, headers={"Cache-Control": "no-store"})
    return JSONResponse({"ticket": made["ticket"], "expires_at": made["expires_at"]}, headers={"Cache-Control": "no-store"})
