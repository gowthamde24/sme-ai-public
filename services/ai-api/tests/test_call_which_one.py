"""8 Dec 2026 (owner, staging): "call test" rang "test oipepull" at once. Fifteen contacts matched and the one with the FEWEST words was taken as "the person the owner named", which also skips the card and the
consent check. A name now acts at once only when exactly one contact carries the full name, or else only one matches at all; otherwise the owner is asked which one."""

# ruff: noqa: E501

from __future__ import annotations

import re
import uuid
from typing import Any

import pytest

from app.assistant_tools import executor
from app.assistant_work import record_actions as ra
from app.tasks import names
from app.tasks.planner import Planner, build_plan, person_question, which_options
from app.tasks.resolver import DbContactSource
from app.turns.service import _mark_guessed
from tests.dr_tasks_fakes import plan_answer
from tests.test_call_limit_and_consent import assistant
from tests.test_dr_tasks import draft
from tests.test_ea_turns import done, events, turn
from tests.test_record_actions import SimpleRouted, acted


class Db:
    """The real lookup's two ways in: "the letters occur in the name" first, and only when that finds nothing, how the name sounds."""

    def __init__(self, *contacts: str) -> None:
        self.contacts: list[dict[str, Any]] = [{"id": str(uuid.UUID(int=1000 + n)), "full_name": name, "phone": f"+91900000{n:04d}", "whatsapp_consent": "unknown", "phone_consent": "unknown",
                          "suppressed_at": None, "erased_at": None, "archived_at": None} for n, name in enumerate(contacts, 1)]

    def rest_rows(self, name: str, path: str, params: dict[str, str]) -> list[dict[str, Any]]:
        if path == "/leads":
            return [{"id": str(uuid.UUID(int=uuid.UUID(c["id"]).int - 1000)), "contact_id": c["id"], "status": "new", "created_at": "2026-12-01T00:00:00Z"} for c in self.contacts if c["id"] in params.get("contact_id", "")]
        if "and" in params:   # every word somewhere in the name
            wanted_words = re.findall(r"ilike\.\*([^*]*)\*", params["and"])
            return [c for c in self.contacts if all(w.casefold() in c["full_name"].casefold() for w in wanted_words)]
        if "full_name" in params:
            wanted = params["full_name"].removeprefix("ilike.*").removesuffix("*").casefold()
            return [c for c in self.contacts if wanted in c["full_name"].casefold()]
        if "id" in params:
            return [c for c in self.contacts if c["id"] in params["id"]]
        return self.contacts


def plan_for(said: str, *contacts: str, channel: str = "call", language: str = "en", instruction: str = "") -> Any:
    changes: dict[str, Any] = {"selectors": [{"name": said}]}
    if channel == "whatsapp":
        changes |= {"channel": "whatsapp", "message_text": "hello"}
    return build_plan(draft(**changes), source=DbContactSource(Db(*contacts)), language=language, provided=None, school=False, instruction=instruction or f"call {said}")


def who(planned: Any) -> list[str]:
    assert planned.question is None, planned.question
    assert planned.plan["consent"]["owner_named"] is True
    return [str(p.name) for p in planned.people]


TESTS = ("test oipepull", "Test Buyer One", "Test Customer One", "Test Customer Two", "Test Hook One", "Test HubSpot One", "Send Test Two")


@pytest.mark.parametrize("channel", ["call", "whatsapp"])
def test_call_test_asks_and_never_picks_the_shortest_name(channel: str) -> None:
    planned = plan_for("test", *TESTS, channel=channel)
    assert planned.plan is None
    assert planned.question == "More than 3 contacts match test. Which one? Tell me the full name or the phone number."


@pytest.mark.parametrize("language", ["en", "te", "hi", "kn"])
def test_the_many_question_offers_no_buttons_as_if_three_were_all(language: str) -> None:
    question = person_question(language, "which_many", "test", "call")
    assert "test" in question and which_options(question) is None


@pytest.mark.parametrize("channel", ["call", "whatsapp"])
def test_two_ravis_are_asked_about_even_when_one_has_fewer_words(channel: str) -> None:
    planned = plan_for("Ravi", "Ravi Kumar", "Ravi Teja Reddy", channel=channel)
    assert planned.plan is None and planned.question == "Which Ravi? Ravi Kumar · …001, Ravi Teja Reddy · …002"


def test_the_full_name_or_the_only_match_still_acts() -> None:
    assert who(plan_for("Ravi", "Ravi", "Ravi Kumar")) == ["Ravi"]
    assert who(plan_for("Ravi", "Ravi Kumar", "Suresh")) == ["Ravi Kumar"]
    assert who(plan_for("Test Customer Two", *TESTS)) == ["Test Customer Two"]


