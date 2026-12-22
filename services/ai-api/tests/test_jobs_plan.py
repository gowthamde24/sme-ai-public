"""The plan card of "New team member" (docs/contracts/jobs-plan.md): POST /jobs/plan, PATCH, /start, /test-call, /test-message, POST /jobs, GET /jobs/suggestions. With fakes of every subsystem (no database): each kind planned and
started, nothing written by a plan, what waits for the Owner's OK, the roles, an expired card, another business's card, and the closed words the web reads."""

# ruff: noqa: E501

from __future__ import annotations

import re
import uuid
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from app.crm.repository import NotFoundError
from app.jobs import listing, plans
from app.jobs.wiring import JobsRuntime
from app.telephony.plivo_outbound import OutboundRefused
from app.tenancy.repository import MfaRequired
from tests.fakes import TENANT_A, TENANT_B, auth
from tests.test_jobs_s2_detail import PACKS, Finder, Outreach, World, offer, rule
from tests.test_jobs_s2a_routes import FakeCatalogue, FakePacks

A = TENANT_A.id
JOBS = f"/v1/tenants/{A}/jobs"
ROOT = Path(__file__).resolve().parents[3]
NOON = datetime(2026, 12, 22, 6, 30, tzinfo=UTC)    # 12:00 in India
NIGHT = datetime(2026, 12, 22, 17, 0, tzinfo=UTC)   # 22:30 in India
KINDS = ("speed_to_lead", "answer_calls", "followups", "store_visits", "offers", "researcher")


def words(name: str, file: str = "plan.ts") -> set[str]:
    """A closed list of the web, read from its own source, so the two sides cannot drift."""
    text = (ROOT / "apps/web/lib/jobs" / file).read_text(encoding="utf-8")
    found = re.search(rf"export const {name} = \[(.*?)\]", text, re.S)
    assert found, name
    return set(re.findall(r'"([a-z_]+)"', found.group(1)))


class Plans:
    """The job_plans functions: one row per card, per workspace."""

    def __init__(self) -> None:
        self.rows: dict[tuple[uuid.UUID, uuid.UUID], dict[str, Any]] = {}
        self.calls: list[str] = []
        self.counts = {"total": 14, "eligible": 9, "excluded": [{"code": "no_consent", "count": 4}, {"code": "stopped", "count": 1}]}
        self.phone: str | None = "+910000000001"

    def save(self, token: str, tenant_id: uuid.UUID, plan_id: uuid.UUID, *, kind: str, template_id: str | None, language: str, area: str | None = None, results: int | None = None, fit_bar: int | None = None) -> dict[str, Any]:
        self.calls.append("save")
        row = {"id": str(plan_id), "expired": False, "kind": kind, "template_id": template_id, "language": language, "search_area": area, "search_results": results, "search_fit_bar": fit_bar}
        self.rows[(tenant_id, plan_id)] = row
        return row

    def get(self, token: str, tenant_id: uuid.UUID, plan_id: uuid.UUID) -> dict[str, Any]:
        row = self.rows.get((tenant_id, plan_id))
        if row is None:
            raise NotFoundError("23503")
        return row

    def search_set(self, token: str, tenant_id: uuid.UUID, plan_id: uuid.UUID, *, area: str | None, results: int | None, fit_bar: int | None) -> dict[str, Any]:
        row = self.get(token, tenant_id, plan_id)
        row.update({k: v for k, v in (("search_area", area), ("search_results", results), ("search_fit_bar", fit_bar)) if v is not None})
        return row

    def said_set(self, token: str, tenant_id: uuid.UUID, plan_id: uuid.UUID, times: dict[str, int]) -> dict[str, Any]:
        row = self.get(token, tenant_id, plan_id)
        row["said"] = dict(times)
        return row

    def mark_started(self, token: str, tenant_id: uuid.UUID, plan_id: uuid.UUID) -> dict[str, Any]:
        self.calls.append("started")
        return self.get(token, tenant_id, plan_id)

    def audience(self, token: str, tenant_id: uuid.UUID, basis: str) -> dict[str, Any]:
        self.calls.append(f"audience:{basis}")
        return self.counts

    def my_phone(self, token: str, tenant_id: uuid.UUID) -> str | None:
        return self.phone


