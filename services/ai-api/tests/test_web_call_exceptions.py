"""Answers of the API that keep some calls of the web asleep (24 Dec 2026). The web has calls to routes the API does not have; `apps/web/scripts/api-calls/exceptions.json` lists them, and those without a switch are harmless only because
the API never answers the word that draws their button. If one of these tests fails, the button appears: build the route first, then take its line out of exceptions.json."""

# ruff: noqa: E501

from __future__ import annotations

import pytest

from app.ai_team.service import BUSINESS, SCHOOL
from tests.fakes import auth
from tests.test_at_ai_team import BASE as TEAM
from tests.test_at_ai_team import raw_day
from tests.test_at_ai_team import world as team_world
from tests.test_at_standup_api import BASE as STANDUP
from tests.test_at_standup_api import world as standup_world
from tests.test_jobs_s2_detail import KINDS, World, offer

SAY = "the web would draw a button whose route does not exist: apps/web/scripts/api-calls/exceptions.json"


@pytest.mark.parametrize("kind", KINDS)
def test_a_job_page_never_offers_a_test_to_my_phone(kind: str) -> None:
    got = World(offers=(offer(),)).get(kind)
    assert got.status_code == 200, got.text
    assert "test_available" not in got.json(), SAY   # test_channel alone draws nothing (apps/web/lib/api/jobs-parse.ts)


@pytest.mark.parametrize(("school", "helper"), [*[(False, h) for h in BUSINESS], *[(True, h) for h in SCHOOL]])
def test_a_helper_never_offers_a_switch_of_its_own(school: bool, helper: str) -> None:
    client, _ = team_world(raw_day(school=school))
    got = client.get(f"{TEAM}/{helper}", headers=auth("a_owner"))
    assert got.status_code == 200, got.text
    assert "can_switch" not in got.json(), SAY


def test_the_stand_up_never_offers_a_sound() -> None:
    client, _ = standup_world()
    made = client.post(STANDUP, headers=auth("a_owner"), json={})
    read = client.get(STANDUP, headers=auth("a_owner"))
    assert made.status_code == read.status_code == 200
    assert made.json()["audio"] is None and read.json()["audio"] is None, SAY
