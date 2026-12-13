"""Qualification (docs/contracts/qualification.md): the owner's own questions per job and the rule that decides qualified, rejected or unclear BY CODE.
No database, no network, no model that decides anything: the closed forms, the three-valued rule, the checked answers, the call end, the job page and the speed-to-lead choices."""

# ruff: noqa: E501

from __future__ import annotations

import asyncio
import functools
import json
from typing import Any

import pytest

from app.conversation.fakes import FakeLlm
from app.jobs.wiring import JobsRuntime
from app.qualification import calls, evaluate
from app.qualification import models as q
from app.telephony import outcome as oc
from app.telephony.call_session import CallPlan
from tests import test_jobs_s2_detail as jd
from tests import test_ph_call as tph
from tests.fakes import TENANT_A, auth
from tests.test_dv_browser_voice import arun, until

TODAY = "2026-12-09"
BHK = {"key": "bhk", "text": "Which size of home are you looking for?", "type": "choice", "options": ["1 BHK", "2 BHK", "3 BHK", "4 BHK"]}
BUDGET = {"key": "budget", "text": "What is your budget in lakh rupees?", "type": "number", "unit": "lakh", "min": 0, "max": 5000}
AREA = {"key": "area", "text": "Which area do you prefer?", "type": "text"}
SOON = {"key": "soon", "text": "Can you visit this week?", "type": "yesno"}
RULE = {"match": "all", "conditions": [{"question": "bhk", "op": "in", "value": ["2 BHK", "3 BHK"]}, {"question": "budget", "op": "at_least", "value": 50}]}
DOC = {"questions": [BHK, BUDGET, AREA, SOON], "rule": RULE}


# ---------------------------------------------------------------------------------------------------------------------------------- the closed forms
def test_the_example_of_the_audit_is_a_valid_config_and_round_trips() -> None:
    config = q.parse(DOC)
    assert [x.key for x in config.questions] == ["bhk", "budget", "area", "soon"]
    assert q.parse(config.as_document()).as_document() == config.as_document()
    assert q.parse(None).questions == [] and q.parse({}).rule is None


@pytest.mark.parametrize("bad", [
    {"questions": [BHK] * 2},                                                                                  # a key used twice
    {"questions": [{**AREA, "key": f"q{i}"} for i in range(9)]},                                               # more than 8 questions
    {"questions": [{**BHK, "options": ["only one"]}]},                                                         # a choice has 2 to 8 options
    {"questions": [{**BHK, "options": ["A", "a"]}]},                                                           # different options
    {"questions": [{**AREA, "options": ["x", "y"]}]},                                                          # only a choice has options
    {"questions": [{**AREA, "unit": "lakh"}]},                                                                 # only a number has a unit
    {"questions": [{**BUDGET, "min": 10, "max": 5}]},                                                          # min above max
    {"questions": [{**AREA, "key": "Area Name"}]},                                                             # a plain key
    {"questions": [{**AREA, "type": "date"}]},                                                                 # a closed list of answer types
    {"questions": [AREA], "rule": {"match": "all", "conditions": [{"question": "nope", "op": "equals", "value": "x"}]}},   # the rule names a question that is not there
    {"questions": [AREA], "rule": {"match": "all", "conditions": [{"question": "area", "op": "at_least", "value": 3}]}},   # at_least needs a number question
    {"questions": [BUDGET], "rule": {"match": "all", "conditions": [{"question": "budget", "op": "at_least", "value": "50"}]}},   # and a number
    {"questions": [BHK], "rule": {"match": "any", "conditions": [{"question": "bhk", "op": "equals", "value": "5 BHK"}]}},   # a choice is compared with ITS options
    {"questions": [SOON], "rule": {"match": "any", "conditions": [{"question": "soon", "op": "in", "value": [True]}]}},   # yes/no is compared with equals
    {"questions": [AREA], "rule": {"match": "some", "conditions": [{"question": "area", "op": "equals", "value": "x"}]}},
    {"questions": [AREA], "rule": {"match": "all", "conditions": []}},
    {"questions": [AREA], "rule": {"match": "all", "conditions": [{"question": "area", "op": "equals", "value": "x"}] * 9}},
    {"questions": [AREA], "extra": 1},
])
def test_a_document_outside_the_closed_form_is_refused(bad: dict[str, Any]) -> None:
    with pytest.raises(ValueError):
        q.parse(bad)