class PlanFinder(Finder):
    left: tuple[int | None, int | None] = (3, 2)

    def __init__(self) -> None:
        super().__init__()
        self.planned: list[tuple[Any, uuid.UUID]] = []

    def free_left(self, token: str, tenant_id: uuid.UUID) -> tuple[int | None, int | None]:
        return self.left

    def data_for(self, token: str, tenant_id: uuid.UUID) -> Any:
        return SimpleNamespace(default_query={"en": "saree shops"}, audience="businesses")

    def plan(self, token: str, tenant_id: uuid.UUID, body: Any, *, search_id: uuid.UUID | None = None) -> Any:
        assert search_id is not None
        self.planned.append((body, search_id))
        return SimpleNamespace(id=search_id)


class Placer:
    def __init__(self, refuse: str | None = None) -> None:
        self.refuse, self.calls = refuse, []   # type: ignore[var-annotated]

    def place(self, token: str, tenant_id: uuid.UUID, to: str, **kw: Any) -> Any:
        self.calls.append((to, kw))
        if self.refuse:
            raise OutboundRefused(self.refuse)
        return SimpleNamespace(call_id=uuid.uuid4(), state="ringing")


class W(World):
    finder: PlanFinder

    def __init__(self, *, now: datetime = NOON, placer: Any = None, phone_state: str = "ready", wa: str = "active", town: str | None = "Vijayawada", **kw: Any) -> None:
        super().__init__(**kw)
        app: Any = self.client.app
        self.runtime = app.state.runtime
        self.plans, self.finder = Plans(), PlanFinder()
        status = self.status.status

        def with_phone(token: str, tenant_id: uuid.UUID) -> Any:
            return SimpleNamespace(**vars(status(token, tenant_id)), phone_number_state=phone_state)

        self.status.status = with_phone   # type: ignore[method-assign]
        self.templates: list[dict[str, Any]] = []
        whatsapp = SimpleNamespace(repository=SimpleNamespace(account_get=lambda t, i: {"status": wa}, template_list=lambda t, i: self.templates))
        self.saves: list[tuple[str, Any]] = []
        campaigns: Any = self.campaigns
        campaigns.save = lambda token, args: self.keep("save", args)
        campaigns.offer_set = lambda token, t, cid, label, cap: self.keep("offer", (str(cid), label, cap))
        campaigns.recipients_add_consented = lambda token, t, cid, day, q: self.keep("people", (str(cid), day))
        trust: Any = self.trust
        workspace = self.runtime.workspace
        workspace.profile = lambda token, tenant_id: {"town": town}
        self.put(jobs=JobsRuntime(directory=PACKS, trust=trust, plans=self.plans, clock=lambda: now), packs=FakePacks(), catalogue=FakeCatalogue(), lead_finder=self.finder, whatsapp=whatsapp,
                 phone_inbound=SimpleNamespace(outbound=placer) if placer is not None else None)

    def keep(self, what: str, value: Any) -> dict[str, Any]:
        self.saves.append((what, value))
        return {}

    def put(self, **values: Any) -> None:
        for k, v in values.items():
            object.__setattr__(self.runtime, k, v)

    def plan(self, body: dict[str, Any], user: str = "a_owner") -> Any:
        return self.client.post(f"{JOBS}/plan", json=body, headers=auth(user))

    def card(self, kind: str) -> dict[str, Any]:
        r = self.plan({"kind": kind, "language": "en"})
        assert r.status_code == 200, r.text
        return r.json()   # type: ignore[no-any-return]

    def act(self, plan_id: str, action: str, user: str = "a_owner", tenant: uuid.UUID = A) -> Any:
        return self.client.post(f"/v1/tenants/{tenant}/jobs/plan/{plan_id}/{action}", json={}, headers=auth(user))

    def start_kind(self, kind: str, user: str = "a_owner") -> Any:
        return self.client.post(JOBS, json={"kind": kind}, headers=auth(user))

    def touched(self) -> list[Any]:
        """Everything a subsystem was told to change."""
        return [*self.outreach.calls, *self.status.calls, *[c for c in self.trust.calls if c[0] != "faq_list"], *self.visits.saved, *self.followups.saved, *self.campaigns.calls, *self.finder.saved, *self.finder.planned, *self.saves]


