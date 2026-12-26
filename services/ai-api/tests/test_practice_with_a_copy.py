# ruff: noqa: E501
"""Trying out a copy of the main assistant before it answers anybody: by voice ("Talk now") and typed. It answers with its own name, voice, job and rules; without it, or with EMPLOYEE_COPY off, practice is as before."""

from __future__ import annotations

import re
import uuid
from collections import defaultdict, deque
from collections.abc import AsyncIterator
from types import SimpleNamespace
from typing import Any

import pytest

from app.browser_voice import routes as bv_routes
from app.errors import ApiError
from app.talk_training import routes as tt
from app.talk_training.models import PracticeIn
from tests.test_call_start_language import arun
from tests.test_practice_with_facts import RAW
from tests.test_tg_phone_greeting import voice
from tests.test_two_numbers_two_employees import COPY, COPY_ID, MAIN, MAN, SHOP, Shop, server

ME = uuid.UUID(COPY_ID)


class ById(Shop):
    down = False

    def employee_runtime(self, tenant: uuid.UUID, employee: uuid.UUID | None, line: str | None) -> dict[str, Any]:
        assert tenant == SHOP and line is None
        if self.down:
            raise RuntimeError("down")
        return COPY if employee == ME else MAIN


class Llm:
    """Says what it is told to say and keeps the instructions it was given."""

    def __init__(self, says: str) -> None:
        self.says, self.system = says, ""

    async def stream(self, system: str, messages: Any, model: str, **_: Any) -> AsyncIterator[str]:
        self.system = system
        yield self.says


def told(system: Any) -> str:
    """The instructions without the marks that are new on every call."""
    return re.sub(r"[0-9a-f]{12}(?=-(?:BEGIN|END))", "", str(system))


def ctx() -> Any:
    return SimpleNamespace(principal=SimpleNamespace(token="t"), tenant=SimpleNamespace(id=SHOP, name="Padma Silks"))


SALES_ID, PAUSED_ID = "00000000-0000-4000-8000-0000000000e1", "00000000-0000-4000-8000-0000000000e2"
SALES = {**MAIN, "id": SALES_ID, "name": "Kiran", "is_default": False, "persona_in": "employee", "status": "on", "role_code": "sales", "role_title": "wholesale desk", "responsibilities": ["quote_chase"], "style": "quick", "languages": ["en", "te"],
         "auto_switch_language": True, "extra_instructions": "Ask how many pieces they need.", "never_say": ["exchange"], "autonomy": {"may_answer_prices": False}, "ask_first": [], "voices": {}, "hours": {"days": [1], "from_minute": 0, "to_minute": 1}}
LIST = [{**MAIN, "is_default": True, "status": "on"}, {"id": COPY_ID, "name": "Arjun", "is_default": False, "status": "on", "copy_of_main": True, "voice_gender": "male", "copy_rules": []}, SALES, {**SALES, "id": PAUSED_ID, "status": "paused"}]


class Mine:
    """The business's own employees, read as the person who practises."""

    asked = 0

    def __init__(self, down: bool) -> None:
        self.down = down

    def employees(self, token: str, tenant: uuid.UUID) -> dict[str, Any]:
        assert token == "t" and tenant == SHOP
        self.asked += 1
        if self.down:
            raise RuntimeError("down")
        return {"employees": LIST}


def runtime(says: str = "", *, copies_on: bool = True, down: bool = False, list_down: bool = False) -> Any:
    store = ById()
    store.down = down
    bv = voice()
    bv.talk_primary = True
    llm = Llm(says)
    bv.fast_llm = lambda: llm
    repo = SimpleNamespace(get=lambda token, tenant: None, fact_pack=lambda token, tenant: RAW)
    return SimpleNamespace(phone_inbound=server(store, copies_on=copies_on), browser_voice=bv, talk_training=repo, packs=None, assistant_settings=None, llm=llm, employees=Mine(list_down))


