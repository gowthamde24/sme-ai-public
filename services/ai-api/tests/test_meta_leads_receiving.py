"""Connect with Facebook, receiving (docs/contracts/meta-lead-ads.md pieces 2 and 6; D1 D2 D3 D4 D5): the one signed webhook, routing by Page id with no way into another business, ids kept before the
200, 1,000 in one delivery, retries, the consent evidence, speed to lead, the worker. Fakes only: no network, no database."""

# ruff: noqa: E501

from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import logging
import threading
from typing import Any

import pytest

from app.hardening.ratelimit import public_rule
from app.lead_sources.meta import MetaError
from app.lead_sources.meta_graph import MetaPageAccess
from app.lead_sources.meta_inbox import FORM_RETRIES, leads_of
from app.lead_sources.service import LeadSourcesService
from app.scheduler.worker import Worker
from tests.dr_sources_fakes import FakeLeadSourcesRepository, Receiver
from tests.fakes import TENANT_A, TENANT_B, make_client
from tests.meta_leads_fakes import APP_SECRET, BASE, VERIFY, WORKER, InboxRepo, World

HOOK = "/v1/webhooks/meta-leads"
PAGE_A, PAGE_B = "100000000000001", "200000000000002"
FORM_A = "700000000000001"
WORDS = {"legal_content": {"custom_disclaimer": {"title": "Contact consent", "body": {"text": "We reply to your enquiry. We may call you about offers."},
                                                 "checkboxes": [{"key": "calls", "text": "Yes, you may call or WhatsApp me about my enquiry."}, {"key": "offers", "text": "Send me offers."}]}}}


def graph_lead(name: str, phone: str, form: str | None = None, ticks: list[tuple[str, str]] | None = None) -> dict[str, Any]:
    body: dict[str, Any] = {"field_data": [{"name": "full_name", "values": [name]}, {"name": "phone_number", "values": [phone]}]}
    if form is not None:
        body["form_id"] = form
    if ticks is not None:
        body["custom_disclaimer_responses"] = [{"checkbox_key": k, "is_checked": v} for k, v in ticks]
    return body


class Setup:
    """Two businesses, each with its own Page and token, through the real service."""

    def __init__(self, *, two: bool = True) -> None:
        self.repo = InboxRepo()
        self.world = World(self.repo)
        self.service = LeadSourcesService(FakeLeadSourcesRepository(), receiver=Receiver(), public_base_url=BASE)
        self.ran = 0
        self.service._first_touch = self._arrived   # type: ignore[method-assign]  # noqa: SLF001
        self.service.attach_meta_leads(self.world.service)
        assert self.world.service.inbox is not None
        self.inbox = self.world.service.inbox
        self.kicked: list[Any] = []
        self.inbox.spawn = self.kicked.append   # the pass at arrival is run by the test, when it says
        self.client, _ = make_client(lead_sources=self.service)
        self.world.graph.my_pages = [MetaPageAccess(PAGE_A, "Invented Page A", "token-of-page-a", frozenset({"ADVERTISE"}))]
        self.world.connect_page(TENANT_A.id, page_id=PAGE_A)
        if two:
            self.world.graph.my_pages = [MetaPageAccess(PAGE_B, "Invented Page B", "token-of-page-b", frozenset({"ADVERTISE"}))]
            self.world.connect_page(TENANT_B.id, page_id=PAGE_B)
            self.world.graph.my_pages = [MetaPageAccess(PAGE_A, "Invented Page A", "token-of-page-a", frozenset({"ADVERTISE"})), MetaPageAccess(PAGE_B, "Invented Page B", "token-of-page-b", frozenset({"ADVERTISE"}))]
        self.world.graph.add_form(PAGE_A, FORM_A, WORDS)

    def _arrived(self) -> None:
        self.ran += 1

    def post(self, payload: object, *, secret: str = APP_SECRET, signature: str | None = None) -> Any:
        raw = json.dumps(payload).encode()
        sig = signature if signature is not None else "sha256=" + hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest()
        return self.client.post(HOOK, content=raw, headers={"X-Hub-Signature-256": sig, "content-type": "application/json"})

    def drain(self) -> None:
        while self.kicked:
            self.kicked.pop(0)()


