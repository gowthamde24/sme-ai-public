"""\"Change what it says on calls: ...\" (owner, 25 Dec 2026): the assistant in the app changes the greeting that incoming calls really speak (Voice & tone), in the language the shop's calls start in, by the rules of a save;
the card shows the whole sentence a caller hears now and would hear, and Undo puts the old one back. Before, it wrote the retired opening line, which no call reads."""

# ruff: noqa: E501

from __future__ import annotations

import json
import uuid
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from app.assistant_work import router
from app.assistant_work import settings_actions as sa
from app.logging_safety import redact_path
from app.talk_training.prompt import greeting
from app.tasks.dialer import FakeDialer
from app.tasks.knowledge import FixedKnowledge
from app.tasks.service import TasksService
from app.telephony.call_opening import call_opening
from tests.aw_fakes import FakeWorkStore
from tests.dr_tasks_fakes import FakeTasksRepository, Scripted
from tests.ea_fakes import FakeTurnDb
from tests.fakes import TENANT_A, auth, make_client
from tests.test_aw_files import BASE, cards_of, events, text_of
from tests.test_tt_talk_training import URL, FakePacks, FakeRepo

SAID = "Welcome to Lakshmi Silks, tell me what you are looking for."
TELUGU = "లక్ష్మి సిల్క్స్‌కి స్వాగతం, ఏం కావాలో చెప్పండి."
PREFILL = {"en": "Change what it says on calls: ", "te": "కాల్స్‌లో చెప్పే మాట మార్చండి: ", "hi": "कॉल पर जो बोलता है उसे बदलें: ", "kn": "ಕಾಲ್ಸ್‌ನಲ್ಲಿ ಹೇಳುವುದನ್ನು ಬದಲಾಯಿಸಿ: "}


def world(*answers: Any, starts_in: str | None = "te", recorded: bool = True, saved: dict[str, Any] | None = None) -> tuple[Any, FakeRepo]:
    llm, db, repo = Scripted(*answers), FakeTurnDb(), FakeRepo()
    if saved is not None:
        repo.rows[TENANT_A.id] = {"doc": saved, "updated_at": "2026-12-01T00:00:00+00:00"}
    agents = SimpleNamespace(assistant_db=lambda token, run_id: db, assistant_llm=lambda: llm, llm_for=lambda job: (lambda: llm), unavailable=None)
    phone = SimpleNamespace(language=starts_in, store=SimpleNamespace(), recording_notice=recorded, monitor_allowed=False) if starts_in else None
    client, _ = make_client(phone_inbound=phone, agents=agents, tasks=TasksService(FakeTasksRepository(), FakeDialer(), FixedKnowledge([])), assistant_work=FakeWorkStore(), talk_training=repo, packs=FakePacks())   # type: ignore[arg-type]
    return client, repo


def say(client: Any, text: str, language: str = "en", user: str = "a_owner") -> list[tuple[str, dict[str, Any]]]:
    return events(client.post(f"{BASE}/turns", json={"message_id": str(uuid.uuid4()), "conversation_id": None, "text": text, "language": language}, headers=auth(user)))


def heard(repo: FakeRepo, language: str = "te") -> str:
    """What a call would open with now, from the function of the live call."""
    doc = repo.rows.get(TENANT_A.id, {}).get("doc") or {}
    return call_opening(language, business=TENANT_A.name, assistant=None, training=doc, say_ai=True, recording_notice=True)


