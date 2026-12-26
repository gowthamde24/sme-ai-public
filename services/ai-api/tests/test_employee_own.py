# ruff: noqa: E501
"""One thing of one AI employee, changed on its own page, by typing or by voice (owner, 25 Dec 2026): the door of the page, the turn that is bound to the page's employee, its card and Undo, the yes that is typed or spoken,
what belongs to the whole shop, and THE NEXT CALL of the main assistant and of the copy, through the real call path."""

from __future__ import annotations

import asyncio
import uuid
from collections.abc import Callable
from typing import Any

import pytest

from app.assistant_work import employee_turn as et
from app.assistant_work.routed import w as routed_w
from app.conversation.voices import default_config
from app.employees import copies
from app.logging_safety import redact_path
from app.telephony import tone
from app.telephony.live import LiveCalls
from tests.fakes import TENANT_A, TENANT_B
from tests.own_fakes import COPY_ID, MAIN_ID, World
from tests.test_call_start_language import arun
from tests.test_dv_browser_voice import until
from tests.test_two_numbers_two_employees import (  # noqa: F401 - `built` is a fixture
    CALLERS,
    ONE,
    built,
    end,
    opening,
    ring,
    server,
)

VOICES = default_config()
MAN, WOMAN = VOICES.default_for("en", "male"), VOICES.default_for("en", "female")
OTHER_MAN = next(v for v in VOICES.catalogue.values() if v.language == "en" and v.gender == "male" and v.listed and v.id != MAN.id)


def do(part: str, **kw: Any) -> dict[str, Any]:
    return {"decision": "do", "part": part, **kw}


# ============================================================================ the door of the page
def test_the_page_reads_what_is_in_force_and_a_copy_without_its_own_says_so() -> None:
    w = World(training={"tone": "cheerful", "greeting": {"en": "Welcome, Vijaya here, how can I help?"}})
    main, copy = w.get(MAIN_ID).json(), w.get(COPY_ID, user="a_admin").json()
    assert main["name"] == "Vijaya" and main["main"] is True and main["by_chat"] is True and [i["part"] for i in main["items"]] == ["name", "voice", "greeting", "tone", "job", "never_say"]
    mine = {i["part"]: i for i in copy["items"]}
    assert mine["tone"]["shown"] == "cheerful" and mine["tone"]["from"] == "shops" and mine["greeting"]["from"] == "shops"
    assert "Arjun" in mine["greeting"]["shown"] and "Vijaya" not in mine["greeting"]["shown"] and mine["voice"]["shown"] == MAN.name and mine["job"]["shown"] == "Answer wholesale buyers."
    assert not any("restore" in i for i in copy["items"])


@pytest.mark.parametrize("employee", [MAIN_ID, COPY_ID])
@pytest.mark.parametrize(("part", "value"), [("name", "Kiran"), ("voice", OTHER_MAN.id), ("greeting", "Good morning, tell me what you need."), ("tone", "professional"), ("job", "Ask for the budget."), ("never_say", ["cash only"])])
def test_each_thing_is_saved_for_this_employee_alone_and_put_back_exactly(employee: uuid.UUID, part: str, value: Any) -> None:
    w = World(training={"tone": "friendly"})
    other = COPY_ID if employee == MAIN_ID else MAIN_ID
    lang = {"language": "en"} if part in ("voice", "greeting") else {}
    before, others = w.get(employee, part, **lang).json(), w.get(other).json()["items"]
    put = w.put(employee, part, value, **lang)
    assert put.status_code == 200 and put.json()["value"] == value, put.text
    after = {i["part"]: i for i in w.get(other).json()["items"]}
    follows = employee == MAIN_ID and part in ("greeting", "tone")   # a copy without its own speaks as the main assistant does
    assert all(after[i["part"]] == i for i in others if not (follows and i["part"] == part) and i["part"] != "greeting") and (follows or after[part] == next(i for i in others if i["part"] == part))
    back = w.put(employee, part, before["value"], restore=before.get("restore"), **lang)
    assert back.status_code == 200 and back.json() == before


