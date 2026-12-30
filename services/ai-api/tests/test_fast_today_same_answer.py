"""fast-reads, Today reads (30 Dec 2026): GET /jobs/today, /today/morning, /ai-assistant/knows, the Lead Finder availability (one allowance read) and GET /calls/{id} read their independent parts side by
side. The answer must be EXACTLY the old one-after-another answer on the same data, for every role, with every failing read; the old code is kept here verbatim (from 35c1d9c2) as the reference."""

# ruff: noqa: E501

from __future__ import annotations

import itertools
import threading
import uuid
from types import SimpleNamespace
from typing import Any

import pytest

from app.assistant_knows import routes as knows_routes
from app.assistant_knows.service import derive, not_available
from app.errors import ApiError
from app.jobs import listing
from app.jobs import needs as needs_mod
from app.jobs import routes as jobs_routes
from app.lead_finder import service as lf_service
from app.lead_finder.errors import NotForThisBusinessError
from app.lead_finder.models import AvailabilityOut, UpgradeNote
from app.tenancy.models import Role
from app.tenancy.repository import Forbidden, RepositoryError, TokenRejected
from app.today import morning, service
from app.today import routes as today_routes

TENANT = uuid.UUID("11111111-1111-4111-8111-111111111111")
ROLES = [Role.OWNER, Role.ADMIN, Role.SALES, Role.VIEWER]


def ctx(role: Role) -> Any:
    return SimpleNamespace(principal=SimpleNamespace(token="tok", user_id=uuid.UUID(int=7)), tenant=SimpleNamespace(id=TENANT, name="Shop", slug="shop"), role=role)


def outcome(fn: Any, *args: Any) -> Any:
    try:
        got = fn(*args)
        if hasattr(got, "body"):   # a Response
            return ("ok", got.status_code, bytes(got.body), dict(got.headers))
        return ("ok", got.model_dump(mode="json") if hasattr(got, "model_dump") else got)
    except Exception as exc:  # noqa: BLE001
        return ("error", type(exc).__name__, getattr(exc, "status", None), str(exc))


# ======================================================================================== /today/morning
def old_get_today_morning(ctx: Any, runtime: Any) -> Any:
    repo = today_routes._repo(runtime)
    raw = repo.morning(ctx.principal.token, ctx.tenant.id)
    today = service.shape_today(repo.today_summary(ctx.principal.token, ctx.tenant.id))
    today_routes._attach_test_calls(runtime, ctx, today.needs_you)
    lanes = today_routes._team_lanes(runtime, ctx)
    try:
        return morning.shape_morning(raw, today, lanes, ctx.tenant.name, today_routes._credits(runtime, ctx), old_setup_extras(runtime, ctx))
    except (KeyError, TypeError, ValueError, AttributeError):
        raise ApiError(502, "bad_gateway", "Today answer could not be read.") from None


def old_setup_extras(runtime: Any, ctx: Any) -> dict[str, bool | None]:
    """cbc747ff today/routes.py _setup_extras, verbatim (removed from the module on 30 Dec 2026: unused)."""
    out: dict[str, bool | None] = {"opening_hours": None, "handover_rules": None}
    visits = getattr(runtime, "visits", None)
    if visits is not None:
        try:
            out["opening_hours"] = not bool(visits.settings_get(ctx.principal.token, ctx.tenant.id).get("is_default"))
        except Exception:  # noqa: BLE001, S110 - the old code logged and left the step out
            pass
    call_settings = getattr(runtime, "call_settings", None)
    if call_settings is not None and ctx.role in (Role.OWNER, Role.ADMIN):
        try:
            out["handover_rules"] = bool(call_settings.get(ctx.principal.token, ctx.tenant.id).settings.handover)
        except Exception:  # noqa: BLE001, S110 - the old code logged and left the step out
            pass
    return out


class MorningRepo:
    def __init__(self, morning_kind: str, summary_kind: str) -> None:
        self.morning_kind, self.summary_kind = morning_kind, summary_kind

    def morning(self, token: str, tenant_id: uuid.UUID) -> Any:
        if self.morning_kind == "fails":
            raise RuntimeError("morning down")
        if self.morning_kind == "bad":
            return {"oops": 1}
        return MORNING_RAW

    def today_summary(self, token: str, tenant_id: uuid.UUID) -> Any:
        if self.summary_kind == "fails":
            raise RepositoryError("summary down")
        return {"cards": {"waiting": 0, "money_held_paise": 0, "orders_open": 0}, "needs_you": [], "recent": []}


