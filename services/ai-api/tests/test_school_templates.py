"""Real school sending, the set-up half (998908, 2 Jan 2027): ready-made templates per kind AND language on the school's own account, "Change the wording", submit per language, the set-up read.
Fake Meta only: nothing here reaches WhatsApp."""

# ruff: noqa: E501

from __future__ import annotations

import re
import uuid
from pathlib import Path
from typing import Any

import pytest

from app.crm.repository import NotFoundError
from app.education import school_templates
from app.whatsapp import status_sync
from tests.test_whatsapp_routes import ACCOUNT, T, World

REPORT = Path(__file__).resolve().parents[3] / "reports" / "school-templates-2jan.md"
INST = T + "/institution"
FEE_TE = ("school", "amount", "due_date")


@pytest.fixture
def w() -> World:
    world = World()
    world.call("PUT", T + "/whatsapp/account", "a_owner", ACCOUNT)
    return world


def _row(w: World, kind: str, lang: str) -> dict[str, Any]:
    return next(i for i in w.call("GET", INST + "/school-templates", "a_owner").json()["items"] if i["kind"] == kind and i["language"] == lang)


# ------------------------------------------------------------------------------------------------ the words
def test_every_ready_template_keeps_meta_s_rules_and_the_database_s() -> None:
    for kind in school_templates.KINDS:
        for lang in school_templates.LANGUAGES:
            body, blanks = school_templates.ready(kind, lang)
            assert school_templates.wording_problem(school_templates.named(body, blanks), blanks) is None, (kind, lang)
            numbers = [int(n) for n in re.findall(r"\{\{(\d)\}\}", body)]
            assert numbers == list(range(1, len(blanks) + 1)), ("in sentence order, each once", kind, lang)
            assert school_templates.numbered(school_templates.named(body, blanks)) == (body, blanks), "named and numbered are each other's way back"
            assert set(blanks) <= set(school_templates.FIELDS) and blanks[0] == "school"
            assert "STOP" in body, "every text says how to stop"
            assert len(re.sub(r"\{\{\d\}\}", "", body)) > 3 * len(blanks) * 5, "the fixed words are longer than the blanks"


def test_free_words_fill_a_blank_only_in_the_four_kinds_that_need_them() -> None:
    """A template variable never holds free message text (15 Nov 2026), except the school's own typed text in info, exam, event and holiday (the database has the same named rule)."""
    for kind in school_templates.KINDS:
        for lang in school_templates.LANGUAGES:
            _, blanks = school_templates.ready(kind, lang)
            assert ("text" in blanks) == (kind in ("info", "exam", "event", "holiday")), (kind, lang)


def test_the_owner_s_copy_holds_exactly_the_words_the_code_sends() -> None:
    report = REPORT.read_text(encoding="utf-8")
    for kind in school_templates.KINDS:
        for lang in school_templates.LANGUAGES:
            body, _ = school_templates.ready(kind, lang)
            assert f"**{lang}**: {body}" in report, (kind, lang)


@pytest.mark.parametrize(("body", "code"), [
    ("", "template_empty"),
    ("   ", "template_empty"),
    ("{school} {amount} {due_date}", "template_empty"),
    ("Hello from {school}. Fee Rs {amount} due soon.", "template_blank_missing"),
    ("Hello from {school}. Fee Rs {amount} by {due_date} or {date}.", "template_blank_unknown"),
    ("Hello from {school}. Fee Rs {amount} by {due_date}, {school} again.", "template_blank_twice"),
    ("{school} says: fee Rs {amount} is due by {due_date}.", "template_blank_at_edge"),
    ("Hello from {school}. Fee Rs {amount}{due_date} please.", "template_blank_at_edge"),
    ("Hello from {school}. Fee Rs {amount} by {due_date}. Ok }}", "template_not_clean"),
    ("Hello from {school}.\n\nFee Rs {amount} by {due_date}.", "template_not_clean"),
    ("Hello from {school}. Fee {{2}} Rs {amount} by {due_date}.", "template_not_clean"),
    ("Hello from {school}.\x07 Fee Rs {amount} by {due_date}.", "template_not_clean"),
    ("Hello from {school}. Fee " + "x" * 1100 + " Rs {amount} by {due_date}.", "template_too_long"),
    ("Namaste from {school}: pay Rs {amount} before {due_date}, thank you.", None),
    ("By {due_date} please pay Rs {amount} to {school}, thank you.", None),
    ("Hello from {school}.\nFee Rs {amount} by {due_date}.", None),
])
def test_changed_words_must_keep_every_blank_once_and_nothing_else_is_checked(body: str, code: str | None) -> None:
    assert school_templates.wording_problem(body, FEE_TE) == code


