"""An incoming call starts in the language the SHOP chose (25 Dec 2026; app/telephony/line_language.py). Before, every shop's calls started in the phone server's one language although the app said "the call starts in ...".

Pinned: te / hi / kn / en; nothing saved, no such key (an older database), an unknown language and an unreadable row are the phone server's language, as before; ONE value for the greeting, its stored recording, the listening
sounds, the recogniser, the ear's home and the call's row; a changed choice applies to the next call and never plays the old recording; no extra read; a call WE place keeps its own language; a missed call, practice and the app
follow the same choice."""

# ruff: noqa: E501

from __future__ import annotations

import asyncio
import dataclasses
import functools
import re
import uuid
from types import SimpleNamespace
from typing import Any, cast

import pytest

from app.browser_voice.limits import Limits
from app.telephony import inbound_routes, persona
from app.telephony.call_session import CallPlan
from app.telephony.inbound_routes import OutboundCall, _prepare_for
from app.telephony.line_language import line_language, read_shop_language, shop_language
from app.telephony.refused_calls import MissedCalls, RefusedCall
from app.telephony.simulator import QueueWire, SimulatedVoicelink
from app.telephony.voicelink_routes import handle as voicelink_handle
from tests.test_dv_browser_voice import until
from tests.test_ph_inbound import FakeStore
from tests.test_tg_phone_greeting import service, voice
from tests.test_voicelink_route import LINE, OWNER, TENANT, TOKEN, VL_LINE
from tests.test_voicelink_route import service as voicelink_service


def arun(test: Any) -> Any:
    """Runs an async test, also one with parameters."""

    @functools.wraps(test)
    def run(*args: Any, **kwargs: Any) -> None:
        asyncio.run(test(*args, **kwargs))

    return run


FALLBACK = "te"
MISSING: Any = object()
AS_BEFORE = [None, {}, {"gender": "female"}, {"main_language": None}, {"main_language": "ta"}, {"main_language": "xx"}, {"main_language": ["kn"]}, "kn"]


class ShopStore(FakeStore):
    """The phone server's store of one shop; `row` is the answer of call_sound_for_call."""

    def __init__(self, row: Any = MISSING, *, down: bool = False, line: dict[str, Any] | None = None) -> None:
        super().__init__(line)
        self.row, self.down, self.reads = row, down, 0

    def call_sound(self, tenant_id: uuid.UUID) -> Any:
        self.reads += 1
        if self.down:
            raise RuntimeError("database down")
        return None if self.row is MISSING else self.row


def chose(language: str) -> dict[str, Any]:
    return {"choices": {}, "gender": "female", "main_language": language}


def standard(language: str) -> str:
    return persona.INBOUND_OPENING[language].replace("{business}", "Padma Silks").replace("{assistant}", persona.DEFAULT_ASSISTANT)


async def prepare(store: ShopStore, line: str = FALLBACK, **kw: Any) -> Any:
    return await _prepare_for(service(cast(Any, store), line), voice(), TENANT, business="Padma Silks", **kw)


# ---- the choice -------------------------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("language", ["te", "hi", "kn", "en"])
@arun
async def test_the_call_is_made_in_the_shops_language_with_one_read(language: str) -> None:
    for line in ("te", "en"):
        store = ShopStore(chose(language))
        prepared = await prepare(store, line)
        assert prepared.language == language and prepared.text == standard(language)
        assert store.reads == 1, "the row a call reads anyway: nothing is read twice"


@pytest.mark.parametrize("row", AS_BEFORE)
@arun
async def test_nothing_saved_an_older_database_or_a_language_no_call_can_be_held_in_is_as_before(row: Any) -> None:
    prepared = await prepare(ShopStore(row))
    assert prepared.language == FALLBACK and prepared.text == standard(FALLBACK)


@arun
async def test_an_unreadable_row_and_a_store_without_the_read_are_as_before() -> None:
    assert (await prepare(ShopStore(down=True))).language == FALLBACK
    assert (await prepare(cast(Any, FakeStore()))).language == FALLBACK