def test_letters_inside_another_name_are_not_that_person() -> None:
    planned = plan_for("Ravi", "Aravind")
    assert planned.plan is None and planned.question == "Which Ravi? Aravind · …001"


def test_the_answer_with_the_full_name_settles_it() -> None:
    asked = "call test\n(The owner was asked: More than 3 contacts match test. Which one? Answer: Test Customer Two)"
    assert who(plan_for("test", *TESTS, instruction=asked)) == ["Test Customer Two"]


@pytest.mark.parametrize("answer", ["yes", "అవును", "हाँ", "Anuradha", "Anuradha Reddy"])
def test_a_short_name_is_confirmed_once_not_asked_forever(answer: str) -> None:
    first = plan_for("Anu", "Anuradha Reddy")
    assert first.question == "Which Anu? Anuradha Reddy · …001"
    again = plan_for("Anu", "Anuradha Reddy", instruction=f"call Anu\n(The owner was asked: {first.question} Answer: {answer})")
    assert who(again) == ["Anuradha Reddy"]


@pytest.mark.parametrize("answer", ["no", "No!", "not him", "వద్దు", "later"])
def test_anything_but_a_yes_or_the_name_dials_nobody(answer: str) -> None:
    asked = f"call Anu\n(The owner was asked: Which Anu? Anuradha Reddy · …001 Answer: {answer})"
    assert plan_for("Anu", "Anuradha Reddy", instruction=asked).plan is None


def test_a_yes_to_some_other_question_does_not_pick_a_person() -> None:
    asked = "call Anu\n(The owner was asked: What should the call be about? Answer: yes)"
    assert plan_for("Anu", "Anuradha Reddy", instruction=asked).plan is None


def test_a_number_still_says_which_one() -> None:
    assert who(plan_for("Ravi", "Ravi Kumar", "Ravi Teja", instruction="call Ravi 9000000002")) == ["Ravi Teja"]


@pytest.mark.parametrize(("said", "language"), [("రవి", "te"), ("रवि", "hi")])
def test_a_name_in_telugu_or_hindi_letters(said: str, language: str) -> None:
    assert who(plan_for(said, "Ravi Kumar", "Suresh", language=language)) == ["Ravi Kumar"]
    two = plan_for(said, "Ravi Kumar", "Ravi Teja Reddy", language=language)
    assert two.plan is None and two.question and "Ravi Kumar" in two.question and "Ravi Teja Reddy" in two.question


@pytest.mark.parametrize("said", ["Ravi garu", "Ravi ji", "Ravi Ji", "రవి గారు", "रवि जी", "Mr. Ravi"])
def test_garu_and_ji_are_not_part_of_the_name(said: str) -> None:
    assert who(plan_for(said, "Ravi", "Ravi Jindal")) == ["Ravi"], said
    two = plan_for(said, "Ravi Kumar", "Ravi Jindal")
    assert two.plan is None and two.question and "Ravi Kumar" in two.question, said


def test_in_the_chat_two_matches_dial_nobody_and_record_no_consent() -> None:
    two = [{"n": n, "name": name, "phone": f"+91 98765 0000{n}", "status": "new", "age": 2, "wa": "unknown"} for n, name in ((1, "Ravi Kumar"), (2, "Ravi Teja Reddy"))]
    client, repo, _ = assistant(plan_answer(selectors=[{"name": "Ravi"}], goal="Say hello", questions=[], template="custom"), who=two)
    seen = events(turn(client, "call Ravi"))
    assert repo.consents == [] and not [n for n, _ in seen if n == "confirm_action"] and done(seen)["kind"] == "clarify"
    assert "Ravi Kumar" in str(seen) and "Ravi Teja Reddy" in str(seen)


def test_a_consent_or_an_archive_said_with_a_name_follows_the_same_rule() -> None:
    rows = [{"display_name": n} for n in ("test oipepull", "Test Buyer One", "Test Hook One", "Ravi", "Ravi Kumar")]
    top, clear = ra.rank("test", rows, "display_name")
    assert not clear and len(top) == 3
    top, clear = ra.rank("Ravi", rows, "display_name")
    assert clear and top == [{"display_name": "Ravi"}]
    assert names.the_one("Ravi", ["Ravi Kumar", "Ravi Teja Reddy"]) is None and names.the_one("Ravi", []) is None


# ============================================================================ sounds alike, spelled differently
@pytest.mark.parametrize("channel", ["call", "whatsapp"])
@pytest.mark.parametrize(("said", "saved"), [("Kiran", "Karan Singh"), ("Anil", "Neela"), ("Kiran", "Karan"), ("Yashwant Reddi", "Yashwanth Reddy")])
def test_a_differently_spelled_name_is_asked_about(said: str, saved: str, channel: str) -> None:
    planned = plan_for(said, saved, "Suresh", channel=channel)
    assert planned.plan is None and planned.question == f"Which {said}? {saved} · …001"
    answered = plan_for(said, saved, "Suresh", channel=channel, instruction=f"call {said}\n(The owner was asked: {planned.question} Answer: yes)")
    assert who(answered) == [saved]