def test_meta_gets_one_example_per_blank_in_the_parent_s_language() -> None:
    body, blanks = school_templates.ready("ptm", "te")
    comps = school_templates.meta_components({"language": "te", "body": body, "blanks": list(blanks)})
    assert comps == [{"type": "BODY", "text": body, "example": {"body_text": [["Sri Vidya School", "Class 5 A", "12 జనవరి", "10:30 AM", "school hall"]]}}]


# ------------------------------------------------------------------------------------------------ the list and the drafts
def test_the_list_has_every_kind_and_language_with_our_words_and_named_blanks(w: World) -> None:
    items = w.call("GET", INST + "/school-templates", "a_sales").json()["items"]
    assert len(items) == 24 and all(i["status"] == "none" and i["source"] == "ready" and i["template_id"] is None and i["usable"] is False for i in items)
    fee_te = next(i for i in items if (i["kind"], i["language"]) == ("fee_due", "te"))
    assert "{amount}" in fee_te["body"] and "{{" not in fee_te["body"]
    assert w.call("GET", INST + "/school-templates", "a_viewer").status_code == 403


def test_a_draft_then_change_the_wording_of_a_refused_one_under_a_new_name(w: World) -> None:
    first = w.call("PUT", INST + "/school-templates/draft", "a_owner", {"kind": "fee_due", "language": "te"})
    assert first.status_code == 200 and first.json()["status"] == "draft" and first.json()["edited"] is False and first.json()["name"] == "school_fee_due"
    row = w.repo.templates[first.json()["template_id"]]
    row["status"], row["reject_code"] = "rejected", "INVALID_FORMAT"
    words = "నమస్తే, {school} నుండి. fee Rs {amount} ను {due_date} లోపు కట్టండి. వద్దు అంటే STOP అని reply చేయండి."
    again = w.call("PUT", INST + "/school-templates/draft", "a_owner", {"kind": "fee_due", "language": "te", "body": words})
    assert again.status_code == 200
    got = again.json()
    assert got["name"] == "school_fee_due_v2" and got["edited"] is True and got["previous_reject_code"] == "INVALID_FORMAT" and got["status"] == "draft" and got["body"] == words
    assert _row(w, "fee_due", "te")["template_id"] == got["template_id"], "one row per kind and language: the newest"
    bad = w.call("PUT", INST + "/school-templates/draft", "a_owner", {"kind": "fee_due", "language": "te", "body": "Pay Rs {amount} to {school} soon please."})
    assert bad.status_code == 422 and bad.json()["error"]["code"] == "template_blank_missing"


def test_the_same_words_again_after_a_refusal_are_not_called_edited(w: World) -> None:
    made = w.call("PUT", INST + "/school-templates/draft", "a_owner", {"kind": "holiday", "language": "en"}).json()
    w.repo.templates[made["template_id"]].update(status="rejected", reject_code="TAG_CONTENT_MISMATCH")
    again = w.call("PUT", INST + "/school-templates/draft", "a_owner", {"kind": "holiday", "language": "en", "body": made["body"]}).json()
    assert again["name"] == "school_holiday_v2" and again["edited"] is False and again["previous_reject_code"] == "TAG_CONTENT_MISMATCH"