def delivery(*pages: tuple[str, list[str]], form: str | None = None) -> dict[str, Any]:
    return {"object": "page", "entry": [{"id": page, "time": 1, "changes": [{"field": "leadgen", "value": {"leadgen_id": lead, "page_id": page, **({"form_id": form} if form else {})}} for lead in leads]} for page, leads in pages]}


# ============================================================================ the handshake and the signature
def test_metas_handshake_needs_the_lead_ads_verify_token() -> None:
    s = Setup(two=False)
    ok = s.client.get(HOOK, params={"hub.mode": "subscribe", "hub.verify_token": VERIFY, "hub.challenge": "12345"})
    assert ok.status_code == 200 and ok.text == "12345" and ok.headers["content-type"].startswith("text/plain")
    for params in ({"hub.mode": "subscribe", "hub.verify_token": "wrong", "hub.challenge": "1"}, {"hub.mode": "other", "hub.verify_token": VERIFY, "hub.challenge": "1"}, {}):
        assert s.client.get(HOOK, params=params).status_code == 403


def test_only_this_apps_signature_over_the_exact_bytes_is_accepted() -> None:
    s = Setup(two=False)
    for bad in ({"secret": "the-whatsapp-apps-secret"}, {"signature": ""}, {"signature": "sha256=00"}, {"signature": "sha1=abc"}):
        assert s.post(delivery((PAGE_A, ["1"])), **bad).status_code == 401
    raw = json.dumps(delivery((PAGE_A, ["1"]))).encode()
    sig = "sha256=" + hmac.new(APP_SECRET.encode(), raw, hashlib.sha256).hexdigest()
    assert s.client.post(HOOK, content=raw + b" ", headers={"X-Hub-Signature-256": sig}).status_code == 401
    assert s.client.post(HOOK, content=b"not json", headers={"X-Hub-Signature-256": "sha256=00"}).status_code == 401, "the signature is checked first"
    assert s.repo.inbox == [] and "receive" not in s.repo.calls


def test_the_flag_off_there_is_no_webhook() -> None:
    client, _ = make_client(lead_sources=LeadSourcesService(FakeLeadSourcesRepository(), receiver=Receiver()))
    assert client.get(HOOK, params={"hub.mode": "subscribe", "hub.verify_token": VERIFY}).status_code == 404 and client.post(HOOK, json={}).status_code == 404


def test_the_webhook_has_its_own_rate_rule() -> None:
    rule = public_rule(HOOK)
    assert rule is not None and rule.name == "meta_leads_webhook" and rule.limit >= 1200
    assert public_rule("/v1/webhooks/razorpay").name == "webhooks"  # type: ignore[union-attr]


def test_a_delivery_over_the_size_limit_is_refused_not_cut() -> None:
    s = Setup(two=False)
    assert s.client.post(HOOK, content=b"x" * (1_048_576 + 1)).status_code == 413


# ============================================================================ reading a delivery and routing it
def test_a_delivery_is_read_page_by_page_and_a_change_that_names_another_page_is_left_out() -> None:
    payload = {"object": "page", "entry": [
        {"id": PAGE_A, "changes": [{"field": "leadgen", "value": {"leadgen_id": 11, "page_id": int(PAGE_A), "form_id": "9"}}, {"field": "leadgen", "value": {"leadgen_id": "12"}},
                                   {"field": "leadgen", "value": {"leadgen_id": "13", "page_id": PAGE_B}}, {"field": "leadgen", "value": {"leadgen_id": "14", "page_id": True}},
                                   {"field": "feed", "value": {"leadgen_id": "15"}}, {"field": "leadgen", "value": {"leadgen_id": "not-digits"}}, {"field": "leadgen", "value": {"leadgen_id": True}}, "junk"]},
        {"changes": [{"field": "leadgen", "value": {"leadgen_id": "16", "page_id": PAGE_A}}]}, "junk"]}
    assert leads_of(payload) == [{"page_id": PAGE_A, "leadgen_id": "11", "form_id": "9"}, {"page_id": PAGE_A, "leadgen_id": "12", "form_id": None}]
    others: list[Any] = [None, [], {"object": "instagram", "entry": []}, {"entry": payload["entry"]}, {"object": "page", "entry": "x"}]
    for other in others:
        assert leads_of(other) == []