def test_across_scripts_the_sound_is_still_enough() -> None:
    assert who(plan_for("యశ్వంత్ రెడ్డి", "Yashwanth Reddy", language="te")) == ["Yashwanth Reddy"]
    assert who(plan_for("Yashwanth Reddyకి", "Yashwanth Reddy")) == ["Yashwanth Reddy"]
    assert names.written_alike("फ़िरोज़", "फिरोज") and names.written_alike("ravi garu", "Ravi")
    assert not names.written_alike("రవి", "రావు")


def test_the_owners_own_name_must_be_written_the_same() -> None:
    assert names.matches("Kiran", "Karan") and not names.written_alike("Kiran", "Karan")


@pytest.mark.parametrize("action", ["consent_record", "lead_archive"])
def test_a_record_action_on_a_sound_alike_asks_and_writes_nothing(action: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("tests.test_record_actions.LEADS", [{"id": str(uuid.uuid4()), "contact_id": str(uuid.uuid4()), "display_name": "Karan Singh", "status": "new"}])
    extra = {"channel": "whatsapp"} if action == "consent_record" else {}
    sentence, choose, writes = acted(action, target="Kiran", **extra)
    assert writes == [] and choose is None and sentence.startswith("I don't have exactly Kiran. Did you mean Karan Singh")


# ============================================================================ a search that came back full
def test_a_full_search_page_makes_nobody_certain() -> None:
    crowd = ["Ravi"] + [f"Ravinder {n}" for n in range(25)]

    class Capped(Db):
        def rest_rows(self, name: str, path: str, params: dict[str, str]) -> list[dict[str, Any]]:
            return super().rest_rows(name, path, params)[: int(params.get("limit", "1000"))]

    planned = build_plan(draft(selectors=[{"name": "Ravi"}]), source=DbContactSource(Capped(*crowd)), language="en", provided=None, school=False, instruction="call Ravi")
    assert planned.plan is None and planned.question
    assert DbContactSource(Capped(*crowd)).by_name("Ravi", 20).more and not DbContactSource(Capped("Ravi")).by_name("Ravi", 20).more


def test_a_full_scan_of_the_contacts_makes_a_sound_match_uncertain(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.tasks.resolver.SCAN_ROWS", 2)
    assert DbContactSource(Db("Yashwanth Reddy", "Suresh")).by_name("యశ్వంత్ రెడ్డి", 20).more


def test_a_full_page_of_people_stops_a_record_action_and_a_tapped_choice_still_works(monkeypatch: pytest.MonkeyPatch) -> None:
    many = [{"id": str(uuid.uuid4()), "contact_id": str(uuid.uuid4()), "display_name": name, "status": "new", "profile": {"city": f"City{n}"}} for n, name in enumerate(["Ravi"] + [f"Ravinder {n}" for n in range(24)])]
    monkeypatch.setattr("tests.test_record_actions.LEADS", many)
    _, card, writes = acted("lead_archive", target="Ravi")
    assert writes == []
    _, card, writes = acted("lead_archive", target="Ravi · City0")
    assert [c.tool for c in writes] == ["leads.archive_leads"]


# ============================================================================ only the owner's own words name a person (8 Dec 2026: "mark Send Test Two as contacted", an hour later "call test")
RETEST = ("Send Test Two", "Test Customer Two", "test oipepull", "Test Buyer One", "Test Hook One")


@pytest.mark.parametrize("filled_in", ["Send Test Two", "Test Two"])
def test_the_retest_a_name_filled_from_the_history_is_not_the_owners(filled_in: str) -> None:
    planned = plan_for(filled_in, *RETEST, instruction="call test")
    assert planned.plan is None and planned.question == "More than 3 contacts match Test. Which one? Tell me the full name or the phone number."


def test_the_retest_in_the_chat_dials_nobody_and_records_no_consent() -> None:
    who_ = [{"n": n, "name": name, "phone": f"+91 98765 0000{n}", "status": "new", "age": 2, "wa": "unknown"} for n, name in enumerate(RETEST, 1)]
    client, repo, _ = assistant(plan_answer(selectors=[{"name": "Send Test Two"}], goal="Call Test Two", questions=[], template="custom"), who=who_)
    seen = events(turn(client, "call test"))
    assert repo.consents == [] and not [n for n, _ in seen if n == "confirm_action"] and done(seen)["kind"] == "clarify"


def test_test_two_also_looks_at_test_customer_two() -> None:
    planned = plan_for("Test Two", "Send Test Two", "Test Customer Two")
    assert planned.plan is None and planned.question and "Send Test Two" in planned.question and "Test Customer Two" in planned.question


@pytest.mark.parametrize(("said", "language"), [("call him", "en"), ("call her now", "en"), ("call them", "en"), ("ఆయనకి కాల్ చేయి", "te"), ("उनको फ़ोन करो", "hi"), ("yes do it", "en")])
def test_a_pronoun_is_confirmed_and_records_nothing_until_the_yes(said: str, language: str) -> None:
    first = plan_for("Ravi Kumar", "Ravi Kumar", "Suresh", language=language, instruction=said)
    assert first.plan is None and first.question and "Ravi Kumar · …001" in first.question and which_options(first.question) is None
    answered = plan_for("Ravi Kumar", "Ravi Kumar", "Suresh", language=language, instruction=f"{said}\n(The owner was asked: {first.question} Answer: yes)")
    assert who(answered) == ["Ravi Kumar"]


def test_a_name_in_this_message_still_acts_also_spoken_in_another_script() -> None:
    for words in ("call Ravi Kumar", "Ravi Kumar ki call cheyyi", "రవి కుమార్‌కి కాల్ చేయి", "रवि कुमार को फ़ोन करो", "call Ravi Kumar's number now"):
        assert who(plan_for("Ravi Kumar", "Ravi Kumar", "Suresh", instruction=words)) == ["Ravi Kumar"], words
    for words in ("send Ravi Kumar: how are you?", "call Ravi Kumar!", "is Ravi Kumar there? call", "call (Ravi Kumar); now", "रवि कुमार को फ़ोन करो।"):
        assert names.all_given("Ravi Kumar", words), words
    assert not names.all_given("Test Two", "call test") and names.words_given("Test Two", "call test") == ["Test"]
    assert not names.all_given("Anil", "call him") and not names.all_given("Neela", "అతనికి కాల్ చేయి")


# ============================================================================ the model's own "which one?"
FIVE = "I found five contacts named Test. Should I call all of them, or only one? If only one, tell me which one."


def finish(question: str, searched: list[str], instruction: str, *contacts: str, language: str = "te") -> Any:
    answer = plan_answer(selectors=[], clarifying_question=question)
    return Planner(None, None)._finish(answer, source=DbContactSource(Db(*contacts)), instruction=instruction, language=language, provided=None, facts=[], school=False,   # type: ignore[arg-type]
                                       answered=False, now=None, searched=searched)


def test_the_models_question_about_who_is_replaced_by_ours_in_the_owners_language() -> None:
    planned = finish(FIVE, ["Test"], "call test", *RETEST)
    assert planned.question == person_question("te", "which_many", "Test", "call") and planned.plan is None


def test_the_models_question_about_something_else_stands() -> None:
    assert finish("What should the call be about?", ["Ravi"], "call Ravi", "Ravi Kumar", "Suresh").question == "What should the call be about?"
    assert finish("Who do you mean?", [], "call him", "Ravi Kumar").question == "Who do you mean?"


# ============================================================================ record actions and chains
@pytest.mark.parametrize(("said", "guessed"), [("mark him as contacted", True), ("mark Anita as contacted", False), ("అతన్ని contacted చేయి", True)])
def test_a_record_name_from_earlier_chat_is_marked(said: str, guessed: bool) -> None:
    routed = SimpleRouted("lead_status", {"target": "Anita", "status": "in_review"})
    _mark_guessed(routed, said)
    assert bool(routed.args.get("guessed")) is guessed


@pytest.mark.parametrize("action", ["consent_record", "lead_archive", "stop_messaging"])
def test_a_guessed_name_is_asked_about_and_nothing_is_written(action: str) -> None:
    extra = {"channel": "whatsapp"} if action == "consent_record" else {}
    sentence, card, writes = acted(action, target="Anita", guessed=True, **extra)
    assert writes == [] and card is None and sentence.startswith("Do you mean Anita Devi")


def test_a_record_name_of_two_words_sees_every_contact_that_has_them(monkeypatch: pytest.MonkeyPatch) -> None:
    rows = [{"id": str(uuid.uuid4()), "contact_id": str(uuid.uuid4()), "display_name": name, "status": "new"} for name in ("Send Test Two", "Test Customer Two")]

    async def narrow_search(self: Any, tenant_id: uuid.UUID, token: str, call: Any, message_id: Any = None) -> Any:
        self.calls.append(call)
        wanted = str(call.query.get("q") or "").casefold()
        items = [r for r in rows if wanted in r["display_name"].casefold()] if call.tool == "leads.list_leads" else []
        return executor.Result(True, 200, None, {"items": items}, None)

    monkeypatch.setattr("tests.test_record_actions.FakeTools.run", narrow_search)
    _, card, writes = acted("lead_archive", target="Test Two")
    assert writes == [] and card is not None and card["kind"] == "choose" and len(card["options"]) == 2