def test_reading_what_is_stored_never_fails_a_call() -> None:
    assert q.parse_or_empty({"questions": "nonsense"}).questions == []
    assert calls.from_store({}) is None and calls.from_store({"questions": [], "rule": None}) is None
    assert calls.from_store(DOC) is not None


# ---------------------------------------------------------------------------------------------------------------------------------- the rule is decided by code
def decide(match: str, conds: list[Any], answers: dict[str, Any]) -> str:
    return evaluate.decide(q.Rule.model_validate({"match": match, "conditions": conds}), answers)


def test_all_of_three_valued() -> None:
    rule = RULE
    assert evaluate.result_for(q.parse(DOC), {"bhk": "3 BHK", "budget": 60}) == "qualified"
    assert evaluate.result_for(q.parse(DOC), {"bhk": "1 BHK", "budget": 60}) == "rejected"
    assert evaluate.result_for(q.parse(DOC), {"bhk": "3 BHK", "budget": 20}) == "rejected"
    assert evaluate.result_for(q.parse(DOC), {"bhk": "3 BHK"}) == "unclear", "a needed answer is missing"
    assert evaluate.result_for(q.parse(DOC), {"bhk": "1 BHK"}) == "rejected", "one definite no rejects, whatever else is missing"
    assert evaluate.result_for(q.parse(DOC), {}) == "unclear"
    assert rule["match"] == "all"


def test_any_of_three_valued() -> None:
    conds = [{"question": "bhk", "op": "equals", "value": "4 BHK"}, {"question": "budget", "op": "at_least", "value": 100}]
    assert decide("any", conds, {"bhk": "4 BHK"}) == "qualified", "one yes qualifies, whatever else is missing"
    assert decide("any", conds, {"bhk": "2 BHK", "budget": 20}) == "rejected"
    assert decide("any", conds, {"bhk": "2 BHK"}) == "unclear"
    assert decide("any", conds, {}) == "unclear"


def test_every_operator_and_the_kinds_of_value() -> None:
    assert decide("all", [{"question": "budget", "op": "at_most", "value": 50}], {"budget": 50}) == "qualified"
    assert decide("all", [{"question": "budget", "op": "at_most", "value": 50}], {"budget": 50.5}) == "rejected"
    assert decide("all", [{"question": "budget", "op": "equals", "value": 50}], {"budget": 50.0}) == "qualified"
    assert decide("all", [{"question": "soon", "op": "equals", "value": True}], {"soon": True}) == "qualified"
    assert decide("all", [{"question": "soon", "op": "equals", "value": True}], {"soon": False}) == "rejected"
    assert decide("all", [{"question": "area", "op": "in", "value": ["Gachibowli", "Kondapur"]}], {"area": "  kondapur "}) == "qualified", "words are compared without case or extra spaces"
    assert decide("all", [{"question": "budget", "op": "at_least", "value": 1}], {"budget": True}) == "unclear", "a stored value of the wrong kind is no answer"
    assert decide("all", [{"question": "soon", "op": "equals", "value": True}], {"soon": 1}) == "rejected", "1 is not yes"


def test_no_rule_means_no_result() -> None:
    assert evaluate.result_for(q.parse({"questions": [AREA]}), {"area": "x"}) is None


# ---------------------------------------------------------------------------------------------------------------------------------- the checked answers (choice and number join the existing types)
TRANSCRIPT = [
    {"who": "assistant", "text": "Hello, this is the assistant of Sri Homes. Which size of home do you want?"},
    {"who": "caller", "text": "We want a three BHK flat, budget is around fifty five lakh."},
    {"who": "assistant", "text": "Which area do you prefer?"},
    {"who": "caller", "text": "Gachibowli side, and we can visit this Saturday."},
]


