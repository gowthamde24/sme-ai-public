# ruff: noqa: E501
"""One shop with Vijaya (the main assistant) and Arjun (a copy of her), in memory, for the tests of "change an employee on its own page": the screens' stores and what the next CALL reads are the same rows, as in the database
(the database's own rules are proved in supabase/tests/database/479 and 490)."""

from __future__ import annotations

import uuid
from types import SimpleNamespace
from typing import Any

from app.assistant_work.employee_turn import LABEL
from app.assistant_work.router import LABEL as ROUTE_LABEL
from app.crm.repository import NotFoundError
from app.employees import copies
from app.employees.repository import EmployeeRefused
from app.tasks.dialer import FakeDialer
from app.tasks.knowledge import FixedKnowledge
from app.tasks.service import TasksService
from tests.aw_fakes import FakeWorkStore
from tests.dr_tasks_fakes import FakeTasksRepository, Scripted
from tests.ea_fakes import FakeTurnDb
from tests.fakes import TENANT_A, auth, make_client
from tests.test_aw_files import BASE, cards_of, events, text_of
from tests.test_nv_picker import FakeChoices
from tests.test_tt_talk_training import FakePacks, FakeRepo
from tests.test_two_numbers_two_employees import ONE, Shop

MAIN_ID, COPY_ID = uuid.UUID(int=0xA1), uuid.UUID(int=0xA2)
MAIN: dict[str, Any] = {"id": str(MAIN_ID), "name": "Vijaya", "role_code": "receptionist", "role_title": None, "responsibilities": ["channel_phone"], "persona_in": "my_assistant", "is_default": True, "never_say": [],
        "extra_instructions": "Ask the fabric first.", "languages": [], "voices": {}, "ask_first": [], "autonomy": {}, "status": "on", "opening_line": {}, "style": None}
COPY = {**MAIN, "id": str(COPY_ID), "name": "Arjun", "is_default": False, "copy_of_main": True, "own_talk": True, "voice_gender": "male", "copy_rules": [], "extra_instructions": "Answer wholesale buyers.", "never_say": ["free gift"]}


class Team:
    """The employees' store; `own_talk` False = a database before migration 20261231998837."""

    def __init__(self, own_talk: bool = True) -> None:
        self.rows: dict[str, dict[str, Any]] = {str(MAIN_ID): dict(MAIN), str(COPY_ID): dict(COPY)}
        self.writes: list[str] = []
        if not own_talk:
            self.rows[str(COPY_ID)].pop("own_talk")

    def employees(self, token: str, tenant: uuid.UUID) -> dict[str, Any]:
        return {"employees": [dict(r) for r in self.rows.values()], "limit": 1}

    def get(self, token: str, tenant: uuid.UUID, employee: uuid.UUID) -> dict[str, Any]:
        if tenant != TENANT_A.id or str(employee) not in self.rows:
            raise NotFoundError("23503")
        return dict(self.rows[str(employee)])

    def update(self, token: str, tenant: uuid.UUID, employee: uuid.UUID, patch: dict[str, Any]) -> dict[str, Any]:
        row = self.rows[str(employee)]
        if "name" in patch and any(r["name"].casefold() == patch["name"].casefold() for i, r in self.rows.items() if i != str(employee)):
            raise EmployeeRefused("SM862")
        self.writes.append(str(employee))
        row.update(patch)
        return dict(row)

    def copy_update(self, token: str, tenant: uuid.UUID, employee: uuid.UUID, own: dict[str, Any]) -> dict[str, Any]:
        self.writes.append(str(employee))
        self.rows[str(employee)].update(name=own["name"], voice_gender=own["gender"], voices=dict(own["voices"]), extra_instructions=own["job"], never_say=list(own["never_say"]), copy_rules=list(own["rules"]))
        return dict(self.rows[str(employee)])


class ThreadDb(FakeTurnDb):
    """The chat's messages; a model run's own bookkeeping (its label and "Done") is another thread in the database and is left out here."""

    def begin_message(self, **kw: Any) -> dict[str, Any]:
        return {"replayed": False, "seq": 1, "conversation_id": kw["conversation_id"]} if kw["text"] in (LABEL, ROUTE_LABEL) else super().begin_message(**kw)

    def save_reply(self, **kw: Any) -> None:
        if kw["text"] != "Done":
            super().save_reply(**kw)


