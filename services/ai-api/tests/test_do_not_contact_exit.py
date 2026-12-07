"""Do-Not-Call at the exit and at the doors (migration 20261231997875). Before EVERY call and message the number's own keys are asked of the list: `clear` lets it through, `listed` and `unknown` (we could not ask)
do not (fail closed). The doors that make a person (live developer intake, CRM pull, the assistant's new person) hand the keys on. The database rules are pgTAP 349."""

# ruff: noqa: E501

from __future__ import annotations

import uuid
from types import SimpleNamespace
from typing import Any, cast

import pytest

from app.developer_api.service import DeveloperApi
from app.outbox.adapter import SendResult
from app.outbox.service import dispatch_due
from app.suppression.exit_check import exit_check
from app.tasks.service import TasksService
from app.telephony.plivo_outbound import OutboundRefused
from tests.fakes import make_client
from tests.suppression_fakes import RING, ROTATED, FakeSuppression
from tests.test_da_developer_api import WORKER, post_lead
from tests.test_developer_live import LiveRepo, enable, live_body, live_key, ready
from tests.test_pl_inbound import OWNER
from tests.test_pl_outbound import TENANT, placer
from tests.test_whatsapp_units import OneClaim, Scripted, item

PHONE = "+919876500001"


def listed_repo(answer: Any) -> FakeSuppression:
    repo = FakeSuppression()
    repo.listed = answer
    return repo


# ------------------------------------------------------------------------------------------------ the one question
def test_the_check_asks_with_every_key_version_of_the_number_and_answers_three_ways() -> None:
    repo = listed_repo(True)
    assert exit_check(repo, ROTATED)("tok", TENANT, PHONE) == "listed"
    assert repo.asked[-1][2] == [ROTATED.key_for("phone", PHONE), ROTATED.previous_key_for("phone", PHONE)]
    assert exit_check(listed_repo(False), RING)("tok", TENANT, PHONE) == "clear"


@pytest.mark.parametrize("case", ["no_ring", "no_repo", "bad_number", "database_down", "odd_answer"])
def test_when_the_list_cannot_be_asked_the_answer_is_unknown_never_clear(case: str) -> None:
    repo: Any = listed_repo(False)
    ring: Any = RING
    number = PHONE
    if case == "no_ring":
        ring = None
    if case == "no_repo":
        repo = None
    if case == "bad_number":
        number = "no digits"
    if case == "database_down":
        repo.listed = RuntimeError("down")
    if case == "odd_answer":
        repo.listed = {"listed": False}
    assert exit_check(repo, ring)("tok", TENANT, number) == "unknown"


# ------------------------------------------------------------------------------------------------ calls
def test_a_listed_number_is_not_dialled_even_when_it_is_on_the_sandbox_list() -> None:
    out, repo, api = placer(do_not_contact=lambda token, tenant, number: "listed")
    with pytest.raises(OutboundRefused) as refused:
        out.place("tok", TENANT, OWNER, approval_kind="owner_test")
    assert refused.value.reason == "suppressed" and api.placed == []
    assert [row["refuse_reason"] for row in repo.rows.values()] == ["suppressed"], "the refusal is recorded"


@pytest.mark.parametrize("check", [lambda token, tenant, number: "unknown", None])
def test_nothing_is_dialled_when_the_list_cannot_be_asked(check: Any) -> None:
    out, repo, api = placer(do_not_contact=check)
    with pytest.raises(OutboundRefused) as refused:
        out.place("tok", TENANT, OWNER, approval_kind="owner_test")
    assert refused.value.reason == "dnd_unknown" and api.placed == []


def test_a_clear_number_is_asked_with_the_callers_token_and_dialled() -> None:
    asked: list[tuple[str, uuid.UUID, str]] = []
    def clear(token: str, tenant: uuid.UUID, number: str) -> str:
        asked.append((token, tenant, number))
        return "clear"

    out, _, api = placer(do_not_contact=clear)
    out.place("tok", TENANT, OWNER, approval_kind="owner_test")
    assert asked == [("tok", TENANT, OWNER)] and len(api.placed) == 1