def entry(value: Any, quote: str, how: str = "said") -> dict[str, Any]:
    return {"value": value, "quote": quote, "how": how}


QS = evaluate.question_dicts(q.parse(DOC))


def test_a_choice_is_stored_only_as_one_of_the_owners_own_words() -> None:
    answers, _ = oc.clean_answers(QS, {"bhk": entry("3 bhk", "three BHK flat")}, TRANSCRIPT, TODAY)
    assert answers == {"bhk": "3 BHK"}, "kept exactly as the owner wrote it"
    assert oc.clean_answers(QS, {"bhk": entry("5 BHK", "three BHK flat")}, TRANSCRIPT, TODAY) == ({}, {}), "not one of the options: no answer"
    assert oc.clean_answers(QS, {"bhk": entry(3, "three BHK flat")}, TRANSCRIPT, TODAY) == ({}, {})


def test_a_number_is_stored_inside_its_limits_and_only_when_the_customer_said_it() -> None:
    assert oc.clean_answers(QS, {"budget": entry(55, "fifty five lakh")}, TRANSCRIPT, TODAY)[0] == {"budget": 55}
    assert oc.clean_answers(QS, {"budget": entry("55.5", "fifty five lakh")}, TRANSCRIPT, TODAY)[0] == {"budget": 55.5}
    assert oc.clean_answers(QS, {"budget": entry(9000, "fifty five lakh")}, TRANSCRIPT, TODAY) == ({}, {}), "above the question's own limit"
    assert oc.clean_answers(QS, {"budget": entry(-5, "fifty five lakh")}, TRANSCRIPT, TODAY) == ({}, {})
    assert oc.clean_answers(QS, {"budget": entry(True, "fifty five lakh")}, TRANSCRIPT, TODAY) == ({}, {})
    assert oc.clean_answers(QS, {"budget": entry(55, "a crore and a half")}, TRANSCRIPT, TODAY) == ({}, {}), "the quote is not in the customer's words"
    assert oc.clean_answers(QS, {"budget": entry(55, "Which size of home do you want")}, TRANSCRIPT, TODAY) == ({}, {}), "the assistant's own words are no evidence"


def test_the_instruction_lists_the_options_and_the_units() -> None:
    rule = oc.questions_rule(QS)
    assert "bhk (choice - exactly one of: 1 BHK | 2 BHK | 3 BHK | 4 BHK)" in rule and "budget (number in lakh)" in rule


# ---------------------------------------------------------------------------------------------------------------------------------- the end of a call
def run_model(reply: dict[str, Any], transcript: list[dict[str, Any]] = TRANSCRIPT, config: q.Config | None = None) -> oc.CallOutcome:
    config = config or q.parse(DOC)
    base = oc.CallOutcome("completed", "goodbye", "unclear", None, transcript=list(transcript))
    result = asyncio.run(oc.from_model(FakeLlm((json.dumps(reply),)), "m", base, "en", TODAY, questions=evaluate.question_dicts(config)))
    calls.apply_to_outcome(config, result)
    return result


GOOD = {"bhk": entry("3 BHK", "three BHK flat"), "budget": entry(55, "fifty five lakh"), "area": entry("Gachibowli", "Gachibowli side"), "soon": entry(True, "we can visit this Saturday")}


def test_a_conversation_gets_its_answers_and_the_rules_result() -> None:
    result = run_model({"summary": "Wants a 3 BHK.", "outcome": "positive", "category": "interested", "answers": GOOD})
    assert result.answers == {"bhk": "3 BHK", "budget": 55, "area": "Gachibowli", "soon": True}
    assert result.qualification == "qualified" and result.category == "interested", "the result is beside the category, never instead of it"
    answers, qualification, snapshot = calls.to_store(q.parse(DOC), result)
    assert (answers, qualification) == ({"bhk": "3 BHK", "budget": 55, "area": "Gachibowli", "soon": True}, "qualified")
    assert snapshot == [{"key": "bhk", "text": BHK["text"], "type": "choice", "value": "3 BHK"}, {"key": "budget", "text": BUDGET["text"], "type": "number", "value": 55, "unit": "lakh"},
                        {"key": "area", "text": AREA["text"], "type": "text", "value": "Gachibowli"}, {"key": "soon", "text": SOON["text"], "type": "yesno", "value": True}], "the words of each question as they were on this call"


