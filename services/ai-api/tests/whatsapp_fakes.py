"""An in-memory WhatsAppRepository for the tests of job BR: it records every call with its token, keeps small state (account, templates) and returns the answers the database would. The database rules
are pgTAP 85/86 (BR) and tests/integration/test_br_whatsapp.py."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from app.crm.repository import NotFoundError
from app.tenancy.repository import InvalidInput, RepositoryError
from app.whatsapp.repository import HasBusinessRecordsError, WhatsAppStateError


class FakeWhatsAppRepo:
    referral_fails = False
    photo_fails = False

    def __init__(self) -> None:
        self.calls: list[tuple[str, Any]] = []
        self.tokens: list[str] = []
        self.account: dict[str, Any] | None = None
        self.templates: dict[str, dict[str, Any]] = {}
        self.thread_items: list[dict[str, Any]] = []   # what a chat's thread holds (empty: one customer message)
        self.photo_rows: list[dict[str, Any]] = []   # the photos the customer sent
        self.media_rows: list[dict[str, Any]] = []   # the photos of a chat, newest first
        self.inbound_outcomes: list[dict[str, Any]] = []  # answered in turn; empty = "stored"
        self.status_outcome: dict[str, Any] = {"outcome": "recorded"}
        self.fail: RepositoryError | None = None
        self.conversations: list[dict[str, Any]] = []
        self.read: list[str] = []
        self.wabas_elsewhere: set[str] = set()   # Meta accounts another workspace receives through now
        self.waba_check_fails = False
        self.business_records = False
        self.nac_answer: dict[str, Any] = {"ignored": True, "removed": True, "contacts_removed": 1, "visits_cancelled": [], "can_send_after_undo": True}
        self.ignored: list[dict[str, Any]] = []
        self.nac_people: list[dict[str, Any]] = []
        self.marks: dict[str, str] = {}   # lead id -> its mark
        self.school_facts: dict[str, Any] = {"demo": False, "real_on": False, "parent_languages": ["te", "en"]}

    def _note(self, name: str, token: str, args: Any = None) -> None:
        self.calls.append((name, args))
        self.tokens.append(token)
        if self.fail is not None:
            raise self.fail

    # the channel principal
    def account_for(self, token: str, phone_number_id: str) -> dict[str, Any] | None:
        self._note("account_for", token, phone_number_id)
        return {"tenant_id": "t", "coexistence": False}

    def ingest_inbound(self, token: str, args: dict[str, Any]) -> dict[str, Any]:
        self._note("ingest_inbound", token, args)
        if self.inbound_outcomes:
            return self.inbound_outcomes.pop(0)
        return {"outcome": "stored", "optout": args["p_optout"], "new_contact": True}

    def ingest_inbound_user(self, token: str, args: dict[str, Any]) -> dict[str, Any]:
        self._note("ingest_inbound_user", token, args)
        if self.inbound_outcomes:
            return self.inbound_outcomes.pop(0)
        return {"outcome": "stored", "optout": args["p_optout"], "new_contact": True, "no_number": True}

    def ingest_status(self, token: str, args: dict[str, Any]) -> dict[str, Any]:
        self._note("ingest_status", token, args)
        return dict(self.status_outcome)

    def ingest_phone_message(self, token: str, args: dict[str, Any]) -> dict[str, Any]:
        self._note("ingest_phone_message", token, args)
        return {"outcome": "stored"}

    def ingest_account_event(self, token: str, args: dict[str, Any]) -> dict[str, Any]:
        self._note("ingest_account_event", token, args)
        return {"outcome": "applied"}

    def ad_referral(self, token: str, args: dict[str, Any]) -> dict[str, Any]:
        self._note("ad_referral", token, args)
        if self.referral_fails:
            raise RuntimeError("data layer down")
        return {"outcome": "recorded"}

    def customer_photo(self, token: str, args: dict[str, Any]) -> dict[str, Any]:
        self._note("customer_photo", token, args)
        if self.photo_fails:
            raise RuntimeError("data layer down")
        return {"outcome": "noted"}

    # people
    def account_get(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        self._note("account_get", token)
        return dict(self.account) if self.account else {"configured": False, "status": "none"}

    def account_save(self, token: str, tenant_id: uuid.UUID, args: dict[str, Any]) -> dict[str, Any]:
        self._note("account_save", token, args)
        self.account = {"configured": True, "waba_id": args["p_waba_id"], "phone_number_id": args["p_phone_number_id"], "display_phone": args["p_display_phone"], "coexistence": args["p_coexistence"],
                        "token_ref": args["p_token_ref"], "status": "pending"}  # fmt: skip
        return dict(self.account)

    def waba_in_use_elsewhere(self, token: str, tenant_id: uuid.UUID, waba_id: str) -> bool:
        self._note("waba_in_use_elsewhere", token, waba_id)
        if self.waba_check_fails:
            raise RuntimeError("data layer down")
        return waba_id in self.wabas_elsewhere

    def number_use_set(self, token: str, tenant_id: uuid.UUID, use: str) -> dict[str, Any]:
        self._note("number_use_set", token, use)
        if self.account is None:
            raise NotFoundError("23503")
        self.account["number_use"] = use
        return dict(self.account)

    def customer_check_yes(self, token: str, tenant_id: uuid.UUID, lead_id: uuid.UUID) -> dict[str, Any]:
        self._note("customer_check_yes", token, str(lead_id))
        return {"customer_check": "yes"}

    def not_a_customer(self, token: str, tenant_id: uuid.UUID, lead_id: uuid.UUID, request_id: uuid.UUID) -> dict[str, Any]:
        self._note("not_a_customer", token, (str(lead_id), str(request_id)))
        if self.business_records:
            raise HasBusinessRecordsError("SM631")
        return dict(self.nac_answer)

    def ignored_list(self, token: str, tenant_id: uuid.UUID) -> list[dict[str, Any]]:
        self._note("ignored_list", token)
        return [dict(r) for r in self.ignored]

    def not_a_customer_people(self, token: str, tenant_id: uuid.UUID, lead_id: uuid.UUID) -> list[dict[str, Any]]:
        self._note("not_a_customer_people", token, str(lead_id))
        return [dict(p) for p in self.nac_people]

    def not_a_customer_check(self, token: str, tenant_id: uuid.UUID, lead_id: uuid.UUID) -> dict[str, Any]:
        self._note("not_a_customer_check", token, str(lead_id))
        return {"can_press": not self.business_records, "refused": "has_business_records" if self.business_records else None, "visits": [], "other_contacts": 0}

    def ignored_undo(self, token: str, tenant_id: uuid.UUID, ignored_id: uuid.UUID) -> dict[str, Any]:
        self._note("ignored_undo", token, str(ignored_id))
        return {"can_send": True}

    def account_set_status(self, token: str, tenant_id: uuid.UUID, status: str) -> dict[str, Any]:
        self._note("account_set_status", token, status)
        if self.account is None:
            raise NotFoundError("23503")
        self.account["status"] = status
        return dict(self.account)

    def template_list(self, token: str, tenant_id: uuid.UUID) -> list[dict[str, Any]]:
        self._note("template_list", token)
        return [dict(t) for t in self.templates.values()]

    def template_save(self, token: str, args: dict[str, Any]) -> dict[str, Any]:
        self._note("template_save", token, args)
        old = self.templates.get(args["p_id"])
        if old and old["status"] in ("approved", "submitted"):
            raise WhatsAppStateError("SM621")
        row = {"id": args["p_id"], "name": args["p_name"], "language": args["p_language"], "category": args["p_category"], "purpose": args["p_purpose"], "body": args["p_body"], "opt_out_label": args.get("p_opt_out_label"), "meta_name": args.get("p_meta_name"), "status": "draft"}
        self.templates[args["p_id"]] = row
        return dict(row)

    # school templates (998908): kept among the templates (purpose "school") so the status sync sees them
    @staticmethod
    def _school_json(t: dict[str, Any]) -> dict[str, Any]:
        return {"kind": t["school_kind"], "language": t["language"], "source": t["source"], "edited": t["edited"], "template_id": t["id"], "name": t.get("meta_name") or t["name"],
                "status": t["status"], "reject_code": t.get("reject_code"), "previous_reject_code": t.get("previous_reject_code"), "category": t["category"], "body": t["body"], "blanks": list(t["blanks"])}

    def school_sending_facts(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        self._note("school_sending_facts", token)
        return dict(self.school_facts)

    def school_template_list(self, token: str, tenant_id: uuid.UUID) -> list[dict[str, Any]]:
        self._note("school_template_list", token)
        return [self._school_json(t) for t in self.templates.values() if t.get("purpose") == "school" and not t.get("superseded")]

    def school_template_save(self, token: str, tenant_id: uuid.UUID, kind: str, language: str, body: str, blanks: list[str], edited: bool) -> dict[str, Any]:
        self._note("school_template_save", token, (kind, language, body, edited))
        same = [t for t in self.templates.values() if t.get("purpose") == "school" and t["school_kind"] == kind and t["language"] == language]
        cur = next((t for t in same if not t.get("superseded")), None)
        new: dict[str, Any] = {"purpose": "school", "school_kind": kind, "language": language, "category": "utility", "blanks": list(blanks), "source": "ready", "status": "draft", "meta_name": None,
               "reject_code": None, "previous_reject_code": None, "body": body, "edited": edited, "superseded": False}
        taken = {n for t in self.templates.values() if t["language"] == language for n in (t["name"], t.get("meta_name")) if n}
        free = next(n for n in (f"school_{kind}" if g == 1 else f"school_{kind}_v{g}" for g in range(1, 61)) if n not in taken)
        if cur is None:
            row = {**new, "id": str(uuid.uuid4()), "name": free}
        elif cur["source"] == "own" or cur["status"] in ("submitted", "approved"):
            raise WhatsAppStateError("SM621")
        elif cur["status"] == "draft":
            cur.update(body=body, blanks=list(blanks), edited=edited)
            return self._school_json(cur)
        else:
            cur["superseded"] = True
            row = {**new, "id": str(uuid.uuid4()), "name": free, "previous_reject_code": cur.get("reject_code")}
        self.templates[row["id"]] = row
        return self._school_json(row)

    def school_template_set_category(self, token: str, tenant_id: uuid.UUID, template_id: uuid.UUID, category: str) -> dict[str, Any]:
        self._note("school_template_set_category", token, category)
        row = self.templates[str(template_id)]
        changed = row["category"] != category
        row["category"] = category
        return {"changed": changed}

    def school_template_set_meta_name(self, token: str, tenant_id: uuid.UUID, template_id: uuid.UUID, meta_name: str) -> dict[str, Any]:
        self._note("school_template_set_meta_name", token, meta_name)
        row = self.templates[str(template_id)]
        row["meta_name"] = meta_name
        return self._school_json(row)

    def template_set_status(self, token: str, tenant_id: uuid.UUID, template_id: uuid.UUID, status: str) -> dict[str, Any]:
        self._note("template_set_status", token, status)
        row = self.templates.get(str(template_id))
        if row is None:
            raise NotFoundError("23503")
        row["status"] = status
        return dict(row)

    def conversation_set_assistant(self, token: str, tenant_id: uuid.UUID, lead_id: uuid.UUID, enabled: bool) -> dict[str, Any]:
        self._note("conversation_set_assistant", token, (str(lead_id), enabled))
        return {"lead_id": str(lead_id), "assistant_enabled": enabled}

    def customer_settings_get(self, token: str, tenant_id: uuid.UUID, lead_id: uuid.UUID) -> dict[str, Any]:
        self._note("customer_settings_get", token, str(lead_id))
        return {"lead_id": str(lead_id), "assistant": "usual", "daily_limit": {"mode": "usual", "value": None}}

    def customer_settings_set(self, token: str, tenant_id: uuid.UUID, lead_id: uuid.UUID, assistant: str | None, limit_mode: str | None, limit: int | None) -> dict[str, Any]:
        self._note("customer_settings_set", token, (str(lead_id), assistant, limit_mode, limit))
        return {"lead_id": str(lead_id), "assistant": assistant or "usual", "daily_limit": {"mode": limit_mode or "usual", "value": limit}}

    def conversation_media(self, token: str, tenant_id: uuid.UUID, lead_id: uuid.UUID, after: uuid.UUID | None, limit: int) -> list[dict[str, Any]]:
        self._note("conversation_media", token, (str(lead_id), after, limit))
        ids = [m["id"] for m in self.media_rows]
        if after is not None and str(after) not in ids:
            raise InvalidInput("22023")
        start = ids.index(str(after)) + 1 if after is not None else 0
        return self.media_rows[start:start + limit]

    def customer_photos(self, token: str, tenant_id: uuid.UUID, message_ids: list[uuid.UUID]) -> list[dict[str, Any]]:
        self._note("customer_photos", token, [str(i) for i in message_ids])
        if self.photo_fails:
            raise RepositoryError("down")
        return [dict(r) for r in self.photo_rows if r["message_id"] in {str(i) for i in message_ids}]

    def conversation_set_done(self, token: str, tenant_id: uuid.UUID, lead_id: uuid.UUID, done: bool) -> dict[str, Any]:
        self._note("conversation_set_done", token, (str(lead_id), done))
        return {"lead_id": str(lead_id), "done": done}

    def conversation_list(self, token: str, tenant_id: uuid.UUID, limit: int, before: datetime | None) -> list[dict[str, Any]]:
        self._note("conversation_list", token, (limit, before))
        return self.conversations[:limit]

    def conversation_thread(self, token: str, tenant_id: uuid.UUID, lead_id: uuid.UUID, limit: int, before: datetime | None) -> dict[str, Any]:
        self._note("conversation_thread", token, (str(lead_id), limit))
        return {"lead_id": str(lead_id), "items": list(self.thread_items) or [{"direction": "in", "id": "e1", "at": "2026-10-05T10:00:00+00:00", "text": "hello"}], "window_open": True}

    def conversation_mark(self, token: str, tenant_id: uuid.UUID, lead_id: uuid.UUID) -> str:
        self._note("conversation_mark", token, (str(tenant_id), str(lead_id)))
        return self.marks.get(str(lead_id), "0123456789abcdef0123")

    def conversation_mark_read(self, token: str, tenant_id: uuid.UUID, lead_id: uuid.UUID) -> None:
        self._note("conversation_mark_read", token)
        self.read.append(str(lead_id))
