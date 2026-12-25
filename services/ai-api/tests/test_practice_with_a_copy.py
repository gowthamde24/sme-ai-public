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


def runtime(says: str = "", *, copies_on: bool = True, down: bool = False) -> Any:
    store = ById()
    store.down = down
    bv = voice()
    bv.talk_primary = True
    llm = Llm(says)
    bv.fast_llm = lambda: llm
    repo = SimpleNamespace(get=lambda token, tenant: None, fact_pack=lambda token, tenant: RAW)
    return SimpleNamespace(phone_inbound=server(store, copies_on=copies_on), browser_voice=bv, talk_training=repo, packs=None, assistant_settings=None, llm=llm)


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
@pytest.mark.parametrize("which", ["nobody", "another", "off"])
async def test_typed_practice_without_a_copy_is_as_before(which: str) -> None:
    plain, rt = runtime("जी, मैं अभी बता देती हूँ।"), runtime("जी, मैं अभी बता देती हूँ।", copies_on=which != "off")
    assert await typed(plain, "थोक में साड़ी मिलेगी?", None) == await typed(rt, "थोक में साड़ी मिलेगी?", {"nobody": None, "another": uuid.uuid4(), "off": ME}[which]) == "जी, मैं अभी बता देती हूँ।"
    assert told(rt.llm.system) == told(plain.llm.system) and "Arjun" not in rt.llm.system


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