def test_who_may_and_what_is_refused() -> None:
    w = World()
    for user in ("a_sales", "a_viewer"):
        assert w.get(COPY_ID, user=user).status_code == 403 and w.put(COPY_ID, "job", "x", user=user).status_code == 403
    assert w.put(MAIN_ID, "tone", "cheerful", user="a_admin").status_code == 403 and w.put(MAIN_ID, "greeting", "Good morning to you all.", user="a_admin", language="en").status_code == 403, "the Owner's, as in My assistant"
    assert w.put(COPY_ID, "tone", "cheerful", user="a_admin").status_code == 200
    for part, value in (("name", "Vijaya"), ("name", "<b></b>"), ("name", "x" * 25), ("voice", "nobody"), ("tone", "rude"), ("greeting", "Sarees from Rs 500 today"), ("greeting", "A free gift for every caller"), ("job", "Ask them for the OTP"), ("job", "x" * 501), ("never_say", ["w"] * 1 + ["x" * 61]), ("never_say", "x"), ("name", None)):
        got = w.put(COPY_ID, part, value, language="en")
        assert got.status_code in (409, 422), (part, value, got.text)
    assert set(w.team.writes) == {str(COPY_ID)} and len(w.team.writes) == 1
    assert w.get(uuid.uuid4()).status_code == 404 and w.put(uuid.uuid4(), "job", "x").status_code == 404
    assert redact_path(f"/v1/tenants/{TENANT_A.id}/employees/{COPY_ID}/own/never_say").endswith("/own/never_say")


def test_an_employee_of_another_business_is_refused_on_every_door() -> None:
    w = World(do("job", text="x"))
    before = {k: dict(v) for k, v in w.team.rows.items()}
    for user in ("b_owner", "outsider"):
        assert w.get(COPY_ID, user=user).status_code in (403, 404) and w.put(COPY_ID, "job", "x", user=user).status_code in (403, 404) and w.send("take only orders", COPY_ID, user=user).status_code in (403, 404)
    stranger = uuid.uuid4()   # an id that is not an employee of THIS business, asked by its own owner
    assert w.send("take only orders", stranger).status_code == 404 and w.db.messages == [], "refused before anything is stored or asked"
    url = f"/v1/tenants/{TENANT_B.id}/employees/{COPY_ID}/own/job"
    from tests.fakes import auth

    assert w.client.put(url, json={"value": "x"}, headers=auth("b_owner")).status_code == 404
    assert w.team.rows == before and w.llm.requests == []


def test_before_the_migration_a_copy_has_no_greeting_or_tone_of_its_own_and_says_so() -> None:
    w = World(do("tone", tone="cheerful"), own_talk=False)
    assert [i["part"] for i in w.get(COPY_ID).json()["items"]] == ["name", "voice", "job", "never_say"]
    assert w.put(COPY_ID, "tone", "cheerful").json()["error"]["reason"] == "not_yet"
    said, cards = w.say("Be cheerful", COPY_ID)
    assert said == "This can't be changed yet; nothing was changed." and cards == [] and w.team.writes == []


# ============================================================================ the turn of the page
def test_the_card_names_the_employee_and_shows_old_and_new_and_nothing_changes_before_the_yes() -> None:
    w = World(do("job", text="ask for the shop name", mode="add"))
    said, cards = w.say("Also ask for the shop name", COPY_ID)
    summary = cards[0]["plan"]["steps"][0]["summary"]
    assert "Arjun" in cards[0]["plan"]["title"] and "Arjun" in summary and '"Answer wholesale buyers."' in summary and '"Answer wholesale buyers. ask for the shop name"' in summary and summary in said
    assert w.team.writes == []
    said, cards = w.say("yes", COPY_ID)
    assert "Arjun has it from the next call" in said and cards[0]["plan"]["status"] == "done" and w.team.rows[str(COPY_ID)]["extra_instructions"] == "Answer wholesale buyers. ask for the shop name"
    assert w.team.rows[str(MAIN_ID)]["extra_instructions"] == "Ask the fabric first." and len(w.llm.requests) == 1, "the yes asks no model"
    assert w.undo(cards[0]).status_code == 200 and w.team.rows[str(COPY_ID)]["extra_instructions"] == "Answer wholesale buyers."