def test_every_page_of_one_delivery_goes_to_its_own_business_and_nowhere_else() -> None:
    s = Setup()
    s.world.graph.add_lead(PAGE_A, "1001", graph_lead("Asha Test", "+00 90000 01001"))
    s.world.graph.add_lead(PAGE_B, "2001", graph_lead("Bela Test", "+00 90000 02001"))
    assert s.post(delivery((PAGE_A, ["1001"]), (PAGE_B, ["2001"]), ("999000000000009", ["9001"]))).json() == {"ok": True}
    s.drain()
    assert sorted((str(t), r["external_id"], r["name"]) for t, r in s.repo.applied) == sorted([(str(TENANT_A.id), "1001", "Asha Test"), (str(TENANT_B.id), "2001", "Bela Test")])
    assert [i["leadgen_id"] for i in s.repo.inbox] == ["1001", "2001"], "a Page nobody holds is stored for nobody"


def test_a_lead_announced_under_the_wrong_page_is_never_read_with_another_pages_token() -> None:
    s = Setup()
    s.world.graph.add_lead(PAGE_B, "2002", graph_lead("Bela Test", "+00 90000 02002"))
    s.post(delivery((PAGE_A, ["2002"])))   # a lead of Page B announced as Page A's
    s.drain()
    assert s.repo.applied == [], "Meta refuses Page A's token for Page B's lead"


def test_a_disconnected_page_receives_nothing() -> None:
    s = Setup()
    s.repo.rows[TENANT_B.id].update(status="disconnected", page_id=None)
    s.post(delivery((PAGE_B, ["2003"])))
    assert s.repo.inbox == [] and s.kicked == []


def test_a_thousand_leads_in_one_delivery_are_all_kept() -> None:
    s = Setup(two=False)
    ids = [str(5_000_000 + n) for n in range(1000)]
    assert s.post(delivery((PAGE_A, ids))).status_code == 200
    assert [i["leadgen_id"] for i in s.repo.inbox] == ids
    s.post(delivery((PAGE_A, [str(6_000_000 + n) for n in range(2500)])))
    assert len(s.repo.inbox) == 3500 and s.repo.received == [1000, 1000, 1000, 500], "more than one call's worth is stored in parts, none dropped"


def test_the_same_lead_twice_is_kept_once() -> None:
    s = Setup(two=False)
    s.world.graph.add_lead(PAGE_A, "1002", graph_lead("Asha Test", "+00 90000 01002"))
    s.post(delivery((PAGE_A, ["1002", "1002"])))
    s.drain()
    s.post(delivery((PAGE_A, ["1002"])))
    s.drain()
    assert len(s.repo.inbox) == 1 and len(s.repo.applied) == 1


# ============================================================================ stored before the answer, off the event loop
def test_nothing_is_fetched_before_the_answer_and_the_fetch_starts_at_once() -> None:
    s = Setup(two=False)
    s.world.graph.add_lead(PAGE_A, "1003", graph_lead("Asha Test", "+00 90000 01003"))
    before = s.world.graph.calls.count("lead")
    assert s.post(delivery((PAGE_A, ["1003"]))).status_code == 200
    assert s.world.graph.calls.count("lead") == before and s.repo.inbox[0]["status"] == "waiting" and len(s.kicked) == 1, "kept and answered; the fetch is another thread's"
    s.drain()
    assert s.repo.inbox[0]["status"] == "done" and s.ran == 1, "speed to lead: the rules run as soon as it is stored"


def test_ids_that_cannot_be_kept_answer_an_error_so_meta_sends_them_again() -> None:
    s = Setup(two=False)
    s.repo.broken.add("receive")
    r = s.post(delivery((PAGE_A, ["1004"])))
    assert r.status_code == 503 and r.json()["error"]["code"] == "meta_receiving_unavailable" and s.kicked == []


def test_the_database_work_does_not_run_on_the_event_loop() -> None:
    s = Setup(two=False)
    seen: list[bool] = []
    original = s.repo.receive

    def receive(token: str, leads: Any) -> Any:
        try:
            asyncio.get_running_loop()
            seen.append(True)
        except RuntimeError:
            seen.append(False)
        return original(token, leads)

    s.repo.receive = receive  # type: ignore[method-assign, assignment]
    s.post(delivery((PAGE_A, ["1005"])))
    assert seen == [False]


