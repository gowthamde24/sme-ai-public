"""25 Dec 2026: a WhatsApp confirmation after a booking (VISIT_CONFIRM_WHATSAPP, migration 20261231998828; pgTAP 481 is the database side). Here: the words, the worker's pass, the chat's answer, the one question on the phone, the
setting and the box on the screens; and that with the switch off everything is as before. Invented names, +00 numbers."""

# ruff: noqa: E501

from __future__ import annotations

import asyncio
import inspect
import logging
import uuid
from dataclasses import replace
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any

import pytest

from app.autoreply.booking import BookingFlow
from app.outbox.adapter import LocalFakeAdapter
from app.scheduler.tick import run_tick
from app.telephony import call_samples, inbound_routes, photo_claims, promises
from app.telephony import visit_message as vm
from app.telephony.call_back_number import NumberKeeper
from app.telephony.call_session import run_call
from app.visits import booking_texts, confirm_texts, texts
from app.visits.confirm_send import visit_confirmation_id
from tests.fakes import TENANT_A, auth, make_client
from tests.scheduler_fakes import TENANT_1, VISIT, FakeScheduler
from tests.suppression_fakes import CLEAR
from tests.test_appointment_chat import FakeBooking, item
from tests.test_call_back_number import NumberStore, inbound_plan
from tests.test_call_samples import Recording, Store, keys
from tests.test_call_visit_book import ASKED_ID, URL, BookRepo
from tests.test_call_visit_book import client as calls_client
from tests.test_dv_browser_voice import arun, until
from tests.test_ph_call import TENANT, Call, parts_for
from tests.test_scheduler_routes import SETTINGS
from tests.test_visits_routes import BOOK
from tests.visits_fakes import LEAD, FakeVisits

PHONE = "+00987650001"
AT = datetime(2026, 11, 4, 9, 30, tzinfo=UTC)   # Wednesday 15:00 in India
LANGS = ("en", "te", "hi", "kn")


# ---- the words ------------------------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("language", LANGS)
def test_every_sentence_is_also_one_of_the_visit_messages(language: str) -> None:
    said = confirm_texts.SENTENCES[language]
    assert said["confirmed"] in texts.TEMPLATES[language]["confirmation"]
    assert said["moved"].rstrip("।.") in booking_texts.TEMPLATES[language]["moved"] and said["change"] in booking_texts.TEMPLATES[language]["booked"]
    assert confirm_texts.is_approved(language)


def test_the_message_says_who_when_where_and_how_to_change_it_and_no_price() -> None:
    text = confirm_texts.render("en", AT, business="City Dental", address="12 Test Street,\n Testville", maps_url="https://maps.app.goo.gl/abc")
    assert text.split("\n") == ["City Dental", "Your visit is confirmed for Wednesday, 4 November at 3:00 pm.", "12 Test Street, Testville", "https://maps.app.goo.gl/abc", "To change it reply RESCHEDULE, to cancel reply CANCEL."]
    assert "₹" not in text and "Rs" not in text


def test_the_telugu_confirmation_is_the_owners_own_text() -> None:
    """Owner, 27 Dec 2026: spoken Telugu with the everyday English words in English letters."""
    text = confirm_texts.render("te", datetime(2026, 12, 28, 5, 30, tzinfo=UTC), business="City Dental", address="12 Test Street, Testville", maps_url="https://maps.app.goo.gl/abc")
    assert text == ("City Dental\nమీ visit confirm అయింది అండి 👍\nMonday, 28 December, ఉదయం 11 గంటలకి.\n12 Test Street, Testville\nhttps://maps.app.goo.gl/abc\n"
                    "Time మార్చాలంటే RESCHEDULE అని, వద్దనుకుంటే CANCEL అని reply చేయండి.")


def test_no_address_no_empty_line_and_a_language_without_words_gets_english() -> None:
    assert confirm_texts.render("ml", AT, business="City Dental", moved=True).split("\n") == ["City Dental", "Your visit is moved to Wednesday, 4 November at 3:00 pm.", "To change it reply RESCHEDULE, to cancel reply CANCEL."]


# ---- the worker -----------------------------------------------------------------------------------------------------------------------------------
def due(**more: Any) -> dict[str, Any]:
    return {"visit_id": str(VISIT), "starts_at": AT.isoformat(), "time_set_at": "2026-11-02T05:30:00+00:00", "language": "te", "moved": False, "business": "City Dental", "address": None, "maps_url": None, **more}


