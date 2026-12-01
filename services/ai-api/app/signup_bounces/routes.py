"""POST /v1/webhooks/resend: the mail provider's events (docs/contracts/signup-bounces.md). Believed through the Svix signature over the raw body and nothing else; 404 while SIGNUP_BOUNCES is off.
NOTE: no `from __future__ import annotations` (request objects are attached at registration time)."""

# ruff: noqa: E501

import logging

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from app.connectors.webhooks import _body, _connectors, _headers, _token
from app.errors import ApiError, not_found
from app.signup_bounces.svix import SignatureRejected
from app.tenancy.repository import RepositoryError

logger = logging.getLogger("app.signup_bounces")
router = APIRouter(prefix="/v1/webhooks", tags=["webhooks"])


@router.post("/resend")
async def resend(request: Request) -> JSONResponse:
    runtime = getattr(request.app.state, "runtime", None)
    service = getattr(runtime, "signup_bounces", None)
    if service is None:
        raise not_found()
    raw = await _body(request)
    try:
        counted = service.receive(lambda: _token(_connectors(request)), await _headers(request), raw)
    except SignatureRejected:
        logger.warning("mail webhook: signature refused")
        raise ApiError(401, "signature_invalid", "Not authorised.") from None
    except ValueError:
        raise ApiError(400, "payload_invalid", "Not understood.") from None
    except RepositoryError:
        raise ApiError(503, "webhooks_unavailable", "Not available right now.") from None   # OUR side failed: the provider may send it again
    return JSONResponse({"ok": True, "stored": counted})