def error(r: Any) -> dict[str, Any]:
    return r.json()["error"]   # type: ignore[no-any-return]


# ------------------------------------------------------------------------------------------------------------------ the card
@pytest.mark.parametrize("kind", KINDS)
def test_every_kind_has_a_card_in_the_webs_words_and_a_card_changes_nothing(kind: str) -> None:
    w = W()
    p = w.card(kind)
    assert set(p) - {"search"} == {"plan_id", "kind", "expires_in_minutes", "title", "who", "says", "when", "finds_out", "cost", "primary", "alternatives", "blockers", "test_available", "rule"}
    assert p["who"]["basis"]["code"] in words("PLAN_BASES") and p["when"]["start"] in words("WHEN_STARTS") and set(p["when"]["days"]) <= words("DAY_CODES")
    assert {e["code"] for e in p["who"]["excluded"]} <= words("EXCLUDED_CODES")
    assert p["who"]["total"] == p["who"]["eligible"] + sum(e["count"] for e in p["who"]["excluded"])   # everybody is counted once
    assert re.fullmatch(r"\d\d:\d\d", p["when"]["from"]) and re.fullmatch(r"\d\d:\d\d", p["when"]["to"])
    assert p["kind"] in plans.BASIS and p["primary"] == "start" and p["alternatives"] == [] and p["blockers"] == [] and 1 <= len(p["title"]) <= 160 and p["expires_in_minutes"] == 30
    assert all(isinstance(p["cost"][k], int) for k in ("minutes", "minutes_included", "minutes_used")) and p["cost"]["rupees"] is None
    assert (p["search"]["area"], p["search"]["results"], p["search"]["fit_bar"], p["cost"]["searches"]) == ("Vijayawada", 10, 70, {"left": 2, "per_month": 3}) if kind == "researcher" else "search" not in p
    assert w.touched() == [], "a plan starts nothing and writes nothing but its own card"
    assert w.plans.calls.count("save") == 1 and "started" not in w.plans.calls


def test_a_calling_card_says_the_real_opening_and_counts_the_people_and_minutes() -> None:
    p = W().card("speed_to_lead")
    assert p["who"] == {"basis": {"code": "enquired_calls", "params": {"days": 7, "count": 14}}, "total": 14, "eligible": 9, "excluded": [{"code": "no_consent", "count": 4}, {"code": "stopped", "count": 1}]}
    assert p["says"] and all(s["channel"] == "call" and "Tenant A" in s["text"] for s in p["says"])
    assert (p["cost"]["minutes"], p["cost"]["minutes_included"], p["cost"]["minutes_used"]) == (14, 60, 13)   # nine people, a minute and a half each, rounded up
    assert all(f["text"] for f in p["finds_out"])


def test_a_message_card_shows_a_message_never_a_calls_opening() -> None:
    w = W()
    for kind in ("followups", "store_visits", "offers"):
        says = w.card(kind)["says"]
        assert len(says) == 1 and says[0]["channel"] == "whatsapp" and "Tenant A" in says[0]["text"] and "{" not in says[0]["text"] and "కాల్ చేశాను" not in says[0]["text"], kind
    card = w.card("offers")
    w.act(card["plan_id"], "start")
    saved, (_, label, _) = next(a for k, a in w.saves if k == "save"), next(a for k, a in w.saves if k == "offer")
    assert card["says"][0]["text"] == saved["p_message_text"].replace("{{name}}", "Ravi").replace("{{business}}", "Tenant A").replace("{{label}}", label), "the card shows the words the draft gets"