def ticked(on: bool, *items: dict[str, Any]) -> tuple[FakeScheduler, Any]:
    db = FakeScheduler()
    db.listed = [TENANT_1]
    db.bookings = {TENANT_1: list(items)}  # type: ignore[attr-defined]
    db.confirmations = {TENANT_1: [{"visit_id": str(VISIT), "starts_at": AT.isoformat(), "language": "en"}]}  # type: ignore[attr-defined]
    if not on:
        return db, run_tick(db, LocalFakeAdapter(), "t", interval_seconds=60, do_not_contact=CLEAR)
    return db, run_tick(db, LocalFakeAdapter(), "t", interval_seconds=60, do_not_contact=CLEAR, visit_confirm=True)


def test_the_worker_hands_over_each_booking_once_with_its_words() -> None:
    db, result = ticked(True, due())
    assert "scheduler_due_confirmations" not in db.names() and "scheduler_confirm_booking" not in db.names(), "one way at a time, never two messages"
    sent = db.args("scheduler_visit_confirmation_send")
    assert [(s["p_visit_id"], s["p_language"], s["p_uncertain"]) for s in sent] == [(str(VISIT), "te", False)]
    assert sent[0]["p_body"].startswith("City Dental\nమీ visit confirm అయింది") and result.tally.reminders == 1
    assert sent[0]["p_message_id"] == ticked(True, due())[0].args("scheduler_visit_confirmation_send")[0]["p_message_id"], "a second worker makes the same message"
    assert visit_confirmation_id(uuid.UUID(str(VISIT)), AT, "a", "en") != visit_confirmation_id(uuid.UUID(str(VISIT)), AT, "b", "en"), "moved away and back again is a new booking of that time"


def test_the_new_attempt_after_a_failed_delivery_is_a_message_of_its_own() -> None:
    first, again, repeat = (ticked(True, due(attempt=n))[0].args("scheduler_visit_confirmation_send")[0] for n in (1, 2, 2))
    old = ticked(True, due())[0].args("scheduler_visit_confirmation_send")[0]
    assert first["p_message_id"] == old["p_message_id"], "a database without the attempt: the id of before"
    assert again["p_message_id"] != first["p_message_id"] and again["p_message_id"] == repeat["p_message_id"], "however many workers ask"
    assert again["p_body"] == first["p_body"]


def test_one_odd_booking_does_not_hold_back_the_others(caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.INFO):
        db, result = ticked(True, due(starts_at="nonsense"), due())
    assert len(db.args("scheduler_visit_confirmation_send")) == 1 and result.tally.errors == 1 and "City Dental" not in caplog.text


def test_with_the_switch_off_the_worker_does_what_it_did_before() -> None:
    db, _ = ticked(False, due())
    assert "scheduler_visit_confirmations_due" not in db.names() and "scheduler_visit_confirmation_send" not in db.names()
    assert db.args("scheduler_confirm_booking")[0]["p_body"] == texts.render("confirmation", "en", AT)


# ---- the chat -------------------------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("language", LANGS)
@pytest.mark.parametrize("kind", ["booked", "moved"])
def test_the_chat_promises_no_message_when_the_message_is_one_of_its_own(language: str, kind: Any) -> None:
    before = booking_texts.render(kind, language, starts_at=AT)
    assert confirm_texts.BY_MESSAGE[language] in before
    now = BookingFlow(FakeBooking(), visit_confirm=True)._say(kind, language, starts_at=AT)
    assert now.text == before.replace(confirm_texts.BY_MESSAGE[language], "") and "message" not in (now.gloss_en or "")
    assert BookingFlow(FakeBooking())._say(kind, language, starts_at=AT).text == before, "off: the words of before"


def test_every_other_answer_of_the_chat_is_the_same_with_the_switch_on() -> None:
    for text in ("I want to book a visit", "cancel my visit", "hello"):
        assert BookingFlow(FakeBooking(), visit_confirm=True).handle("t", item(text)) == BookingFlow(FakeBooking()).handle("t", item(text))


# ---- the phone ------------------------------------------------------------------------------------------------------------------------------------
def said(*lines: tuple[str, str]) -> list[dict[str, Any]]:
    return [{"who": who, "text": text} for who, text in lines]