def test_the_pass_at_arrival_is_one_at_a_time_and_looks_again_for_what_came_during_it() -> None:
    s = Setup(two=False)
    for n in ("1006", "1007"):
        s.world.graph.add_lead(PAGE_A, n, graph_lead("Asha Test", f"+00 90000 0{n}"))
    s.post(delivery((PAGE_A, ["1006"])))
    s.post(delivery((PAGE_A, ["1007"])))
    assert len(s.kicked) == 1
    s.drain()
    assert [i["status"] for i in s.repo.inbox] == ["done", "done"]
    s.post(delivery((PAGE_A, ["1006"])))
    assert len(s.kicked) == 1, "a later delivery starts a new pass"


def test_the_default_pass_runs_in_its_own_thread() -> None:
    s = Setup(two=False)
    from app.lead_sources.meta_inbox import _thread

    done = threading.Event()
    names: list[str] = []
    def note() -> None:
        names.append(threading.current_thread().name)
        done.set()

    _thread(note)
    assert done.wait(5) and names == ["meta-leads"] and s.inbox is not None


# ============================================================================ failures are retried, never lost
@pytest.mark.parametrize("reason", ["unreachable", "refused"])
def test_a_lead_that_cannot_be_fetched_is_tried_again_and_at_last_shown_as_failed(reason: str) -> None:
    s = Setup(two=False)
    s.world.graph.add_lead(PAGE_A, "1008", graph_lead("Asha Test", "+00 90000 01008"))
    s.world.graph.fail["lead"] = MetaError(reason)
    assert s.post(delivery((PAGE_A, ["1008"]))).status_code == 200
    s.drain()
    assert (s.repo.inbox[0]["status"], s.repo.inbox[0]["attempts"], s.repo.inbox[0]["reason"]) == ("waiting", 1, reason)
    for _ in range(11):
        s.repo.due_again()
        s.world.service.run(WORKER)
    assert (s.repo.inbox[0]["status"], s.repo.inbox[0]["attempts"]) == ("failed", 12) and s.repo.applied == []


def test_a_lead_that_failed_once_arrives_on_the_workers_next_try() -> None:
    s = Setup(two=False)
    s.world.graph.add_lead(PAGE_A, "1009", graph_lead("Asha Test", "+00 90000 01009"))
    s.world.graph.fail["lead"] = MetaError("unreachable")
    s.post(delivery((PAGE_A, ["1009"])))
    s.drain()
    del s.world.graph.fail["lead"]
    s.repo.due_again()
    s.world.service.run(WORKER)
    assert s.repo.inbox[0]["status"] == "done" and len(s.repo.applied) == 1


@pytest.mark.parametrize("reason", ["token", "permission"])
def test_a_dead_connection_asks_for_the_owner_and_keeps_the_lead_without_counting_a_try(reason: str) -> None:
    s = Setup()
    s.world.graph.fail["lead"] = MetaError(reason)
    s.post(delivery((PAGE_A, ["1010"])))
    s.drain()
    assert (s.repo.rows[TENANT_A.id]["status"], s.repo.rows[TENANT_A.id]["problem"]) == ("needs_attention", reason)
    assert (s.repo.inbox[0]["status"], s.repo.inbox[0]["attempts"], s.repo.inbox[0]["wait"]) == ("waiting", 0, 3600)
    assert s.repo.rows[TENANT_B.id]["status"] == "connected", "the other business is not touched"


def test_metas_slow_down_waits_without_counting_a_try() -> None:
    s = Setup(two=False)
    s.world.graph.fail["lead"] = MetaError("rate")
    s.post(delivery((PAGE_A, ["1011"])))
    s.drain()
    assert (s.repo.inbox[0]["attempts"], s.repo.inbox[0]["reason"], s.repo.inbox[0]["wait"]) == (0, "rate", 300) and s.repo.rows[TENANT_A.id]["status"] == "connected"


