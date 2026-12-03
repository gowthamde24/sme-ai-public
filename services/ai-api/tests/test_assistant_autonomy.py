"""`GET/PUT /assistant/autonomy` (3 Dec 2026): ONE level over two stored settings. Roles, the strict model, 'custom' when the two settings match no level, one call per change.
The shape of the real SQL json is pinned in `tests/fixtures/autonomy_real_json.json` (taken from the real functions in a real database; pgTAP 327 proves the SQL)."""

# ruff: noqa: E501

from __future__ import annotations

import json
import uuid
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from app.activity.routes import AutonomyOut

LEVELS = {"ask_all": (False, False), "routine": (True, False), "routine_and_visits": (True, True)}


def _word(auto_reply: bool, book_visits: bool) -> str:
    for word, pair in LEVELS.items():
        if pair == (auto_reply, book_visits):
            return word
    return "custom"


class FakeActivity:
    def __init__(self, auto_reply: bool = False, book_visits: bool = True, saved: bool = True) -> None:
        self.auto_reply, self.book_visits, self.saved = auto_reply, book_visits, saved
        self.sets: list[str] = []

    def _json(self) -> dict[str, Any]:
        return {"level": _word(self.auto_reply, self.book_visits), "auto_reply": self.auto_reply, "book_visits": self.book_visits, "saved": self.saved}

    def autonomy(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        return self._json()

    def set_autonomy(self, token: str, tenant_id: uuid.UUID, level: str) -> dict[str, Any]:
        if not self.saved:
            return {"ok": False, "reason": "not_saved"}
        self.sets.append(level)
        self.auto_reply, self.book_visits = LEVELS[level]
        return {"ok": True, "autonomy": self._json()}


def _client(fake: FakeActivity | None) -> Any:
    from tests.fakes import make_client

    client, _ = make_client(activity=fake)
    return client


def _url() -> str:
    from tests.fakes import TENANT_A

    return f"/v1/tenants/{TENANT_A.id}/assistant/autonomy"


def test_every_member_reads_it_and_a_state_that_matches_no_level_says_custom_with_both_raw_values() -> None:
    from tests.fakes import auth

    client = _client(FakeActivity(auto_reply=False, book_visits=True))   # visits are booked on calls although replies are off
    got = client.get(_url(), headers=auth("a_viewer"))
    assert got.status_code == 200 and got.json() == {"level": "custom", "auto_reply": False, "book_visits": True, "saved": True}
    assert client.get(_url(), headers=auth("outsider")).status_code == 404 and client.get(_url()).status_code == 401


@pytest.mark.parametrize("level", list(LEVELS))
def test_the_owner_sets_each_level_and_the_answer_is_that_level(level: str) -> None:
    from tests.fakes import auth

    fake = FakeActivity()
    out = _client(fake).put(_url(), json={"level": level}, headers=auth("a_owner"))
    assert out.status_code == 200 and out.json()["level"] == level and fake.sets == [level]
    assert (out.json()["auto_reply"], out.json()["book_visits"]) == LEVELS[level]


def test_only_the_owner_sets_it_and_a_bad_body_changes_nothing() -> None:
    from tests.fakes import auth

    fake = FakeActivity()
    client = _client(fake)
    for who in ("a_admin", "a_sales", "a_viewer"):
        assert client.put(_url(), json={"level": "routine"}, headers=auth(who)).status_code == 403
    for body in ({"level": "always"}, {"level": None}, {}, {"level": "routine", "auto_reply": True}):
        assert client.put(_url(), json=body, headers=auth("a_owner")).status_code == 422
    assert fake.sets == []


def test_nothing_saved_yet_is_a_409_not_saved_and_nothing_is_written() -> None:
    from tests.fakes import auth

    fake = FakeActivity(saved=False)
    out = _client(fake).put(_url(), json={"level": "routine"}, headers=auth("a_owner"))
    assert out.status_code == 409 and out.json()["error"]["code"] == "not_saved" and fake.sets == []


def test_without_the_repository_wired_the_route_says_so() -> None:
    from tests.fakes import auth

    assert _client(None).get(_url(), headers=auth("a_owner")).status_code == 503


def test_the_strict_model_refuses_a_key_or_a_word_the_database_does_not_promise() -> None:
    with pytest.raises(ValidationError):
        AutonomyOut.model_validate({"level": "ask_all", "auto_reply": False, "book_visits": False, "saved": True, "extra": 1})
    with pytest.raises(ValidationError):
        AutonomyOut.model_validate({"level": "ask_everything", "auto_reply": False, "book_visits": False, "saved": True})


def test_the_real_sql_json_passes_the_strict_model_and_the_level_rule_matches_the_sql() -> None:
    real = json.loads((Path(__file__).parent / "fixtures" / "autonomy_real_json.json").read_text())
    assert set(real) == {"get_nothing_saved", "get_custom", "set_ask_all", "set_routine", "set_routine_and_visits", "set_not_saved"}
    for name, payload in real.items():
        if name == "set_not_saved":
            assert payload == {"ok": False, "reason": "not_saved"}
            continue
        body = payload["autonomy"] if "autonomy" in payload else payload
        parsed = AutonomyOut.model_validate(body)
        assert parsed.level == _word(parsed.auto_reply, parsed.book_visits), name