class World:
    def __init__(self, *answers: Any, own_talk: bool = True, training: dict[str, Any] | None = None, starts_in: str = "en") -> None:
        self.llm, self.db, self.team, self.training, self.choices, self.starts_in = Scripted(*answers), ThreadDb(), Team(own_talk), FakeRepo(), FakeChoices(), starts_in
        if training is not None:
            self.training.rows[TENANT_A.id] = {"doc": training, "updated_at": "2026-12-01T00:00:00+00:00"}
        agents = SimpleNamespace(assistant_db=lambda token, run_id: self.db, assistant_llm=lambda: self.llm, llm_for=lambda job: (lambda: self.llm), unavailable=None)
        phone = SimpleNamespace(language=starts_in, store=SimpleNamespace(), recording_notice=False, monitor_allowed=False)
        self.work = FakeWorkStore()
        self.client, _ = make_client(phone_inbound=phone, agents=agents, tasks=TasksService(FakeTasksRepository(), FakeDialer(), FixedKnowledge([])), assistant_work=self.work, talk_training=self.training, packs=FakePacks(),   # type: ignore[arg-type]
                                     employees=self.team, employee_copy=True, workspace=self.choices)
        self.thread: str | None = None

    # ---- the page
    def url(self, employee: uuid.UUID, part: str = "") -> str:
        return f"/v1/tenants/{TENANT_A.id}/employees/{employee}/own" + (f"/{part}" if part else "")

    def get(self, employee: uuid.UUID, part: str = "", user: str = "a_owner", **query: str) -> Any:
        return self.client.get(self.url(employee, part), params=query, headers=auth(user))

    def put(self, employee: uuid.UUID, part: str, value: Any, user: str = "a_owner", restore: Any = None, **query: str) -> Any:
        return self.client.put(self.url(employee, part), params=query, json={"value": value, **({"restore": restore} if restore is not None else {})}, headers=auth(user))

    # ---- the box on the page (and the voice, which sends the same turn)
    def send(self, text: str, employee: uuid.UUID | None, user: str = "a_owner", language: str = "en") -> Any:
        body = {"message_id": str(uuid.uuid4()), "conversation_id": self.thread, "text": text, "language": language, **({"employee_id": str(employee)} if employee else {})}
        return self.client.post(f"{BASE}/turns", json=body, headers=auth(user))

    def say(self, text: str, employee: uuid.UUID | None, user: str = "a_owner", language: str = "en") -> tuple[str, list[dict[str, Any]]]:
        evs = events(self.send(text, employee, user, language))
        self.thread = next(d["conversation_id"] for n, d in evs if n == "done")
        return text_of(evs), cards_of(evs)

    def undo(self, card: dict[str, Any], user: str = "a_owner") -> Any:
        return self.client.post(f"{BASE}/plans/{card['plan']['plan_id']}/undo", headers=auth(user))

    # ---- the next call
    def shop(self, employee: uuid.UUID) -> Shop:
        world = self

        class Calls(Shop):
            def employee_runtime(self, tenant: uuid.UUID, asked: uuid.UUID | None, line: str | None) -> dict[str, Any]:
                main = world.team.rows[str(MAIN_ID)]
                return dict(main) if employee == MAIN_ID or line != ONE else copies.record(main, world.team.rows[str(employee)])

            def line_find(self, number: str) -> dict[str, Any] | None:
                found = super().line_find(number)
                return {**found, "assistant": world.team.rows[str(MAIN_ID)]["name"]} if found else None

            def call_sound(self, tenant: uuid.UUID) -> dict[str, Any]:
                return {"choices": dict(world.choices.choices), "gender": world.choices.gender, "speed": 1.0, "style": "friendly", "main_language": world.starts_in, "may_answer_prices": True}

            def talk_training(self, tenant: uuid.UUID) -> dict[str, Any]:
                return dict((world.training.rows.get(TENANT_A.id) or {}).get("doc") or {})

        return Calls()
