"""People who visited or spoke to the shop and agreed to a call (the owner's line RC-VISIT1, 21 Dec 2026; VISIT_CALLS, off by default; docs/contracts/visit-lists.md).

The shop's Owner, Admin or Sales confirms the statement for ONE upload, with a visit date and what was asked for every person. The upload makes ONE call plan (an ordinary task the Owner approves). Only a call of that task carries
the visit to the gate; a campaign, another list or a rule never can. The lawyer's draft says such a confirmation is not enough proof; the owner accepted that risk in the line. Nothing here calls anybody."""

# ruff: noqa: E501

from __future__ import annotations

import re
import uuid
from collections import Counter
from datetime import UTC, datetime
from typing import Any

from app.errors import ApiError
from app.rpc_base import RpcClient
from app.tasks import cost
from app.tasks.models import TaskOut
from app.telephony.gate import IST, VISIT_DAYS

STATEMENT = "These people visited or spoke to us and agreed to a call."
STATEMENT_VERSION = "visit-2026-12-21"
MAX_PEOPLE = 200
GOAL = "Talk with each person about what they asked at the shop."
# what a shop may not put in "what they asked": an offer or a link (the call is about their question, never a sales message)
_NOT_ALLOWED = re.compile(r"https?:|www\.|\b(?:offers?|discounts?|sale|coupons?|cashback|free gift|limited time)\b|ఆఫర్|డిస్కౌంట్|కూపన్|ऑफर|ऑफ़र|डिस्काउंट|छूट|ಆಫರ್|ಡಿಸ್ಕೌಂಟ್|ರಿಯಾಯಿತಿ|சலுகை|ഓഫർ", re.IGNORECASE)


def asked_ok(text: str) -> bool:
    return _NOT_ALLOWED.search(text) is None


class VisitLists:
    def __init__(self, rpc: RpcClient, dialer: Any) -> None:
        self._rpc, self._dialer = rpc, dialer

    @staticmethod
    def settings() -> dict[str, Any]:
        return {"statement": STATEMENT, "statement_version": STATEMENT_VERSION, "statement_language": "en", "max_people": MAX_PEOPLE, "days": VISIT_DAYS}

    def add(self, token: str, tenant_id: uuid.UUID, list_id: uuid.UUID, version: str, confirmed: bool, people: list[dict[str, Any]]) -> dict[str, Any]:
        if not confirmed:
            raise ApiError(422, "consent_required", "Confirm that these people visited or spoke to you and agreed to a call.")
        if version != STATEMENT_VERSION:
            raise ApiError(409, "statement_changed", "The statement has changed. Read it again and confirm.")
        refused = [{"row": n, "reason": "asked_about_not_allowed"} for n, p in enumerate(people) if not asked_ok(str(p["asked_about"]))]
        bad = {r["row"] for r in refused}
        kept = [n for n in range(len(people)) if n not in bad]
        if not kept:
            return {"list_id": str(list_id), "added": 0, "left_out": refused, "call_until": None}
        out = self._rpc.object(token, "visit_list_add", {"p_tenant_id": str(tenant_id), "p_list_id": str(list_id), "p_statement": STATEMENT, "p_statement_version": version, "p_people": [people[n] for n in kept]})
        left = [{"row": kept[int(r["row"])], "reason": str(r["reason"])} for r in out.get("left_out") or []]
        return {"list_id": str(list_id), "added": int(out.get("added") or 0), "left_out": sorted(refused + left, key=lambda r: int(r["row"])), "call_until": out.get("call_until")}

    def _reason(self, person: dict[str, Any], facts: dict[str, Any] | None) -> str | None:
        """Why this person cannot be called: the contact's own state, then the gate's rules about the person with the visit in them."""
        for key, word in (("erased", "erased"), ("archived", "archived"), ("suppressed", "suppressed")):
            if person.get(key):
                return word
        if not person.get("phone"):
            return "no_phone"
        if person.get("phone_consent") != "granted":
            return "opted_out" if person.get("phone_consent") == "withdrawn" else "no_consent"
        ask = getattr(self._dialer, "person_reason", None)
        if ask is None:
            return None if int(person["age_days"]) <= VISIT_DAYS else "enquiry_too_old"
        return str(why) if (why := ask({**(facts or {}), "visit_age_days": person["age_days"]})) is not None else None

    def plan(self, tasks: Any, token: str, tenant_id: uuid.UUID, list_id: uuid.UUID, language: str) -> TaskOut:
        found = self._rpc.object(token, "visit_list_get", {"p_tenant_id": str(tenant_id), "p_list_id": str(list_id)})
        if found.get("task_id"):
            return tasks.get(token, tenant_id, uuid.UUID(str(found["task_id"])))  # type: ignore[no-any-return]   # the same upload again: its one plan
        people = list(found.get("people") or [])
        if not people:
            raise ApiError(422, "nobody_to_call", "Nobody on this list can be called.")
        facts = tasks.repository.call_facts(token, tenant_id, [uuid.UUID(str(p["lead_id"])) for p in people])
        skips = {str(p["contact_id"]): self._reason(p, facts.get(str(p["lead_id"]))) for p in people}
        left_out = [w for w in skips.values() if w is not None]
        ready = len(people) - len(left_out)
        now = datetime.now(UTC).astimezone(IST)
        plan = {
            "channel": "call", "goal": GOAL, "questions": [], "script_notes": "", "message_text": None, "window": {"date": now.date().isoformat(), "from_minute": 600, "to_minute": 1260}, "follow_up": {"kind": "none"},
            "contacts_total": ready, "notes": ["some_skipped"] if left_out else [], "audience": {"kind": "list", "count": len(people)}, "unmatched": [], "person_notes": None, "needs_second_confirm": ready > 50,
            "consent": {"callable": ready, "skipped": len(left_out), "reason_counts": dict(Counter(left_out)), "owner_named": False},
        }
        estimate = cost.estimate(ready, "call", "none")
        task_id = uuid.uuid4()
        tasks.repository.save(token, {
            "p_tenant_id": str(tenant_id), "p_task_id": str(task_id), "p_instruction": GOAL, "p_language": language, "p_status": "planned", "p_template": "custom", "p_question": None, "p_answer": None, "p_plan": plan, "p_estimate": estimate,
            "p_estimated_paise": int(estimate["cost_paise"]), "p_contacts": [{"contact_id": str(p["contact_id"]), "lead_id": str(p["lead_id"]), "skip_reason": skips[str(p["contact_id"])]} for p in people],
        })
        if self._rpc.call(token, "visit_list_task", {"p_tenant_id": str(tenant_id), "p_list_id": str(list_id), "p_task_id": str(task_id)}) is not True:
            tasks.set_state(token, tenant_id, task_id, "cancel")   # somebody else made the plan at the same moment: theirs is the list's plan, this one never runs
            raise ApiError(409, "plan_exists", "This list already has a call plan. Open it again.")
        return tasks.get(token, tenant_id, task_id)  # type: ignore[no-any-return]