def _morning_raw() -> Any:
    """A real-shaped morning answer: the one the existing morning tests use."""
    from tests import test_today_morning as tm

    return tm.raw()


MORNING_RAW: Any = None


class Pricing:
    def __init__(self, kind: str) -> None:
        self.kind = kind

    def balance(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        if self.kind == "fails":
            raise RuntimeError("wallet down")
        return {"balance_paise": 123456}


class Visits:
    def __init__(self, kind: str) -> None:
        self.kind = kind

    def settings_get(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        if self.kind == "fails":
            raise RuntimeError("visits down")
        return {"is_default": self.kind == "default"}


class CallSettings:
    def __init__(self, kind: str) -> None:
        self.kind = kind

    def get(self, token: str, tenant_id: uuid.UUID) -> Any:
        if self.kind == "fails":
            raise RuntimeError("settings down")
        return SimpleNamespace(settings=SimpleNamespace(handover=["someone"] if self.kind == "set" else []))


MORNING_CASES = list(itertools.product(ROLES, ["ok", "fails", "bad"], ["ok", "fails"], ["ok", "fails", "none"], ["saved", "default", "fails", "none"], ["set", "empty", "fails", "none"]))


@pytest.mark.parametrize(("role", "morning_kind", "summary_kind", "wallet", "visits", "settings"), MORNING_CASES)
def test_morning_is_the_same_as_the_old_one_after_another_code(role: Role, morning_kind: str, summary_kind: str, wallet: str, visits: str, settings: str) -> None:
    global MORNING_RAW
    if MORNING_RAW is None:
        MORNING_RAW = _morning_raw()

    def build() -> Any:
        return SimpleNamespace(
            today=MorningRepo(morning_kind, summary_kind), calls=None, ai_team=None,
            pricing=None if wallet == "none" else Pricing(wallet),
            visits=None if visits == "none" else Visits(visits),
            call_settings=None if settings == "none" else CallSettings(settings),
        )

    assert outcome(today_routes.get_today_morning, ctx(role), build()) == outcome(old_get_today_morning, ctx(role), build())


# ======================================================================================== /ai-assistant/knows
def old_knows(ctx: Any, runtime: Any) -> Any:
    repo = runtime.assistant_knows
    if repo is None:
        return not_available("unavailable")
    try:
        raw = repo.fact_pack(ctx.principal.token, ctx.tenant.id)
    except TokenRejected:
        raise
    except Forbidden:
        return not_available("refused")
    except RepositoryError:
        return not_available("unavailable")
    training, training_ok = knows_routes._training(runtime, ctx)
    return derive(raw, knows_routes._profile(runtime, ctx), training, training_ok=training_ok, pack_id=knows_routes._pack_id(runtime, ctx))


class Facts:
    def __init__(self, kind: str) -> None:
        self.kind = kind

    def fact_pack(self, token: str, tenant_id: uuid.UUID) -> Any:
        errors: dict[str, Exception] = {"token": TokenRejected("x"), "refused": Forbidden("x"), "repo": RepositoryError("x"), "other": RuntimeError("x")}
        if self.kind in errors:
            raise errors[self.kind]
        return {"business_name": "Shop", "products": [{"name": "Silk saree"}], "hours": None}


def _src(kind: str, value: Any) -> Any:
    def read(*_a: Any) -> Any:
        if kind == "fails":
            raise RuntimeError("down")
        return value

    return read


@pytest.mark.parametrize(("role", "facts", "training", "profile", "pack"), list(itertools.product([Role.OWNER, Role.ADMIN], ["ok", "token", "refused", "repo", "other", "none"], ["ok", "fails", "none"], ["ok", "fails", "none"], ["ok", "fails", "none"])))
def test_knows_is_the_same_as_the_old_one_after_another_code(monkeypatch: pytest.MonkeyPatch, role: Role, facts: str, training: str, profile: str, pack: str) -> None:
    from datetime import UTC, datetime

    def build() -> Any:
        return SimpleNamespace(
            assistant_knows=None if facts == "none" else Facts(facts),
            talk_training=None if training == "none" else SimpleNamespace(get=_src(training, {"handover": {"person": "owner"}})),
            workspace=None if profile == "none" else SimpleNamespace(business=_src(profile, {"name": "Shop", "city": "Hyderabad"})),
            packs=None if pack == "none" else SimpleNamespace(workspace_pack=_src(pack, {"pack_id": "textiles"})),
        )

    at = datetime(2026, 12, 30, 6, 0, tzinfo=UTC)
    monkeypatch.setattr(knows_routes, "derive", lambda *a, **k: derive(*a, **{**k, "now": at}))
    new = outcome(knows_routes.knows, ctx(role), build())
    old = outcome(lambda c, r: old_knows_at(c, r, at), ctx(role), build())
    assert new == old


def old_knows_at(ctx: Any, runtime: Any, at: Any) -> Any:
    repo = runtime.assistant_knows
    if repo is None:
        return not_available("unavailable")
    try:
        raw = repo.fact_pack(ctx.principal.token, ctx.tenant.id)
    except TokenRejected:
        raise
    except Forbidden:
        return not_available("refused")
    except RepositoryError:
        return not_available("unavailable")
    training, training_ok = knows_routes._training(runtime, ctx)
    return derive(raw, knows_routes._profile(runtime, ctx), training, training_ok=training_ok, pack_id=knows_routes._pack_id(runtime, ctx), now=at)


# ======================================================================================== /jobs/today (the composition: readers, names, waiting items, ETag)
def old_jobs_of(runtime: Any, token: str, tenant_id: uuid.UUID, needs: Any = None) -> list[dict[str, Any]]:
    metas = listing.metas_of(runtime, token, tenant_id)
    counts = needs_mod.count_by_job(needs if needs is not None else needs_mod.items_of(runtime, token, tenant_id))
    out: list[dict[str, Any]] = []
    for kind, _ in listing._READERS:
        job = listing.read_one(runtime, token, tenant_id, kind)
        if job is not None:
            out.append(listing.overlay(job, metas, counts))
    return out


def old_jobs_today(request: Any, ctx: Any, runtime: Any) -> Any:
    token, tenant_id = ctx.principal.token, ctx.tenant.id
    items = needs_mod.items_of(runtime, token, tenant_id)
    assistant = runtime.repository.get_assistant_name(token, tenant_id)
    return jobs_routes._answer(request, {"jobs": old_jobs_of(runtime, token, tenant_id, items), "needs_you": items, "assistant": {"name": assistant}})


def fake_readers(kind: str) -> dict[str, Any]:
    def job(k: str, status: str = "running") -> Any:
        return lambda rt, t, tid: listing._job(tid, k, enabled=True, status=status, code="ok")

    readers: dict[str, Any] = {k: job(k) for k, _ in listing._READERS}
    if kind == "one_broken":
        def broken(rt: Any, t: str, tid: uuid.UUID) -> Any:
            raise RuntimeError("subsystem down")
        readers["offers"] = broken
    if kind == "no_researcher":
        readers["researcher"] = lambda rt, t, tid: None
    if kind == "waiting":
        readers["followups"] = job("followups", "running")
    return readers


@pytest.mark.parametrize(("readers_kind", "metas_kind", "items_kind", "name_kind", "if_none_match"), list(itertools.product(["ok", "one_broken", "no_researcher", "waiting"], ["ok", "empty", "off"], ["some", "none"], ["ok", "none", "fails"], [False, True])))
def test_jobs_today_is_the_same_as_the_old_one_after_another_code(monkeypatch: pytest.MonkeyPatch, readers_kind: str, metas_kind: str, items_kind: str, name_kind: str, if_none_match: bool) -> None:
    monkeypatch.setattr(listing, "READERS", fake_readers(readers_kind))
    metas = {"ok": {"followups": {"kind": "followups", "custom_name": "Ravi", "enabled": True, "id": str(uuid.UUID(int=3))}}, "empty": {}, "off": {"researcher": {"kind": "researcher", "enabled": False}}}[metas_kind]
    monkeypatch.setattr(listing, "metas_of", lambda rt, t, tid: metas)
    items = [{"id": str(uuid.UUID(int=9)), "code": "follow_up_owed", "kind": "followups", "at": "2026-12-30T01:00:00+00:00", "target": {"type": "phone_call", "id": str(uuid.UUID(int=9))}}] if items_kind == "some" else []
    monkeypatch.setattr(needs_mod, "items_of", lambda rt, t, tid: list(items))
    monkeypatch.setattr(needs_mod, "count_by_job", lambda xs: {"followups": len(xs)} if xs else {})

    def name(token: str, tenant_id: uuid.UUID) -> str | None:
        if name_kind == "fails":
            raise RepositoryError("name down")
        return "Meera" if name_kind == "ok" else None

    rt = SimpleNamespace(repository=SimpleNamespace(get_assistant_name=name))
    first = outcome(old_jobs_today, SimpleNamespace(headers={}), ctx(Role.OWNER), rt)
    etag = first[3].get("etag") if first[0] == "ok" else None
    request = SimpleNamespace(headers={"if-none-match": etag} if if_none_match and etag else {})
    assert outcome(jobs_routes.jobs_today, request, ctx(Role.OWNER), rt) == outcome(old_jobs_today, request, ctx(Role.OWNER), rt)


def test_jobs_today_runs_the_reads_side_by_side_with_the_researcher_in_the_calling_thread(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: dict[str, str] = {}
    readers = fake_readers("ok")
    def spy(kind: str, inner: Any) -> Any:
        def read(rt: Any, t: str, tid: uuid.UUID) -> Any:
            seen[kind] = threading.current_thread().name
            return inner(rt, t, tid)
        return read

    readers = {k: spy(k, fn) for k, fn in readers.items()}
    monkeypatch.setattr(listing, "READERS", readers)
    monkeypatch.setattr(listing, "metas_of", lambda rt, t, tid: {})
    monkeypatch.setattr(needs_mod, "items_of", lambda rt, t, tid: [])
    listing.jobs_and(SimpleNamespace(), "tok", TENANT)
    assert seen["researcher"] == threading.current_thread().name, "the reader with its own side reads runs in the calling thread"
    assert set(seen) == {k for k, _ in listing._READERS}


# ======================================================================================== Lead Finder availability: one allowance read, the same answer
def old_availability(svc: Any, token: str, tenant_id: uuid.UUID) -> Any:
    try:
        data = svc.data_for(token, tenant_id)
    except ApiError as exc:
        reason = "switched_off" if exc.code == "lead_finder_off" else "not_for_this_business"
        return AvailabilityOut(available=False, source=None, reason=reason, access="hidden")  # type: ignore[arg-type]
    except NotForThisBusinessError:
        return AvailabilityOut(available=False, source=None, reason="not_for_this_business", access="hidden")
    ctx_row = svc.repo.context(token, tenant_id)
    try:
        allowance = svc.repo.allowance(token, tenant_id)
        per, left = allowance.get("per_month"), allowance.get("left")
        per, left = (int(per) if isinstance(per, int) else None, int(left) if isinstance(left, int) else None)
    except Exception:  # noqa: BLE001
        per, left = None, None
    try:
        got = svc.repo.allowance(token, tenant_id).get("extra_search_paise")
        extra = got if isinstance(got, int) and got >= 0 else None
    except Exception:  # noqa: BLE001
        extra = None
    return AvailabilityOut(
        available=True, source=svc.source_for(data, bool(ctx_row.get("real_data_open"))).provider, reason="ok", audience=data.audience,
        access="limit_reached" if left == 0 else "available", searches_per_month=per, searches_left_this_month=left,
        upgrade=UpgradeNote(note=lf_service.UPGRADE_NOTE) if per is not None else None, extra_search_paise=extra,
    )


@pytest.mark.parametrize("allowance", [{"per_month": 1, "left": 1, "extra_search_paise": 4900}, {"per_month": 1, "left": 0, "extra_search_paise": 4900}, {"per_month": None, "left": None, "extra_search_paise": None}, {"per_month": 5, "left": 2, "extra_search_paise": -1}, "fails"])
def test_availability_reads_the_allowance_once_with_the_same_answer(allowance: Any) -> None:
    from tests.lf_fakes import NOW, FakeLeadFinderRepo

    reads = {"n": 0}

    def build() -> Any:
        svc = lf_service.LeadFinderService(FakeLeadFinderRepo("textiles", real_data_open=False), mode="fixture", clock=lambda: NOW)
        real = svc.repo

        class Repo:
            def __getattr__(self, name: str) -> Any:
                return getattr(real, name)

            def allowance(self, token: str, tenant_id: uuid.UUID) -> Any:
                reads["n"] += 1
                if allowance == "fails":
                    raise RuntimeError("allowance down")
                return dict(allowance)

        svc.repo = Repo()
        return svc

    new_svc, old_svc = build(), build()
    reads["n"] = 0
    new = outcome(new_svc.availability, "tok", TENANT)
    new_reads = reads["n"]
    old = outcome(old_availability, old_svc, "tok", TENANT)
    assert new == old
    assert new_reads <= 1