def test_a_plan_with_no_included_minutes_shows_the_price_of_the_business_own_plan() -> None:
    w = W(billing=False)
    w.put(pricing=SimpleNamespace(catalogue=lambda t: SimpleNamespace(plans=[SimpleNamespace(id="payg", rate_paise_per_minute=500)]), balance=lambda t, i: SimpleNamespace(plan_id="payg")))
    assert w.card("speed_to_lead")["cost"] == {"minutes": 14, "minutes_included": 0, "minutes_used": 0, "rupees": 70, "rupees_per_minute": 5}


def test_what_is_missing_is_a_blocker_the_web_has_words_for() -> None:
    allowed = words("PLAN_BLOCKERS", "plan-const.ts")
    no_number, no_whatsapp = W(phone_state="none"), W(wa="none")
    assert no_number.card("speed_to_lead")["blockers"] == [{"code": "no_number"}] and no_whatsapp.card("offers")["blockers"] == [{"code": "no_whatsapp"}]
    w = W(town=None)
    w.finder.left = (3, 0)
    assert w.card("researcher")["blockers"] == [{"code": "search_limit"}, {"code": "area_needed"}]
    assert {"no_number", "no_whatsapp", "search_limit", "area_needed", "unclear_who"} <= allowed
    for world, kind in ((no_number, "answer_calls"), (no_whatsapp, "followups")):   # Start checks again: the card is never a permission
        r = world.act(world.card(kind)["plan_id"], "start")
        assert r.status_code == 409 and error(r)["code"] == "job_not_set_up" and world.touched() == []


# ------------------------------------------------------------------------------------------------------------------ a sentence, a template
def test_a_sentence_becomes_the_card_of_the_template_it_fits(monkeypatch: pytest.MonkeyPatch) -> None:
    w = W()
    said: list[str] = []

    def read(runtime: Any, ctx: Any, jobs: Any, text: str) -> dict[str, Any]:
        said.append(text)
        return {"understood": "Guntur" in text, "template_id": next(t.id for t in plans.shown(plans.pack_of(runtime, jobs, "", A), jobs) if t.kind == "researcher")}

    monkeypatch.setattr("app.jobs.plan_routes.read_sentence", read)
    p = w.plan({"text": "Find new shops in Guntur", "language": "te"}).json()
    assert p["search"]["area"] == "Guntur" and said == ["Find new shops in Guntur"]
    assert "Guntur" in str(list(w.plans.rows.values())) and "Find new shops" not in str(list(w.plans.rows.values())), "the sentence itself is not kept"
    r = w.plan({"text": "blah blah blah", "language": "en"})
    assert r.status_code == 200 and r.json()["blockers"] == [{"code": "unclear_who"}] and w.plans.calls.count("save") == 1
    assert w.act(r.json()["plan_id"], "start").status_code == 404 and w.touched() == []


def test_a_template_card_starts_from_its_own_id_and_an_idea_with_no_job_behind_it_is_refused() -> None:
    w = W()
    pack = plans.pack_of(w.runtime, w.runtime.jobs, "", A)
    assert pack is not None
    for t in pack.templates:
        r = w.plan({"template_id": t.id, "language": "te"})
        if t.kind == "custom" or t.goal == "get_paid" or (t.kind == "store_visits" and "reminder" not in t.id):   # (nobody asks customers to visit yet: templates.offered)
            assert r.status_code == 422 and error(r)["code"] == "job_unknown_template", t.id
        else:
            assert r.status_code == 200 and r.json()["title"] == t.title["te"], t.id
    assert error(w.plan({"template_id": "no_such_idea", "language": "en"}))["code"] == "job_unknown_template"
    assert error(w.plan({"kind": "custom", "language": "en"}))["code"] == "job_unknown_kind" and w.touched() == []


