# ruff: noqa: E501, S608
"""Automatic WhatsApp replies end to end on the real stack (28 Dec 2026, before AUTO-REPLY-ON): the REAL runner (app.autoreply.runner.AutoReplyRunner) with the REAL PostgREST
repository and the worker's OWN registered account, against the real database functions; only the model is replaced by a SCRIPTED drafter that also returns bad answers (an
amount, a promise, an empty text, a wrong language), so the database's own holds are seen. Nothing leaves the stack: there is no channel here, a reply only becomes an
outbox row. Made-up customers, +00 numbers.

Not here, and where they are proved: STOP ends a waiting reply (test_outbox_api.py::test_after_stop_nothing_more_goes_and_what_waited_is_blocked_at_once: the database
blocks what waited the moment a contact is stopped); a visit request is answered by fixed code and confirms no visit by itself (test_scheduler_api.py visit tests and
test_visit_words.py: a visit is confirmed only by the Owner or by the customer's own number choice)."""

from __future__ import annotations

import hashlib
import uuid
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import operator_sql
import pytest
from conftest import Stack
from connect_support import Shop, plus00, shop_for

from app.autoreply.drafter import Draft
from app.autoreply.repository import PostgrestAutoReplyRepository
from app.autoreply.runner import AutoReplyRunner
from app.scheduler.session import PrincipalSession

NOW = datetime.now(UTC)
SINCE = NOW - timedelta(minutes=30)


@dataclass
class Script:
    """The model, scripted: what it answers for a customer's words, and every context it was asked with (a message from before SINCE must never reach it)."""
    answers: dict[str, Draft] = field(default_factory=dict)
    asked: list[str] = field(default_factory=list)

    def draft(self, context: dict[str, Any]) -> Draft | None:
        text = str(context.get("text") or "")
        self.asked.append(text)
        return self.answers.get(text)


def d(text: str, language: str = "en", *, confidence: float = 0.9, wants_person: bool = False, promises: bool = False) -> Draft:
    return Draft(text=text, language=language, gloss_en=text if language == "en" else "(gloss)", confidence=confidence, wants_person=wants_person, promises=promises)  # type: ignore[arg-type]


@dataclass
class World:
    shop: Shop
    token: str
    script: Script
    runner: AutoReplyRunner
    leads: dict[str, str] = field(default_factory=dict)

    def customer(self, key: str) -> str:
        cid, lid = str(uuid.uuid4()), str(uuid.uuid4())
        company = operator_sql.sql(f"select id from public.companies where tenant_id = '{self.shop.tenant}' limit 1") or str(uuid.uuid4())
        if not operator_sql.sql(f"select id from public.companies where id = '{company}'"):
            operator_sql.sql(f"insert into public.companies (id, tenant_id, name) values ('{company}', '{self.shop.tenant}', 'Walk-in customers')")
        operator_sql.sql(f"insert into public.contacts (id, tenant_id, company_id, full_name, phone) values ('{cid}', '{self.shop.tenant}', '{company}', 'Customer {key}', '{plus00()}')")
        operator_sql.sql(f"insert into public.leads (id, tenant_id, company_id, contact_id) values ('{lid}', '{self.shop.tenant}', '{company}', '{cid}')")
        # the contact's do-not-contact key (fail closed: a contact without a key for the channel gets nothing), recorded by the Owner as the app does
        r = httpx.post(f"{self.shop.stack.rest}/rpc/record_contact_keys", headers=self.shop.stack.headers(self.shop.owner.token),
                       json={"p_contact_id": cid, "p_keys": {"version": 1, "phone": hashlib.sha256(cid.encode()).hexdigest()}, "p_also": {}}, timeout=60)
        assert r.status_code == 200, r.text
        self.leads[key] = lid
        return lid

    def says(self, key: str, body: str, at: datetime) -> str:
        eid = str(uuid.uuid4())
        lid = self.leads.get(key) or self.customer(key)
        operator_sql.sql(
            f"insert into public.enquiries (id, tenant_id, lead_id, channel, received_at, body, body_sha256) "
            f"values ('{eid}', '{self.shop.tenant}', '{lid}', 'whatsapp', timestamptz '{at.isoformat()}', $t${body}$t$, repeat('a', 64))"
        )
        return eid

    def done(self, eid: str) -> str:
        return operator_sql.sql(f"select coalesce(result, '') || '|' || coalesce(note, '') from workspace.auto_reply_done where enquiry_id = '{eid}'")

    def replies(self, key: str) -> list[str]:
        rows = operator_sql.sql(f"select status || '/' || reason from public.outbox_messages where lead_id = '{self.leads[key]}' and source = 'assistant' order by created_at")
        return [r for r in rows.splitlines() if r]


