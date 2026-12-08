"""8 Dec 2026 (owner, staging): "call test" rang "test oipepull" at once. Fifteen contacts matched and the one with the FEWEST words was taken as "the person the owner named", which also skips the card and the
consent check. A name now acts at once only when exactly one contact carries the full name, or else only one matches at all; otherwise the owner is asked which one."""

# ruff: noqa: E501

from __future__ import annotations

import uuid
from typing import Any

import pytest

from app.assistant_work import record_actions as ra
from app.tasks import names
from app.tasks.planner import build_plan, person_question, which_options
from app.tasks.resolver import DbContactSource
from tests.dr_tasks_fakes import plan_answer
from tests.test_call_limit_and_consent import assistant
from tests.test_dr_tasks import draft
from tests.test_ea_turns import done, events, turn
from tests.test_record_actions import acted


class Db:
    """The real lookup's two ways in: "the letters occur in the name" first, and only when that finds nothing, how the name sounds."""

    def __init__(self, *contacts: str) -> None:
        self.contacts: list[dict[str, Any]] = [{"id": str(uuid.UUID(int=1000 + n)), "full_name": name, "phone": f"+91900000{n:04d}", "whatsapp_consent": "unknown", "phone_consent": "unknown",
                          "suppressed_at": None, "erased_at": None, "archived_at": None} for n, name in enumerate(contacts, 1)]

    def rest_rows(self, name: str, path: str, params: dict[str, str]) -> list[dict[str, Any]]:
        if path == "/leads":
            return [{"id": str(uuid.UUID(int=uuid.UUID(c["id"]).int - 1000)), "contact_id": c["id"], "status": "new", "created_at": "2026-12-01T00:00:00Z"} for c in self.contacts if c["id"] in params.get("contact_id", "")]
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
