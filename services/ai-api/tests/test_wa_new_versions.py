"""New words for messages a business already uses (27 Dec 2026): the three visit messages in spoken Telugu, Hindi and Kannada. Sent once, only those, under names Meta cannot hold yet; the approved old ones stay
in use until the new ones are approved, language by language (the database's part: supabase/tests/database/497_new_template_versions.test.sql). Fake Graph only, no network."""

# ruff: noqa: E501

from __future__ import annotations

import re
import uuid
from pathlib import Path
from typing import Any

import pytest

from app.whatsapp import first_templates
from tests.test_whatsapp_routes import ACCOUNT, T, World

NEW = T + "/whatsapp/templates/new-versions"
PAIRS = {"visit_reminder_spoken": "visit_reminder", "visit_confirmation_spoken": "visit_confirmation", "visit_booked_spoken": "visit_booked"}
SPOKEN = ("te", "hi", "kn")
NINE = sorted((n, lang) for n in PAIRS for lang in SPOKEN)


def row(world: World, name: str, language: str, status: str, **more: Any) -> dict[str, Any]:
    r = {"id": str(uuid.uuid4()), "name": name, "language": language, "category": "utility", "purpose": "visit", "body": f"Hello {{{{1}}}}, old {name} {language} {{{{2}}}} {{{{3}}}} words.", "opt_out_label": None, "meta_name": None, "status": status, **more}
    world.repo.templates[r["id"]] = r
    return r


@pytest.fixture
def shop() -> World:
    """A business of today: its old messages are approved, one of them under the name Meta took after a renaming; one unrelated draft of its own."""
    w = World()
    w.call("PUT", T + "/whatsapp/account", "a_owner", ACCOUNT)
    for old in PAIRS.values():
        for lang in ("en", *SPOKEN):
            row(w, old, lang, "approved", meta_name={"visit_reminder": "visit_reminder_v2", "visit_confirmation": "visit_confirmation_v3"}.get(old))
    row(w, "lead_ack", "en", "approved")
    row(w, "my_own_words", "en", "draft")
    w.graph.meta_has = {(f"{old}{v}", lang) for old in PAIRS.values() for v in ("", "_v2", "_v3") for lang in ("en", *SPOKEN)}
    return w


def look(w: World) -> dict[tuple[str, str], tuple[str, str | None]]:
    out = w.call("GET", NEW, "a_owner").json()
    return {(m["name"], x["language"]): (x["state"], x["in_use"]) for m in out["messages"] for x in m["languages"]}


def asked(w: World) -> list[tuple[str, str]]:
    return sorted((c["name"], c["language"]) for c in w.graph.templates_created)


def test_the_new_names_can_never_be_one_that_a_renaming_made_and_the_database_knows_the_same_pairs() -> None:
    assert first_templates.new_versions() == PAIRS
    names = {str(t["name"]) for t in first_templates.load()} | {str(t["meta_name"]) for t in first_templates.load() if t.get("meta_name")}
    for new in PAIRS:
        assert not re.search(r"_v\d{1,2}$", new) and re.sub(r"_v\d{1,2}$", "", new) not in names - {new}, "its own renames (<new>_v2) cannot be an old one's either"
    sql = next((Path(__file__).resolve().parents[3] / "supabase" / "migrations").glob("*_new_template_versions.sql")).read_text(encoding="utf-8")
    body = sql.split("select case p_name ", 1)[1].split(" end", 1)[0]
    assert {b: a for a, b in re.findall(r"when '(\w+)' then '(\w+)'", body)} == PAIRS


def test_the_owner_sees_the_new_words_and_that_the_old_ones_are_in_use(shop: World) -> None:
    out = shop.call("GET", NEW, "a_admin").json()
    assert out["to_send"] == 9 and [(m["name"], m["replaces"]) for m in out["messages"]] == list(PAIRS.items())
    assert set(look(shop).values()) == {("new", "old")}
    booked = {x["language"]: x["text"] for x in out["messages"][2]["languages"]}
    assert booked["te"] == "నమస్తే {{1}}, {{2}} లో మీ visit confirm అయింది 👍 Time: {{3}}. Time మార్చాలన్నా, cancel చేయాలన్నా ఇక్కడే reply చేయండి."
    assert shop.call("GET", NEW, "a_sales").status_code == 403 and shop.graph.templates_created == []


def test_one_press_sends_the_nine_and_nothing_else_and_a_second_press_sends_nothing(shop: World) -> None:
    before = {k: dict(v) for k, v in shop.repo.templates.items()}
    out = shop.call("POST", NEW + "/submit", "a_owner").json()
    assert out["submitted"] == 9 and out["refused"] == 0 and out["to_send"] == 0 and asked(shop) == NINE, "their own names: never <old>_v2, _v3 or _v4"
    assert {k: shop.repo.templates[k] for k in before} == before, "the approved ones, their names at Meta and the business's own draft are untouched"
    assert set(look(shop).values()) == {("waiting", "old")}
    again = shop.call("POST", NEW + "/submit", "a_owner").json()
    assert again["submitted"] == 0 and again["refused"] == 0 and asked(shop) == NINE
    samples = {v for c in shop.graph.templates_created for v in c["components"][0]["example"]["body_text"][0]}
    assert samples == {"Ravi", "City Dental", "City Dental, 12 Test Street, Testville", "Sat 07 Nov, 11:00 AM", "Wed 04 Nov, 03:00 PM"}, "made-up, neutral"