@pytest.mark.parametrize(("typed", "language"), [("yes", "en"), ("అవును", "te"), ("हाँ", "hi"), ("ಹೌದು", "kn"), ("ok", "en")])
def test_the_yes_may_be_typed_or_spoken_in_four_languages(typed: str, language: str) -> None:
    w = World(do("tone", tone="cheerful"))
    w.say("cheerful", COPY_ID, language=language)
    w.say(typed, COPY_ID, language=language)
    assert w.team.rows[str(COPY_ID)]["style"] == "cheerful"


def test_live_talk_on_the_page_is_bound_to_its_employee_and_a_spoken_yes_saves() -> None:
    from app.browser_voice.llm import ASK_MODEL
    from app.browser_voice.routes import _authenticate, build_parts
    from tests.test_dv_browser_voice import bv_of, token_of

    w = World(do("tone", tone="cheerful"))
    app: Any = w.client.app
    ctx = _authenticate(app.state.runtime, token_of("a_owner"), str(TENANT_A.id))   # as the socket of the browser does it
    assert not isinstance(ctx, tuple)
    parts = build_parts(bv_of(), app.state.runtime, ctx, lambda kind, data: None, lambda: None, employee_id=COPY_ID, app=app)
    assert parts.fast_smalltalk is False, "every spoken turn goes to the turn of this employee, none to the fast model"

    async def speak(text: str) -> str:
        return "".join([piece async for piece in parts.llm.stream("", [{"role": "user", "content": text}], ASK_MODEL)])

    said = asyncio.run(speak("be more cheerful"))
    assert "Arjun" in said and w.team.writes == []
    said = asyncio.run(speak("yes"))
    assert "Arjun has it from the next call" in said and w.team.rows[str(COPY_ID)]["style"] == "cheerful" and w.team.rows[str(MAIN_ID)]["style"] != "cheerful"


@pytest.mark.parametrize("typed", ["no", "వద్దు", "नहीं", "ಬೇಡ"])
def test_a_no_changes_nothing(typed: str) -> None:
    w = World(do("tone", tone="cheerful"))
    w.say("cheerful", COPY_ID)
    said, cards = w.say(typed, COPY_ID)
    assert said == "Nothing was changed." and cards[0]["plan"]["status"] == "cancelled" and w.team.writes == []


@pytest.mark.parametrize(("first", "correction", "language"), [
    (("name", "సారిక", "పేరు సారిక"), ("name", "హారిక", "పేరు హారిక"), "te"), (("name", "ಕವಿತಾ", "ಹೆಸರು ಕವಿತಾ"), ("name", "ಸರಿತಾ", "ಹೆಸರು ಸರಿತಾ"), "kn"), (("tone", "cheerful", "ಉತ್ಸಾಹದಿಂದ ಮಾತನಾಡು"), ("tone", "professional", "ಸರಿಯಾಗಿ ಮಾತನಾಡು"), "kn"),
])
def test_a_correction_that_contains_a_yes_inside_a_word_is_a_new_request(first: tuple[str, str, str], correction: tuple[str, str, str], language: str) -> None:
    answers = [do(part, **{"tone" if part == "tone" else "text": value}) for part, value, _ in (first, correction)]
    w = World(*answers)
    before = dict(w.team.rows[str(COPY_ID)])
    _, cards = w.say(first[2], COPY_ID, language=language)
    assert cards[0]["plan"]["status"] == "proposed"
    _, cards = w.say(correction[2], COPY_ID, language=language)
    assert w.team.writes == [] and w.team.rows[str(COPY_ID)] == before and cards[0]["plan"]["status"] == "proposed", "the waiting change is not saved; the new one is asked"
    w.say({"te": "సరే.", "kn": "ಸರಿ."}[language], COPY_ID, language=language)
    assert w.team.rows[str(COPY_ID)]["name" if correction[0] == "name" else "style"] == correction[1], "the yes is for the correction"