# ============================================================================ the door of one greeting
def test_one_greeting_is_read_checked_and_saved_and_everything_else_stays() -> None:
    client, repo = world(saved={"greeting": {"en": "Hello from the AI assistant."}, "never_say": ["cash only"], "tone": "friendly"})
    before = client.get(f"{URL}/greeting/te", headers=auth("a_admin")).json()
    assert before["text"] is None and before["spoken"] == heard(repo) and before["line_language"] == "te"
    would = client.post(f"{URL}/greeting/te/check", json={"text": TELUGU}, headers=auth("a_admin")).json()
    assert would["text"] == TELUGU and "స్వాగతం" in would["spoken"]
    assert "te" not in repo.rows[TENANT_A.id]["doc"]["greeting"], "a check saves nothing"
    assert client.put(f"{URL}/greeting/te", json={"text": TELUGU}, headers=auth("a_admin")).status_code == 403, "the Owner's"
    put = client.put(f"{URL}/greeting/te", json={"text": TELUGU}, headers=auth("a_owner"))
    assert put.status_code == 200 and put.json()["spoken"] == would["spoken"] == heard(repo), put.text
    doc = repo.rows[TENANT_A.id]["doc"]
    assert doc["greeting"] == {"en": "Hello from the AI assistant.", "te": TELUGU} and doc["never_say"] == ["cash only"] and doc["tone"] == "friendly"
    assert client.put(f"{URL}/greeting/te", json={"text": None}, headers=auth("a_owner")).json()["text"] is None
    assert repo.rows[TENANT_A.id]["doc"]["greeting"] == {"en": "Hello from the AI assistant."}


def test_the_rules_of_a_save_hold_and_sales_has_no_door() -> None:
    client, repo = world()
    for text, reason in (("Sarees from Rs 500 today", "price_or_promise"), ("x" * 201, "invalid"), ("Hello {secret} there", "invalid")):
        for got in (client.post(f"{URL}/greeting/en/check", json={"text": text}, headers=auth("a_owner")), client.put(f"{URL}/greeting/en", json={"text": text}, headers=auth("a_owner"))):
            assert got.status_code == 422, (text, got.text)
        assert client.post(f"{URL}/greeting/en/check", json={"text": text}, headers=auth("a_owner")).json()["error"]["reason"] == reason
    assert client.get(f"{URL}/greeting/en", headers=auth("a_sales")).status_code == 403 and client.get(f"{URL}/greeting/ta", headers=auth("a_owner")).status_code == 422 and not repo.rows


def test_the_ai_mention_and_the_recording_notice_stay_in_whatever_the_owner_writes() -> None:
    client, _ = world()
    spoken = client.post(f"{URL}/greeting/en/check", json={"text": SAID}, headers=auth("a_owner")).json()["spoken"]
    assert "AI assistant" in spoken and "recorded" in spoken and "Welcome to Lakshmi Silks" in spoken
    quiet, _ = world(recorded=False)
    assert "recorded" not in quiet.post(f"{URL}/greeting/en/check", json={"text": SAID}, headers=auth("a_owner")).json()["spoken"]


def test_the_path_is_readable_in_the_log() -> None:
    said = redact_path(f"{URL}/greeting/te/check")
    assert "/talk-training/greeting/" in said and said.endswith("/check")


# ============================================================================ from the chat
@pytest.mark.parametrize("language", ["en", "te", "hi", "kn"])
def test_the_words_of_the_button_need_no_model_and_change_what_a_caller_hears_with_undo(language: str) -> None:
    client, repo = world()   # no model answer: a model call would fail the turn
    was = heard(repo)
    evs = say(client, PREFILL[language] + TELUGU, language)
    card = cards_of(evs)[0]
    step = card["plan"]["steps"][0]
    assert card["kind"] == "plan" and card["plan"]["owner_only"] is True and step["tool"] == "talk-training.put_call_greeting" and step["undoable"] is True
    assert was in step["summary"] and "స్వాగతం" in step["summary"] and was in text_of(evs), "the old and the new sentence, whole, before anything is saved"
    assert len(card["plan"]["title"]) <= 200 and not repo.rows, "nothing saved before the OK"
    done = client.post(f"{BASE}/plans/{card['plan']['plan_id']}/decide", json={"decision": "do", "confirmed": True}, headers=auth("a_owner"))
    assert done.json()["status"] == "done", done.text
    assert greeting(repo.rows[TENANT_A.id]["doc"], "te") == TELUGU and heard(repo) != was and heard(repo) in step["summary"]
    undone = client.post(f"{BASE}/plans/{card['plan']['plan_id']}/undo", headers=auth("a_owner"))
    assert undone.json()["status"] == "undone" and heard(repo) == was, undone.text