# ------------------------------------------------------------------------------------------------ messages
@pytest.mark.parametrize("check", [lambda token, tenant, number: "listed", lambda token, tenant, number: "unknown", None])
def test_a_message_is_not_sent_to_a_listed_number_or_when_the_list_cannot_be_asked(check: Any) -> None:
    adapter, port = Scripted(SendResult(True, "wamid.NO")), OneClaim(item(1))
    out = dispatch_due(port, adapter, "tok", uuid.uuid4(), do_not_contact=check)
    assert (out.sent, out.failed, out.retry_later) == (0, 0, 1) and adapter.seen == [] and port.marks == [], "not sent and not marked: the next claim re-checks the person, now marked"


def test_a_message_to_a_clear_number_is_sent() -> None:
    adapter = Scripted(SendResult(True, "wamid.OK"))
    out = dispatch_due(OneClaim(item(1)), adapter, "tok", uuid.uuid4(), do_not_contact=lambda token, tenant, number: "clear")
    assert out.sent == 1 and len(adapter.seen) == 1


# ------------------------------------------------------------------------------------------------ the doors: live developer intake
def test_the_live_intake_computes_the_keys_itself_and_a_client_cannot_send_its_own() -> None:
    client, made, secret = ready()
    repo: Any = made
    seen: list[dict[str, Any]] = []
    real = repo.live_lead_create

    def spy(worker: str, key_hash: str, idem_key: str, body_sha: str, lead: dict[str, Any]) -> dict[str, Any]:
        seen.append(lead)
        out: dict[str, Any] = real(worker, key_hash, idem_key, body_sha, lead)
        return out

    repo.live_lead_create = spy
    assert post_lead(client, secret, live_body()).status_code == 201
    assert seen[-1]["keys"] == {"version": 1, "phone": RING.key_for("phone", "+919800000001")}
    for forged in ({"keys": {"version": 1, "phone": "0" * 64}}, {"also": {"phone": ["0" * 64]}}):
        refused = post_lead(client, secret, live_body(**forged), idem="forged")
        assert refused.status_code == 422 and refused.json()["error"]["code"] == "invalid_lead"
    assert len(seen) == 1, "a forged key never reaches the database"


def test_a_listed_number_is_refused_in_plain_words_and_nothing_is_called_callable() -> None:
    client, made, secret = ready()
    repo: Any = made
    repo.live_lead_create = lambda worker, key_hash, idem_key, body_sha, lead: {"status": "blocked", "reason": "opted_out"}
    got = post_lead(client, secret, live_body())
    assert got.status_code == 409 and got.json()["error"]["code"] == "do_not_contact" and "callable" not in got.json()
    assert repo.log[-1]["action"] == "lead_not_callable" and repo.log[-1]["gate"] == "do_not_contact"


def test_without_a_key_ring_the_live_intake_takes_nothing() -> None:
    repo = LiveRepo()
    api = DeveloperApi(cast(Any, repo), SimpleNamespace(token=lambda: WORKER), live=True, hash_key=b"k" * 32)
    client, _ = make_client(developer_api=api)
    enable(client)
    secret = live_key(client)["secret"]
    got = post_lead(client, secret, live_body())
    assert got.status_code == 503 and got.json()["error"]["code"] == "live_leads_unavailable" and repo.live_leads == {}


# ------------------------------------------------------------------------------------------------ the doors: the assistant's new person
def test_a_person_the_owner_names_is_keyed_at_once_and_a_failure_to_key_does_not_lose_the_person() -> None:
    contact = uuid.uuid4()
    saved: list[tuple[str, uuid.UUID, str]] = []
    repo = SimpleNamespace(person_save=lambda token, tenant, name, phone: {"contact_id": str(contact), "created": True})
    assert TasksService(cast(Any, repo), record_keys=lambda token, cid, phone: saved.append((token, cid, phone)))._saver("tok", TENANT)("Ravi", PHONE) == ""
    assert saved == [("tok", contact, PHONE)]

    def broken(token: str, cid: uuid.UUID, phone: str) -> None:
        raise RuntimeError("down")

    assert TasksService(cast(Any, repo), record_keys=broken)._saver("tok", TENANT)("Ravi", PHONE) == "", "saved all the same: the call and the send ask the list themselves"