@pytest.mark.parametrize("body", [{"language": "en"}, {"text": "hi", "language": "en"}, {"text": "call them all", "kind": "offers"}, {"as": "whatsapp"}, {"kind": "offers", "language": "fr"}, {"kind": "offers", "extra": 1}])
def test_a_body_that_is_not_one_question_is_422(body: dict[str, Any]) -> None:
    assert W().plan(body).status_code == 422


def test_a_whatsapp_version_is_never_offered_and_is_refused_plainly() -> None:
    w = W()
    r = w.plan({"as": "whatsapp", "plan_id": w.card("speed_to_lead")["plan_id"]})
    assert r.status_code == 409 and error(r)["code"] == "job_not_set_up"


# ------------------------------------------------------------------------------------------------------------------ Start, by kind
def test_start_of_a_job_that_was_never_set_up_waits_for_the_owner_and_saves_no_approval() -> None:
    for kind, w in (("speed_to_lead", W(outreach=Outreach())), ("followups", W(followups_none=True)), ("store_visits", W(visits_default=True))):
        card = w.card(kind)
        assert card["when"]["start"] == "after_ok"
        r = w.act(card["plan_id"], "start")
        assert r.status_code == 409 and error(r)["code"] == "approval_needed" and error(r)["approval"] == {"id": str(listing.job_id(A, kind)), "kind": "rule"}, kind
        assert w.outreach.calls == [] and w.followups.saved == [] and w.visits.saved == [] and ("enabled", True) not in w.trust.calls, "saving a rule, a policy or the hours IS the approval: never done here"


def test_start_of_a_job_the_owner_approved_before_is_the_same_resume_as_its_page() -> None:
    paused = Outreach(rule(1, active=False, reason="owner"), rule(2))
    w = W(outreach=paused)
    r = w.act(w.card("speed_to_lead")["plan_id"], "start")
    assert r.status_code == 200 and r.json() == {"job_id": str(listing.job_id(A, "speed_to_lead"))}
    assert paused.calls == [("rule_state", (str(rule(1).id), "resume"))]
    w = W(live=False)
    assert w.act(w.card("answer_calls")["plan_id"], "start").json()["job_id"] == str(listing.job_id(A, "answer_calls")) and w.status.calls == ["go_live"]
    for kind in ("followups", "store_visits"):
        w = W()
        w.trust.meta_ensure("", A, kind)["enabled"] = False
        assert w.act(w.card(kind)["plan_id"], "start").status_code == 200 and ("enabled", True) in w.trust.calls


def test_a_rule_held_by_a_limit_is_never_said_to_have_started() -> None:
    w = W(outreach=Outreach(rule(1, active=False, reason="cap_calls")))
    r = w.act(w.card("speed_to_lead")["plan_id"], "start")
    assert r.status_code == 409 and error(r)["code"] == "job_not_set_up" and w.outreach.calls == []


def test_the_second_factor_of_the_underlying_function_is_the_answer() -> None:
    class Strong(Outreach):
        def rule_state(self, token: str, tenant_id: uuid.UUID, rule_id: uuid.UUID, action: str) -> Any:
            raise MfaRequired("SM901")

    w = W(outreach=Strong(rule(1, active=False, reason="owner")))
    r = w.act(w.card("speed_to_lead")["plan_id"], "start")
    assert r.status_code == 403 and error(r)["code"] == "mfa_required"