@pytest.mark.parametrize(("language", "yes", "other"), [("en", "Yes please", "no, on my husband's number"), ("te", "అవును", "వేరే నంబర్ కి పంపండి"), ("hi", "जी हाँ", "नहीं, दूसरे नंबर पर भेजिए"), ("kn", "ಹೌದು", "ಬೇರೆ ನಂಬರ್ ಗೆ ಕಳಿಸಿ")])
def test_the_answer_is_read_from_the_calls_own_lines(language: str, yes: str, other: str) -> None:
    ask = ("assistant", vm.ASK[language])
    assert vm.answer(said(ask, ("caller", yes), ("assistant", vm.YES[language]))) == "agreed"
    assert vm.answer(said(ask, ("caller", other))) == "other_number"
    assert vm.answer(said(("assistant", "?"), ("caller", yes))) is None, "a yes to another question is no permission"
    assert vm.answer(said(ask, ("assistant", "Are you there?"), ("caller", yes))) is None
    assert vm.answer(said(("caller", yes))) is None


@pytest.mark.parametrize("text", ["No", "No thanks", "what is the price", "maybe later", "yes but how much is it", "వద్దు", "नहीं", "ಬೇಡ"])
def test_only_a_plain_yes_is_a_yes(text: str) -> None:
    assert vm.answer(said(("assistant", vm.ASK["en"]), ("caller", text))) is None


def test_a_number_read_out_is_another_number() -> None:
    assert vm.answer(said(("assistant", vm.ASK["en"]), ("caller", "send it to 98765 4321 0"))) == "other_number"


@pytest.mark.parametrize("language", LANGS)
def test_what_the_call_says_claims_nothing_was_sent_and_the_guard_lets_it_through(language: str) -> None:
    for words in (vm.ASK, vm.YES, vm.OTHER):
        assert promises.find(words[language]) is None and words[language] in vm.rule(language)
    assert "sent" not in vm.YES["en"] and "Only AFTER the caller agreed" in vm.rule(language) and "only once" in vm.rule(language)


@pytest.mark.parametrize("language", LANGS)
def test_a_yes_to_photos_is_no_yes_to_the_visit_details(language: str) -> None:
    """Both features on: the two questions name WhatsApp, each yes belongs to its own."""
    assert vm.answer(said(("assistant", call_samples.LINES[language]["ask"]), ("caller", "yes"))) is None
    assert vm.answer(said(("assistant", call_samples.LINES[language]["ask"]), ("caller", "yes"), ("assistant", vm.ASK[language]), ("caller", "yes"))) == "agreed"
    assert call_samples.wish(vm.ASK[language]) != "send" and photo_claims.claims(vm.YES[language]) is None


@arun
async def test_with_every_new_switch_on_a_caller_who_asks_for_a_person_is_still_connected() -> None:
    from tests import test_hand_over as ho
    from tests import test_voicelink_route as vl

    class Everything(ho.Store):
        def visit_confirmation_ask(self, *_: Any) -> dict[str, Any]:
            return {"ask": True}

        def call_samples(self, *_: Any) -> dict[str, Any]:
            return {"samples": "whatsapp", "items": []}

    store = Everything(ho.SETTING)
    svc = vl.service(store=store)
    svc.parts_for = ho.asks_for_a_person
    svc.hand_over_on = svc.call_samples = svc.visit_confirm = svc.employee_copies = svc.keep_questions = True
    sim, task = await vl._call(svc, vl.TOKEN)
    await until(lambda: bool(sim.heard.marks), 5)
    await sim.speak_for(600)
    await sim.quiet_for(700)
    await until(lambda: bool(sim.transfers), 10)
    await sim.hang_up()
    await asyncio.wait_for(task, 10)
    result = store.finished[0][1]
    assert sim.transfers == ["9000000011"] and result.handover and "whatsapp" not in result.captured


def test_every_switch_reaches_the_phone_server_and_all_are_off_by_default() -> None:
    from app.config import Settings
    from app.telephony.wiring import build_phone_inbound

    base: dict[str, Any] = {"exotel_stream_secret": "x" * 40, "public_base_url": "https://api.example.test", "scheduler_email": "s@example.test", "scheduler_password": "p" * 20, "telephony_mode": "sandbox"}
    names = {"call_samples": "call_samples", "visit_confirm_whatsapp": "visit_confirm", "employee_copy": "employee_copies", "call_hand_over": "hand_over_on", "could_not_answer": "keep_questions"}
    off = build_phone_inbound(Settings(_env_file=None, **base), "http://rest", "http://sb", "anon")  # type: ignore[call-arg]
    on = build_phone_inbound(Settings(_env_file=None, **base, **dict.fromkeys(names, True)), "http://rest", "http://sb", "anon")  # type: ignore[call-arg, arg-type]
    assert off is not None and on is not None
    assert [getattr(off, n) for n in names.values()] == [False] * 5 and [getattr(on, n) for n in names.values()] == [True] * 5


