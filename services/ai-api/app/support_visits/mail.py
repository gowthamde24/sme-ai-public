"""The e-mail to the Owner when support asks to look at their account (16 Dec 2026; docs/contracts/support-visit-requests.md; SUPPORT_ASK_EMAIL, off until the Owner switches it on).

Sent by the WORKER, once per request, to the workspace Owners' CONFIRMED sign-in addresses only (no address is typed in). It says who asks (Stack19 support), why (the staff reason, which the database checked clean), that nothing is
opened until the Owner says Allow (30 minutes) or Not now, that the request ends by itself, and where to answer: the Today page of the workspace. No customer data, no number, no name of a person. A failed send is not marked and
is tried again on the next pass; a request that ended or is more than a day old is never mailed (the database says so)."""

# ruff: noqa: E501

from __future__ import annotations

import hashlib
import logging
import uuid
from functools import partial
from typing import Any, Protocol

from app.billing.mail import Email, EmailSender, to_html
from app.claim_waits import mail_owners

logger = logging.getLogger("app.support_visits.mail")


def link(base_url: str | None, tenant_id: uuid.UUID | str) -> str | None:
    if not base_url or not base_url.startswith("https://"):
        return None
    return f"{base_url.rstrip('/')}/app/tenants/{tenant_id}"


def compose(item: dict[str, Any], to: str, base_url: str | None) -> Email:
    tenant = uuid.UUID(str(item["tenant_id"]))
    business = str(item.get("tenant_name") or "your workspace")
    reason = " ".join(str(item.get("reason") or "").split())[:300]
    where = link(base_url, tenant)
    lines = [
        f"Stack19 support asks to look at the account of {business}.",
        f"Why: {reason}" if reason else "Support gave no reason.",
        "Nothing is opened until you say so. Choose Allow (support can look for 30 minutes) or Not now. If you do nothing, the request ends by itself within a day.",
    ]
    if where:
        lines.append(f"Answer here (sign-in needed): {where}")
    lines.append("If you did not expect this, choose Not now and write to us.")
    signoff = "Stack19"
    digest = hashlib.sha256(f"{item['id']}\x1f{to}".encode()).hexdigest()[:24]
    return Email(to=to, subject="Stack19 support asks to look at your account", body="\n\n".join([*lines, signoff]) + "\n", html=to_html(lines, signoff), idempotency_key=f"support-ask:{tenant}:{digest}")


class SupportAskRepository(Protocol):
    def support_asks_due(self, token: str, limit: int) -> list[dict[str, Any]]: ...
    def support_ask_mark(self, token: str, request_id: uuid.UUID) -> None: ...


class SupportAskMails:
    """One pass of the worker: the open requests whose Owner has not been told, mailed and then marked. One that fails is not marked and waits (app/claim_waits.py), so it does not hold the place of the next."""

    def __init__(self, repository: SupportAskRepository, sender: EmailSender, base_url: str | None, *, limit: int = 20) -> None:
        self._repo, self._sender, self._base, self._limit = repository, sender, base_url, limit

    def run(self, token: str) -> int:
        sent = 0
        for item in self._repo.support_asks_due(token, self._limit):
            try:
                request_id = uuid.UUID(str(item["id"]))
                tenant = uuid.UUID(str(item["tenant_id"]))
                # no confirmed address: nothing is sent and nothing is marked, it waits (the Today item is still there)
                row = {**item, "wait_ref": str(request_id)}
                sent += int(mail_owners(self._repo, token, "mail_support", tenant, row, partial(self._send, item), partial(self._repo.support_ask_mark, token, request_id)))
            except (KeyError, ValueError):
                logger.error("support ask e-mails: an unexpected item was skipped")
        return sent

    def _send(self, item: dict[str, Any], address: str) -> bool:
        return bool(self._sender.send(compose(item, address, self._base)))


class PostgrestSupportAskRepository:
    def __init__(self, rest_url: str, anon_key: str, *, client: Any = None) -> None:
        from app.rpc_base import RpcClient

        self._rpc = RpcClient(rest_url, anon_key, {}, client=client)

    def support_asks_due(self, token: str, limit: int) -> list[dict[str, Any]]:
        return self._rpc.array(token, "scheduler_support_asks_due", {"p_limit": limit})

    def support_ask_mark(self, token: str, request_id: uuid.UUID) -> None:
        self._rpc.object(token, "scheduler_support_ask_mark", {"p_request_id": str(request_id)})

    def mail_failed(self, token: str, kind: str, tenant_id: uuid.UUID, ref: uuid.UUID, sent: int) -> dict[str, Any]:
        return self._rpc.object(token, "scheduler_mail_failed", {"p_kind": kind, "p_tenant_id": str(tenant_id), "p_ref": str(ref), "p_sent": sent})