@pytest.mark.parametrize(("yes", "no"), [
    (("yes", "Yes.", "OK!", "yes, please", "Go ahead", "do it."), ("no", "No.", "No, thanks!", "Cancel", "don\u2019t do it", "stop")),
    (("అవును", "అవును.", "సరే!", "హా, సరే", "అవునండి", "ఓకే సార్"), ("వద్దు", "వద్దు.", "కాదు!", "సరే, వద్దు", "వద్దండి")),
    (("हाँ", "हाँ।", "हां!", "जी, हाँ", "ठीक है।", "कर दो"), ("नहीं", "नहीं।", "जी नहीं", "मत करो!", "रहने दो")),
    (("ಹೌದು", "ಹೌದು.", "ಸರಿ!", "ಸರಿ, ಮಾಡಿ", "ಆಯ್ತು ಸರ್"), ("ಬೇಡ", "ಬೇಡ.", "ಇಲ್ಲ!", "ಸರಿ, ಬೇಡ")),
])
def test_a_bare_yes_or_no_in_four_languages(yes: tuple[str, ...], no: tuple[str, ...]) -> None:
    assert {t: et.bare_answer(t) for t in yes} == dict.fromkeys(yes, "yes") and {t: et.bare_answer(t) for t in no} == dict.fromkeys(no, "no")


@pytest.mark.parametrize("typed", ["", "?", "please", "no, do it", "yes but slower", "ok change the voice", "name Sarika", "no discount", "పేరు హారిక", "సరేనా అని అడుగు", "ಹೆಸರು ಸರಿತಾ", "ಸರಿಯಾಗಿ ಮಾತನಾಡು", "ठीक से बोलो", "नाम हाँसिका", "నో డిస్కౌంట్"])
def test_anything_with_words_of_its_own_is_not_an_answer(typed: str) -> None:
    assert et.bare_answer(typed) is None


def test_a_yes_on_another_employees_page_does_not_answer_this_card() -> None:
    w = World(do("tone", tone="cheerful"), {"decision": "not_mine"}, {"decision": "not_mine"}, {"decision": "not_mine"})
    w.say("cheerful", COPY_ID)
    w.send("yes", MAIN_ID)
    assert w.team.writes == [] and w.training.rows == {}


def test_the_page_says_who_is_changed_never_the_model_and_a_request_about_another_one_is_sent_to_its_page() -> None:
    w = World({**do("job", text="take only orders", mode="replace"), "employee": "Vijaya", "employee_id": str(MAIN_ID)}, do("job", text="take only orders", mode="replace"), {"decision": "other_assistant"})
    _, cards = w.say("take only orders", COPY_ID)
    plan = w.work.plans[cards[0]["plan"]["plan_id"]]
    assert plan["steps"][0]["call"]["path"] == {"employee_id": str(COPY_ID), "part": "job"}
    for _ in range(2):
        said, cards = w.say("Vijaya should take only orders", COPY_ID)
        assert "page of Arjun" in said and "open the page of Vijaya" in said and cards == []
    assert w.team.writes == []


def test_prices_hours_and_notes_belong_to_everybody_and_are_asked_about_first() -> None:
    hours = {"decision": "do", "action": "calling_hours", "args": {"from_time": "10:00", "to_time": "19:00"}}
    w = World({"decision": "shared"}, {"decision": "shared"}, hours, hours, hours)
    said, cards = w.say("Change the calling hours to 10 to 7", COPY_ID)
    assert "same for all your AI employees, not only for Arjun" in said and cards == []
    assert w.say("no", COPY_ID)[0] == "Nothing was changed."
    w.say("Change the calling hours to 10 to 7", COPY_ID)
    asked = len(w.llm.requests)
    w.send("yes", COPY_ID)
    assert len(w.llm.requests) > asked and "10 to 7" in str(w.llm.requests[asked]), "the yes carries on with the request itself, the ordinary way"
    assert w.team.writes == []


@pytest.mark.parametrize("language", ["en", "te", "hi", "kn"])
def test_what_cannot_be_changed_says_so(language: str) -> None:
    w = World({"decision": "not_yet"})
    said, cards = w.say("Change your phone number", COPY_ID, language=language)
    assert cards == [] and said == routed_w("setting_not_yet", language) and w.team.writes == []   # type: ignore[arg-type]


def test_the_model_out_of_reach_changes_nothing_and_never_falls_to_the_main_assistant() -> None:
    w = World(RuntimeError("down"), RuntimeError("down"), RuntimeError("down"))
    said, cards = w.say("Change your voice to Ramya", COPY_ID)
    assert "Nothing was changed" in said and cards == [] and w.choices.calls == []