def test_a_key_store_that_does_not_answer_waits_and_a_missing_token_asks_for_the_owner() -> None:
    s = Setup(two=False)
    s.world.store.broken.add("access")
    s.post(delivery((PAGE_A, ["1012"])))
    s.drain()
    assert s.repo.inbox[0]["reason"] == "secret_store" and s.repo.rows[TENANT_A.id]["status"] == "connected"
    s.world.store.broken.clear()
    s.world.store.secrets.clear()
    for tries in (1, 2):   # the moment between a claim and its saved token: tried again, the connection is not called broken
        s.repo.due_again()
        s.world.service.inbox.process_due(WORKER)  # type: ignore[union-attr]
        assert (s.repo.inbox[0]["reason"], s.repo.inbox[0]["attempts"], s.repo.rows[TENANT_A.id]["status"]) == ("no_token", tries, "connected")
    s.repo.due_again()
    s.world.service.inbox.process_due(WORKER)  # type: ignore[union-attr]
    assert s.repo.rows[TENANT_A.id]["problem"] == "token" and s.repo.applied == []


def test_a_lead_that_arrives_before_the_token_is_saved_comes_through_on_the_next_try() -> None:
    s = Setup(two=False)
    s.world.graph.add_lead(PAGE_A, "1018", graph_lead("Asha Test", "+00 90000 01018"))
    kept = dict(s.world.store.secrets)
    s.world.store.secrets.clear()
    s.post(delivery((PAGE_A, ["1018"])))
    s.drain()
    s.world.store.secrets.update(kept)
    s.repo.due_again()
    s.world.service.run(WORKER)
    assert s.repo.inbox[0]["status"] == "done" and s.repo.rows[TENANT_A.id]["status"] == "connected"


def test_a_lead_with_no_way_to_reach_the_person_is_dropped_and_not_retried() -> None:
    s = Setup(two=False)
    s.world.graph.add_lead(PAGE_A, "1013", {"field_data": [{"name": "full_name", "values": ["No Contact"]}]})
    s.post(delivery((PAGE_A, ["1013"])))
    s.drain()
    assert (s.repo.inbox[0]["status"], s.repo.inbox[0]["reason"]) == ("dropped", "no_contact")


def test_one_broken_lead_does_not_stop_the_others() -> None:
    s = Setup(two=False)
    s.world.graph.add_lead(PAGE_A, "1015", graph_lead("Asha Test", "+00 90000 01015"))
    s.post(delivery((PAGE_A, ["1014", "1015"])))   # Meta knows nothing of 1014
    s.drain()
    assert [i["status"] for i in s.repo.inbox] == ["waiting", "done"]


def test_a_database_fault_while_storing_leaves_the_lead_waiting() -> None:
    s = Setup(two=False)
    s.world.graph.add_lead(PAGE_A, "1016", graph_lead("Asha Test", "+00 90000 01016"))
    s.repo.broken.add("apply")
    s.post(delivery((PAGE_A, ["1016"])))
    s.drain()
    assert s.repo.inbox[0]["status"] == "waiting" and s.ran == 0


def test_an_old_lead_stored_late_starts_no_rule() -> None:
    s = Setup(two=False)
    s.world.graph.add_lead(PAGE_A, "1017", graph_lead("Asha Test", "+00 90000 01017"))
    s.post(delivery((PAGE_A, ["1017"])))
    s.repo.inbox[0]["late"] = True
    s.drain()
    assert s.repo.inbox[0]["status"] == "done" and s.ran == 0


# ============================================================================ the consent evidence travels with the lead
def one_lead(ticks: list[tuple[str, str]] | None, *, prepare: Any = None) -> tuple[Setup, dict[str, Any]]:
    s = Setup(two=False)
    s.world.graph.add_lead(PAGE_A, "1100", graph_lead("Asha Test", "+00 90000 01100", FORM_A, ticks))
    if prepare:
        prepare(s)
    s.post(delivery((PAGE_A, ["1100"]), form=FORM_A))
    s.drain()
    return s, (s.repo.applied[0][1] if s.repo.applied else {})


def test_only_the_ticked_boxs_words_travel_with_every_answer_kept() -> None:
    _, row = one_lead([("calls", "1")])
    assert row["consent"]["box_text"] == "Yes, you may call or WhatsApp me about my enquiry." and row["consent"]["ticked"] is True
    assert row["consent"]["checkboxes"] == [{"key": "calls", "ticked": True}] and "We may call you about offers." in row["consent"]["disclaimer"]
    assert "_consent" not in row and row["is_test"] is True


def test_a_ticked_box_and_an_unticked_one_grant_nothing_as_before() -> None:
    _, row = one_lead([("calls", "1"), ("offers", "0")])
    assert row["consent"]["ticked"] is False and row["consent"]["box_text"] == "Yes, you may call or WhatsApp me about my enquiry."


