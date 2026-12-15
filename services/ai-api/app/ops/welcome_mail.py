"""The founder welcome mail (15 Dec 2026): ONE e-mail, once, right after a person's account setup is finished. English only, for everyone, whatever language they chose in the app.

The database says who is due (public.scheduler_welcome_mail_due: setup finished, e-mail confirmed, the workspace's Owner, not staff, not a billing-exempt/demo workspace) and remembers the outcome
(public.scheduler_welcome_mail_mark). Nothing here decides who gets it. A failed send is marked failed and tried again later (at most 3 times). A retry of the same send is harmless at Resend (idempotency key per person).
The words live in app/ops/data/welcome_mail.json (C2). Logs hold COUNTS ONLY: never an address, a name, a business or a word of the mail. Off unless the worker setting WELCOME_MAIL is on."""

# ruff: noqa: E501

from __future__ import annotations

import json
import logging
import re
from pathlib import Path
from typing import Any, Protocol

from app.billing.mail import Email, EmailSender, to_html

log = logging.getLogger("app.ops.welcome_mail")

TEMPLATE = Path(__file__).resolve().parent / "data" / "welcome_mail.json"
LANGUAGE_NAMES = {"en": "English", "te": "Telugu", "hi": "Hindi", "kn": "Kannada", "ta": "Tamil", "ml": "Malayalam", "mr": "Marathi", "bn": "Bengali", "gu": "Gujarati", "pa": "Punjabi", "ur": "Urdu", "or": "Odia"}
_CONTROL = re.compile(r"[\x00-\x1f\x7f]+")
_FIELD = re.compile(r"\{([a-z_]+)\}")


class WelcomeRpc(Protocol):
    def object(self, token: str, function: str, args: dict[str, Any]) -> dict[str, Any]: ...
    def call(self, token: str, function: str, args: dict[str, Any]) -> Any: ...


def _clean(value: object, limit: int = 120) -> str:
    return _CONTROL.sub(" ", str(value or "")).strip()[:limit]


def _fill(text: str, values: dict[str, str]) -> str:
    """Fill {name} fields; a field with no value becomes empty (never an error, never a leftover brace)."""
    return _FIELD.sub(lambda m: values.get(m.group(1), ""), text)


def load_template() -> dict[str, Any]:
    return json.loads(TEMPLATE.read_text(encoding="utf-8"))  # type: ignore[no-any-return]


def build_email(person: dict[str, Any], template: dict[str, Any]) -> Email | None:
    """One person's mail, or None when the row is unusable (no address). Plain text always; a simple HTML version of the same words."""
    to = _clean(person.get("email"), 320)
    if "@" not in to:
        return None
    first = _clean(person.get("first_name"), 40)
    rupees = max(int(person.get("credit_paise") or 0), 0) // 100
    code = _clean(person.get("language"), 8).lower()
    values = {
        "first_name": first,
        "business_name": _clean(person.get("business_name")),
        "business_type": _clean(person.get("business_type")).replace("_", " "),
        "language": LANGUAGE_NAMES.get(code, "your language"),
        "credit_rupees": str(rupees),
        "tenant_id": _clean(person.get("tenant_id"), 40),
    }
    values.update({k: _fill(v, values) for k, v in template["links"].items()})
    lines = [_fill(template["greeting"] if first else template["greeting_no_name"], values)]
    for line in template["lines"]:
        if line.get("needs") == "credit" and rupees <= 0:
            continue
        if line.get("needs") == "name" and not first:
            continue
        lines.append(_fill(line["text"], values))
    footer = _fill(template["footer"], values)
    signoff = template["signoff"]
    body = "\n\n".join([*lines, signoff, footer]) + "\n"
    return Email(to=to, subject=_fill(template["subject"], values)[:200], body=body, html=to_html([*lines, footer], signoff), reply_to="support@stack19.com",
                 idempotency_key=f"welcome-{_clean(person.get('user_id'), 40)}", from_name=template.get("from_name"))


class WelcomeMail:
    def __init__(self, rpc: WelcomeRpc, sender: EmailSender, template: dict[str, Any] | None = None) -> None:
        self._rpc, self._sender = rpc, sender
        self._template = template if template is not None else load_template()

    def run(self, token: str) -> int:
        """Send what is due. Returns the number of mails sent."""
        due = self._rpc.object(token, "scheduler_welcome_mail_due", {"p_limit": 20})
        people = [p for p in (due.get("items") or []) if isinstance(p, dict)]
        sent = failed = 0
        for person in people:
            user_id = person.get("user_id")
            email = build_email(person, self._template)
            if email is None or not user_id:
                failed += 1
                continue
            ok = bool(self._sender.send(email))
            self._rpc.call(token, "scheduler_welcome_mail_mark", {"p_user_id": str(user_id), "p_sent": ok})
            sent += ok
            failed += not ok
        if people:
            log.info("welcome mail: %d due, %d sent, %d not sent", len(people), sent, failed)
        return sent