@arun
async def test_a_shop_with_the_phone_servers_own_language_is_exactly_as_before() -> None:
    before, now = await prepare(ShopStore({"choices": {}, "gender": "female"})), await prepare(ShopStore(chose("te")))
    assert (before.text, before.language, before.title, before.model, before.ai_disclosed, before.background) == (now.text, now.language, now.title, now.model, now.ai_disclosed, now.background)
    same = [re.sub(r"\b[0-9a-f]{12}\b", "", p.parts.system_for("te")) for p in (before, now)]   # (the marks around the shop's own words are new for every call)
    assert same[0] == same[1] and before.parts.voice_for("te") == now.parts.voice_for("te")


@arun
async def test_an_ai_employees_own_voices_do_not_hide_the_shops_language() -> None:
    store: Any = ShopStore(chose("kn"))
    store.employee_runtime = lambda tenant, employee, line: {"id": str(uuid.uuid4()), "name": "Ravi", "persona_in": "employee", "languages": ["en"], "voices": {}}
    svc = dataclasses.replace(service(store, FALLBACK), employees_on=True)
    assert (await _prepare_for(svc, voice(), TENANT, business="Padma Silks")).language == "kn"


@arun
async def test_a_call_we_place_keeps_its_own_language() -> None:
    out = OutboundCall(row_id=uuid.uuid4(), language="en", purpose="followup")
    prepared = await prepare(ShopStore(chose("kn")), outbound=out)
    assert prepared.language == "en"


@arun
async def test_the_fixed_title_is_for_a_telugu_call_only() -> None:
    class Titled(ShopStore):
        def talk_training(self, tenant_id: uuid.UUID) -> Any:
            return {"caller_address": "sir"}

    for language in ("te", "kn"):
        store = Titled(chose(language))
        prepared = await prepare(store, "te")
        assert (prepared.title is not None) <= (language == "te")