def test_a_ticked_lead_whose_form_cannot_be_read_for_a_moment_is_tried_again_then_stored_without_words() -> None:
    def broken(s: Setup) -> None:
        s.world.graph.fail["form"] = MetaError("unreachable")

    s, row = one_lead([("calls", "1")], prepare=broken)
    assert row == {} and (s.repo.inbox[0]["reason"], s.repo.inbox[0]["attempts"]) == ("form_unread", 1)
    for _ in range(FORM_RETRIES):
        s.repo.due_again()
        s.world.service.run(WORKER)
    stored = s.repo.applied[0][1]["consent"]
    assert stored["ticked"] is True and stored["box_text"] is None and stored["disclaimer"] is None, "the lead is not lost, and it grants nothing"


def test_a_form_meta_will_not_show_does_not_delay_the_lead() -> None:
    def refused(s: Setup) -> None:
        s.world.graph.fail["form"] = MetaError("refused")

    _, row = one_lead([("calls", "1")], prepare=refused)
    assert row["consent"]["box_text"] is None and row["consent"]["ticked"] is True


def test_a_form_is_read_once_for_its_page() -> None:
    s, _ = one_lead([("calls", "1")])
    s.world.graph.add_lead(PAGE_A, "1101", graph_lead("Bina Test", "+00 90000 01101", FORM_A, [("calls", "1")]))
    s.post(delivery((PAGE_A, ["1101"])))
    s.drain()
    assert s.world.graph.calls.count("form") == 1 and len(s.repo.applied) == 2


# ============================================================================ the worker
class _Session:
    def token(self) -> str:
        return WORKER

    def invalidate(self) -> None:
        return None


def worker_with(meta_leads: Any) -> Worker:
    return Worker(object(), object(), _Session(), meta_leads=meta_leads)  # type: ignore[arg-type]


def test_the_workers_pass_does_nothing_while_off() -> None:
    worker_with(None)._meta_leads_pass(WORKER)  # noqa: SLF001


def test_the_workers_pass_fetches_what_waits_and_a_crash_does_not_fail_the_tick() -> None:
    s = Setup(two=False)
    s.world.graph.add_lead(PAGE_A, "1200", graph_lead("Asha Test", "+00 90000 01200"))
    s.post(delivery((PAGE_A, ["1200"])))   # the pass at arrival never runs (the process restarted)
    worker_with(s.world.service)._meta_leads_pass(WORKER)  # noqa: SLF001
    assert s.repo.inbox[0]["status"] == "done"
    s.repo.claim = lambda *a: 1 / 0  # type: ignore[assignment]
    worker_with(s.world.service)._meta_leads_pass(WORKER)  # noqa: SLF001


def test_a_token_that_cannot_be_deleted_is_asked_again() -> None:
    s = Setup(two=False)
    s.repo.rows[TENANT_A.id].update(purge_token=True)
    s.world.store.broken.add("delete")
    assert s.world.service.clean_secrets(WORKER) == 0 and s.repo.rows[TENANT_A.id]["purge_token"] is True
    s.world.store.broken.clear()
    assert s.world.service.clean_secrets(WORKER) == 1 and s.repo.rows[TENANT_A.id]["purge_token"] is False and s.world.stored() == ""


# ============================================================================ nothing personal or secret in a log
def test_no_name_number_token_or_wording_reaches_a_log(caplog: pytest.LogCaptureFixture) -> None:
    s = Setup(two=False)
    s.world.graph.add_lead(PAGE_A, "1300", graph_lead("Asha Secretname", "+00 90000 01300", FORM_A, [("calls", "1")]))
    with caplog.at_level(logging.DEBUG, logger="app"):
        s.post(delivery((PAGE_A, ["1300", "1301"])))
        s.drain()
        s.post(delivery((PAGE_A, ["1302"])), secret="wrong")
    text = " ".join(r.getMessage() + json.dumps(getattr(r, "fields", {})) for r in caplog.records)
    for hidden in ("Asha", "Secretname", "90000", "token-of-page-a", APP_SECRET, VERIFY, "you may call"):
        assert hidden not in text, hidden
    assert "meta webhook: leads=2 stored=2" in text