def test_english_words_under_telugu_are_numbered_for_their_own_order(w: World) -> None:
    """B7: the blanks are named, so words written in another order (English pasted under Telugu) never put the date where the time belongs."""
    english = school_templates.ready_named("event", "en")   # {school} {text} {date} {time} {place}
    saved = w.call("PUT", INST + "/school-templates/draft", "a_owner", {"kind": "event", "language": "te", "body": english}).json()
    stored = w.repo.templates[saved["template_id"]]
    assert stored["blanks"] == ["school", "text", "date", "time", "place"] and stored["body"].startswith("Hello from {{1}}. {{2}} is on {{3}} at {{4}}")
    assert saved["body"] == english


def test_a_name_the_business_already_uses_is_skipped(w: World) -> None:
    w.repo.templates["own"] = {"id": "own", "name": "school_info", "language": "en", "category": "utility", "purpose": "info", "body": "Hello {{1}} ok.", "status": "approved"}
    made = w.call("PUT", INST + "/school-templates/draft", "a_owner", {"kind": "info", "language": "en"}).json()
    assert made["name"] == "school_info_v2"


def test_words_with_whatsapp_or_approved_are_never_changed(w: World) -> None:
    made = w.call("PUT", INST + "/school-templates/draft", "a_owner", {"kind": "exam", "language": "en"}).json()
    w.repo.templates[made["template_id"]]["status"] = "approved"
    locked = w.call("PUT", INST + "/school-templates/draft", "a_owner", {"kind": "exam", "language": "en", "body": "Hi from {school}: exams for {class} on {date}. {text} ok. Reply STOP to stop."})
    assert locked.status_code == 409 and locked.json()["error"]["code"] == "template_approved_locked"


# ------------------------------------------------------------------------------------------------ to Meta
def test_submit_sends_each_chosen_language_once_on_the_school_s_account_and_pressing_again_is_safe(w: World) -> None:
    done = w.call("POST", INST + "/school-templates/submit", "a_owner", {"kind": "ptm", "languages": ["te", "en", "kn"]})
    assert done.status_code == 200
    assert done.json()["results"] == [{"language": "te", "result": "submitted", "code": None}, {"language": "en", "result": "submitted", "code": None},
                                      {"language": "kn", "result": "failed", "code": "language_not_used"}], "a language the parents don't use is answered, not dropped"
    sent = [c for c in w.graph.templates_created if c["name"] == "school_ptm"]
    assert len(sent) == 2 and all(c["category"] == "UTILITY" and len(c["components"]) == 1 and len(c["components"][0]["example"]["body_text"][0]) == 5 for c in sent)
    again = w.call("POST", INST + "/school-templates/submit", "a_owner", {"kind": "ptm", "languages": ["te"]}).json()
    assert again["results"] == [{"language": "te", "result": "already", "code": None}] and len(w.graph.templates_created) == 2
    w.graph.approve_template("school_ptm", "te")
    w.call("POST", T + "/whatsapp/templates/sync", "a_owner")
    assert _row(w, "ptm", "te")["status"] == "approved" and _row(w, "ptm", "en")["status"] == "submitted", "Meta approves every language on its own"
    assert _row(w, "ptm", "te")["usable"] is True


def test_meta_keeping_a_template_but_losing_its_answer_never_makes_a_second_one(w: World) -> None:
    """B1: Meta takes the template and answers 500; the second press finds the same name with the same words and counts it as submitted."""
    w.graph.lose_template_answers = 1
    first = w.call("POST", INST + "/school-templates/submit", "a_owner", {"kind": "info", "languages": ["en"]}).json()
    assert first["results"] == [{"language": "en", "result": "failed", "code": "meta_unavailable"}] and _row(w, "info", "en")["status"] == "draft"
    second = w.call("POST", INST + "/school-templates/submit", "a_owner", {"kind": "info", "languages": ["en"]}).json()
    assert second["results"] == [{"language": "en", "result": "submitted", "code": None}]
    assert [c["name"] for c in w.graph.templates_created] == ["school_info"], "one template at Meta, no school_info_v2"