class Db:
    def __init__(self, ask: Any = True, reason: str | None = None) -> None:
        self.answer, self.reason, self.asked = ask, reason, []  # type: ignore[var-annotated]

    def visit_confirmation_ask(self, tenant: uuid.UUID, phone: str, keys: dict[str, Any], also: dict[str, Any]) -> dict[str, Any]:
        self.asked.append(phone)
        if isinstance(self.answer, Exception):
            raise self.answer
        return {"ask": self.answer, "reason": self.reason}


async def one_call(message: vm.VisitMessage | None, text: str = "yes", system: str = "S") -> tuple[Any, Recording, Store, NumberStore]:
    model, store, numbers = Recording(), Store(), NumberStore()
    parts = parts_for(text, llm=model)
    base = parts.system_for
    if message is not None:
        parts.system_for = message.wrap(base)
    call = await Call(parts, inbound_plan(PHONE), store, number_keeper=NumberKeeper(numbers, TENANT, PHONE), visit_message=message).start()
    await call.after_opening()
    if message is not None:
        await message.loaded()
        if message.ask:
            call.line.transcript.append({"who": "assistant", "text": vm.ASK["en"], "t": 1.0})
    before = len(call.line.transcript)
    await call.say()
    await until(lambda: len(call.line.transcript) >= before + 2, 5)
    await call.sim.hang_up()
    return await call.result(), model, store, numbers


@arun
async def test_a_whole_call_asks_and_keeps_the_yes() -> None:
    db = Db()
    out, model, _, _ = await one_call(vm.VisitMessage(db, TENANT, PHONE, keys), "yes")
    assert db.asked == [PHONE] and all(vm.ASK["en"] in s for s, _ in model.asked)
    assert out.captured["whatsapp"] == "agreed" and "follow_up" not in out.captured


@arun
async def test_another_number_is_a_to_do_and_nothing_is_sent() -> None:
    out, _, _, numbers = await one_call(vm.VisitMessage(Db(), TENANT, PHONE, keys), "no, on my husband's number please")
    assert out.captured["whatsapp"] == "other_number" and out.captured["follow_up"] == "question"
    assert {n for _, n, _ in numbers.kept} == {PHONE}, "the shop calls the caller's own number back"


@arun
async def test_a_call_that_may_not_ask_is_the_call_of_today() -> None:
    """The switch off, a caller who wrote on WhatsApp before (`known`), WhatsApp not connected, a database that fails: the model is asked the same and the record is the same."""
    seen = []
    for message in (None, vm.VisitMessage(Db(False, "known"), TENANT, PHONE, keys), vm.VisitMessage(Db(False, "not_connected"), TENANT, PHONE, keys), vm.VisitMessage(Db(RuntimeError(PHONE)), TENANT, PHONE, keys)):
        out, model, store, numbers = await one_call(message)
        seen.append((model.asked, [(t["who"], t["text"]) for t in out.transcript], out.captured, store.follow_ups, numbers.kept))
    assert all(s == seen[0] for s in seen[1:])


def test_a_failure_never_logs_the_number(caplog: pytest.LogCaptureFixture) -> None:
    async def go() -> None:
        message = vm.VisitMessage(Db(RuntimeError(PHONE)), TENANT, PHONE, keys)
        message.begin(lambda: None)
        await message.loaded()
        assert not message.ask

    with caplog.at_level(logging.DEBUG):
        asyncio.run(go())
    assert PHONE not in caplog.text and "RuntimeError" in caplog.text


def test_the_switch_is_off_by_default_and_the_phone_makes_nothing_then() -> None:
    from app.config import Settings

    assert Settings.model_fields["visit_confirm_whatsapp"].default is False
    assert inbound_routes.InboundService.__dataclass_fields__["visit_confirm"].default is False
    assert inspect.signature(run_call).parameters["visit_message"].default is None
    service: Any = SimpleNamespace(visit_confirm=False, key_ring=None, store=None)
    assert inbound_routes._visit_message_for(service, TENANT, PHONE, [1], False) is None
    service.visit_confirm = True
    assert inbound_routes._visit_message_for(service, TENANT, None, [1], False) is None, "a hidden number"
    assert inbound_routes._visit_message_for(service, TENANT, PHONE, [], False) is None, "no free times: no visit is agreed"
    assert inbound_routes._visit_message_for(service, TENANT, PHONE, [1], True) is None, "a goal call has its own goal"
    assert inbound_routes._visit_message_for(service, TENANT, PHONE, [1], False) is not None