def test_undo_puts_the_owners_earlier_sentence_back() -> None:
    client, repo = world(saved={"greeting": {"te": "నమస్కారం, నేను AI assistant ని."}})
    card = cards_of(say(client, PREFILL["en"] + TELUGU))[0]
    assert "నమస్కారం, నేను AI assistant ని." in card["plan"]["steps"][0]["summary"]
    for do in ("decide", "undo"):
        client.post(f"{BASE}/plans/{card['plan']['plan_id']}/{do}", json={"decision": "do", "confirmed": True} if do == "decide" else None, headers=auth("a_owner"))
    assert repo.rows[TENANT_A.id]["doc"]["greeting"] == {"te": "నమస్కారం, నేను AI assistant ని."}


def test_a_sentence_in_latin_letters_goes_to_the_language_calls_start_in() -> None:
    client, _ = world()
    evs = say(client, PREFILL["en"] + SAID)
    assert "(Telugu)" in cards_of(evs)[0]["plan"]["title"] and "Your calls start in" not in text_of(evs)


def test_another_language_is_the_owners_choice_and_the_answer_says_callers_do_not_hear_it_first() -> None:
    model = {"decision": "do", "action": "setting", "args": {"setting": "opening_line", "changes": {"text": SAID, "language": "en"}}}
    client, _ = world(model)
    evs = say(client, f"Set the English greeting to: {SAID}")
    assert "(English)" in cards_of(evs)[0]["plan"]["title"] and "Your calls start in Telugu" in text_of(evs)
    client, _ = world(model)
    assert "(Telugu)" in cards_of(say(client, f"Set the greeting to: {SAID}"))[0]["plan"]["title"], "a language only the model named is not the owner's"


def test_what_a_save_would_refuse_is_said_and_gets_no_card() -> None:
    for text, words in (("Sarees from Rs 500 today", "price"), ("Welcome " * 40, "too long")):
        client, repo = world()
        evs = say(client, PREFILL["en"] + text)
        assert not cards_of(evs) and words in text_of(evs) and not repo.rows


def test_when_it_cannot_be_read_the_answer_says_where_to_change_it_and_claims_nothing() -> None:
    client, repo = world()

    def down(token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        raise RuntimeError("down")

    repo.get = down  # type: ignore[method-assign]
    evs = say(SimpleNamespace(post=_no_raise(client).post), PREFILL["en"] + SAID)
    assert not cards_of(evs) and "Nothing was changed" in text_of(evs) and "Voice & tone" in text_of(evs)


def _no_raise(client: Any) -> Any:
    from fastapi.testclient import TestClient

    return TestClient(client.app, raise_server_exceptions=False)


def test_the_same_sentence_changes_nothing() -> None:
    client, _ = world(saved={"greeting": {"te": TELUGU}})
    evs = say(client, PREFILL["en"] + TELUGU)
    assert not cards_of(evs) and "already" in text_of(evs)


# ============================================================================ the pieces
def test_the_button_writes_the_words_the_router_knows() -> None:
    strings = json.loads((Path(__file__).resolve().parents[3] / "apps/web/i18n/strings/app.json").read_text(encoding="utf-8"))["jobs.page.say_prefill"]
    for language, words in PREFILL.items():
        assert strings[language].strip() == words.strip() and router.touches(words) and router.shortcut(words + TELUGU) is not None, language
        assert router.shortcut(words) is None, "no sentence yet: the model asks"


@pytest.mark.parametrize(("text", "named", "starts", "want"), [(TELUGU, None, "hi", "te"), (SAID, None, "te", "te"), (SAID, None, None, "en"), (SAID, "en", "te", "en"), ("नमस्ते, बताइए।", None, "te", "hi")])
def test_the_language_of_a_greeting(text: str, named: str | None, starts: str | None, want: str) -> None:
    assert sa.greeting_language(text, named, starts) == want
