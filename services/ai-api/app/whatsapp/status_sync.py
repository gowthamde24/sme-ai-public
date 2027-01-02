"""WhatsApp's decision on our templates, read by the worker (planner, 20 Nov 2026; Customer Zero code list item 3, part 2).

Right after "Connect WhatsApp" the catalogue is sent to the shop's account for review. Meta answers in minutes to a day, and nothing told us: a template stayed `submitted` until somebody pressed "Check WhatsApp's answer".
Now, every few minutes, the worker asks the database which connected accounts still have submitted templates (`scheduler_wa_templates_due`), asks Meta for the status of that account's templates (the same call as the
button) and tells the database (`scheduler_wa_templates_decided`: one call per account; the status changes only when Meta's word is different; a rejection is a "Needs you" item for the owner, see migration 986800).

Off by default (`TEMPLATE_SYNC`). The token of an account is read from the same token store as the sends; nothing about it is logged, only counts and closed words."""

from __future__ import annotations

import logging
import uuid
from typing import Any, Protocol

from app.claim_waits import put_back
from app.config import Settings
from app.tenancy.repository import TokenRejected
from app.whatsapp import first_templates

logger = logging.getLogger("app.whatsapp.status_sync")


class Rpc(Protocol):
    def object(self, token: str, function: str, args: dict[str, Any]) -> dict[str, Any]: ...
    def call(self, token: str, function: str, args: dict[str, Any]) -> Any: ...


class Graph(Protocol):
    def list_templates(self, waba_id: str, token: str) -> list[dict[str, Any]] | None: ...


class Tokens(Protocol):
    def get(self, ref: str) -> str | None: ...


def decisions(due: list[dict[str, Any]], theirs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """For each submitted template of an account: what Meta says, as the database's words. A template Meta does not list yet stays `submitted` (it is only marked as asked)."""
    exact = {(str(t["name"]), str(t["language"])): t for t in theirs}
    loose = {(str(t["name"]), str(t["language"])[:2]): t for t in theirs}
    out: list[dict[str, Any]] = []
    for template in due:
        key = (str(template.get("meta_name") or template["name"]), str(template["language"]))
        # the exact language code first; a school template ONLY by it (Meta's en_US is not our en: 998908). A shop template keeps the older two-letter match as a fallback.
        found = exact.get(key) or (None if template.get("purpose") == "school" else loose.get(key))
        status = first_templates.META_STATUS.get(str(found["status"]).upper()) if found else None
        reason = str(found.get("rejected_reason") or "") if found else ""
        code = reason if status in ("rejected", "paused", "disabled") and reason.isascii() and reason.replace("_", "").isalnum() and reason.upper() == reason and reason not in ("NONE",) and 2 <= len(reason) <= 40 else None
        category = str(found.get("category") or "").lower() if found else ""
        keep = str(template.get("status") or "submitted")   # Meta does not list it (yet): nothing changes (an approved school template asked again daily stays approved)
        out.append({"id": str(template["id"]), "status": status or keep, "reject_code": code, **({"category": category} if category in ("utility", "marketing", "authentication") else {})})
    return out


class TemplateStatusSync:
    def __init__(self, graph: Graph, tokens: Tokens, rpc: Rpc, *, limit: int = 20, minutes: int = 10) -> None:
        self._graph, self._tokens, self._rpc = graph, tokens, rpc
        self._limit, self._minutes = limit, minutes

    def run(self, token: str) -> int:
        """One pass (every tick; the database says which accounts are due, so most ticks do nothing). Returns how many templates changed status."""
        accounts = self._rpc.call(token, "scheduler_wa_templates_due", {"p_limit": self._limit, "p_minutes": self._minutes})
        changed = 0
        for account in accounts if isinstance(accounts, list) else []:
            try:
                done = self._one(token, account)
            except TokenRejected:
                raise
            except Exception as exc:   # one account never stops the others
                logger.error("template sync: one account failed (%s)", exc.__class__.__name__)
                done = None
            if done is None:   # no token, or Meta did not answer: the account waits longer each time and does not hold the places of the others
                put_back(self, token, "templates", uuid.UUID(str(account["tenant_id"])))
            else:
                changed += done
        if changed:
            logger.info("template sync: %d template(s) changed status", changed)
        return changed

    def claim_failed(self, token: str, kind: str, ref: uuid.UUID) -> dict[str, Any]:
        return self._rpc.object(token, "scheduler_claim_failed", {"p_kind": kind, "p_ref": str(ref)})

    def _one(self, token: str, account: dict[str, Any]) -> int | None:
        access = self._tokens.get(str(account.get("token_ref") or ""))
        if access is None:
            logger.warning("template sync: no token for an account, skipped")
            return None
        theirs = self._graph.list_templates(str(account["waba_id"]), access)
        if theirs is None:
            return None
        result = self._rpc.object(token, "scheduler_wa_templates_decided", {"p_tenant_id": str(account["tenant_id"]), "p_decisions": decisions(account.get("templates") or [], theirs)})
        return int(result.get("changed") or 0)


def build_template_sync(settings: Settings, rest_url: str, anon_key: str, *, graph: Graph | None = None, tokens: Tokens | None = None, rpc: Rpc | None = None) -> TemplateStatusSync | None:
    """The sync for the worker, or None while TEMPLATE_SYNC is off (the default)."""
    if not settings.template_sync:
        return None
    from app.rpc_base import RpcClient
    from app.whatsapp.factory import token_resolver
    from app.whatsapp.graph import GraphClient

    resolver = tokens or token_resolver(settings)
    return TemplateStatusSync(graph or GraphClient(settings.whatsapp_api_base, settings.whatsapp_graph_version), resolver, rpc or RpcClient(rest_url, anon_key, {}))