@pytest.fixture(scope="module")
def world(stack: Stack, signup: Any) -> Iterator[World]:
    with shop_for(stack, signup, "reply") as shop:
        operator_sql.sql("update public.platform_flags set enabled = true where key = 'outbox_enabled'")
        operator_sql.sql(f"select app.operator_enable_assistant((select slug from public.tenants where id = '{shop.tenant}'))")
        operator_sql.sql(f"insert into workspace.auto_reply (workspace_id, enabled) values ('{shop.tenant}', true) on conflict (workspace_id) do update set enabled = true")
        r = shop.api("PUT", "/outbox/settings", json={"auto_send_enabled": True, "per_customer_daily_limit": 5})
        assert r.status_code == 200, r.text
        assert shop.scheduler is not None
        token = PrincipalSession(f"{stack.url}/auth/v1", stack.anon_key, shop.scheduler.email, shop.scheduler.password).token()
        script = Script()
        runner = AutoReplyRunner(PostgrestAutoReplyRepository(f"{stack.url}/rest/v1", stack.anon_key), script, since=SINCE)
        yield World(shop, token, script, runner)


@pytest.fixture(scope="module")
def ran(world: World) -> dict[str, str]:
    w, s, at = world, world.script.answers, NOW - timedelta(minutes=5)
    e: dict[str, str] = {}
    # ordinary questions, four languages: answered by themselves
    for key, body, reply, lang in (("en", "Are you open today?", "Yes, we are open today until 8 pm.", "en"),
                                   ("te", "ఈ రోజు షాప్ తెరిచి ఉందా?", "అవునండీ, ఈ రోజు రాత్రి 8 గంటల వరకు తెరిచి ఉంది.", "te"),
                                   ("hi", "क्या आज दुकान खुली है?", "जी हाँ, आज रात 8 बजे तक खुली है।", "hi"),
                                   ("kn", "ಇವತ್ತು ಅಂಗಡಿ ತೆರೆದಿದೆಯಾ?", "ಹೌದು, ಇವತ್ತು ರಾತ್ರಿ 8 ಗಂಟೆವರೆಗೆ ತೆರೆದಿದೆ.", "kn")):
        s[body] = d(reply, lang)
        e[key] = w.says(key, body, at)
    # from before the switch-on moment: left for the owner, the model is never asked
    s["Do you have cotton sarees?"] = d("Yes, we do.")
    e["before"] = w.says("before", "Do you have cotton sarees?", SINCE - timedelta(minutes=10))
    # "call me" and a complaint: held for a person
    s["Please call me"] = d("Sure, the owner will call you.", wants_person=True)
    e["callme"] = w.says("callme", "Please call me", at)
    s["The saree I bought is torn, I want a refund"] = d("We are sorry, the owner will look into it.")
    e["complaint"] = w.says("complaint", "The saree I bought is torn, I want a refund", at)
    # bad answers of the model: an amount, a promise, an empty text, a wrong language
    s["Do you have silk sarees?"] = d("Yes, silk sarees are Rs 12,000.")
    e["amount"] = w.says("amount", "Do you have silk sarees?", at)
    s["Can you keep one for me?"] = d("Yes, we promise to keep it reserved for you.", promises=True)
    e["promise"] = w.says("promise", "Can you keep one for me?", at)
    s["Hello"] = d("")
    e["empty"] = w.says("empty", "Hello", at)
    s["Which colours do you have?"] = d("We have red and green.", "fr")
    e["language"] = w.says("language", "Which colours do you have?", at)
    # a person not yet confirmed as a customer ("Is this a customer?"): nothing
    s["Is the shop open on Sunday?"] = d("Yes, on Sunday too.")
    e["ask"] = w.says("ask", "Is the shop open on Sunday?", at)
    operator_sql.sql(f"insert into workspace.customer_checks (tenant_id, contact_id, state) select tenant_id, contact_id, 'ask' from public.leads where id = '{w.leads['ask']}'")
    # someone of the shop answered from the shop's phone 3 hours ago: nothing
    s["Thank you, see you soon"] = d("You are welcome!")
    e["phone"] = w.says("phone", "Thank you, see you soon", at)
    operator_sql.sql(f"insert into integrations.wa_phone_messages (tenant_id, lead_id, contact_id, phone_hmac, wamid, kind, body, sent_at) "
                     f"select tenant_id, id, contact_id, repeat('b', 64), 'wamid.test.phone.{uuid.uuid4().hex[:8]}', 'text', 'Okay, come tomorrow', timestamptz '{(at - timedelta(hours=3)).isoformat()}' "
                     f"from public.leads where id = '{w.leads['phone']}'")
    # the same words twice, a moment apart: one reply
    s["Do you deliver?"] = d("Yes, we deliver within the city.")
    e["twice_1"] = w.says("twice", "Do you deliver?", at - timedelta(seconds=40))
    e["twice_2"] = w.says("twice", "Do you deliver?", at)
    for _ in range(6):   # the runner takes 5 per pass
        w.runner.run(w.token)
    return e


