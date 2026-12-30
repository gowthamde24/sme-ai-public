"""fast-reads, numbers and billing pages (30 Dec 2026): GET /numbers, GET /phone-kyc/business, GET /billing/usage-by-employee and GET /employees/copy read their independent parts side by side, and the
numbers page shows the STORED verification (business_kyc.shown_as). The side-by-side answers must be EXACTLY the old one-after-another answers; the old code is kept here verbatim (from 35c1d9c2)."""

# ruff: noqa: E501

from __future__ import annotations

import itertools
import uuid
from types import SimpleNamespace
from typing import Any

import pytest

from app.business_kyc import routes as kyc_routes
from app.numbers import routes as numbers_routes
from app.numbers.routes import NumberOut, NumbersOut, StockAlertsOut
from app.tenancy.models import Role

TENANT = uuid.UUID("11111111-1111-4111-8111-111111111111")
ROLES = [Role.OWNER, Role.ADMIN, Role.SALES, Role.VIEWER]


def ctx(role: Role) -> Any:
    return SimpleNamespace(principal=SimpleNamespace(token="tok", user_id=uuid.UUID(int=7), email="owner@example.test"), tenant=SimpleNamespace(id=TENANT, name="Shop", slug="shop"), role=role)


def outcome(fn: Any, *args: Any) -> Any:
    try:
        got = fn(*args)
        if hasattr(got, "body"):
            return ("ok", got.status_code, bytes(got.body))
        return ("ok", got.model_dump(mode="json") if hasattr(got, "model_dump") else got)
    except Exception as exc:  # noqa: BLE001
        return ("error", type(exc).__name__, getattr(exc, "status_code", None), str(exc))


# ======================================================================================== GET /numbers
def old_my_numbers(ctx: Any, runtime: Any) -> Any:
    reader = getattr(runtime, "number_listing", None) or numbers_routes._service(runtime)
    alerts: StockAlertsOut | None
    try:
        alerts = StockAlertsOut(mobile=bool(reader.stock_alerts(ctx.principal.token, ctx.tenant.id).get("mobile")))
    except Exception:  # noqa: BLE001
        alerts = None
    rows = reader.numbers(ctx.principal.token, ctx.tenant.id)
    return NumbersOut(numbers=[NumberOut(**n) for n in rows], stock_alerts=alerts, **numbers_routes._rent(runtime, ctx, rows))


ROW = {"id": None, "number": "+919800000001", "display": "+91 98000 00001", "type": "mobile", "state": "calls_on", "ready_hint": None, "monthly_price_paise": 49900, "paid_until": "2027-01-18T04:00:00+00:00", "renews": True, "label": None, "takes_real_calls": False, "takes_real_calls_reason": "not_live"}