def test_start_of_a_search_plans_it_once_and_waits() -> None:
    w = W()
    plan_id = w.card("researcher")["plan_id"]
    changed = w.client.patch(f"{JOBS}/plan/{plan_id}", json={"search": {"area": "Guntur", "results": 20, "fit_bar": 80}}, headers=auth("a_owner"))
    assert changed.status_code == 200 and changed.json()["search"] == {"area": "Guntur", "results": 20, "fit_bar": 80} and changed.json()["plan_id"] == plan_id
    assert w.touched() == []
    first, again = w.act(plan_id, "start"), w.act(plan_id, "start")
    assert first.status_code == 409 and error(first)["approval"]["kind"] == "search" and error(first)["approval"] == error(again)["approval"], "Start twice is one search"
    body, search_id = w.finder.planned[0]
    assert (body.query, body.area, body.max_results) == ("saree shops", "Guntur", 20) and str(search_id) == error(first)["approval"]["id"]
    assert w.finder.saved == [{"fit_bar": 80, "results_per_search": 20}]


def test_start_of_an_offer_makes_one_draft_with_our_templates_words_and_waits() -> None:
    w = W()
    w.templates = [{"id": str(uuid.UUID(int=0x77)), "name": "new_collection_offer", "language": "te", "status": "approved"}]
    plan_id = w.card("offers")["plan_id"]
    first, again = w.act(plan_id, "start"), w.act(plan_id, "start")
    assert first.status_code == 409 and error(first)["approval"]["kind"] == "offer" and error(first)["approval"] == error(again)["approval"]
    saved = next(a for k, a in w.saves if k == "save")
    assert saved["p_campaign_id"] == error(first)["approval"]["id"] and saved["p_kind"] == "offer" and saved["p_language"] == "te"
    assert "{{name}}" in saved["p_message_text"] and "{{business}}" in saved["p_message_text"] and "{{label}}" in saved["p_message_text"] and "{{1}}" not in saved["p_message_text"]
    assert w.campaigns.calls == [], "nothing is approved, resumed or sent"
    assert {k for k, _ in w.saves} == {"save", "offer", "people"}


def test_one_tap_on_a_suggestion_passes_the_same_checks_and_reuses_a_waiting_offer() -> None:
    w = W(offers=(offer("draft"),))
    r = w.start_kind("offers")
    assert r.status_code == 409 and error(r)["approval"] == {"id": offer("draft")["id"], "kind": "offer"} and w.saves == []
    r = W(outreach=Outreach()).start_kind("speed_to_lead")
    assert r.status_code == 409 and error(r)["approval"]["kind"] == "rule"
    assert error(W().start_kind("custom"))["code"] == "job_unknown_kind"
    assert W(phone_state="getting_ready").start_kind("answer_calls").status_code == 409


# ------------------------------------------------------------------------------------------------------------------ who, whose, when
def test_roles_and_other_businesses() -> None:
    w = W()
    plan_id = w.card("followups")["plan_id"]
    for user in ("a_sales", "a_viewer"):
        assert w.plan({"kind": "followups"}, user).status_code == 403 and w.act(plan_id, "start", user).status_code == 403 and w.start_kind("followups", user).status_code == 403
        assert w.client.get(f"{JOBS}/suggestions", headers=auth(user)).status_code == 403
    assert w.plan({"kind": "followups"}, "a_admin").status_code == 200
    assert w.act(plan_id, "test-call", "a_admin").status_code == 403, "a test call is the Owner's, as on its own screen"
    assert w.act(plan_id, "start", "b_owner").status_code == 404   # not this person's workspace
    assert w.act(plan_id, "start", "b_owner", TENANT_B.id).status_code == 404   # their own workspace does not have that card
    assert w.act("not-an-id", "start").status_code == 404 and w.touched() == []


def test_an_expired_card_says_so_and_does_nothing() -> None:
    w = W()
    for action in ("start", "test-call", "test-message"):
        plan_id = w.card("speed_to_lead")["plan_id"]
        w.plans.rows[(A, uuid.UUID(plan_id))] = {"id": plan_id, "expired": True}
        r = w.act(plan_id, action)
        assert r.status_code == 409 and error(r)["code"] == "plan_expired"
    assert w.client.patch(f"{JOBS}/plan/{plan_id}", json={"search": {"results": 5}}, headers=auth("a_owner")).status_code == 409 and w.touched() == []