def test_a_press_whose_answer_was_lost_is_not_sent_a_second_time_under_another_name(shop: World) -> None:
    """Meta took them but we never wrote it down (the connection broke, or two presses ran at once): the same words under the same name are ours, not an older message."""
    shop.call("POST", NEW + "/submit", "a_owner")
    for r in shop.repo.templates.values():
        if r["name"] in PAIRS:
            r["status"] = "draft"
    out = shop.call("POST", NEW + "/submit", "a_owner").json()
    assert out["submitted"] == 9 and out["refused"] == 0 and asked(shop) == NINE and all(r["meta_name"] is None for r in shop.repo.templates.values() if r["name"] in PAIRS)


def test_the_name_held_by_other_words_is_not_taken_for_ours(shop: World) -> None:
    shop.graph.templates_created.append({"name": "visit_booked_spoken", "language": "te", "category": "UTILITY", "components": [{"type": "BODY", "text": "Some other words {{1}} here."}]})
    shop.call("POST", NEW + "/submit", "a_owner")
    te = next(r for r in shop.repo.templates.values() if (r["name"], r["language"]) == ("visit_booked_spoken", "te"))
    assert te["meta_name"] == "visit_booked_spoken_v2" and te["status"] == "submitted"


@pytest.mark.parametrize("lang", SPOKEN)
def test_the_new_words_are_in_use_only_in_the_language_that_is_approved(shop: World, lang: str) -> None:
    shop.call("POST", NEW + "/submit", "a_owner")
    for name in PAIRS:
        shop.graph.approve_template(name, lang)
    shop.call("POST", T + "/whatsapp/templates/sync", "a_owner")
    assert look(shop) == {(n, x): (("approved", "new") if x == lang else ("waiting", "old")) for n, x in NINE}


@pytest.mark.parametrize("lang", SPOKEN)
def test_a_refused_one_says_why_and_the_old_one_stays_and_nothing_is_sent_again(shop: World, lang: str) -> None:
    shop.call("POST", NEW + "/submit", "a_owner")
    r = next(r for r in shop.repo.templates.values() if (r["name"], r["language"]) == ("visit_booked_spoken", lang))
    r.update(status="rejected", reject_code="INVALID_FORMAT")
    booked = next(m for m in shop.call("GET", NEW, "a_owner").json()["messages"] if m["name"] == "visit_booked_spoken")
    mine = next(x for x in booked["languages"] if x["language"] == lang)
    assert (mine["state"], mine["reject_code"], mine["in_use"]) == ("refused", "INVALID_FORMAT", "old")
    assert shop.call("POST", NEW + "/submit", "a_owner").json()["submitted"] == 0 and asked(shop) == NINE


def test_what_whatsapp_did_not_take_stays_to_send_and_the_next_press_sends_only_that(shop: World) -> None:
    real = shop.graph._template
    shop.graph._template = lambda p: (400, {"error": {"message": "Too many", "code": 80008}}) if p["language"] == "kn" else real(p)  # type: ignore[method-assign]
    out = shop.call("POST", NEW + "/submit", "a_owner").json()
    assert out["submitted"] == 6 and {(f["language"], f["code"]) for f in out["failed"]} == {("kn", "rate_limited")} and out["to_send"] == 3
    shop.graph._template = real  # type: ignore[method-assign]
    assert shop.call("POST", NEW + "/submit", "a_owner").json()["submitted"] == 3 and asked(shop) == NINE


def test_the_block_goes_away_when_everything_is_approved_and_a_week_old(shop: World) -> None:
    from datetime import UTC, datetime, timedelta

    shop.call("POST", NEW + "/submit", "a_owner")
    for days, shown in ((1, 3), (8, 0)):
        for r in shop.repo.templates.values():
            if r["name"] in PAIRS:
                r.update(status="approved", updated_at=(datetime.now(UTC) - timedelta(days=days)).isoformat())
        assert len(shop.call("GET", NEW, "a_owner").json()["messages"]) == shown


def test_a_business_that_connects_now_sends_the_new_words_by_itself_and_sees_no_block() -> None:
    w = World()
    w.call("PUT", T + "/whatsapp/account", "a_owner", ACCOUNT)
    w.call("POST", T + "/whatsapp/templates/first", "a_owner")
    names = {(r["name"], r["language"]) for r in w.repo.templates.values()}
    assert set(NINE) <= names and not {(old, lang) for old in PAIRS.values() for lang in SPOKEN} & names and {(old, "en") for old in PAIRS.values()} <= names
    w.call("POST", T + "/whatsapp/templates/submit-drafts", "a_owner")
    assert w.call("GET", NEW, "a_owner").json() == {"to_send": 0, "messages": []}


def test_without_a_connected_number_there_is_no_block_and_nothing_is_made() -> None:
    bare = World()
    assert bare.call("GET", NEW, "a_owner").json() == {"to_send": 0, "messages": []}
    assert bare.call("POST", NEW + "/submit", "a_owner").status_code == 409 and bare.repo.templates == {}


def test_only_owner_and_admin_with_the_second_factor_step_send(shop: World) -> None:
    assert shop.call("POST", NEW + "/submit", "a_sales").status_code == 403
    assert shop.call("POST", NEW + "/submit", "a_owner", aal="aal1").status_code == 403 and shop.graph.templates_created == []