def test_the_model_cannot_decide_the_result() -> None:
    """A model that answers "qualified" in its own reply changes nothing: only the checked answers and the rule decide."""
    reply = {"summary": "x", "outcome": "positive", "category": "interested", "qualification": "qualified", "qualified": True, "answers": {"bhk": entry("3 BHK", "a villa with a pool")}}
    assert "qualification" not in (oc.validate(json.dumps(reply)) or {}), "the model's own word is not even kept"
    result = run_model(reply)
    assert result.answers == {} and result.qualification == "unclear", "the quoted words are not the customer's: no answer, so unclear, never qualified"
    rejected = run_model({"summary": "x", "answers": {**GOOD, "budget": entry(20, "fifty five lakh")}})
    assert rejected.qualification == "rejected"


def test_a_missing_answer_is_unclear_not_a_guess() -> None:
    assert run_model({"summary": "x", "answers": {"bhk": entry("3 BHK", "three BHK flat")}}).qualification == "unclear"
    assert run_model({"summary": "x", "answers": {}}).qualification == "unclear"


def test_a_call_that_was_not_a_conversation_gets_no_result() -> None:
    silent = [{"who": "assistant", "text": "Hello, I am an AI assistant."}]
    r = run_model({"summary": "x", "answers": GOOD}, transcript=silent)
    assert r.qualification is None and r.answers == {}
    stop = oc.CallOutcome("completed", "goodbye", "negative", "do_not_call", transcript=list(TRANSCRIPT), do_not_call=True, answers={"bhk": "3 BHK"})
    calls.apply_to_outcome(q.parse(DOC), stop)
    assert stop.qualification is None and stop.answers == {}, "somebody who asked not to be called leaves no answers"
    unanswered = oc.CallOutcome("no_answer", "no_answer", "no_answer", None, transcript=[])
    calls.apply_to_outcome(q.parse(DOC), unanswered)
    assert unanswered.qualification is None


def test_without_a_rule_the_answers_are_kept_and_there_is_no_result() -> None:
    result = run_model({"summary": "x", "answers": GOOD}, config=q.parse({"questions": [BHK, BUDGET]}))
    assert result.qualification is None and result.answers == {"bhk": "3 BHK", "budget": 55}


def test_the_call_asks_the_owners_questions_as_questions_not_as_a_script() -> None:
    text = calls.prompt_rule(q.parse(DOC))
    assert "1. Which size of home are you looking for? (the answer is one of: 1 BHK, 2 BHK, 3 BHK, 4 BHK)" in text
    assert "2. What is your budget in lakh rupees? (a number, in lakh)" in text and "4. Can you visit this week? (yes or no)" in text
    assert "never promise or refuse anything because of an answer" in text and "drop it" in text
    assert calls.prompt_rule(q.parse({})) == ""