def test_a_failure_in_one_language_is_that_language_s_answer_and_the_others_still_go(w: World, monkeypatch: pytest.MonkeyPatch) -> None:
    real = w.repo.school_template_save

    def save(token: str, tenant_id: uuid.UUID, kind: str, language: str, body: str, blanks: list[str], edited: bool) -> dict[str, Any]:
        if language == "te":
            raise NotFoundError("23503")
        return real(token, tenant_id, kind, language, body, blanks, edited)

    monkeypatch.setattr(w.repo, "school_template_save", save)
    done = w.call("POST", INST + "/school-templates/submit", "a_owner", {"kind": "exam", "languages": ["te", "en"]})
    assert done.status_code == 200 and done.json()["results"] == [{"language": "te", "result": "failed", "code": "not_saved"}, {"language": "en", "result": "submitted", "code": None}]


def test_a_refused_language_is_never_answered_already(w: World) -> None:
    """B2: refused, paused or disabled words would be refused again: the answer says new words are needed."""
    made = w.call("PUT", INST + "/school-templates/draft", "a_owner", {"kind": "event", "language": "te"}).json()
    w.repo.templates[made["template_id"]]["status"] = "rejected"
    done = w.call("POST", INST + "/school-templates/submit", "a_owner", {"kind": "event", "languages": ["te"]}).json()
    assert done["results"] == [{"language": "te", "result": "failed", "code": "needs_new_wording"}] and w.graph.templates_created == []


def test_the_shop_s_template_page_never_shows_or_sends_a_school_template_but_its_sync_still_sees_them(w: World) -> None:
    """B3."""
    made = w.call("PUT", INST + "/school-templates/draft", "a_owner", {"kind": "holiday", "language": "en"}).json()
    assert all(t.get("purpose") != "school" for t in w.call("GET", T + "/whatsapp/templates", "a_owner").json()["templates"])
    assert w.call("POST", T + f"/whatsapp/templates/{made['template_id']}/submit", "a_owner").status_code == 404
    done = w.call("POST", T + "/whatsapp/templates/submit-drafts", "a_owner").json()
    assert all(not c["name"].startswith("school_") for c in w.graph.templates_created) and done["submitted"] == 0
    w.call("POST", INST + "/school-templates/submit", "a_owner", {"kind": "holiday", "languages": ["en"]})
    w.graph.approve_template("school_holiday", "en")
    assert w.call("POST", T + "/whatsapp/templates/sync", "a_owner").json()["changed"] == 1 and _row(w, "holiday", "en")["status"] == "approved"


def test_a_template_meta_makes_marketing_is_never_usable(w: World) -> None:
    """B5: Meta's category is read from its answer to the submit and from its list; the runner sends only utility."""
    w.graph.recategorized[("school_info", "en")] = "MARKETING"
    w.call("POST", INST + "/school-templates/submit", "a_owner", {"kind": "info", "languages": ["en"]})
    assert _row(w, "info", "en")["category"] == "marketing"
    w.call("POST", INST + "/school-templates/submit", "a_owner", {"kind": "ptm", "languages": ["en"]})
    w.graph.approve_template("school_ptm", "en")
    w.graph.recategorized[("school_ptm", "en")] = "MARKETING"
    w.call("POST", T + "/whatsapp/templates/sync", "a_owner")
    ptm = _row(w, "ptm", "en")
    assert ptm["status"] == "approved" and ptm["category"] == "marketing" and ptm["usable"] is False


def test_meta_s_en_us_is_not_our_en() -> None:
    """B6: the exact language code."""
    due = [{"id": "1", "name": "school_info", "meta_name": None, "language": "en", "purpose": "school"}]
    theirs = [{"name": "school_info", "language": "en_US", "status": "APPROVED", "category": "UTILITY"}]
    assert status_sync.decisions(due, theirs) == [{"id": "1", "status": "submitted", "reject_code": None}]
    theirs.append({"name": "school_info", "language": "en", "status": "APPROVED", "category": "MARKETING"})
    assert status_sync.decisions(due, theirs) == [{"id": "1", "status": "approved", "reject_code": None, "category": "marketing"}]


