"""Admin console API, phase 1: the flag, the shapes, the coded refusals as API errors, paging, validation, and the shop owner's switch. The rules themselves (staff row, second factor, 30-minute session, reasons, masking, audit) are pgTAP 197."""

# ruff: noqa: E501

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

import pytest

from app.admin.service import (
    AccessRequiredError,
    AdminService,
    NotStaffError,
    OwnerOkRequiredError,
    ReasonRequiredError,
    SecondFactorRequiredError,
    SessionEndedError,
)
from tests.fakes import TENANT_A, auth, make_client

NOW = datetime(2026, 11, 13, 10, 0, tzinfo=UTC)
T1, T2 = uuid.UUID(int=1), uuid.UUID(int=2)


def row(tid: uuid.UUID, name: str, balance: int = 155000) -> dict[str, Any]:
    return {"tenant_id": str(tid), "name": name, "demo": False, "business_type": "textiles", "plan": "sales_assistant", "plan_name": "Sales Assistant", "town": None, "balance_paise": balance, "status": "live",
            "signup_at": NOW.isoformat(), "last_activity_at": NOW.isoformat()}


class FakeAdmin:
    def __init__(self, fail: Exception | None = None) -> None:
        self.fail = fail
        self.calls: list[tuple[str, Any]] = []
        self.require_ok = False
        self.role = "owner"

    def _go(self, name: str, arg: Any = None) -> None:
        self.calls.append((name, arg))
        if self.fail:
            raise self.fail

    def me(self, token: str) -> dict[str, Any]:
        self._go("me")
        return {"staff_id": str(uuid.UUID(int=9)), "name": "Sia Support", "role": "support", "second_factor": True, "session_idle_limit_minutes": 30}

    def businesses(self, token: str, q: str | None, limit: int, after: tuple[str, uuid.UUID] | None, sort: str = "name") -> dict[str, Any]:
        self._go("businesses", (q, limit, after))
        items = [row(T1, "Neelambari Silks (demo)"), row(T2, "Sri Lakshmi Sarees", 0)]
        if after is None and limit == 1:
            return {"items": items[:1], "next": {"after_name": "neelambari silks (demo)", "after_id": str(T1)}}
        return {"items": items[1:] if after else items, "next": None}

    def open_access(self, token: str, tenant_id: uuid.UUID, scope: str, reason_code: str, reason_text: str | None) -> dict[str, Any]:
        self._go("open_access", (tenant_id, scope, reason_code, reason_text))
        return {"access_id": str(uuid.UUID(int=77)), "tenant_id": str(tenant_id), "scope": scope, "expires_at": NOW.isoformat()}

    def business(self, token: str, tenant_id: uuid.UUID, access_id: uuid.UUID) -> dict[str, Any]:
        self._go("business", (tenant_id, access_id))
        return {"business": row(tenant_id, "Neelambari Silks (demo)"), "setup": {"business_name": True, "phone_number": False, "voice_saved": True, "rules_saved": False},
                "phone_numbers": [], "whatsapp": {"connected": False, "status": None, "display_phone": None, "connected_at": None},
                "numbers_30d": {"calls": 9, "call_minutes": 14.5, "messages_sent": 6, "leads": 19, "quotes": 5, "visits": 4},
                "recent_calls": [{"id": str(uuid.UUID(int=5)), "at": NOW.isoformat(), "direction": "inbound", "state": "completed", "duration_s": 84, "outcome": "answered", "customer": "P•••••• N••••", "customer_phone": "+•• ••••• ••210"}],
                "recent_chats": []}

    def audit(self, token: str, tenant_id: uuid.UUID | None, staff_id: uuid.UUID | None, limit: int, before: tuple[datetime, uuid.UUID] | None, filters: Any = None) -> dict[str, Any]:
        self._go("audit", (tenant_id, staff_id, limit, before, filters))
        item = {"id": str(uuid.UUID(int=3)), "at": NOW.isoformat(), "staff": {"id": str(uuid.UUID(int=9)), "name": "Sia Support"}, "action": "access", "tenant_id": str(T1), "scope": "profile",
                "reason_code": "support_ticket", "reason_text": None, "target_kind": "business", "target_id": str(T1), "customer_visible": True}
        return {"items": [item], "next": {"before_at": NOW.isoformat(), "before_id": str(uuid.UUID(int=3))} if limit == 1 else None}


    def overview(self, token: str) -> dict[str, Any]:
        self._go("overview")
        ticket = {"id": str(uuid.UUID(int=21)), "tenant_id": str(T1), "business_name": "Sri Venkateswara Sarees", "subject": "Calls not reaching assistant since 10:15", "channel": "phone", "priority": "urgent",
                  "status": "open", "created_at": NOW.isoformat(), "last_message_at": NOW.isoformat(), "waiting_minutes": 12, "assignee": {"id": str(uuid.UUID(int=9)), "name": "Ravi K."}}
        money = self.role in ("owner", "finance")
        return {"generated_at": NOW.isoformat(), "role": self.role, "badges": {"businesses": 128, "support_open": 7, "health_issues": 2, "compliance_open": 3},
                "kpis": {"mrr": {"paise": 24180000, "change_percent": None} if money else None, "active_businesses": {"count": 128, "added_this_week": 9, "on_free_start": 14},
                         "calls_today": {"count": 3412, "connected_percent": 98.6},
                         "gross_margin": {"percent": 41.0, "revenue_paise": 24180000, "cost_paise": 8390000, "costs_recorded_since": NOW.isoformat()} if money else None},
                "support_queue": {"total_open": 7, "items": [ticket]} if self.role in ("owner", "support") else None,
                "health": {"components": [{"key": "api", "label": "API", "state": "healthy", "note": None}, {"key": "voice", "label": "Voice", "state": "unknown", "note": "Latency is not measured yet"}], "issues": 0},
                "businesses": [{**row(T1, "Sri Lakshmi Silks"), "plan_name": "Sales Assistant", "town": "Dharmavaram"}],
                "costs_this_month": {"period_start": NOW.isoformat(), "revenue_paise": 24180000, "cost_paise": 8390000, "margin_paise": 15790000,
                                     "providers": [{"provider": "cartesia", "role": "voice", "cost_paise": 3890000}, {"provider": "sarvam", "role": "speech_to_text", "cost_paise": 1240000}]} if money else None}

    def search(self, token: str, q: str) -> dict[str, Any]:
        self._go("search", q)
        return {"businesses": [row(T1, "Sri Lakshmi Silks")], "invoices": [{"number": "S19-2026-000001", "kind": "topup", "tenant_id": str(T1), "business_name": "Sri Lakshmi Silks", "total_paise": 118000, "issued_at": NOW.isoformat()}], "tickets": []}

    def tickets(self, token: str, status: str, limit: int) -> dict[str, Any]:
        self._go("tickets", (status, limit))
        return {"items": [], "total": 0}

    def ticket_create(self, token: str, tenant_id: uuid.UUID, subject: str, channel: str, priority: str, assignee_id: uuid.UUID | None) -> dict[str, Any]:
        self._go("ticket_create", (tenant_id, subject, channel, priority, assignee_id))
        return {"id": str(uuid.UUID(int=22)), "tenant_id": str(tenant_id), "business_name": "Sri Lakshmi Silks", "subject": subject, "channel": channel, "priority": priority, "status": "open",
                "created_at": NOW.isoformat(), "last_message_at": NOW.isoformat(), "waiting_minutes": 0, "assignee": None}

    def assistant_pause(self, token: str, tenant_id: uuid.UUID, reason_code: str, reason_text: str | None) -> dict[str, Any]:
        self._go("assistant_pause", (tenant_id, reason_code, reason_text))
        return {**row(tenant_id, "Sri Lakshmi Silks"), "status": "paused"}

    def assistant_resume(self, token: str, tenant_id: uuid.UUID, reason_code: str, reason_text: str | None) -> dict[str, Any]:
        self._go("assistant_resume", (tenant_id, reason_code, reason_text))
        return row(tenant_id, "Sri Lakshmi Silks")

    def ai_watch(self, token: str) -> list[dict[str, Any]]:
        self._go("ai_watch")
        return [{"tenant_id": str(T1), "name": "Sri Lakshmi Silks", "payer": True, "day_spend_paise": 410, "day_pause_paise": 500, "day_percent": 82, "paused": False, "has_override": False}]

    def ai_limit(self, token: str, tenant_id: uuid.UUID, cap_paise: int | None, reason_code: str, reason_text: str) -> dict[str, Any]:
        self._go("ai_limit", (tenant_id, cap_paise, reason_code, reason_text))
        return {"tenant_id": str(tenant_id), "day_pause_paise": 500 if cap_paise is None else cap_paise}

    def goodwill_credit(self, token: str, tenant_id: uuid.UUID, amount_paise: int, confirm_paise: int, reason_code: str, reason_text: str, key: str) -> dict[str, Any]:
        self._go("goodwill_credit", (tenant_id, amount_paise, confirm_paise, reason_code, reason_text, key))
        return {"credited_paise": amount_paise, "balance_paise": 155000 + amount_paise, "replayed": False}

    def unmask(self, token: str, tenant_id: uuid.UUID, access_id: uuid.UUID, reason_code: str, reason_text: str) -> dict[str, Any]:
        self._go("unmask", (tenant_id, access_id, reason_code, reason_text))
        return {"recent_calls": [{"id": str(uuid.UUID(int=5)), "customer": "Padmaja Naidu", "customer_phone": "+91 98765 43210"}], "recent_chats": [{"lead_id": str(uuid.UUID(int=6)), "customer": None, "customer_phone": None}]}
    def _thread(self, ticket_id: uuid.UUID, status: str = "open", messages: list[dict[str, Any]] | None = None, assignee: dict[str, Any] | None = None) -> dict[str, Any]:
        return {"id": str(ticket_id), "tenant_id": str(T1), "business_name": "Sri Lakshmi Silks", "subject": "Invoice GST number missing", "channel": "email", "priority": "normal", "status": status,
                "created_at": NOW.isoformat(), "last_message_at": NOW.isoformat(), "waiting_minutes": 0, "assignee": assignee, "messages": messages or []}

    def ticket_get(self, token: str, ticket_id: uuid.UUID) -> dict[str, Any]:
        self._go("ticket_get", ticket_id)
        return self._thread(ticket_id)

    def ticket_reply(self, token: str, ticket_id: uuid.UUID, body: str, kind: str) -> dict[str, Any]:
        self._go("ticket_reply", (ticket_id, body, kind))
        msg = {"id": str(uuid.UUID(int=31)), "kind": kind, "at": NOW.isoformat(), "staff": {"id": str(uuid.UUID(int=9)), "name": "Sia Support"}, "body": body, "delivered": False}
        return self._thread(ticket_id, "waiting" if kind == "reply" else "open", [msg])

    def ticket_status(self, token: str, ticket_id: uuid.UUID, status: str) -> dict[str, Any]:
        self._go("ticket_status", (ticket_id, status))
        return self._thread(ticket_id, status)

    def ticket_assign(self, token: str, ticket_id: uuid.UUID, staff_id: uuid.UUID | None) -> dict[str, Any]:
        self._go("ticket_assign", (ticket_id, staff_id))
        return self._thread(ticket_id, assignee={"id": str(staff_id), "name": "Sia Support"} if staff_id else None)

    def canned_list(self, token: str, include_archived: bool) -> dict[str, Any]:
        self._go("canned_list", include_archived)
        return {"items": [{"id": str(uuid.UUID(int=41)), "title": "We are looking", "body": "We are looking at it.", "archived": False}]}

    def canned_save(self, token: str, canned_id: uuid.UUID, title: str, body: str, archived: bool) -> dict[str, Any]:
        self._go("canned_save", (canned_id, title, body, archived))
        return {"id": str(canned_id), "title": title, "body": body, "archived": archived}

    def note_add(self, token: str, tenant_id: uuid.UUID, body: str) -> dict[str, Any]:
        self._go("note_add", (tenant_id, body))
        return {"id": str(uuid.UUID(int=42)), "at": NOW.isoformat(), "staff": {"id": str(uuid.UUID(int=9)), "name": "Sia Support", "role": "support"}, "body": body}

    def notes_list(self, token: str, tenant_id: uuid.UUID, limit: int) -> dict[str, Any]:
        self._go("notes_list", (tenant_id, limit))
        return {"items": []}

    def money_summary(self, token: str, start: str, end: str) -> dict[str, Any]:
        self._go("money_summary", (start, end))
        z = {"count": 0, "subtotal_paise": 0, "gst_paise": 0, "total_paise": 0}
        return {"mrr_paise": 241800, "active_by_plan": [{"plan_id": "sales_assistant", "plan_name": "Sales Assistant", "count": 3, "mrr_paise": 599700}],
                "movement": {"recorded_since": NOW.isoformat(), "new": 2, "upgrades": 1, "downgrades": 0, "cancellations": 1, "mrr_delta_paise": -150000},
                "topups": {**z, "count": 2, "total_paise": 236000}, "subscription_invoices": z, "refunds": {"count": 0, "total_paise": 0}, "goodwill": {"count": 1, "total_paise": 50000},
                "failed_payments": {"charges_failed": 1, "halted": 0, "past_due_now": 1}}

    def money_invoices(self, token: str, start: str, end: str, limit: int, after: tuple[str, uuid.UUID] | None, kind: str | None = None, q: str | None = None) -> dict[str, Any]:
        self._go("money_invoices", (start, end, limit, after))
        item = {"id": str(uuid.UUID(int=43)), "number": "S19-2026-000001", "kind": "topup", "tenant_id": str(T1), "business_name": "=cmd Sri Lakshmi", "shop_gstin": "27AAPFU0939F1ZV", "subtotal_paise": 100000,
                "gst_paise": 18000, "total_paise": 118000, "issued_at": NOW.isoformat()}
        return {"items": [item], "next": None if after else {"after_at": NOW.isoformat(), "after_id": str(uuid.UUID(int=43))}}

    def money_export(self, token: str, start: str, end: str) -> dict[str, Any]:
        self._go("money_export", (start, end))
        return {"items": self.money_invoices(token, start, end, 1, ("x", uuid.UUID(int=1)))["items"], "test_mode": True}

    def money_failed(self, token: str) -> dict[str, Any]:
        self._go("money_failed")
        return {"items": [{"tenant_id": str(T2), "business_name": "Sri Lakshmi Sarees", "plan_name": "Pay as you go", "status": "past_due", "failures_30d": 2, "last_failed_at": NOW.isoformat(), "period_end": NOW.isoformat()}]}

    def usage_google(self, token: str) -> dict[str, Any]:
        self._go("usage_google")
        return {"month_starts": "2026-11-01", "resets_on": "2026-12-01", "items": [
            {"unit": "details_enterprise", "label": "Place Details Enterprise", "tier": "enterprise", "used": 5600, "free_cap": 7000, "alert_percent": 80, "percent": 80.0, "state": "warn", "estimated_overage_paise": 0},
            {"unit": "search_ids", "label": "Text Search Essentials (IDs only)", "tier": "essentials", "used": 12, "free_cap": 70000, "alert_percent": 80, "percent": 0.0, "state": "ok", "estimated_overage_paise": 0}]}

    def usage_summary(self, token: str, start: str, end: str, limit: int) -> dict[str, Any]:
        self._go("usage_summary", (start, end, limit))
        return {"period": {"from": start, "to": end}, "costs_recorded_since": NOW.isoformat(), "totals": {"revenue_paise": 500000, "cost_paise": 120000, "margin_paise": 380000, "margin_percent": 76.0},
                "providers": [{"provider": "google", "role": "lead_search", "cost_paise": 0, "units": {"search_enterprise": 3, "details_enterprise": 40}}],
                "businesses": [{"tenant_id": str(T1), "name": "Sri Lakshmi", "demo": False, "revenue_paise": 500000, "cost_paise": 120000, "margin_paise": 380000, "negative_margin": False, "minutes": 12.5,
                                "messages_sent": 30, "lead_searches": 43, "ai_tokens": 9000, "by_provider": {"google": 0, "plivo": 120000}}]}

    def alerts_list(self, token: str, include_acknowledged: bool) -> dict[str, Any]:
        self._go("alerts_list", include_acknowledged)
        return {"items": [{"id": str(uuid.UUID(int=77)), "kind": "google_cap", "severity": "warn", "title": "Place Details Enterprise: 80% of the free monthly limit used",
                           "detail": "5600 of 7000 requests this month.", "created_at": NOW.isoformat(), "acknowledged": False}]}

    def alert_ack(self, token: str, alert_id: uuid.UUID) -> dict[str, Any]:
        self._go("alert_ack", alert_id)
        return {"id": str(alert_id), "acknowledged": True}

    def support_get(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        self._go("support_get")
        return {"require_ok": self.require_ok, "approved_until": None}

    def support_set(self, token: str, tenant_id: uuid.UUID, require_ok: bool) -> dict[str, Any]:
        self._go("support_set", require_ok)
        self.require_ok = require_ok
        return {"require_ok": require_ok, "approved_until": None}

    def support_approve(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        self._go("support_approve")
        return {"require_ok": self.require_ok, "approved_until": NOW.isoformat()}


def test_usage_and_cost_and_the_google_lines_and_the_alerts() -> None:
    client, fake = world()
    h = auth("a_owner")
    g = client.get("/v1/admin/usage/google", headers=h).json()
    assert [i["unit"] for i in g["items"]] == ["details_enterprise", "search_ids"] and g["items"][0]["state"] == "warn" and g["resets_on"] == "2026-12-01"
    u = client.get("/v1/admin/usage?from=2026-11-01&to=2026-11-14", headers=h).json()
    assert u["totals"]["margin_text"] == "₹3,800" and u["providers"][0]["provider"] == "google" and u["businesses"][0]["lead_searches"] == 43 and ("usage_summary", ("2026-11-01", "2026-11-14", 100)) in fake.calls
    assert client.get("/v1/admin/usage?from=2026-11-01", headers=h).status_code == 422
    a = client.get("/v1/admin/alerts", headers=h).json()
    assert a["items"][0]["severity"] == "warn" and ("alerts_list", False) in fake.calls
    done = client.post(f"/v1/admin/alerts/{a['items'][0]['id']}/ack", headers=h).json()
    assert done == {"id": a["items"][0]["id"], "acknowledged": True}
    c2, _ = world(NotStaffError("SM941"))
    for path in ("/v1/admin/usage/google", "/v1/admin/usage?from=2026-11-01&to=2026-11-14", "/v1/admin/alerts"):
        assert c2.get(path, headers=h).json()["error"]["code"] == "not_staff", path


def world(fail: Exception | None = None) -> tuple[Any, FakeAdmin]:
    repo = FakeAdmin(fail)
    client, _ = make_client(admin=AdminService(repo))  # type: ignore[arg-type]
    return client, repo


def test_the_console_does_not_exist_unless_the_flag_is_on() -> None:
    client, _ = make_client()
    for path in ("/v1/admin/me", "/v1/admin/businesses", "/v1/admin/audit"):
        assert client.get(path, headers=auth("a_owner")).status_code == 404, path
    assert client.get(f"/v1/tenants/{TENANT_A.id}/support-access", headers=auth("a_owner")).status_code == 404
    assert client.get("/v1/admin/me").status_code == 401   # and a request without a login is refused first


def test_me_and_the_businesses_list_in_rupees_with_paging() -> None:
    client, repo = world()
    assert client.get("/v1/admin/me", headers=auth("a_owner")).json() == {"staff_id": str(uuid.UUID(int=9)), "name": "Sia Support", "role": "support", "second_factor": True, "session_idle_limit_minutes": 30}
    page1 = client.get("/v1/admin/businesses?limit=1", headers=auth("a_owner")).json()
    assert page1["items"][0]["balance_text"] == "₹1,550" and page1["items"][0]["status"] == "live" and page1["items"][0]["plan"] == "sales_assistant" and page1["next_cursor"]
    page2 = client.get(f"/v1/admin/businesses?limit=1&cursor={page1['next_cursor']}", headers=auth("a_owner")).json()
    assert [i["name"] for i in page2["items"]] == ["Sri Lakshmi Sarees"] and page2["items"][0]["balance_text"] == "₹0" and page2["next_cursor"] is None
    assert repo.calls[-1] == ("businesses", (None, 1, ("neelambari silks (demo)", T1)))
    assert client.get("/v1/admin/businesses?cursor=not-a-cursor", headers=auth("a_owner")).json()["error"]["code"] == "bad_cursor"
    assert client.get("/v1/admin/businesses?limit=0", headers=auth("a_owner")).status_code == 422
    assert client.get("/v1/admin/businesses?q=" + "x" * 81, headers=auth("a_owner")).status_code == 422


def test_looking_at_a_business_needs_an_access_with_a_reason() -> None:
    client, repo = world()
    body = {"tenant_id": str(T1), "scope": "profile", "reason_code": "support_ticket", "reason_text": "Customer wrote in about calls"}
    got = client.post("/v1/admin/access", json=body, headers=auth("a_owner"))
    assert got.status_code == 201 and got.json()["scope"] == "profile"
    assert repo.calls[-1] == ("open_access", (T1, "profile", "support_ticket", "Customer wrote in about calls"))
    assert client.post("/v1/admin/access", json={**body, "reason_code": "whim"}, headers=auth("a_owner")).status_code == 422
    assert client.post("/v1/admin/access", json={**body, "reason_text": "ab"}, headers=auth("a_owner")).status_code == 422
    assert client.post("/v1/admin/access", json={**body, "scope": "calls"}, headers=auth("a_owner")).status_code == 422
    assert client.post("/v1/admin/access", json={**body, "extra": 1}, headers=auth("a_owner")).status_code == 422
    without = {k: v for k, v in body.items() if k != "reason_text"}
    assert client.post("/v1/admin/access", json=without, headers=auth("a_owner")).status_code == 422, "the shop sees every look: a typed reason is always required (18 Dec)"
    assert client.get(f"/v1/admin/businesses/{T1}", headers=auth("a_owner")).status_code == 422   # no access id at all
    d = client.get(f"/v1/admin/businesses/{T1}?access_id={uuid.UUID(int=77)}", headers=auth("a_owner")).json()
    assert d["support_view"] is True and d["business"]["name"] == "Neelambari Silks (demo)" and d["numbers_30d"]["calls"] == 9
    assert d["recent_calls"][0]["customer"] == "P•••••• N••••" and d["recent_calls"][0]["customer_phone"] == "+•• ••••• ••210"
    assert d["setup"]["phone_number"] is False


def test_the_databases_refusals_become_clear_api_errors() -> None:
    cases = [(NotStaffError("SM941"), 403, "not_staff"), (SecondFactorRequiredError("SM942"), 403, "second_factor_required"), (SessionEndedError("SM943"), 401, "session_ended"),
             (AccessRequiredError("SM944"), 403, "access_required"), (OwnerOkRequiredError("SM945"), 409, "owner_ok_required"), (ReasonRequiredError("SM946"), 422, "reason_required")]
    for exc, status, code in cases:
        client, _ = world(exc)
        for method, path, body in (("get", "/v1/admin/me", None), ("get", "/v1/admin/businesses", None), ("post", "/v1/admin/access", {"tenant_id": str(T1), "reason_code": "incident", "reason_text": "Calls drop after a minute"}),
                                   ("get", f"/v1/admin/businesses/{T1}?access_id={uuid.UUID(int=1)}", None), ("get", "/v1/admin/audit", None)):
            r = client.request(method.upper(), path, json=body, headers=auth("a_owner"))
            assert r.status_code == status and r.json()["error"]["code"] == code, (code, path, r.status_code, r.text)


def test_the_audit_trail_pages_and_never_names_a_customer() -> None:
    client, repo = world()
    first = client.get(f"/v1/admin/audit?tenant_id={T1}&limit=1", headers=auth("a_owner")).json()
    assert first["items"][0]["action"] == "access" and first["items"][0]["customer_visible"] is True and first["next_cursor"]
    client.get(f"/v1/admin/audit?cursor={first['next_cursor']}", headers=auth("a_owner"))
    assert repo.calls[-1][1][3] == (NOW, uuid.UUID(int=3))
    assert set(first["items"][0]) == {"id", "at", "staff", "action", "tenant_id", "scope", "reason_code", "reason_text", "target_kind", "target_id", "customer_visible"}


def test_the_shop_owners_switch_is_the_owners_alone() -> None:
    client, repo = world()
    url = f"/v1/tenants/{TENANT_A.id}/support-access"
    assert client.get(url, headers=auth("a_owner")).json() == {"require_ok": False, "approved_until": None}
    assert client.put(url, json={"require_ok": True}, headers=auth("a_owner")).json()["require_ok"] is True
    assert client.get(url, headers=auth("a_admin")).status_code == 403
    assert client.put(url, json={"require_ok": False}, headers=auth("a_admin")).status_code == 403
    assert client.put(url, json={"require_ok": "maybe"}, headers=auth("a_owner")).status_code == 422
    assert client.post(url + "/approve", headers=auth("a_owner")).json()["approved_until"] is not None
    assert client.post(url + "/approve", headers=auth("a_sales")).status_code == 403
    assert client.get(url).status_code == 401
    assert ("support_set", True) in repo.calls


def test_the_overview_shows_a_stopped_worker_on_the_top_bar_even_when_its_alert_was_acknowledged() -> None:
    repo = FakeAdmin()
    stale = {"id": str(uuid.UUID(int=78)), "kind": "worker_stale", "severity": "warn", "title": "The background worker has stopped", "detail": "The worker last reported 42 minutes ago.",
             "created_at": NOW.isoformat(), "acknowledged": True}
    base = repo.alerts_list

    def alerts(token: str, include_acknowledged: bool) -> dict[str, Any]:
        out = base(token, include_acknowledged)
        return {"items": [*out["items"], stale]}

    repo.alerts_list = alerts  # type: ignore[method-assign]
    client, _ = make_client(admin=AdminService(repo, "staging"))  # type: ignore[arg-type]
    o = client.get("/v1/admin/overview", headers=auth("a_owner")).json()
    assert o["badges"]["worker_stopped"] is True and o["badges"]["alerts_open"] == 1
    worker = [c for c in o["health"]["components"] if c["key"] == "worker"]
    assert worker == [{"key": "worker", "label": "Background worker", "state": "down", "note": "The worker last reported 42 minutes ago."}]
    assert o["health"]["issues"] == 1   # the fake database counts none; the stopped worker is one


def test_the_overview_is_one_call_with_rupee_text_and_the_environment_tag() -> None:
    repo = FakeAdmin()
    client, _ = make_client(admin=AdminService(repo, "staging"))  # type: ignore[arg-type]
    o = client.get("/v1/admin/overview", headers=auth("a_owner")).json()
    assert o["environment"] == {"key": "staging", "label": "Staging · test data"} and o["role"] == "owner"
    assert o["badges"] == {"businesses": 128, "support_open": 7, "health_issues": 2, "compliance_open": 3, "alerts_open": 1, "worker_stopped": False}
    assert o["kpis"]["mrr"] == {"paise": 24180000, "text": "₹2,41,800", "change_percent": None}
    assert o["kpis"]["active_businesses"] == {"count": 128, "added_this_week": 9, "on_free_start": 14} and o["kpis"]["calls_today"] == {"count": 3412, "connected_percent": 98.6}
    assert o["kpis"]["gross_margin"]["percent"] == 41.0 and o["kpis"]["gross_margin"]["cost_text"] == "₹83,900"
    q = o["support_queue"]
    assert q["total_open"] == 7 and q["items"][0]["priority"] == "urgent" and q["items"][0]["channel"] == "phone" and q["items"][0]["waiting_minutes"] == 12 and q["items"][0]["assignee"]["name"] == "Ravi K."
    assert [c["state"] for c in o["health"]["components"]] == ["healthy", "unknown"]
    assert o["businesses"][0]["plan_name"] == "Sales Assistant" and o["businesses"][0]["town"] == "Dharmavaram" and o["businesses"][0]["balance_text"] == "₹1,550"
    assert o["costs_this_month"]["margin_text"] == "₹1,57,900" and [p["provider"] for p in o["costs_this_month"]["providers"]] == ["cartesia", "sarvam"]
    assert o["costs_this_month"]["providers"][0]["cost_text"] == "₹38,900" and o["costs_this_month"]["providers"][0]["role"] == "voice"


def test_each_role_gets_only_its_parts_of_the_overview() -> None:
    for role, money, queue in (("owner", True, True), ("finance", True, False), ("support", False, True)):
        repo = FakeAdmin()
        repo.role = role
        client, _ = make_client(admin=AdminService(repo))  # type: ignore[arg-type]
        o = client.get("/v1/admin/overview", headers=auth("a_owner")).json()
        assert (o["kpis"]["mrr"] is not None) == money and (o["kpis"]["gross_margin"] is not None) == money and (o["costs_this_month"] is not None) == money, role
        assert (o["support_queue"] is not None) == queue, role
        assert o["kpis"]["calls_today"]["count"] == 3412 and o["badges"]["support_open"] == 7   # everyone sees the calls and the sidebar numbers


def test_search_and_the_ticket_routes() -> None:
    client, repo = world()
    s = client.get("/v1/admin/search?q=lakshmi", headers=auth("a_owner")).json()
    assert s["businesses"][0]["name"] == "Sri Lakshmi Silks" and s["invoices"][0]["total_text"] == "₹1,180" and s["tickets"] == []
    assert client.get("/v1/admin/search?q=x", headers=auth("a_owner")).status_code == 422
    assert client.get("/v1/admin/support/tickets", headers=auth("a_owner")).json() == {"items": [], "total": 0}
    assert repo.calls[-1] == ("tickets", ("active", 30))
    assert client.get("/v1/admin/support/tickets?status=weird", headers=auth("a_owner")).status_code == 422
    body = {"tenant_id": str(T1), "subject": "Invoice GST number missing", "channel": "email", "priority": "normal"}
    got = client.post("/v1/admin/support/tickets", json=body, headers=auth("a_owner"))
    assert got.status_code == 201 and got.json()["subject"] == "Invoice GST number missing" and got.json()["assignee"] is None
    for bad in ({**body, "channel": "pigeon"}, {**body, "subject": "ab"}, {**body, "priority": "meh"}, {**body, "extra": 1}):
        assert client.post("/v1/admin/support/tickets", json=bad, headers=auth("a_owner")).status_code == 422
    assert client.get("/v1/admin/businesses?sort=last_activity", headers=auth("a_owner")).status_code == 200
    assert client.get("/v1/admin/businesses?sort=random", headers=auth("a_owner")).status_code == 422
    client2, _ = world(NotStaffError("SM941"))
    for method, path in (("GET", "/v1/admin/overview"), ("GET", "/v1/admin/search?q=ab"), ("GET", "/v1/admin/support/tickets")):
        assert client2.request(method, path, headers=auth("a_owner")).json()["error"]["code"] == "not_staff", path


def test_ai_watch_lists_and_the_day_limit_is_set_in_rupees_with_a_reason() -> None:
    client, fake = world()
    repo: Any = fake
    h = auth("a_owner")
    watch = client.get("/v1/admin/ai-watch", headers=h)
    assert watch.status_code == 200 and watch.json()["items"][0]["day_percent"] == 82 and repo.calls[-1] == ("ai_watch", None)
    raised = client.put(f"/v1/admin/businesses/{T1}/ai-limit", json={"day_rupees": 20, "reason_code": "other", "reason_text": "Busy launch day"}, headers=h)
    assert raised.status_code == 200 and raised.json() == {"tenant_id": str(T1), "day_pause_paise": 2000} and repo.calls[-1] == ("ai_limit", (T1, 2000, "other", "Busy launch day"))
    reset = client.put(f"/v1/admin/businesses/{T1}/ai-limit", json={"day_rupees": None, "reason_code": "other", "reason_text": "Back to normal"}, headers=h)
    assert reset.status_code == 200 and repo.calls[-1] == ("ai_limit", (T1, None, "other", "Back to normal"))
    for bad in ({}, {"day_rupees": 501, "reason_code": "other", "reason_text": "too much"}, {"day_rupees": -1, "reason_code": "other", "reason_text": "negative"},
                {"day_rupees": 10, "reason_code": "other"}, {"day_rupees": 10, "reason_code": "other", "reason_text": "ab"}, {"day_rupees": 10, "reason_code": "whim", "reason_text": "abc"}):
        assert client.put(f"/v1/admin/businesses/{T1}/ai-limit", json=bad, headers=h).status_code == 422
    client2, _ = world(NotStaffError("SM941"))
    assert client2.get("/v1/admin/ai-watch", headers=h).json()["error"]["code"] == "not_staff"
    assert client2.put(f"/v1/admin/businesses/{T1}/ai-limit", json={"day_rupees": 5, "reason_code": "other", "reason_text": "abc"}, headers=h).json()["error"]["code"] == "not_staff"


def test_support_pauses_and_resumes_an_assistant_with_a_reason() -> None:
    client, fake = world()
    repo: Any = fake
    h = auth("a_owner")
    paused = client.post(f"/v1/admin/businesses/{T1}/assistant/pause", json={"reason_code": "incident", "reason_text": "Wrong numbers being called"}, headers=h)
    assert paused.status_code == 200 and paused.json()["status"] == "paused" and repo.calls[-1] == ("assistant_pause", (T1, "incident", "Wrong numbers being called"))
    resumed = client.post(f"/v1/admin/businesses/{T1}/assistant/resume", json={"reason_code": "customer_asked"}, headers=h)
    assert resumed.json()["status"] == "live" and repo.calls[-1] == ("assistant_resume", (T1, "customer_asked", None))
    for bad in ({}, {"reason_code": "whim"}, {"reason_code": "other", "reason_text": "ab"}, {"reason_code": "incident", "extra": 1}):
        assert client.post(f"/v1/admin/businesses/{T1}/assistant/pause", json=bad, headers=h).status_code == 422
    client2, _ = world(ReasonRequiredError("SM946"))
    r = client2.post(f"/v1/admin/businesses/{T1}/assistant/pause", json={"reason_code": "other", "reason_text": "abc"}, headers=h)
    assert r.status_code == 422 and r.json()["error"]["code"] == "reason_required"
    client3, _ = world(NotStaffError("SM941"))
    assert client3.post(f"/v1/admin/businesses/{T1}/assistant/resume", json={"reason_code": "incident"}, headers=h).json()["error"]["code"] == "not_staff"


def test_a_goodwill_credit_is_a_checked_money_action() -> None:
    from app.admin.service import GoodwillLimitError, SecondConfirmRequiredError

    client, fake = world()
    repo: Any = fake
    h = auth("a_owner")
    body = {"amount_paise": 50000, "confirm_paise": 50000, "reason_code": "billing_dispute", "reason_text": "Agreed on the call: missed calls on Monday", "idempotency_key": "click-20261114-0001"}
    got = client.post(f"/v1/admin/businesses/{T1}/goodwill-credit", json=body, headers=h)
    assert got.status_code == 201 and got.json() == {"credited_paise": 50000, "credited_text": "₹500", "balance_paise": 205000, "balance_text": "₹2,050", "replayed": False}
    assert repo.calls[-1] == ("goodwill_credit", (T1, 50000, 50000, "billing_dispute", "Agreed on the call: missed calls on Monday", "click-20261114-0001"))
    for bad in ({**body, "amount_paise": 99}, {**body, "amount_paise": 100_001}, {**body, "reason_text": "ab"}, {**body, "idempotency_key": "short"}, {**body, "reason_code": "whim"}, {**body, "extra": 1},
                {k: v for k, v in body.items() if k != "confirm_paise"}, {k: v for k, v in body.items() if k != "reason_text"}):
        assert client.post(f"/v1/admin/businesses/{T1}/goodwill-credit", json=bad, headers=h).status_code == 422
    for err, status, code in ((SecondConfirmRequiredError("SM948"), 403, "second_confirm_required"), (GoodwillLimitError("SM949"), 409, "goodwill_limit"), (ReasonRequiredError("SM946"), 422, "reason_required")):
        c, _ = world(err)
        r = c.post(f"/v1/admin/businesses/{T1}/goodwill-credit", json=body, headers=h)
        assert (r.status_code, r.json()["error"]["code"]) == (status, code)


def test_unmasking_needs_the_access_and_a_second_reason_in_words() -> None:
    client, fake = world()
    repo: Any = fake
    h = auth("a_owner")
    acc = str(uuid.UUID(int=77))
    body = {"access_id": acc, "reason_code": "incident", "reason_text": "Checking the wrong number the shop reported"}
    got = client.post(f"/v1/admin/businesses/{T1}/unmask", json=body, headers=h)
    assert got.status_code == 200 and got.json()["recent_calls"][0]["customer_phone"] == "+91 98765 43210" and got.json()["recent_chats"][0]["customer"] is None
    assert repo.calls[-1] == ("unmask", (T1, uuid.UUID(acc), "incident", "Checking the wrong number the shop reported"))
    for bad in ({k: v for k, v in body.items() if k != "reason_text"}, {**body, "reason_text": "ab"}, {**body, "reason_code": "whim"}, {k: v for k, v in body.items() if k != "access_id"}, {**body, "extra": 1}):
        assert client.post(f"/v1/admin/businesses/{T1}/unmask", json=bad, headers=h).status_code == 422
    c2, _ = world(AccessRequiredError("SM944"))
    assert c2.post(f"/v1/admin/businesses/{T1}/unmask", json=body, headers=h).json()["error"]["code"] == "access_required"
    c3, _ = world(ReasonRequiredError("SM946"))
    assert c3.post(f"/v1/admin/businesses/{T1}/unmask", json=body, headers=h).json()["error"]["code"] == "reason_required"
def test_the_ticket_thread_routes() -> None:
    client, fake = world()
    repo: Any = fake
    tid = uuid.UUID(int=22)
    h = auth("a_owner")
    got = client.get(f"/v1/admin/support/tickets/{tid}", headers=h)
    assert got.status_code == 200 and got.json()["messages"] == [] and repo.calls[-1] == ("ticket_get", tid)
    sent = client.post(f"/v1/admin/support/tickets/{tid}/reply", json={"body": "We are looking at it."}, headers=h)
    assert sent.status_code == 201 and sent.json()["status"] == "waiting" and sent.json()["messages"][0]["delivered"] is False
    assert repo.calls[-1] == ("ticket_reply", (tid, "We are looking at it.", "reply"))
    note = client.post(f"/v1/admin/support/tickets/{tid}/reply", json={"body": "Call back tomorrow", "kind": "note"}, headers=h)
    assert note.json()["messages"][0]["kind"] == "note" and repo.calls[-1][1][2] == "note"
    for bad in ({"body": ""}, {"body": "x" * 4001}, {"body": "hi", "kind": "shout"}, {"body": "hi", "extra": 1}, {}):
        assert client.post(f"/v1/admin/support/tickets/{tid}/reply", json=bad, headers=h).status_code == 422
    assert client.post(f"/v1/admin/support/tickets/{tid}/status", json={"status": "closed"}, headers=h).json()["status"] == "closed"
    assert client.post(f"/v1/admin/support/tickets/{tid}/status", json={"status": "gone"}, headers=h).status_code == 422
    staff = uuid.UUID(int=9)
    assert client.post(f"/v1/admin/support/tickets/{tid}/assign", json={"staff_id": str(staff)}, headers=h).json()["assignee"]["name"] == "Sia Support"
    assert client.post(f"/v1/admin/support/tickets/{tid}/assign", json={"staff_id": None}, headers=h).json()["assignee"] is None
    assert client.post(f"/v1/admin/support/tickets/{tid}/assign", json={}, headers=h).status_code == 422
    assert client.get("/v1/admin/support/tickets/not-an-id", headers=h).status_code == 422


def test_a_closed_ticket_refuses_a_reply_and_the_other_refusals_keep_their_words() -> None:
    from app.admin.service import TicketClosedError

    tid = uuid.UUID(int=22)
    client, _ = world(TicketClosedError("SM947"))
    r = client.post(f"/v1/admin/support/tickets/{tid}/reply", json={"body": "hello"}, headers=auth("a_owner"))
    assert r.status_code == 409 and r.json()["error"]["code"] == "ticket_closed"
    client2, _ = world(NotStaffError("SM941"))
    for method, path, body in (("GET", f"/v1/admin/support/tickets/{tid}", None), ("POST", f"/v1/admin/support/tickets/{tid}/status", {"status": "open"})):
        assert client2.request(method, path, json=body, headers=auth("a_owner")).json()["error"]["code"] == "not_staff", path


def test_canned_replies_and_notes() -> None:
    client, fake = world()
    repo: Any = fake
    h = auth("a_owner")
    cid = uuid.UUID(int=41)
    assert client.get("/v1/admin/support/canned", headers=h).json()["items"][0]["title"] == "We are looking" and repo.calls[-1] == ("canned_list", False)
    assert client.get("/v1/admin/support/canned?include_archived=true", headers=h).status_code == 200 and repo.calls[-1] == ("canned_list", True)
    saved = client.put(f"/v1/admin/support/canned/{cid}", json={"title": "We are looking", "body": "We are looking at it.", "archived": True}, headers=h)
    assert saved.status_code == 200 and saved.json()["archived"] is True and repo.calls[-1] == ("canned_save", (cid, "We are looking", "We are looking at it.", True))
    for bad in ({"title": "x", "body": "ok"}, {"title": "Title", "body": ""}, {"title": "Title", "body": "y" * 2001}, {"title": "Title", "body": "ok", "extra": 1}):
        assert client.put(f"/v1/admin/support/canned/{cid}", json=bad, headers=h).status_code == 422
    note = client.post(f"/v1/admin/businesses/{T1}/notes", json={"body": "Prefers calls after 5 pm"}, headers=h)
    assert note.status_code == 201 and note.json()["staff"]["role"] == "support" and repo.calls[-1] == ("note_add", (T1, "Prefers calls after 5 pm"))
    assert client.post(f"/v1/admin/businesses/{T1}/notes", json={"body": ""}, headers=h).status_code == 422
    assert client.get(f"/v1/admin/businesses/{T1}/notes?limit=5", headers=h).json() == {"items": []} and repo.calls[-1] == ("notes_list", (T1, 5))


def test_the_money_screens() -> None:
    client, fake = world()
    repo: Any = fake
    h = auth("a_owner")
    s = client.get("/v1/admin/money/summary?from=2026-11-01&to=2026-11-14", headers=h).json()
    assert s["mrr_text"] == "₹2,418" and s["active_by_plan"][0]["mrr_text"] == "₹5,997" and s["movement"]["mrr_delta_text"] == "-₹1,500" and s["topups"]["total_text"] == "₹2,360"
    assert s["failed_payments"]["past_due_now"] == 1 and s["test_mode"] is True and s["movement"]["recorded_since"] is not None and repo.calls[-1] == ("money_summary", ("2026-11-01", "2026-11-14"))
    assert client.get("/v1/admin/money/summary?from=2026-11-01", headers=h).status_code == 422
    first = client.get("/v1/admin/money/invoices?from=2026-11-01&to=2026-11-14&limit=1", headers=h).json()
    assert first["items"][0]["total_text"] == "₹1,180" and first["next_cursor"]
    second = client.get(f"/v1/admin/money/invoices?from=2026-11-01&to=2026-11-14&limit=1&cursor={first['next_cursor']}", headers=h).json()
    assert second["next_cursor"] is None and repo.calls[-1][1][3] is not None
    assert client.get("/v1/admin/money/invoices?from=2026-11-01&to=2026-11-14&cursor=garbage", headers=h).json()["error"]["code"] == "bad_cursor"
    csv = client.get("/v1/admin/money/invoices.csv?from=2026-11-01&to=2026-11-14", headers=h)
    assert csv.status_code == 200 and csv.headers["content-type"].startswith("text/csv") and "attachment" in csv.headers["content-disposition"]
    lines = csv.text.splitlines()
    assert lines[0].startswith("# Stack19 invoices 2026-11-01 to 2026-11-14 (TEST MODE") and lines[1].startswith("number,kind,business")
    assert lines[2] == '"S19-2026-000001","topup","\'=cmd Sri Lakshmi","27AAPFU0939F1ZV",1000.00,180.00,1180.00,"2026-11-13T10:00:00+00:00","","",0.00,0.00,0.00,""', lines[2]   # a leading = is defused for a spreadsheet
    assert client.get("/v1/admin/money/failed-payments", headers=h).json()["items"][0]["status"] == "past_due"
    c2, _ = world(NotStaffError("SM941"))
    for path in ("/v1/admin/money/summary?from=2026-11-01&to=2026-11-14", "/v1/admin/money/failed-payments", "/v1/admin/support/canned"):
        assert c2.get(path, headers=h).json()["error"]["code"] == "not_staff", path


# ============================================================================ launch support gaps (25 Nov 2026)
def test_staff_find_by_email_read_a_statement_take_credits_back_and_see_failing_webhooks() -> None:
    client, fake = world()
    repo: Any = fake
    repo.find_by_email = lambda token, email: (repo._go("find_by_email", email), {"businesses": [row(T1, "Neelambari Silks (demo)")]})[1]
    repo.statement = lambda token, tid, start, end, limit, before: (repo._go("statement", (tid, start, end, limit, before)), {"items": [], "has_more": False, "next_before": None, "opening_paise": 0, "closing_paise": 0, "balance_paise": 155000})[1]
    repo.wallet_debit = lambda token, tid, amount, confirm, code, text, key: (repo._go("wallet_debit", (tid, amount, confirm, code, text, key)), {"debited_paise": amount, "balance_paise": 155000 - amount, "replayed": False})[1]
    repo.webhook_failures = lambda token, limit: (repo._go("webhook_failures", limit), {"items": [{"tenant_id": str(T1), "business_name": "Neelambari Silks (demo)", "endpoint_id": str(uuid.UUID(int=8)), "failing_since": NOW.isoformat(), "events": ["lead.created"], "dead_7d": 3, "last_error": "timeout", "last_status_code": None}]})[1]
    h = auth("a_owner")
    assert client.get("/v1/admin/businesses/by-email", params={"email": "owner@example.test"}, headers=h).json()["businesses"][0]["tenant_id"] == str(T1)
    assert client.get("/v1/admin/businesses/by-email", headers=h).status_code == 422
    assert client.get(f"/v1/admin/businesses/{T1}/statement", params={"limit": 500}, headers=h).json()["balance_paise"] == 155000 and repo.calls[-1] == ("statement", (T1, None, None, 200, None))
    body = {"amount_paise": 1000, "confirm_paise": 1000, "reason_code": "billing_dispute", "reason_text": "Agreed on the call", "idempotency_key": "click-debit-0001"}
    got = client.post(f"/v1/admin/businesses/{T1}/wallet-debit", json=body, headers=h)
    assert got.status_code == 201 and got.json() == {"debited_paise": 1000, "debited_text": "₹10", "balance_paise": 154000, "balance_text": "₹1,540", "replayed": False}
    assert repo.calls[-1] == ("wallet_debit", (T1, 1000, 1000, "billing_dispute", "Agreed on the call", "click-debit-0001"))
    for bad in ({**body, "amount_paise": 99}, {**body, "reason_text": "ab"}, {**body, "idempotency_key": "short"}, {k: v for k, v in body.items() if k != "confirm_paise"}):
        assert client.post(f"/v1/admin/businesses/{T1}/wallet-debit", json=bad, headers=h).status_code == 422
    assert client.get("/v1/admin/webhook-failures", headers=h).json()["items"][0]["dead_7d"] == 3


def test_the_computed_alert_kinds_are_accepted_by_the_alerts_answer() -> None:
    from app.admin.service import AlertOut

    for kind in ("worker_stale", "quiet_line", "wallet_low", "webhook_failing", "kyc_pending"):
        assert AlertOut.model_validate({"id": str(uuid.UUID(int=1)), "kind": kind, "severity": "warn", "title": "t", "detail": None, "created_at": NOW.isoformat(), "acknowledged": False}).kind == kind


def test_an_alert_kind_the_api_does_not_know_never_breaks_the_staff_list() -> None:
    from app.admin.service import AdminService

    base = {"severity": "warn", "title": "t", "detail": None, "created_at": NOW.isoformat(), "acknowledged": False}
    rows = [{"id": str(uuid.UUID(int=1)), "kind": "telephony_setting", **base}, {"id": str(uuid.UUID(int=2)), "kind": "recording_deletion", **base},
            {"id": str(uuid.UUID(int=3)), "kind": "a_kind_from_a_newer_database", **{**base, "severity": "loud"}}, {"id": "not-an-id", "kind": "google_cap", **base}, "junk"]
    repo: Any = FakeAdmin(None)
    repo.alerts_list = lambda token, include: {"items": rows}
    got = AdminService(repo).alerts("t", False)
    assert [(a.kind, a.severity) for a in got.items] == [("telephony_setting", "warn"), ("recording_deletion", "warn"), ("other", "warn")], "a broken row is skipped, the rest are shown"


def test_every_alert_kind_the_database_allows_is_known_to_the_api() -> None:
    import re
    from pathlib import Path

    from app.admin.service import ALERT_KINDS

    migrations = sorted((Path(__file__).resolve().parents[3] / "supabase" / "migrations").glob("*.sql"))
    last = ""
    for path in migrations:   # the newest definition of the check wins (each migration drops and re-adds it)
        found = re.findall(r"alerts_kind_check check \(kind in \(([^)]*)\)\)", path.read_text(encoding="utf-8"))
        if found:
            last = found[-1]
    allowed = set(re.findall(r"'([a-z_]+)'", last))
    assert allowed and allowed <= ALERT_KINDS, f"kinds the database allows but the API does not know: {sorted(allowed - ALERT_KINDS)}"


def test_staff_resend_an_invoice_to_the_owner_of_that_business() -> None:
    from datetime import UTC, datetime

    from app.billing.mail import FakeEmailSender

    mail = FakeEmailSender()
    repo: Any = FakeAdmin(None)
    invoice = {"number": "S19-2627-000001", "kind": "topup", "issued_at": datetime(2026, 11, 20, 10, 0, tzinfo=UTC).isoformat(), "subtotal_paise": 100000, "gst_paise": 18000, "total_paise": 118000, "cgst_paise": 9000, "sgst_paise": 9000, "igst_paise": 0,
               "tax_split": "cgst_sgst", "against_number": None, "gst_percent": 18.0, "buyer_name": "Neelambari Silks", "buyer_gstin": None, "buyer_state_code": "36", "seller_name": None, "seller_gstin": None, "seller_address": None, "seller_sac": None}
    repo.invoice_resend = lambda token, tid, number, code, text: (repo._go("invoice_resend", (tid, number, code, text)), {"to": "owner@example.test", "invoice": invoice})[1]
    client, _ = make_client(admin=AdminService(repo), mail_sender=mail)
    body = {"reason_code": "customer_asked", "reason_text": "They lost the first e-mail"}
    got = client.post(f"/v1/admin/businesses/{T1}/invoices/S19-2627-000001/resend", json=body, headers=auth("a_owner"))
    assert got.status_code == 200 and got.json() == {"sent": True, "to_hint": "o***@example.test"}
    assert repo.calls[-1] == ("invoice_resend", (T1, "S19-2627-000001", "customer_asked", "They lost the first e-mail"))
    assert [m.to for m in mail.sent] == ["owner@example.test"] and "S19-2627-000001" in mail.sent[0].subject
    for bad in ({**body, "reason_text": "ab"}, {**body, "reason_code": "because"}, {"reason_code": "other"}):
        assert client.post(f"/v1/admin/businesses/{T1}/invoices/S19-2627-000001/resend", json=bad, headers=auth("a_owner")).status_code == 422
    assert client.post(f"/v1/admin/businesses/{T1}/invoices/not-a-number/resend", json=body, headers=auth("a_owner")).status_code == 422
    no_mail, _ = make_client(admin=AdminService(repo))
    assert no_mail.post(f"/v1/admin/businesses/{T1}/invoices/S19-2627-000001/resend", json=body, headers=auth("a_owner")).json()["error"]["code"] == "mail_unavailable"


def test_a_ticket_a_shop_made_in_the_app_is_listed_and_read(monkeypatch: pytest.MonkeyPatch) -> None:
    """Channel `app`, and a first message of kind `request` that no staff member wrote (the database sends a staff object of nulls)."""
    client, repo = world()
    thread = {**repo._thread(uuid.UUID(int=21)), "channel": "app", "subject": "Set up hubspot",
              "messages": [{"id": str(uuid.UUID(int=31)), "kind": "request", "at": NOW.isoformat(), "staff": {"id": None, "name": None, "role": None}, "body": "Please connect it", "delivered": False}]}
    row = {k: v for k, v in thread.items() if k != "messages"}
    monkeypatch.setattr(repo, "tickets", lambda token, status, limit: {"items": [row], "total": 1})
    monkeypatch.setattr(repo, "ticket_get", lambda token, ticket_id: thread)
    listed = client.get("/v1/admin/support/tickets", headers=auth("a_owner"))
    assert listed.status_code == 200 and listed.json()["items"][0]["channel"] == "app"
    got = client.get(f"/v1/admin/support/tickets/{uuid.UUID(int=21)}", headers=auth("a_owner"))
    assert got.status_code == 200 and got.json()["messages"][0]["kind"] == "request" and got.json()["messages"][0]["staff"] is None
    assert client.post("/v1/admin/support/tickets", json={"tenant_id": str(T1), "subject": "By hand", "channel": "app"}, headers=auth("a_owner")).status_code == 422