@pytest.mark.parametrize("key", ["en", "te", "hi", "kn"])
def test_an_ordinary_question_is_answered_by_itself_in_its_language(world: World, ran: dict[str, str], key: str) -> None:
    assert world.replies(key) == ["queued/auto_allowed"], (key, world.replies(key), world.done(ran[key]))


def test_a_message_from_before_the_switch_on_is_left_and_the_model_never_sees_it(world: World, ran: dict[str, str]) -> None:
    assert world.replies("before") == []
    assert world.done(ran["before"]).startswith("skipped|from before the replies were switched on")
    assert "Do you have cotton sarees?" not in world.script.asked


def test_call_me_and_a_complaint_wait_for_a_person(world: World, ran: dict[str, str]) -> None:
    assert [r.split("/")[0] for r in world.replies("callme")] == ["needs_approval"], world.replies("callme")
    assert [r.split("/")[0] for r in world.replies("complaint")] == ["needs_approval"], world.replies("complaint")


def test_the_models_bad_answers_are_held_or_dropped_by_the_database(world: World, ran: dict[str, str]) -> None:
    assert world.replies("amount") == ["needs_approval/money"], world.replies("amount")
    assert [r.split("/")[0] for r in world.replies("promise")] == ["needs_approval"], world.replies("promise")
    assert world.replies("empty") == [] and world.done(ran["empty"]).startswith("skipped"), world.done(ran["empty"])
    assert world.replies("language") == [], world.replies("language")   # refused by the database (a language it does not know): never an outbox row


def _keyed(world: World, key: str) -> bool:
    return operator_sql.sql(f"select count(*) from suppression.contact_keys k join public.leads l on l.contact_id = k.contact_id where l.id = '{world.leads[key]}'") == "1"


def test_a_person_not_yet_confirmed_as_a_customer_gets_nothing(world: World, ran: dict[str, str]) -> None:
    """For the RIGHT reason: the contact has its key (so "no key" is not why), and the message was never even offered (no done row: the pending list leaves it out)."""
    assert _keyed(world, "ask")
    assert world.replies("ask") == [] and world.done(ran["ask"]) == "" and "Is the shop open on Sunday?" not in world.script.asked


def test_a_chat_answered_from_the_shops_phone_within_4_hours_gets_nothing(world: World, ran: dict[str, str]) -> None:
    """For the RIGHT reason: keyed, and never offered (no done row)."""
    assert _keyed(world, "phone")
    assert world.replies("phone") == [] and world.done(ran["phone"]) == "" and "Thank you, see you soon" not in world.script.asked


def test_the_same_words_twice_get_one_reply(world: World, ran: dict[str, str]) -> None:
    assert world.replies("twice") == ["queued/auto_allowed"], world.replies("twice")