def test_a_test_business_never_reaches_meta_and_nothing_goes_without_a_connected_number(w: World) -> None:
    w.repo.school_facts["demo"] = True
    demo = w.call("POST", INST + "/school-templates/submit", "a_owner", {"kind": "info", "languages": ["en"]})
    assert demo.status_code == 409 and demo.json()["error"]["code"] == "not_available_yet" and w.graph.templates_created == []
    bare = World()
    none = bare.call("POST", INST + "/school-templates/submit", "a_owner", {"kind": "info", "languages": ["en"]})
    assert none.status_code == 409 and none.json()["error"]["code"] == "whatsapp_not_connected" and bare.graph.templates_created == []
    assert w.call("POST", INST + "/school-templates/submit", "a_sales", {"kind": "info", "languages": ["en"]}).status_code == 403
    w.repo.school_facts["demo"] = False
    unused = w.call("POST", INST + "/school-templates/submit", "a_owner", {"kind": "info", "languages": ["kn", "hi"]})
    assert unused.status_code == 422 and unused.json()["error"]["code"] == "language_not_used"


# ------------------------------------------------------------------------------------------------ the set-up read
def test_the_set_up_read_says_what_is_missing_in_order(w: World) -> None:
    read = w.call("GET", INST + "/school-sending", "a_sales").json()
    assert read["mode"] == "real" and read["sending"] == "not_available_yet" and read["whatsapp"]["connected"] is True
    assert read["parent_languages"] == ["te", "en"] and read["default_language"] == "te" and len(read["kinds"]) == 6 and len(read["kinds"][0]["languages"]) == 2
    w.repo.school_facts["real_on"] = True
    assert w.call("GET", INST + "/school-sending", "a_owner").json()["sending"] == "needs_template"
    made = w.call("PUT", INST + "/school-templates/draft", "a_owner", {"kind": "fee_due", "language": "te"}).json()
    w.repo.templates[made["template_id"]].update(status="approved", category="marketing")
    assert w.call("GET", INST + "/school-sending", "a_owner").json()["sending"] == "needs_template", "a template Meta made marketing is not used"
    w.repo.templates[made["template_id"]]["category"] = "utility"
    ready = w.call("GET", INST + "/school-sending", "a_owner").json()
    assert ready["sending"] == "ready" and ready["kinds"][0]["languages"][0] == {"language": "te", "status": "approved", "source": "ready", "usable": True}
    w.repo.school_facts["demo"] = True
    assert w.call("GET", INST + "/school-sending", "a_owner").json()["sending"] == "demo"
    assert World().call("GET", INST + "/school-sending", "a_owner").json()["whatsapp"] == {"connected": False, "display_phone": None}


def test_a_school_whose_first_language_is_tamil_keeps_tamil_as_its_default() -> None:
    world = World()
    world.repo.school_facts["parent_languages"] = ["ta", "en"]
    read = world.call("GET", INST + "/school-sending", "a_owner").json()
    assert read["default_language"] == "ta" and read["parent_languages"] == ["ta", "en"] and [x["language"] for x in read["kinds"][0]["languages"]] == ["en"]


# ------------------------------------------------------------------------------------------------ re-review fixes
@pytest.mark.parametrize(("body", "code"), [
    ("Hello from {School}. Fee Rs {amount} by {due_date}.", "template_blank_unknown"),
    ("Hello from {school}.\u200b Fee Rs {amount} by {due_date}.", "template_not_clean"),
    ("Hello from {school}.\u2028Fee Rs {amount} by {due_date}.", "template_not_clean"),
    ("Hello from {school}.\n\u00a0\u00a0\nFee Rs {amount} by {due_date}.", "template_not_clean"),
    ("నమస్తే, {school} నుండి. fee Rs {amount}, {due_date} లోపు కట్టండి.", None),
    ("ನಮಸ್ಕಾರ {school}. ನಿಮ್ಮ\u200cfee Rs {amount}, {due_date} ಒಳಗೆ.", None),
])
def test_capital_blanks_invisible_characters_and_empty_lines_are_refused(body: str, code: str | None) -> None:
    assert school_templates.wording_problem(body, FEE_TE) == code


