"""Staff notices, e-mailed (admin console, 13 Dec 2026): when support tickets have arrived, and when tickets are close to (or past) their answer-by time. COUNTS ONLY: never a name, a subject or a customer's word.
One e-mail per kind per tick to the active staff owner account(s) (the recipients of the Google cap alerts); a failed send leaves the tickets unmarked and is tried again on the next tick."""

# ruff: noqa: E501

from __future__ import annotations

import hashlib
import logging
import uuid
from typing import Any, Protocol

from app.billing.mail import Email, EmailSender

log = logging.getLogger("app.ops.staff_notices")


class NoticeRpc(Protocol):
    def object(self, token: str, function: str, args: dict[str, Any]) -> dict[str, Any]: ...
    def call(self, token: str, function: str, args: dict[str, Any]) -> Any: ...


def _who(address: str) -> str:
    """A short stable tag of the recipient for the e-mail idempotency key (two owners must not share one key: Resend answers 409 for a different payload)."""
    return hashlib.sha256(address.lower().encode()).hexdigest()[:8]


def _plural(n: int, one: str, many: str) -> str:
    return f"{n} {one if n == 1 else many}"


def arrived_email(to: str, total: int, urgent: int, key: str) -> Email:
    lead = f"{_plural(total, 'new support request has', 'new support requests have')} arrived in the Stack19 console"
    body = "\n".join([lead + (f" ({urgent} urgent)." if urgent else "."), "", "Open the staff console, Support, to answer."])
    return Email(to=to, subject=f"[Stack19] {_plural(total, 'new request', 'new requests')}{' (urgent)' if urgent else ''}"[:200], body=body, idempotency_key=f"staff-new-{key}")


def risk_email(to: str, total: int, late: int, key: str) -> Email:
    lead = f"{_plural(total, 'support request is', 'support requests are')} within 15 minutes of the answer-by time or already late"
    body = "\n".join([lead + (f" ({late} late)." if late else "."), "", "Open the staff console, Support, to answer."])
    return Email(to=to, subject=f"[Stack19] Answer soon: {_plural(total, 'request', 'requests')} due"[:200], body=body, idempotency_key=f"staff-risk-{key}")


class StaffNotices:
    def __init__(self, rpc: NoticeRpc, sender: EmailSender) -> None:
        self._rpc, self._sender = rpc, sender

    def run(self, token: str) -> int:
        """Send what is due. Returns the number of notices sent."""
        due = self._rpc.object(token, "scheduler_staff_notice_due", {})
        new_ids = [str(i) for i in due.get("new_ids") or []]
        risk_ids = [str(i) for i in due.get("risk_ids") or []]
        if not new_ids and not risk_ids:
            return 0
        emails = [e for e in (self._rpc.object(token, "ops_alert_recipients", {}).get("emails") or []) if isinstance(e, str) and "@" in e]
        if not emails:
            log.warning("staff notices: no owner account to tell (%d waiting)", len(new_ids) + len(risk_ids))
            return 0
        sent = 0
        if new_ids:
            key = uuid.uuid5(uuid.NAMESPACE_URL, ",".join(sorted(new_ids))).hex
            if all([self._sender.send(arrived_email(e, int(due.get("new_total") or len(new_ids)), int(due.get("new_urgent") or 0), f"{key}-{_who(e)}")) for e in emails]):
                self._rpc.call(token, "scheduler_staff_notice_mark", {"p_kind": "new", "p_ids": new_ids})
                sent += 1
        if risk_ids:
            key = uuid.uuid5(uuid.NAMESPACE_URL, ",".join(sorted(risk_ids))).hex
            if all([self._sender.send(risk_email(e, int(due.get("risk_total") or len(risk_ids)), int(due.get("risk_late") or 0), f"{key}-{_who(e)}")) for e in emails]):
                self._rpc.call(token, "scheduler_staff_notice_mark", {"p_kind": "risk", "p_ids": risk_ids})
                sent += 1
        return sent