# ---- the screens ----------------------------------------------------------------------------------------------------------------------------------
SETTING = f"/v1/tenants/{TENANT_A.id}/scheduler/settings"
VISITS = f"/v1/tenants/{TENANT_A.id}/visits"


def test_the_setting_is_part_of_the_visit_settings_only_with_the_switch_on() -> None:
    db = FakeScheduler()
    on, off = make_client(scheduler=db, visit_confirm=True)[0], make_client(scheduler=FakeScheduler())[0]
    got = on.get(SETTING, headers=auth("a_owner")).json()
    assert got["visit_confirmation_enabled"] is True and got["visit_confirmation_blocked_by"] is None
    saved = on.put(SETTING, json={**SETTINGS, "visit_confirmation_enabled": False}, headers=auth("a_owner")).json()
    assert saved["visit_confirmation_enabled"] is False and saved["visit_confirmation_blocked_by"] == "whatsapp_not_connected"
    assert on.put(SETTING, json=SETTINGS, headers=auth("a_owner")).json()["visit_confirmation_enabled"] is False, "left out: it stays"
    assert on.put(SETTING, json={**SETTINGS, "visit_confirmation_enabled": None}, headers=auth("a_owner")).status_code == 422
    # off: the answer has exactly the old fields, and the field is refused with the words of an unknown one; nothing is saved
    assert set(off.get(SETTING, headers=auth("a_owner")).json()) == {*SETTINGS, "is_default"}
    unknown = off.put(SETTING, json={**SETTINGS, "x": 1}, headers=auth("a_owner"))
    refused = off.put(SETTING, json={**SETTINGS, "visit_confirmation_enabled": True}, headers=auth("a_owner"))
    assert refused.status_code == unknown.status_code == 422
    a, b = refused.json()["error"], unknown.json()["error"]
    assert a["code"] == b["code"] and a["message"] == b["message"].replace(": x", ": visit_confirmation_enabled") and a["fields"] == ["visit_confirmation_enabled"]


def test_the_box_beside_a_booking() -> None:
    db = FakeVisits()
    on = make_client(visits=db, visit_confirm=True)[0]
    assert on.post(VISITS, json={**BOOK, "send_confirmation": False}, headers=auth("a_sales")).status_code == 200
    assert [c[2] for c in db.calls if c[0] == "visit_book_choice"] == [{"send": False}]
    db.calls.clear()
    assert on.post(VISITS, json=BOOK, headers=auth("a_sales")).status_code == 200
    assert "visit_book_choice" not in [c[0] for c in db.calls], "left out: the business's own setting"
    off_db = FakeVisits()
    off = make_client(visits=off_db)[0]
    assert off.post(VISITS, json={**BOOK, "send_confirmation": True}, headers=auth("a_sales")).status_code == 422 and off_db.calls == []


def test_the_screen_asks_before_saving() -> None:
    db = FakeVisits()
    on = make_client(visits=db, visit_confirm=True)[0]
    r = on.get(f"{VISITS}/confirmation", params={"lead_id": LEAD}, headers=auth("a_sales"))
    assert r.json() == {"will_send": False, "reason": "no_mobile", "ticked": True, "when": None}
    assert db.calls[-1][2] == {"p_tenant_id": str(TENANT_A.id), "p_lead_id": LEAD}
    assert on.get(f"{VISITS}/confirmation", headers=auth("a_sales")).status_code == 422
    assert on.get(f"{VISITS}/confirmation", params={"lead_id": LEAD, "call_id": LEAD}, headers=auth("a_sales")).status_code == 422
    assert make_client(visits=db)[0].get(f"{VISITS}/confirmation", params={"lead_id": LEAD}, headers=auth("a_sales")).status_code == 404, "off: not there"


def test_book_this_visit_from_a_call_takes_the_box_too() -> None:
    class Repo(BookRepo):
        def book_visit(self, *args: Any, send: bool | None = None) -> dict[str, Any]:
            out = super().book_visit(*args)
            self.booked[-1]["send"] = send
            return out

    repo = Repo()
    c = calls_client(repo)
    body = {"date": "2026-11-03", "slot_start": "18:00"}
    assert c.post(f"{URL}/{ASKED_ID}/book-visit", json={**body, "send_confirmation": False}, headers=auth("a_owner")).status_code == 422 and repo.booked == [], "off: refused"
    c.app.state.runtime = replace(c.app.state.runtime, visit_confirm=True)
    assert c.post(f"{URL}/{ASKED_ID}/book-visit", json={**body, "send_confirmation": False}, headers=auth("a_owner")).status_code == 200
    assert repo.booked[-1]["send"] is False
