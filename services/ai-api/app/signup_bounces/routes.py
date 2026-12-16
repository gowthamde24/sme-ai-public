"""POST /v1/webhooks/resend: the mail provider's events (docs/contracts/signup-bounces.md). Believed through the Svix signature over the raw body and nothing else; 404 while SIGNUP_BOUNCES is off.
NOTE: no `from __future__ import annotations` (request objects are attached at registration time)."""

# ruff: noqa: E501

import json
import logging
import re
from typing import Annotated

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, StringConstraints

from app.connectors.webhooks import _body, _headers
from app.errors import ApiError, not_found
from app.hardening.clientip import client_ip
from app.integrations.ratelimit import SlidingWindow
from app.signup_bounces.service import AccountUnavailable
from app.signup_bounces.svix import SignatureRejected
from app.tenancy.repository import RepositoryError

logger = logging.getLogger("app.signup_bounces")
router = APIRouter(prefix="/v1/webhooks", tags=["webhooks"])
public_router = APIRouter(prefix="/v1/signup", tags=["signup"])
_PER_ADDRESS = SlidingWindow(5, 3600.0)   # 5 an hour per address (the per-minute rule per caller is in app/hardening/ratelimit.py)
_PER_IP = SlidingWindow(20, 3600.0)   # 20 an hour per caller address. Both windows are kept IN THIS PROCESS (no shared store exists for public routes): with N API instances the real allowance is up to N times these.
_ADDRESS = re.compile(r"^[^@\s]{1,64}@[^@\s]{1,255}$")


class EmailDeliveryIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=320)]


def _is_received_mail(raw: bytes) -> bool:
    """Only to choose the handler: each handler checks the signature itself before it believes anything."""
    try:
        event = json.loads(raw or b"null")
    except ValueError:
        return False
    return isinstance(event, dict) and event.get("type") == "email.received"


@router.post("/resend")
async def resend(request: Request) -> JSONResponse:
    """ONE Resend webhook for the whole account (the plan allows one; 16 Dec 2026): `email.received` goes to the lead e-mail door (same signing secret in LEAD_RESEND_WEBHOOK_SECRET), every other event is the sign-up mail's
    bounce, complaint, delivered or delayed. One request is one event, so a lead mail that cannot be fetched (502, Resend sends it again) never touches the bounce events."""
    runtime = getattr(request.app.state, "runtime", None)
    raw = await _body(request)
    if _is_received_mail(raw):
        leads = getattr(runtime, "lead_sources", None)
        if leads is None:
            return JSONResponse({"ok": True, "stored": 0, "ignored": "lead_mail_off"})   # nothing to retry: the lead door is not switched on here
        headers = await _headers(request)
        try:
            payload: object = json.loads(raw)
        except ValueError:
            payload = None
        status = leads.receive_resend(raw, headers.get("svix-id"), headers.get("svix-timestamp"), headers.get("svix-signature"), payload)
        return JSONResponse({"status": status}, status_code=202)
    service = getattr(runtime, "signup_bounces", None)
    if service is None:
        raise not_found()
    try:
        counted = service.receive(service.account_token, await _headers(request), raw)
    except SignatureRejected:
        logger.warning("mail webhook: signature refused")
        raise ApiError(401, "signature_invalid", "Not authorised.") from None
    except AccountUnavailable:
        raise ApiError(503, "webhooks_unavailable", "Not available right now.") from None   # OUR side: the provider may send it again
    except ValueError:
        raise ApiError(400, "payload_invalid", "Not understood.") from None
    except RepositoryError:
        raise ApiError(503, "webhooks_unavailable", "Not available right now.") from None   # OUR side failed: the provider may send it again
    return JSONResponse({"ok": True, "stored": counted})


@public_router.post("/email-delivery")
async def email_delivery(body: EmailDeliveryIn, request: Request) -> JSONResponse:
    """The check-your-e-mail page has no session yet: one word about the sign-up confirmation mail of THIS address (never the address back). 404 while SIGNUP_BOUNCES is off."""
    runtime = getattr(request.app.state, "runtime", None)
    service = getattr(runtime, "signup_bounces", None)
    if service is None:
        raise not_found()
    if not _ADDRESS.match(body.email):
        raise ApiError(422, "validation_error", "That does not look like an e-mail address.")
    ip = client_ip(request.scope, getattr(request.app.state, "trusted_proxy_hops", 0))
    if (ip != "unknown" and not _PER_IP.allow(ip)) or not _PER_ADDRESS.allow(service.email_hash(body.email)):
        raise ApiError(429, "rate_limited", "Please wait a while before asking again.")
    try:
        token = service.account_token()
    except AccountUnavailable:
        raise ApiError(503, "webhooks_unavailable", "Not available right now.") from None
    state = service.delivery_state(token, body.email)
    return JSONResponse({"email_delivery": "bounced" if state == "blocked" else state})   # the page needs four words; "blocked" (an earlier hard bounce) would tell a stranger more than the page needs