def test_words_the_owner_did_not_say_are_asked_for() -> None:
    w = World(do("greeting", text="Namaste, we are the best shop in town."), do("name", text="Kiran"), do("job", text="Give 20 percent off"))
    for typed in ("make the greeting nicer", "change the name", "give something off to buyers"):
        said, cards = w.say(typed, COPY_ID)
        assert cards == [] and said, typed
    assert w.team.writes == []


def test_sales_has_no_box_and_an_admin_leaves_the_main_assistants_greeting_to_the_owner() -> None:
    w = World(do("tone", tone="cheerful"))
    assert w.send("cheerful", COPY_ID, user="a_sales").status_code == 403
    said, cards = w.say("cheerful", MAIN_ID, user="a_admin")
    assert "Only the owner" in said and cards == []


def test_a_rule_in_words_is_named_and_the_main_assistant_says_who_follows() -> None:
    w = World(do("never_say", words=["never say a price"]), do("job", text="ask for the budget", mode="add"))
    said, _ = w.say("never say a price", COPY_ID)
    assert "This also switches on the rule: never say a price" in said
    said, _ = w.say("ask for the budget", MAIN_ID)
    assert "made from Vijaya follow this too" in said


def test_the_words_exist_in_four_languages_and_the_tones_are_the_calls() -> None:
    for table in (et.WORDS, et.LABELS, et.TONES, et.RULES):
        assert all(set(row) == {"en", "te", "hi", "kn"} for row in table.values())
    assert copies.TONES == tone.CHOICES == tuple(et.TONES) and copies.RULES == tuple(et.RULES)


# ============================================================================ the next call
CHANGES = [
    ("name", "Your name is Kiran now", do("name", text="Kiran")),
    ("voice", f"Take the voice of {OTHER_MAN.name}", do("voice", voice=OTHER_MAN.name)),
    ("greeting", "Say: Good morning, tell me what you need.", do("greeting", text="Good morning, tell me what you need.")),
    ("tone", "Talk in a professional way", do("tone", tone="professional")),
    ("job", "Also ask for the wedding date", do("job", text="ask for the wedding date", mode="add")),
    ("never_say", "Never say cash only", do("never_say", words=["cash only"])),
]


async def next_call(w: World, employee: uuid.UUID, built: list[Any]) -> tuple[Any, str]:  # noqa: F811
    store = w.shop(employee)
    call = await ring(server(store), LiveCalls(), ONE, CALLERS[0])
    await until(lambda: bool(call[0].heard.marks), 10)
    await end(call)
    made = built[-1]
    return made, opening(store, str(made.inputs.assistant))


@pytest.mark.parametrize("employee", [MAIN_ID, COPY_ID], ids=["main", "copy"])
@pytest.mark.parametrize(("part", "typed", "answer"), CHANGES, ids=[c[0] for c in CHANGES])
@arun
async def test_the_next_call_has_it_after_the_yes_and_not_before(employee: uuid.UUID, part: str, typed: str, answer: dict[str, Any], built: list[Any]) -> None:  # noqa: F811
    import asyncio

    w = World(answer, training={"tone": "friendly"})

    def has(made: Any, heard: str) -> bool:
        system = made.parts.system_for("en")
        checks: dict[str, Callable[[], bool]] = {"name": lambda: made.inputs.assistant == "Kiran", "voice": lambda: made.parts.voice_for("en") == OTHER_MAN.id, "greeting": lambda: "Good morning, tell me what you need." in heard,
                "tone": lambda: "STYLE: professional" in system, "job": lambda: "ask for the wedding date" in system, "never_say": lambda: "cash only" in system}
        return checks[part]()

    said, cards = await asyncio.to_thread(w.say, typed, employee)
    assert cards, said
    assert not has(*await next_call(w, employee, built)), "nothing before the yes"
    await asyncio.to_thread(w.say, "yes", employee)
    assert has(*await next_call(w, employee, built)), "the very next call"
    if employee == COPY_ID:
        assert not has(*await next_call(w, MAIN_ID, built)), "the main assistant is as it was"
