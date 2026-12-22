"""The calling rule filled in from a plan, and no lead source (the owner's fault of 21 Dec 2026: Start said "waiting for your OK: the standing rule" and the page it led to was empty)."""

# ruff: noqa: E501

from __future__ import annotations

import re
import uuid
from types import SimpleNamespace
from typing import Any

import pytest

from app.jobs import plans
from app.outreach import models as om
from tests.fakes import auth
from tests.test_jobs_plain_words import OWNER
from tests.test_jobs_plan import JOBS, W, error


def world(*rows: tuple[str, str, str], fail: bool = False) -> W:
    w = W()

    def sources(token: str, tenant_id: uuid.UUID) -> list[dict[str, Any]]:
        if fail:
            raise RuntimeError("down")
        return [{"kind": "website_form", "tag": tag, "label": label, "status": status} for tag, label, status in rows]

    w.put(lead_sources=SimpleNamespace(sources=sources))
    w.outreach.rows = []   # never set up
    w.outreach.pol.hours = SimpleNamespace(days=[1, 2, 3, 4, 5, 6], from_minute=540, to_minute=1140, from_="default")
    return w


def test_the_owners_sentence_becomes_a_filled_in_rule_that_the_rule_page_can_save(monkeypatch: pytest.MonkeyPatch) -> None:
    w = world(("website_form", "Our website", "active"))
    monkeypatch.setattr("app.jobs.plan_routes.read_sentence", lambda *a: {"understood": True, "template_id": None, "kind": "speed_to_lead"})
    r = w.plan({"text": OWNER, "language": "en"})
    assert r.status_code == 200, r.text
    rule = r.json()["rule"]
    assert rule["source"] == "website_form" and rule["sources"] == [{"source": "website_form", "label": "Our website"}] and rule["within_minutes"] == 0
    assert rule["asked_hours"] == {"from_minute": 600, "to_minute": 1080, "days": None} and rule["hours"] == {"days": [1, 2, 3, 4, 5, 6], "from_minute": 540, "to_minute": 1140, "from": "default"}
    om.RuleIn(rule_id=uuid.uuid4(), **{k: v for k, v in rule.items() if k not in ("sources", "hours", "asked_hours")})   # the very body the rule page sends
    again = w.client.get(f"{JOBS}/plan/{r.json()['plan_id']}", headers=auth("a_owner"))
    assert again.status_code == 200 and again.json()["rule"] == rule, "the page where the OK is given reads the same card"
    assert w.touched() == [], "neither the card nor reading it again saves a rule"


@pytest.mark.parametrize(("text", "language", "title", "minutes"), [
    ("Call every new enquiry within an hour, between 10 and 6", "en", "Call every new enquiry within an hour", 60),
    ("call new leads in 15 minutes", "en", "Call every new enquiry within 15 minutes", 15),
    ("కొత్త ఎంక్వైరీకి రెండు గంటల్లో కాల్ చేయండి", "te", "ప్రతి కొత్త ఎంక్వైరీకి రెండు గంటల్లో కాల్ చేయండి", 120),
    (OWNER, "en", "Call every new enquiry right away", 0)])
def test_the_title_keeps_the_time_the_owner_asked_for(monkeypatch: pytest.MonkeyPatch, text: str, language: str, title: str, minutes: int) -> None:
    """22 Dec 2026: "within an hour" came back titled "right away" (the template's own title); the rule waited 0 minutes."""
    w = world(("website_form", "Our website", "active"))
    monkeypatch.setattr("app.jobs.plan_routes.read_sentence", lambda *a: {"understood": True, "template_id": None, "kind": "speed_to_lead"})
    r = w.plan({"text": text, "language": language})
    assert r.status_code == 200, r.text
    assert r.json()["title"] == title and r.json()["rule"]["within_minutes"] == minutes


def test_a_time_a_rule_cannot_hold_keeps_the_templates_title() -> None:
    assert plans.soon_title(0, "en") is None and plans.soon_title(180, "en") is None
    assert plans.soon_title(60, "mr") == "Call every new enquiry within an hour", "a language without these words falls back to English"
    assert plans.soon_title(30, "hi") == "हर नई इन्क्वायरी को आधे घंटे में कॉल करें" and plans.soon_title(45, "kn") == "ಪ್ರತಿ ಹೊಸ ಎನ್‌ಕ್ವೈರಿಗೆ 45 ನಿಮಿಷದೊಳಗೆ ಕಾಲ್ ಮಾಡಿ"


def test_with_no_connected_source_the_card_says_so_and_start_is_refused() -> None:
    for w in (world(), world(("website_form", "Our website", "paused")), world(("my_own_tag", "A connection of my own", "active"))):
        card = w.card("speed_to_lead")
        assert card["blockers"] == [{"code": "no_lead_source"}] and card["rule"]["sources"] == [] and card["rule"]["source"] is None
        r = w.act(card["plan_id"], "start")
        assert r.status_code >= 400 and error(r)["code"] != "approval_needed" and "no_lead_source" in r.text
        assert w.card("answer_calls")["blockers"] == []   # only new enquiries need a source


def test_sources_that_cannot_be_read_block_nothing_and_several_leave_the_choice_to_the_owner() -> None:
    assert world(fail=True).card("speed_to_lead")["blockers"] == []
    rule = world(("website_form", "Our website", "active"), ("meta_lead_ads", "Facebook", "active")).card("speed_to_lead")["rule"]
    assert rule["source"] is None and [s["source"] for s in rule["sources"]] == ["website_form", "meta_lead_ads"]


def test_a_rule_is_offered_only_for_the_job_that_has_one_and_only_until_it_exists() -> None:
    w = world(("website_form", "Our website", "active"))
    assert all(w.card(k)["rule"] is None for k in ("answer_calls", "followups", "store_visits", "offers", "researcher"))
    assert W().card("speed_to_lead")["rule"] is None   # already set up there


def test_only_the_owner_and_admin_read_a_card_again_and_never_another_business() -> None:
    w = world(("website_form", "Our website", "active"))
    plan_id = w.card("speed_to_lead")["plan_id"]
    assert w.client.get(f"{JOBS}/plan/{plan_id}", headers=auth("a_sales")).status_code == 403
    assert w.client.get(f"{JOBS}/plan/{uuid.uuid4()}", headers=auth("a_owner")).status_code == 404
    assert w.client.get(f"{JOBS}/plan/not-an-id", headers=auth("a_owner")).status_code == 404


def test_every_source_offered_is_one_the_call_gate_takes_as_a_written_request() -> None:
    """The list here against the database's own (app.call_back_proof), so a source is never offered and then refused at every call."""
    from pathlib import Path

    root = Path(__file__).resolve().parents[3] / "supabase" / "migrations"
    made = re.compile(r"create (?:or replace )?function app\.call_back_proof\(.*?\$\$(.*?)\$\$;", re.S)
    newest = [m for p in sorted(root.glob("*.sql")) for m in made.findall(p.read_text(encoding="utf-8"))][-1]
    lists = [set(re.findall(r"'([a-z0-9_]+)'", x)) for x in re.findall(r"source(?:_tag)? in \(([^)]*)\)", newest)]
    assert lists and all(x == plans.WRITTEN_SOURCES for x in lists)