def test_no_answer_of_the_shop_s_template_page_ever_carries_a_school_template(w: World) -> None:
    """N1: the web replaces its whole list with each answer."""
    made = w.call("PUT", INST + "/school-templates/draft", "a_owner", {"kind": "ptm", "language": "en"}).json()
    answers = [w.call("POST", T + "/whatsapp/templates/first", "a_owner").json()["templates"],
               w.call("POST", T + "/whatsapp/templates/submit-drafts", "a_owner").json()["templates"],
               w.call("POST", T + "/whatsapp/templates/sync", "a_owner").json()["templates"]]
    assert all(answer and all(t.get("purpose") != "school" for t in answer) for answer in answers)
    hand = w.call("POST", T + f"/whatsapp/templates/{made['template_id']}/status", "a_owner", {"status": "approved"})
    assert hand.status_code == 404 and _row(w, "ptm", "en")["status"] == "draft", "a school template's status comes only from Meta"


def test_meta_s_words_for_a_school_template_are_read_in_its_exact_language(w: World) -> None:
    """N3: Meta holding school_info only as en_US (the school's own) is not our en."""
    w.graph.templates_created.append({"name": "school_info", "language": "en_US", "category": "UTILITY", "components": [{"type": "BODY", "text": "Other words {{1}} here."}]})
    graph = w.runtime.graph
    assert graph is not None
    assert graph.template_body(str(ACCOUNT["waba_id"]), "fake-token", "school_info", "en", exact=True) == (True, None)
    assert graph.template_body(str(ACCOUNT["waba_id"]), "fake-token", "school_info", "en")[1] == "Other words {{1}} here.", "the shop's older rule is unchanged"


def test_our_words_again_are_not_edited_any_more(w: World) -> None:
    ours = school_templates.ready_named("exam", "en")
    changed = w.call("PUT", INST + "/school-templates/draft", "a_owner", {"kind": "exam", "language": "en", "body": ours.replace("Details:", "More:")}).json()
    assert changed["edited"] is True
    back = w.call("PUT", INST + "/school-templates/draft", "a_owner", {"kind": "exam", "language": "en", "body": ours}).json()
    assert back["edited"] is False and back["template_id"] == changed["template_id"]


def test_the_slower_of_two_presses_answers_already(w: World, monkeypatch: pytest.MonkeyPatch) -> None:
    from app.whatsapp.repository import WhatsAppStateError

    real = w.repo.template_set_status

    def racing(token: str, tenant_id: uuid.UUID, template_id: uuid.UUID, status: str) -> dict[str, Any]:
        real(token, tenant_id, template_id, status)   # the other press got there first
        raise WhatsAppStateError("SM621")

    monkeypatch.setattr(w.repo, "template_set_status", racing)
    done = w.call("POST", INST + "/school-templates/submit", "a_owner", {"kind": "holiday", "languages": ["te"]}).json()
    assert done["results"] == [{"language": "te", "result": "already", "code": None}]


def test_an_approved_school_template_meta_does_not_list_stays_approved() -> None:
    due = [{"id": "1", "name": "school_ptm", "meta_name": None, "language": "te", "purpose": "school", "status": "approved"}]
    assert status_sync.decisions(due, []) == [{"id": "1", "status": "approved", "reject_code": None}]
    theirs = [{"name": "school_ptm", "language": "te", "status": "APPROVED", "category": "UTILITY"}]
    assert status_sync.decisions(due, theirs) == [{"id": "1", "status": "approved", "reject_code": None, "category": "utility"}], "marketing -> utility again is seen too"
