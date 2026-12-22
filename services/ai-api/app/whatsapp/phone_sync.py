"""Coexistence: the two requests Meta wants within 24 hours of connecting a number that stays in the WhatsApp Business app (docs/contracts/whatsapp-coexistence.md): the phone's contacts, then its chats.

We ask so that the number is not taken off again. We do NOT want the answer: Meta's `history` and `smb_app_state_sync` notifications are not subscribed to, and the webhook drops them if they come.

Meta takes each request ONCE per onboarding, so the database decides (migration 20261231998700): `scheduler_wa_sync_claim` hands out one request and writes down that it is being made BEFORE Meta is asked;
`scheduler_wa_sync_done` writes down Meta's answer. A request with an answer is never made again. A request that was handed out and has no answer (this process died, Meta's answer got lost) MAY have been taken and
is not made again either. Only a request Meta itself refused, or that never left us, is made again, later and later, until 23 hours after connecting.

Runs right after Connect (the API) and on every tick (the worker). Nothing here logs a number, an id or a token: only which of the two requests, and Meta's codes."""

# ruff: noqa: E501

from __future__ import annotations

import logging
import re
import time
from collections.abc import Callable
from typing import Any, Protocol

from app.config import Settings
from app.tenancy.repository import UpstreamError
from app.whatsapp.graph import GraphClient, GraphResult

logger = logging.getLogger("app.whatsapp.phone_sync")

SYNC_TYPES = {"contacts": "smb_app_state_sync", "history": "history"}
NOT_SHARED = 2593109   # the shop did not share its chats: a normal answer, and we do not want them
MAX_PER_PASS = 20
_REQUEST_ID = re.compile(r"[A-Za-z0-9_.:=/+-]{1,200}")


class Rpc(Protocol):
    def call(self, token: str, function: str, args: dict[str, Any]) -> Any: ...


class Graph(Protocol):
    def sync_app_data(self, phone_number_id: str, token: str, sync_type: str) -> GraphResult: ...


class Tokens(Protocol):
    def get(self, ref: str) -> str | None: ...


class PhoneSync:
    def __init__(self, graph: Graph, tokens: Tokens, rpc: Rpc, *, sleep: Callable[[float], None] = time.sleep) -> None:
        self._graph, self._tokens, self._rpc, self._sleep = graph, tokens, rpc, sleep

    def run(self, token: str, tenant_id: str | None = None) -> int:
        """Make the requests that are due (of one business, or of all). One is handed out at a time, so a stop here leaves at most one without an answer. Returns how many Meta settled."""
        settled = 0
        for _ in range(MAX_PER_PASS):
            claim = self._rpc.call(token, "scheduler_wa_sync_claim", {"p_tenant_id": tenant_id})
            if not isinstance(claim, dict):
                break
            settled += self._ask(token, claim)
        return settled

    def _ask(self, token: str, claim: dict[str, Any]) -> bool:
        step = str(claim["step"])
        access = self._tokens.get(str(claim.get("token_ref") or ""))
        if access is None:
            logger.warning("phone sync: no token for an account, %s not asked for yet", step)
            self._done(token, claim, "refused", None)
            return False
        result = self._graph.sync_app_data(str(claim["phone_number_id"]), access, SYNC_TYPES[step])
        if result.unknown:
            logger.error("phone sync: no answer to the %s request (http=%s); it may have been taken, so it is not made again", step, result.status)
            return False
        if result.ok:
            request_id = result.body.get("request_id")
            self._done(token, claim, "accepted", request_id if isinstance(request_id, str) and _REQUEST_ID.fullmatch(request_id) else None)
        elif result.error_code == NOT_SHARED:
            self._done(token, claim, "not_shared", None)
        else:
            logger.warning("phone sync: Meta did not take the %s request: http=%s code=%s", step, result.status, result.error_code or "-")
            self._done(token, claim, "refused", None)
            return False
        logger.info("phone sync: the %s request is settled", step)
        return True

    def _done(self, token: str, claim: dict[str, Any], outcome: str, request_id: str | None) -> None:
        args = {"p_tenant_id": claim["tenant_id"], "p_step": claim["step"], "p_asked_at": claim["asked_at"], "p_outcome": outcome, "p_request_id": request_id}
        for wait in (0.5, 2.0, None):   # Meta has answered: the answer is worth a few tries (the same answer twice changes nothing)
            try:
                self._rpc.call(token, "scheduler_wa_sync_done", args)
                return
            except UpstreamError:
                if wait is None:
                    logger.error("phone sync: the answer to the %s request (%s) could not be saved; it is not made again", claim["step"], outcome)
                    raise
                self._sleep(wait)


def build_phone_sync(settings: Settings, rest_url: str, anon_key: str, *, graph: Graph | None = None, tokens: Tokens | None = None, rpc: Rpc | None = None) -> PhoneSync | None:
    """None while WHATSAPP_COEXISTENCE is off (the default)."""
    if not settings.whatsapp_coexistence:
        return None
    from app.rpc_base import RpcClient
    from app.whatsapp.factory import token_resolver

    return PhoneSync(graph or GraphClient(settings.whatsapp_api_base, settings.whatsapp_graph_version), tokens or token_resolver(settings), rpc or RpcClient(rest_url, anon_key, {}))