@pytest.fixture(autouse=True)
def fresh(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(tt, "_practice_turns", defaultdict(deque))
    monkeypatch.setattr(bv_routes, "_saved_assistant_name", lambda runtime, ctx: "Vijaya")


@arun
async def test_talk_now_is_the_copy_with_its_own_name_voice_and_job() -> None:
    rt = runtime()
    mine = await bv_routes.practice_parts(rt.browser_voice, rt, ctx(), "hi", ME)
    main = await bv_routes.practice_parts(rt.browser_voice, rt, ctx(), "hi")
    assert "Arjun" in str(mine.greeting_for("hi")) and "बोल रहा हूँ" in str(mine.greeting_for("hi")) and mine.voice_for("hi") == MAN.id
    assert "Answer wholesale buyers." in str(mine.system_for("hi"))
    assert "Vijaya" in str(main.greeting_for("hi")) and main.voice_for("hi") != MAN.id and "Answer wholesale buyers." not in str(main.system_for("hi"))
    off = runtime(copies_on=False)
    same = await bv_routes.practice_parts(off.browser_voice, off, ctx(), "hi", ME)
    assert same.greeting_for("hi") == main.greeting_for("hi") and told(same.system_for("hi")) == told(main.system_for("hi"))


async def typed(rt: Any, text: str, employee: uuid.UUID | None, language: str = "hi") -> str:
    body = PracticeIn.model_validate({"language": language, "turns": [{"who": "customer", "text": text}], "employee_id": employee})
    return (await tt.practice_talk_training(ctx(), rt, body)).reply


@arun
async def test_typed_practice_answers_as_the_copy() -> None:
    rt = runtime("जी, मैं अभी बता देती हूँ।")
    assert await typed(rt, "थोक में साड़ी मिलेगी?", ME) == "जी, मैं अभी बता देता हूँ।", "a man speaks as a man"
    assert "YOU ARE Arjun" in rt.llm.system and "Answer wholesale buyers." in rt.llm.system and "Kanchi silk saree" in rt.llm.system, "its own job, the shop's own facts"


@arun
@pytest.mark.parametrize("which", ["nobody", "the main one", "off", "off, a stranger", "off, sales"])
async def test_typed_practice_with_the_main_assistant_is_as_before(which: str) -> None:
    plain, rt = runtime("जी, मैं अभी बता देती हूँ।"), runtime("जी, मैं अभी बता देती हूँ।", copies_on=not which.startswith("off"))
    chosen = {"nobody": None, "the main one": uuid.UUID(MAIN["id"]), "off": ME, "off, a stranger": uuid.uuid4(), "off, sales": uuid.UUID(SALES_ID)}[which]
    assert await typed(plain, "थोक में साड़ी मिलेगी?", None) == await typed(rt, "थोक में साड़ी मिलेगी?", chosen) == "जी, मैं अभी बता देती हूँ।"
    assert told(rt.llm.system) == told(plain.llm.system) and "Arjun" not in rt.llm.system and "Kiran" not in rt.llm.system
    assert rt.employees.asked == (1 if which == "the main one" else 0), "with the switch off nothing new is read"


@arun
@pytest.mark.parametrize("text", ["How much is the Kanchi saree?", "ok bye"])
async def test_the_answer_says_which_employee_gave_it_and_nothing_new_for_the_main_one(text: str) -> None:
    async def out(rt: Any, employee: Any) -> dict[str, Any]:
        body = PracticeIn.model_validate({"language": "en", "turns": [{"who": "customer", "text": text}], "employee_id": employee})
        return dict((await tt.practice_talk_training(ctx(), rt, body)).model_dump(mode="json", exclude_none=True))

    assert (await out(runtime("Yes."), SALES_ID))["employee_id"] == SALES_ID and (await out(runtime("Yes."), COPY_ID))["employee_id"] == COPY_ID
    assert set(await out(runtime("Yes."), None)) == set(await out(runtime("Yes.", copies_on=False), COPY_ID)) == {"reply", "ended", "handover", "simulated"}
    route = next(r for r in tt.router.routes if getattr(r, "path", "").endswith("/talk-training/practice"))
    assert getattr(route, "response_model_exclude_none", False) is True, "the body is the one of before for the main assistant"


@arun
async def test_any_other_employee_answers_with_its_own_job_tone_and_words_also_outside_its_hours() -> None:
    rt = runtime("Yes, we have them.")
    assert await typed(rt, "Do you have silk sarees?", uuid.UUID(SALES_ID), "en") == "Yes, we have them."
    told_now = rt.llm.system
    assert "YOU ARE Kiran, wholesale desk of this business." in told_now and "follow up on quotes" in told_now and "Ask how many pieces they need." in told_now
    assert "Kanchi silk saree" in told_now and "12,500" not in told_now, "the shop's own facts; this employee says no price"
    slow = runtime("Yes.")
    slow.employees.employees = lambda token, tenant: {"employees": [{**SALES, "style": "casual"}]}
    await typed(slow, "Do you have silk sarees?", uuid.UUID(SALES_ID), "en")
    assert told(slow.llm.system) != told(told_now), "its tone reaches the instructions"
    for words in ("You can exchange it any time.", "The Kanchi silk saree is Rs 12,500."):
        assert await typed(runtime(words), "And?", uuid.UUID(SALES_ID), "en") != words, "its own never-say words and its price rule hold in code"


@arun
async def test_an_employee_answers_in_a_language_it_has() -> None:
    rt = runtime("Yes.")
    await typed(rt, "साड़ी मिलेगी क्या?", uuid.UUID(SALES_ID), "te")   # (typed in Hindi, which it does not have: it stays in the language of the call, as on a real one)
    te = runtime("Yes.")
    await typed(te, "చీర ఉందా?", uuid.UUID(SALES_ID), "te")
    assert told(rt.llm.system) == told(te.llm.system)
    other = runtime("Yes.")
    await typed(other, "साड़ी मिलेगी क्या?", uuid.UUID(SALES_ID), "hi")   # not even the call's language: its own first one
    en = runtime("Yes.")
    await typed(en, "Any saree?", uuid.UUID(SALES_ID), "en")
    assert told(other.llm.system) == told(en.llm.system)


@arun
@pytest.mark.parametrize(("which", "status", "code"), [("a stranger", 404, "not_found"), ("paused", 409, "practice_employee_off"), ("list down", 503, "practice_unavailable"), ("copy switched off meanwhile", 409, "practice_employee_off")])
async def test_nobody_else_answers_in_the_chosen_ones_place(which: str, status: int, code: str) -> None:
    rt = runtime("Hello.", list_down=which == "list down")
    chosen = {"a stranger": uuid.uuid4(), "paused": uuid.UUID(PAUSED_ID)}.get(which, ME)
    if which == "copy switched off meanwhile":
        rt.phone_inbound.store.employee_runtime = lambda tenant, employee, line: MAIN
    with pytest.raises(ApiError) as refused:
        await typed(rt, "Hello?", chosen, "en")
    assert (refused.value.status_code, refused.value.code) == (status, code) and rt.llm.system == ""


@arun
async def test_the_copys_own_rules_hold_in_typed_practice(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(COPY, "copy", {**COPY["copy"], "rules": ["prices", "discounts"], "never_say": ["exchange"]})
    rt = runtime("The Kanchi silk saree is Rs 12,500.")
    assert "12,500" not in await typed(rt, "How much is the Kanchi saree?", ME, "en") and "12,500" not in rt.llm.system
    assert "12,500" in await typed(rt, "How much is the Kanchi saree?", None, "en")
    for words in ("We give a ten percent discount.", "You can exchange it any time."):
        assert (await typed(runtime(words), "And?", ME, "en")) != words


@arun
async def test_a_copy_that_cannot_be_read_is_said_never_the_main_assistant_in_its_place() -> None:
    with pytest.raises(ApiError) as refused:
        await typed(runtime("Hello.", down=True), "Hello?", ME, "en")
    assert refused.value.status_code == 503