def test_only_a_search_card_takes_search_choices() -> None:
    w = W()
    plan_id = w.card("offers")["plan_id"]
    assert error(w.client.patch(f"{JOBS}/plan/{plan_id}", json={"search": {"results": 5}}, headers=auth("a_owner")))["code"] == "setting_invalid"
    for bad in ({}, {"results": 7}, {"fit_bar": 65}, {"area": " "}, {"area": "x" * 61}):
        assert w.client.patch(f"{JOBS}/plan/{plan_id}", json={"search": bad}, headers=auth("a_owner")).status_code == 422


def test_everything_is_404_while_jobs_is_off() -> None:
    w = World(on=False)
    for call in (w.client.post(f"{JOBS}/plan", json={"kind": "offers"}, headers=auth("a_owner")), w.client.post(JOBS, json={"kind": "offers"}, headers=auth("a_owner")), w.client.get(f"{JOBS}/suggestions", headers=auth("a_owner"))):
        assert call.status_code == 404


# ------------------------------------------------------------------------------------------------------------------ the test, to the owner's own phone
def test_a_test_call_goes_only_to_the_owners_own_phone_through_the_gate() -> None:
    placer = Placer()
    w = W(placer=placer)
    r = w.act(w.card("speed_to_lead")["plan_id"], "test-call")
    assert r.status_code == 200 and r.json() == {"placed": True, "minutes_used": 1}
    to, kw = placer.calls[0]
    assert to == "+910000000001" and kw["approval_kind"] == "owner_test" and kw["owner_test"] is True and "lead_id" not in kw


@pytest.mark.parametrize(("reason", "code"), [("no_proof_of_request", "test_not_available"), ("not_on_sandbox_list", "test_not_available"), ("billing_blocked", "test_not_available"), ("outside_window", "quiet_hours")])
def test_what_the_gate_refuses_stays_refused(reason: str, code: str) -> None:
    w = W(placer=Placer(reason))
    r = w.act(w.card("speed_to_lead")["plan_id"], "test-call")
    assert r.status_code == 409 and error(r)["code"] == code


def test_a_test_is_refused_at_night_without_a_phone_without_a_line_and_for_a_message() -> None:
    placer = Placer()
    night = W(now=NIGHT, placer=placer)
    assert error(night.act(night.card("speed_to_lead")["plan_id"], "test-call"))["code"] == "quiet_hours"
    nobody = W(placer=placer)
    nobody.plans.phone = None
    assert error(nobody.act(nobody.card("speed_to_lead")["plan_id"], "test-call"))["code"] == "test_not_available"
    w = W()
    assert error(w.act(w.card("speed_to_lead")["plan_id"], "test-call"))["code"] == "test_not_available"
    w = W(placer=placer)
    assert error(w.act(w.card("followups")["plan_id"], "test-call"))["code"] == "test_not_available"
    assert error(w.act(w.card("followups")["plan_id"], "test-message"))["code"] == "test_not_available" and placer.calls == []


# ------------------------------------------------------------------------------------------------------------------ suggestions
def test_suggestions_are_the_jobs_that_are_not_on_with_true_numbers() -> None:
    w = W(outreach=Outreach(), followups_none=True, visits_default=True)
    body = w.client.get(f"{JOBS}/suggestions", headers=auth("a_owner")).json()
    assert [i["kind"] for i in body["items"]] == ["speed_to_lead", "followups", "store_visits", "offers"] and body["heading"] is None
    assert body["items"][3]["why"] == {"code": "offer_yes", "params": {"n": 9}} and all(i["preview"] and i["ready"] and i["title"] is None for i in body["items"])
    w.plans.counts = {"total": 0, "eligible": 0, "excluded": []}
    assert "offers" not in [i["kind"] for i in w.client.get(f"{JOBS}/suggestions", headers=auth("a_owner")).json()["items"]]
    blocked = W(outreach=Outreach(), phone_state="none").client.get(f"{JOBS}/suggestions", headers=auth("a_owner")).json()["items"][0]
    assert blocked["ready"] is False and blocked["why"] == {"code": "no_number", "params": {}}
    assert [i["kind"] for i in W().client.get(f"{JOBS}/suggestions", headers=auth("a_owner")).json()["items"]] == ["offers"], "a job that is on is not suggested"
    assert w.touched() == []