class Listing:
    def __init__(self, alerts: str, rows: str) -> None:
        self.alerts, self.rows = alerts, rows

    def stock_alerts(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        if self.alerts == "fails":
            raise RuntimeError("tick down")
        return {"mobile": self.alerts == "on"}

    def numbers(self, token: str, tenant_id: uuid.UUID) -> list[dict[str, Any]]:
        if self.rows == "fails":
            raise RuntimeError("numbers down")
        return [dict(ROW)] if self.rows == "one" else []


class Pricing:
    def __init__(self, kind: str) -> None:
        self.kind = kind

    def balance(self, token: str, tenant_id: uuid.UUID, *, exempt: bool = False) -> Any:
        if self.kind == "fails":
            raise RuntimeError("wallet down")
        return SimpleNamespace(balance_paise=8850, owed_paise=0)


def dpdp(kind: str) -> Any:
    if kind == "none":
        return None

    def lapse(token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        if kind == "fails":
            raise RuntimeError("lapse down")
        return {"exempt": kind == "exempt"}

    return SimpleNamespace(repository=SimpleNamespace(lapse_status=lapse))


@pytest.mark.parametrize(("alerts", "rows", "wallet", "flag"), list(itertools.product(["on", "off", "fails"], ["one", "none", "fails"], ["ok", "fails", "none"], ["paying", "exempt", "fails"])))
def test_numbers_is_the_same_as_the_old_one_after_another_code(alerts: str, rows: str, wallet: str, flag: str) -> None:
    def build() -> Any:
        return SimpleNamespace(number_listing=Listing(alerts, rows), pricing=None if wallet == "none" else Pricing(wallet), dpdp=dpdp(flag))

    assert outcome(numbers_routes.my_numbers, ctx(Role.OWNER), build()) == outcome(old_my_numbers, ctx(Role.OWNER), build())


# ======================================================================================== GET /phone-kyc/business
def old_status(ctx: Any, runtime: Any) -> Any:
    service = kyc_routes._service(runtime)
    out = service.status(ctx.principal.token, ctx.tenant.id)
    if out["state"] == "waiting_for_line" and ctx.role == Role.OWNER:
        out = kyc_routes._retry(service, ctx, out)
    reserve = service.reserve_info(ctx.principal.token, ctx.tenant.id)
    short = {"can_afford": False} if out.get("can_afford") is False else {}
    return {**out, "reserve": reserve, **old_hold(runtime, ctx, reserve), **short}


def old_hold(runtime: Any, ctx: Any, reserve: Any) -> dict[str, Any]:
    from app.pricing.routes import _billing_exempt

    if reserve is None:
        return {}
    if reserve.get("state") in ("held", "applied"):
        return {"hold_paise": 0, "can_afford": True}
    exempt = _billing_exempt(runtime, ctx.principal.token, ctx.tenant.id)
    hold = 0 if exempt else int(reserve.get("price_paise") or 0)
    if exempt or hold == 0:
        return {"hold_paise": hold, "can_afford": True}
    pricing = getattr(runtime, "pricing", None)
    try:
        balance = pricing.balance(ctx.principal.token, ctx.tenant.id, exempt=False).balance_paise if pricing is not None else None
    except Exception:  # noqa: BLE001
        balance = None
    return {"hold_paise": hold, "can_afford": True if balance is None else int(balance) >= hold}


class Kyc:
    """`retry_waiting` changes the reserve, as the real one can: the route must read the reserve AFTER the retry."""

    def __init__(self, state: str, reserve: str, retry: str) -> None:
        self.state, self.reserve, self.retry = state, reserve, retry
        self.retried = False

    def status(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        if self.state == "fails":
            raise RuntimeError("status down")
        return {"state": self.state, "reason": None, "words": None}

    def retry_waiting(self, token: str, tenant_id: uuid.UUID, email: str, name: str) -> dict[str, Any]:
        self.retried = True
        if self.retry == "fails":
            raise RuntimeError("retry down")
        return {"state": "in_progress", "reason": None, "words": None}

    def reserve_info(self, token: str, tenant_id: uuid.UUID) -> Any:
        if self.reserve == "fails":
            raise RuntimeError("reserve down")
        if self.reserve == "none":
            return None
        if self.retried:
            return {"state": "held", "price_paise": 49900}
        return {"state": self.reserve, "price_paise": 49900}


@pytest.mark.parametrize(("role", "state", "reserve", "retry", "wallet", "flag"), list(itertools.product([Role.OWNER, Role.ADMIN], ["in_progress", "waiting_for_line", "fails"], ["open", "held", "none", "fails"], ["ok", "fails"], ["ok", "fails", "none"], ["paying", "exempt"])))
def test_kyc_status_is_the_same_as_the_old_one_after_another_code(role: Role, state: str, reserve: str, retry: str, wallet: str, flag: str) -> None:
    def build() -> Any:
        return SimpleNamespace(business_kyc=Kyc(state, reserve, retry), pricing=None if wallet == "none" else Pricing(wallet), dpdp=dpdp(flag))

    assert outcome(kyc_routes.status, ctx(role), build()) == outcome(old_status, ctx(role), build())


# ======================================================================================== GET /billing/usage-by-employee
def _usage(days: int) -> dict[str, Any]:
    """The shape test_payments_due uses, with spending that differs per period so the pace is really computed from the 7-day answer."""
    row = {"employee_id": "00000000-0000-4000-8000-000000000001", "name": "Priya", "role": "sales", "is_default": True, "status": "on", "spent_paise": 700 * days, "calls": days, "minutes": 3.0, "avg_paise_per_call": 700, "avg_call_seconds": 68, "share": None}
    return {"days": days, "total_spent_paise": 1000 * days + (500 if days == 7 else 0), "employees": [row], "searches": {"spent_paise": 0, "searches": 0, "share": None}, "balance_paise": 50000, "spent_24h_paise": 1000, "calls_30d": 30, "calls_from": "calls", "last_top_up": None}


class Insights:
    def __init__(self, fails: int | None) -> None:
        self.fails = fails

    def usage_by_employee(self, token: str, tenant_id: uuid.UUID, days: int) -> dict[str, Any]:
        if self.fails == days:
            raise RuntimeError(f"usage {days} down")
        return _usage(days)


def old_usage(ctx: Any, runtime: Any, days: int) -> Any:
    from app.insights.routes import PACE_DAYS, UsageByEmployeeOut, _days, _repo, pace, rent_row
    from app.pricing.inr import inr

    d = _repo(runtime).usage_by_employee(ctx.principal.token, ctx.tenant.id, _days(days))
    employees = [
        {**e, "spent_text": inr(int(e["spent_paise"])), "avg_per_call_text": inr(int(e["avg_paise_per_call"])) if e.get("avg_paise_per_call") is not None else None}
        for e in d.get("employees") or []
    ]
    s = d.get("searches") or {"spent_paise": 0, "searches": 0, "share": None}
    top = d.get("last_top_up")
    week = d if int(d["days"]) == PACE_DAYS else _repo(runtime).usage_by_employee(ctx.principal.token, ctx.tenant.id, PACE_DAYS)
    daily, runway = pace(week, int(d["balance_paise"]))
    return UsageByEmployeeOut.model_validate({
        "days": d["days"], "total_spent_paise": d["total_spent_paise"], "total_spent_text": inr(int(d["total_spent_paise"])), "employees": employees,
        "searches": {**s, "spent_text": inr(int(s["spent_paise"]))}, "balance_paise": d["balance_paise"], "balance_text": inr(int(d["balance_paise"])),
        "daily_spend_paise": daily, "runway_days": runway, "runway_text": None if runway is None else ("about 1 day" if runway == 1 else f"about {runway} days"),
        "spent_24h_paise": d["spent_24h_paise"], "spent_24h_text": inr(int(d["spent_24h_paise"])), "calls_30d": d["calls_30d"], "calls_from": "calls" if d.get("calls_from") == "calls" else "charges",
        "last_top_up": None if not top else {**top, "amount_text": inr(int(top["amount_paise"]))},
        "rent": rent_row(d),
    })


@pytest.mark.parametrize(("days", "fails"), list(itertools.product([30, 7, 90], [None, 30, 7, 90])))
def test_usage_by_employee_is_the_same_as_the_old_one_after_another_code(days: int, fails: int | None) -> None:
    from app.insights import routes as r

    def run(fn: Any) -> Any:
        try:
            got = fn()
            return ("ok", got.model_dump(mode="json"))
        except Exception as exc:  # noqa: BLE001
            return ("error", type(exc).__name__, str(exc))

    rt = SimpleNamespace(insights=Insights(fails))
    assert run(lambda: r.usage_by_employee(ctx(Role.OWNER), rt, days)) == run(lambda: old_usage(ctx(Role.OWNER), rt, days))  # type: ignore[arg-type]


# ======================================================================================== GET /employees/copy
def old_copy_form(ctx: Any, runtime: Any) -> Any:
    from app.conversation.picker import voice_state
    from app.conversation.voices import default_config
    from app.employees import copy_routes as _module

    cr: Any = _module
    NAMES, _json, _on, _run, _shop, copies = cr.NAMES, cr._json, cr._on, cr._run, cr._shop, cr.copies

    repo = _on(runtime)
    listed = _run(repo.employees, ctx.principal.token, ctx.tenant.id).get("employees") or []
    main: dict[str, Any] = next((e for e in listed if e.get("is_default")), {})
    taken = {str(e.get("name") or "").casefold() for e in listed}
    business, language, held = _shop(runtime, ctx)
    _, gender = voice_state(runtime, ctx) if runtime.workspace is not None else ({}, "female")
    config = default_config()
    if not config.has_voices(language):
        language = "en"
    voices = [{"id": v.id, "name": v.name, "gender": v.gender, "language": v.language, "suggested": v.id == config.default_for(language, v.gender).id} for v in config.voices_of(language, listed_only=True)]
    return _json({
        "main": {"id": main.get("id"), "name": main.get("name"), "gender": gender},
        "language": language, "business_type": business,
        "gender": "female" if gender == "male" else "male",   # the other one than the main assistant's: callers hear at once that somebody else answers
        "names": {g: [n for n in names if n.casefold() not in taken][:3] for g, names in NAMES.items()},
        "voices": voices,
        "rules": [r for r in copies.RULES if r not in held],
        "questions": bool(getattr(runtime, "employee_questions", False)),   # may the form ask what the job needs (question_routes.py)?
    })


@pytest.mark.parametrize(("listed", "shop", "voice"), list(itertools.product(["two", "none", "fails"], ["ok", "fails"], ["male", "female", "no_workspace"])))
def test_copy_form_is_the_same_as_the_old_one_after_another_code(monkeypatch: pytest.MonkeyPatch, listed: str, shop: str, voice: str) -> None:
    from app.conversation import picker
    from app.employees import copy_routes
    from app.errors import ApiError

    def employees(token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        if listed == "fails":
            raise ApiError(503, "employees_unavailable", "down")
        return {"employees": [{"id": "e1", "name": "Meera", "is_default": True}, {"id": "e2", "name": "Ravi"}] if listed == "two" else []}

    monkeypatch.setattr(copy_routes, "_on", lambda runtime: SimpleNamespace(employees=employees))
    monkeypatch.setattr(copy_routes, "_run", lambda fn, *a: fn(*a))
    monkeypatch.setattr(copy_routes, "_shop", lambda runtime, c: ("textiles", "te", ["prices"]) if shop == "ok" else ("generic", "en", []))
    monkeypatch.setattr(picker, "voice_state", lambda runtime, c: ({}, voice))
    rt = SimpleNamespace(workspace=None if voice == "no_workspace" else object(), employee_questions=True)
    assert outcome(copy_routes.copy_form, ctx(Role.OWNER), rt) == outcome(old_copy_form, ctx(Role.OWNER), rt)


def test_the_usage_case_really_answers() -> None:
    from app.insights import routes as r

    body = r.usage_by_employee(ctx(Role.OWNER), SimpleNamespace(insights=Insights(None)), 30).model_dump(mode="json")  # type: ignore[arg-type]
    assert body["days"] == 30 and body["daily_spend_paise"] is not None