# ---------------------------------------------------------------------------------------------------------------------------------- the job page
@pytest.fixture
def on(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(jd, "JobsRuntime", functools.partial(JobsRuntime, qualification=True))
    monkeypatch.setattr(jd.Trust, "meta_set_qualification", lambda self, token, tenant_id, meta_id, doc: (self.calls.append(("qualification", doc)), self._row(meta_id).__setitem__("qualification", doc), self._row(meta_id))[2], raising=False)


def test_off_by_default_the_page_shows_none_and_a_write_is_a_404() -> None:
    w = jd.World()
    assert w.get("speed_to_lead").json()["qualification"] is None
    r = w.patch("speed_to_lead", {"qualification": DOC})
    assert r.status_code == 404 and r.json()["error"]["code"] == "not_found" and not [c for c in w.trust.calls if c[0] == "qualification"]


def test_the_owner_saves_reads_and_clears_the_questions(on: None) -> None:
    w = jd.World()
    empty = w.get("speed_to_lead").json()["qualification"]
    assert empty["questions"] == [] and empty["rule"] is None and empty["limits"]["max_questions"] == 8
    saved = w.patch("speed_to_lead", {"qualification": DOC})
    assert saved.status_code == 200, saved.text
    body = saved.json()["qualification"]
    assert [x["key"] for x in body["questions"]] == ["bhk", "budget", "area", "soon"] and body["rule"]["match"] == "all"
    assert w.get("speed_to_lead").json()["qualification"]["rule"] == body["rule"]
    assert w.get("answer_calls").json()["qualification"]["questions"] == [], "each job has its own"
    assert w.patch("speed_to_lead", {"qualification": None}).json()["qualification"]["questions"] == []
    assert [c for c in w.trust.calls if c[0] == "qualification"][-1] == ("qualification", {})


@pytest.mark.parametrize(("user", "status"), [("a_owner", 200), ("a_admin", 200), ("a_sales", 403), ("a_viewer", 403), ("outsider", 404)])
def test_only_owner_and_admin_save_questions(on: None, user: str, status: int) -> None:
    w = jd.World()
    assert w.patch("speed_to_lead", {"qualification": DOC}, user).status_code == status
    if status != 200:
        assert not [c for c in w.trust.calls if c[0] == "qualification"]


def test_a_member_reads_the_questions(on: None) -> None:
    w = jd.World()
    w.patch("speed_to_lead", {"qualification": DOC})
    for user in ("a_owner", "a_admin", "a_sales", "a_viewer"):
        assert w.get("speed_to_lead", user).json()["qualification"]["questions"][0]["key"] == "bhk"


def test_a_bad_document_is_422_with_the_fields_and_nothing_is_written(on: None) -> None:
    w = jd.World()
    r = w.patch("speed_to_lead", {"qualification": {"questions": [BHK, BHK]}})
    assert r.status_code == 422 and r.json()["error"]["code"] == "qualification_invalid" and r.json()["error"]["fields"], r.text
    r2 = w.patch("speed_to_lead", {"qualification": {"questions": [{**BHK, "options": ["x"]}]}})
    assert r2.status_code == 422 and r2.json()["error"]["code"] == "qualification_invalid"
    assert not [c for c in w.trust.calls if c[0] in ("qualification", "ensure")], "checked before the first write"
    for kind in ("followups", "offers", "researcher", "store_visits"):   # a job that never asks
        bad = w.patch(kind, {"qualification": DOC})
        assert bad.status_code == 422 and bad.json()["error"]["code"] == "qualification_invalid"
        assert w.get(kind).json()["qualification"] is None


# ---------------------------------------------------------------------------------------------------------------------------------- speed to lead: 0, 1, 5 and 10 minutes
def test_speed_to_lead_offers_only_what_the_web_can_name_while_the_switch_is_off() -> None:
    """Release 9n ships the API alone: the web in production has words for right away and 10 minutes only, so 1 and 5 minutes are not offered, read or accepted until QUALIFICATION is on."""
    w = jd.World()
    assert jd.setting(w.get("speed_to_lead").json(), "when")["options"] == ["right_away", "after_10_min"]
    for word in ("after_1_min", "after_5_min"):
        assert w.patch("speed_to_lead", {"settings": {"when": word}}).status_code == 422, word
    quick = jd.World(outreach=jd.Outreach(jd.rule(1, within=5), jd.rule(2, within=5)))
    assert jd.setting(quick.get("speed_to_lead").json(), "when")["value"] is None, "a rule at 5 minutes draws nothing selected, as before this change, and is untouched"
    assert {r.within_minutes for r in quick.outreach.rows} == {5}


def test_speed_to_lead_offers_0_1_5_and_10_minutes_and_older_values_keep_working(on: None) -> None:
    w = jd.World()
    when = jd.setting(w.get("speed_to_lead").json(), "when")
    assert when["options"] == ["right_away", "after_1_min", "after_5_min", "after_10_min"]
    for word, minutes in (("right_away", 0), ("after_1_min", 1), ("after_5_min", 5), ("after_10_min", 10)):
        body = w.patch("speed_to_lead", {"settings": {"when": word}}).json()
        assert jd.setting(body, "when")["value"] == word and {r.within_minutes for r in w.outreach.rows} == {minutes}
    assert w.patch("speed_to_lead", {"settings": {"when": "after_7_min"}}).status_code == 422
    old = jd.World(outreach=jd.Outreach(jd.rule(1, within=2), jd.rule(2, within=2)))   # a rule saved with 2 minutes before this change
    assert jd.setting(old.get("speed_to_lead").json(), "when")["value"] is None, "draws nothing selected, the rule is untouched"
    assert {r.within_minutes for r in old.outreach.rows} == {2}
    assert old.patch("speed_to_lead", {"settings": {"language": "te"}}).status_code == 200 and {r.within_minutes for r in old.outreach.rows} == {2}



# ---------------------------------------------------------------------------------------------------------------------------------- one whole call
class _Store(tph.FakeCallStore):
    def __init__(self) -> None:
        super().__init__()
        self.qualified: list[tuple[Any, dict[str, Any], str | None, list[dict[str, Any]]]] = []
        self.order: list[str] = []

    def set_qualification(self, call_id: Any, answers: dict[str, Any], qualification: str | None, labelled: list[dict[str, Any]] | None = None) -> None:
        self.order.append("qualify")
        self.qualified.append((call_id, answers, qualification, labelled or []))

    def finish(self, call_id: Any, outcome: Any, duration_s: float) -> None:
        self.order.append("finish")
        super().finish(call_id, outcome, duration_s)


SAID = "we want a three BHK flat and the budget is fifty five lakh"
MODEL = json.dumps({"summary": "Wants a 3 BHK.", "outcome": "positive", "category": "interested", "answers": {"bhk": entry("3 BHK", "three BHK flat"), "budget": entry(55, "budget is fifty five lakh")}})


@arun
async def test_a_call_writes_its_answers_and_result_before_it_finishes_and_the_category_is_untouched() -> None:
    plan = CallPlan(call_id=tph.CALL, tenant_id=tph.TENANT, direction="outbound", language="en", business="Sri Homes", max_call_s=60, qualify=q.parse(DOC))
    store = _Store()
    call = await tph.Call(tph.parts_for(SAID), plan, store, outcome_llm=FakeLlm((MODEL,)), model="fast-model", today=lambda: TODAY).start()
    await call.after_opening()
    await call.say()
    await until(lambda: sum(1 for t in call.line.transcript if t["who"] == "assistant") >= 2, 5)
    await call.sim.hang_up()
    out = await call.result()
    assert out.category == "interested" and out.outcome == "positive"
    assert out.answers == {"bhk": "3 BHK", "budget": 55} and out.qualification == "qualified", "the rule needs the size and the budget only: the area and the visit are asked but not part of it"
    assert store.qualified == [(tph.CALL, {"bhk": "3 BHK", "budget": 55}, "qualified", [{"key": "bhk", "text": BHK["text"], "type": "choice", "value": "3 BHK"}, {"key": "budget", "text": BUDGET["text"], "type": "number", "value": 55, "unit": "lakh"}])] and store.order == ["qualify", "finish"], "written while the call is still on, so the finished row has them"


@arun
async def test_a_job_without_questions_changes_nothing_in_a_call() -> None:
    store = _Store()
    call = await tph.Call(tph.parts_for(SAID), None, store, outcome_llm=FakeLlm((MODEL,)), model="fast-model", today=lambda: TODAY).start()
    await call.after_opening()
    await call.say()
    await until(lambda: sum(1 for t in call.line.transcript if t["who"] == "assistant") >= 2, 5)
    await call.sim.hang_up()
    out = await call.result()
    assert out.answers == {} and out.qualification is None and store.qualified == [] and store.order == ["finish"]


def test_the_snapshot_keeps_the_words_of_the_call_whatever_the_owner_edits_later() -> None:
    result = run_model({"summary": "x", "answers": GOOD})
    _, _, snapshot = calls.to_store(q.parse(DOC), result)
    edited = q.parse({"questions": [{**BHK, "text": "How many bedrooms?"}, {**BUDGET, "unit": "crore"}]})   # the owner rewrites the questions after the call
    assert snapshot[0]["text"] == BHK["text"] and snapshot[1]["unit"] == "lakh", "the snapshot is a copy: nothing re-reads the job"
    assert [r["text"] for r in calls.labelled(edited, result.answers)] == ["How many bedrooms?", BUDGET["text"]], "a new call would carry the new words"
    assert calls.labelled(q.parse({"questions": [AREA]}), {"bhk": "3 BHK"}) == [], "an answer to a question the job does not hold is left out"


def test_the_call_page_carries_the_snapshot_beside_the_answers() -> None:
    from tests import test_ph_calls_api as ca

    snapshot: list[dict[str, Any]] = [{"key": "bhk", "text": BHK["text"], "type": "choice", "value": "3 BHK"}, {"key": "budget", "text": BUDGET["text"], "type": "number", "value": 55, "unit": "lakh"}]
    repo = ca.FakeCallsRepo()
    repo.rows[ca.DONE_ID] = {**repo.rows[ca.DONE_ID], "answers": {"bhk": "3 BHK", "budget": 55}, "answers_labelled": snapshot, "qualification": "qualified"}
    client = ca.client(repo)
    body = client.get(f"/v1/tenants/{TENANT_A.id}/calls/{ca.DONE_ID}", headers=auth("a_owner")).json()
    assert body["answers"] == {"bhk": "3 BHK", "budget": 55} and body["qualification"] == "qualified"
    assert body["answers_labelled"] == [{**snapshot[0], "unit": None}, snapshot[1]]
    plain = client.get(f"/v1/tenants/{TENANT_A.id}/calls/{ca.LIVE_ID}", headers=auth("a_owner")).json()
    assert plain["answers_labelled"] is None and plain["answers"] is None


# ---------------------------------------------------------------------------------------------------------------------------------- the shapes while there is no result
def test_the_new_api_reads_the_old_shape_because_the_database_leaves_the_keys_out_until_there_is_a_value() -> None:
    """Migration 997922 adds its keys only when they hold something (supabase/tests/database/359, D1e to D1g), so both the API before this release and this one read the same rows."""
    from app.insights.routes import CallTotalsOut
    from app.outcomes.models import OutcomeOut

    totals = CallTotalsOut.model_validate({"total": 0, "answered": 0, "qualified": 0, "callbacks": 0, "answer_rate": None, "qualified_rate": None})
    assert totals.qualification is None
    row: dict[str, object] = {"id": "11111111-1111-4111-8111-111111111111", "contact_id": "22222222-2222-4222-8222-222222222222", "lead_id": None, "kind": "call", "source_id": "33333333-3333-4333-8333-333333333333",
           "outcome": "positive", "category": "interested", "reason": None, "recorded_by": "ai", "corrected": False, "corrected_at": None, "ai_outcome": None, "ai_category": None,
           "occurred_at": "2026-12-10T10:00:00Z", "recorded_at": "2026-12-10T10:00:01Z", "callback_at": None, "captured": {}}
    assert OutcomeOut.model_validate(row).qualification is None


def test_a_call_with_no_number_or_choice_question_is_asked_in_the_words_it_was_before() -> None:
    old = [{"key": "area", "type": "text", "text": "Which area?"}, {"key": "price", "type": "amount", "text": "What price?"}]
    assert "An amount is a number of rupees, a date is YYYY-MM-DD" in oc.questions_rule(old) and "plain number" not in oc.questions_rule(old) and "listed words" not in oc.questions_rule(old)
    new = oc.questions_rule([{"key": "bhk", "type": "choice", "text": "Which size?", "options": ["2 BHK", "3 BHK"]}, {"key": "budget", "type": "number", "text": "Budget?", "unit": "lakh"}])
    assert "a number is a plain number in the unit named" in new and "a choice is exactly one of its listed words" in new and "exactly one of: 2 BHK | 3 BHK" in new