def test_starting_and_testing_are_spending_and_the_assistant_must_ask_first() -> None:
    from app.assistant_tools.catalog import Operation as Op
    from app.assistant_tools.catalog import _sensitive
    from app.billing.gate import classify

    for tail in ("/jobs", "/jobs/plan", "/jobs/plan/x/start", "/jobs/plan/x/test-call", "/jobs/plan/x/test-message"):
        assert classify("POST", tail) == "spend", tail
        assert _sensitive(Op("POST", "/v1/tenants/{tenant_id}" + tail, "jobs.x", "", False)) == "sending", tail
    assert classify("GET", "/jobs") == "read" and classify("GET", "/jobs/suggestions") == "read" and classify("PATCH", "/jobs/plan/x") == "change" and classify("POST", "/jobs/describe") == "change"


def test_the_test_button_is_offered_only_where_a_test_could_really_be_placed() -> None:
    class Able(Placer):
        def __init__(self, able: bool) -> None:
            super().__init__()
            self.able = able

        def can_test(self, *_: Any) -> bool:
            return self.able

    assert W(placer=Able(True)).card("speed_to_lead")["test_available"] is True
    assert W(placer=Able(True)).card("followups")["test_available"] is False   # a message: there is no test message
    assert W(placer=Able(False)).card("speed_to_lead")["test_available"] is False
    assert W().card("speed_to_lead")["test_available"] is False   # no phone system
    nobody = W(placer=Able(True))
    nobody.plans.phone = None
    assert nobody.card("speed_to_lead")["test_available"] is False


def test_the_live_mode_and_a_number_off_the_list_offer_no_test() -> None:
    from types import SimpleNamespace

    from app.telephony import gate
    from app.telephony.plivo_outbound import PlivoOutbound

    def outbound(mode: str, line: Any) -> PlivoOutbound:
        out = PlivoOutbound.__new__(PlivoOutbound)
        out._gate = gate.Settings(mode=mode, live_confirmed=True, outbound_real=True, sandbox_numbers=frozenset({"+919000000011"}))  # type: ignore[arg-type]
        out._repo = SimpleNamespace(line_for_tenant=lambda *_: line)
        return out

    assert outbound("sandbox", {"number": "x"}).can_test("tok", A, "+91 90000 00011") is True
    assert outbound("sandbox", {"number": "x"}).can_test("tok", A, "+91 90000 00012") is False
    assert outbound("sandbox", None).can_test("tok", A, "+91 90000 00011") is False
    assert outbound("live", {"number": "x"}).can_test("tok", A, "+91 90000 00011") is False


def test_every_plan_that_makes_or_answers_calls_says_what_a_minute_costs_and_the_others_do_not() -> None:
    priced = W(billing=False)
    priced.put(pricing=SimpleNamespace(catalogue=lambda t: SimpleNamespace(plans=[SimpleNamespace(id="payg", rate_paise_per_minute=500)]), balance=lambda t, i: SimpleNamespace(plan_id="payg")))
    for kind in KINDS:
        assert priced.card(kind)["cost"]["rupees_per_minute"] == (5 if kind in ("speed_to_lead", "answer_calls") else None), kind
    assert W().card("speed_to_lead")["cost"]["rupees_per_minute"] is None   # a rate that cannot be read is not made up