# ---- the greeting that is kept ------------------------------------------------------------------------------------------------------------------------
@arun
async def test_a_changed_choice_never_plays_the_old_recording(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.telephony.greeting_audio import GreetingAudio

    monkeypatch.setattr(inbound_routes, "GREETINGS", GreetingAudio())
    asked: list[str] = []
    files: dict[str, bytes] = {}

    class Files:
        def get(self, path: str) -> bytes | None:
            asked.append(path)
            return files.get(path)

        def put(self, path: str, pcm: bytes) -> bool:
            files[path] = pcm
            return True

    store = ShopStore(chose("te"))
    svc = dataclasses.replace(service(cast(Any, store), "te"), opening_store=cast(Any, Files()))

    async def next_call() -> Any:
        return await _prepare_for(svc, voice(), TENANT, business="Padma Silks")

    first = await next_call()
    pcm = b"\x01\x00" * 24000
    assert first.parts.greeting_keep("te", first.text, pcm, rate=24000, engine="cartesia"), "the first call spoke its greeting and keeps it"
    await until(lambda: bool(files), 2)
    again = await next_call()
    assert again.parts.greeting_audio("te", again.text) is not None
    store.row = chose("hi")
    changed = await next_call()
    assert changed.language == "hi" and changed.text == standard("hi")
    assert changed.parts.greeting_audio("hi", changed.text) is None, "nothing recorded in Hindi yet: it is streamed, the Telugu one is not played"
    assert asked[-1] not in files, "another file for another language"


# ---- a whole call: one value for everything -------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize(("language", "row"), [("te", chose("te")), ("hi", chose("hi")), ("kn", chose("kn")), ("en", chose("en")), ("en", {"main_language": "ta"})])
@arun
async def test_a_whole_call_greets_listens_and_is_recorded_in_the_shops_language(language: str, row: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    seen: dict[str, list[str]] = {"plan": [], "stt": [], "greeting": [], "sounds": []}

    def noted(what: str, spoken: str) -> str:
        seen[what].append(spoken)
        return spoken

    store = ShopStore(row, line=VL_LINE)
    svc = voicelink_service(store=store)   # its phone server's language is English
    made = svc.parts_for
    assert made is not None

    def parts_for(bv: Any, business: str, lang: str, llm: str) -> Any:
        parts, model = made(bv, business, lang, llm)
        stt, greeting = parts.stt_for, parts.greeting_for
        parts.stt_for = lambda spoken: stt(noted("stt", spoken))
        parts.greeting_for = lambda spoken: greeting(noted("greeting", spoken))
        return parts, model

    monkeypatch.setattr(inbound_routes, "CallPlan", lambda **kw: CallPlan(**{**kw, "language": noted("plan", kw["language"])}))
    monkeypatch.setattr(inbound_routes, "_listening_voice", lambda bv, stored: object())
    monkeypatch.setattr(inbound_routes, "listening_sounds_of", lambda line, prepared: seen["sounds"].append)
    svc = dataclasses.replace(svc, parts_for=parts_for, backchannels=True)
    ours, theirs = QueueWire.pair()
    sim = SimulatedVoicelink(theirs, pace=0, call_id="vl-call-lang", caller=OWNER, to=LINE)
    task = asyncio.ensure_future(voicelink_handle(svc, cast(Any, SimpleNamespace(limits=Limits())), None, TOKEN, ours, open_timeout=2.0))
    await sim.connect()
    await until(lambda: bool(sim.heard.marks), 5)
    await sim.speak_for(600)
    await sim.quiet_for(700)
    await until(lambda: bool(seen["stt"]), 5)
    await sim.hang_up()
    await asyncio.wait_for(task, 10)
    assert store.begun == [(TENANT, language)], "the call's row"
    assert seen["plan"] == [language], "the session's language: the recogniser's, the ear's home and the closing lines come from it"
    assert set(seen["stt"]) == {language} and set(seen["greeting"]) == {language} and seen["sounds"] == [language], seen
    said = next(t["text"] for t in store.finished[0][1].transcript if t["who"] == "assistant")
    assert said.startswith(persona.opening_line(language, business=svc.business, assistant=None, customer=None, inbound=True)[:12])


# ---- what is not a live call ------------------------------------------------------------------------------------------------------------------------------
def test_a_call_missed_because_the_lines_were_busy_is_written_in_the_shops_language() -> None:
    for row, down, want in ((chose("kn"), False, "kn"), ({}, False, "te"), (chose("kn"), True, "te")):
        store = ShopStore(row, down=down, line={**VL_LINE, "line_id": None})
        missed = MissedCalls()
        assert missed.record(store, RefusedCall(key=str(uuid.uuid4()), line=LINE, provider="voicelink", language="te", ending="998", hidden=False, keeper_for=lambda t: SimpleNamespace(keep=lambda c: True)))
        missed.stop()
        assert store.begun == [(TENANT, want)]


def test_practice_and_the_app_follow_the_same_choice() -> None:
    def runtime(row: Any, language: str = "te") -> Any:
        return SimpleNamespace(phone_inbound=SimpleNamespace(language=language, store=ShopStore(row)))

    assert [line_language(runtime(chose(x)), TENANT) for x in ("te", "hi", "kn", "en", "ta")] == ["te", "hi", "kn", "en", "te"]
    assert line_language(runtime(chose("kn"), "xx"), TENANT) == "kn" and line_language(runtime({}, "xx"), TENANT) is None
    assert line_language(SimpleNamespace(phone_inbound=None), TENANT) is None and line_language(runtime(chose("kn"))) == "te", "no workspace named: the phone server's"


def test_get_talk_training_says_the_shops_language() -> None:
    from tests.fakes import TENANT_A, auth, make_client
    from tests.test_tt_talk_training import FakePacks, FakeRepo

    client, _ = make_client(talk_training=FakeRepo(), packs=FakePacks(), phone_inbound=SimpleNamespace(language="te", store=ShopStore(chose("kn"))))
    assert client.get(f"/v1/tenants/{TENANT_A.id}/talk-training", headers=auth("a_owner")).json()["line_language"] == "kn"


def test_the_helpers_never_raise() -> None:
    assert [shop_language(row, "te") for row in AS_BEFORE] == ["te"] * len(AS_BEFORE)
    assert read_shop_language(ShopStore(down=True), TENANT, "te") == "te" and read_shop_language(None, TENANT, "te") == "te"
