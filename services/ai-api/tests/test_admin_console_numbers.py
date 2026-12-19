"""Staff console numbers (app/admin/console_numbers.py, PR-12): "tell waiting businesses now" is a DRY RUN unless STAFF_STOCK_TELL_SEND is on (a sink sender proves the send; nobody real is ever
written to), and releasing a number calls VoiceLink's release_did ONCE, between the database's check and its write; a VoiceLink failure changes nothing. Fakes only, test numbers only
(+91 9000000xxx). The rules themselves are pgTAP 428."""

# ruff: noqa: E501

from __future__ import annotations

import uuid
from typing import Any

from app.admin.console_numbers import ConsoleNumbers, mask
from app.admin.plus import AdminPlusService
from app.billing.mail import Email
from app.config import Settings
from app.crm.repository import InvalidValueError
from app.telephony.voicelink_api import VoicelinkError
from tests.fakes import TENANT_A, auth, make_client

T = TENANT_A.id
TELL = f"/v1/admin/businesses/{T}/numbers/stock-tell"
RELEASE = f"/v1/admin/businesses/{T}/numbers/release"
OK = {"reason_code": "other", "reason_text": "Stock is back on the VoiceLink portal"}
REL = {"reason_code": "customer_asked", "reason_text": "The owner asked us to give it back: ticket 8810", "number": "+919000000071", "confirm": "0071"}
OWNERS = {"tenant_id": str(T), "tenant_name": "Sri Lakshmi Sarees", "emails": ["ravi@example.test", "anu@example.test"]}


class Db:
    """The console's repository: answers per function, records every call in order (shared with the fake VoiceLink so the order is visible)."""

    def __init__(self, log: list[tuple[str, Any]], fail: dict[str, Exception] | None = None) -> None:
        self.log, self.fail = log, fail or {}
        self.calls: list[tuple[str, dict[str, Any]]] = []

    def call(self, token: str, function: str, args: dict[str, Any]) -> dict[str, Any]:
        self.calls.append((function, args))
        self.log.append(("db", (function, args.get("p_dry_run"))))
        if function in self.fail:
            raise self.fail[function]
        if function == "admin_stock_alert_owners":
            return dict(OWNERS)
        if function == "admin_stock_waiting":
            return {"items": [{"tenant_id": str(T), "business_name": "Sri Lakshmi Sarees", "asked_at": "2026-12-18T09:00:00+00:00"}]}
        if function == "admin_number_of":
            return {"number": "+919000000072"}
        if function == "admin_number_release":
            return {"last4": args["p_number"][-4:], "dry_run": True} if args["p_dry_run"] else {"last4": args["p_number"][-4:], "released": True, "refunded_paise": 0}
        return {"done": True}


class Sink:
    """A sender that delivers nowhere: it only keeps what it was given."""
    name = "sink"

    def __init__(self, ok: bool = True) -> None:
        self.ok = ok
        self.sent: list[Email] = []

    def send(self, email: Email) -> bool:
        self.sent.append(email)
        return self.ok


class FakeVoicelink:
    def __init__(self, log: list[tuple[str, Any]], fail: Exception | None = None) -> None:
        self.log, self.fail = log, fail
        self.released: list[str] = []

    def release_did(self, number: str) -> bool:
        self.log.append(("voicelink", number))
        if self.fail:
            raise self.fail
        self.released.append(number)
        return True


def world(*, send: bool = False, sender: Any = None, voicelink: Any = None, fail: dict[str, Exception] | None = None, actions: bool = True, log: list[tuple[str, Any]] | None = None) -> tuple[Any, Db]:
    db = Db(log if log is not None else [], fail)
    console = ConsoleNumbers(sender, voicelink, send=send, base_url="https://app.stack19.test", today=lambda: "2026-12-19")
    client, _ = make_client(admin_plus=AdminPlusService(db), admin_actions=actions, console_numbers=console)  # type: ignore[arg-type]
    return client, db


def test_switch_off_means_the_routes_do_not_exist() -> None:
    client, db = world(actions=False)
    assert client.post(TELL, json=OK, headers=auth("a_owner")).status_code == 404
    assert client.post(RELEASE, json=REL, headers=auth("a_owner")).status_code == 404
    assert db.calls == []


def test_the_waiting_list_names_businesses_only() -> None:
    client, db = world()
    r = client.get("/v1/admin/telephony/stock/waiting", headers=auth("a_owner"))
    assert r.status_code == 200, r.text
    assert r.json() == {"items": [{"tenant_id": str(T), "business_name": "Sri Lakshmi Sarees", "asked_at": "2026-12-18T09:00:00+00:00"}]}
    assert db.calls == [("admin_stock_waiting", {})]
    off, _ = world(actions=False)
    assert off.get("/v1/admin/telephony/stock/waiting", headers=auth("a_owner")).status_code == 404


def test_the_send_switch_is_off_by_default_and_never_declared() -> None:
    assert Settings(_env_file=None).staff_stock_tell_send is False  # type: ignore[call-arg]


def test_stock_tell_is_a_dry_run_by_default_sends_nothing_and_clears_nothing() -> None:
    sink = Sink()
    client, db = world(sender=sink)
    r = client.post(TELL, json=OK, headers=auth("a_owner"))
    assert r.status_code == 200, r.text
    assert r.json() == {"dry_run": True, "would_tell": 2, "emails": ["r***@example.test", "a***@example.test"], "sent": 0}
    assert "ravi@" not in r.text and "anu@" not in r.text   # masked only
    assert sink.sent == [] and [c[0] for c in db.calls] == ["admin_stock_alert_owners"]   # nothing sent, the tick untouched


def test_with_the_switch_on_each_owner_gets_the_stock_mail_then_the_tick_clears() -> None:
    sink = Sink()
    client, db = world(send=True, sender=sink)
    r = client.post(TELL, json=OK, headers=auth("a_owner"))
    assert r.status_code == 200, r.text
    assert r.json()["dry_run"] is False and r.json()["sent"] == 2
    assert [e.to for e in sink.sent] == ["ravi@example.test", "anu@example.test"]
    assert all(e.subject == "Mobile numbers are available again" and "Sri Lakshmi Sarees" in e.body for e in sink.sent)   # the worker's own e-mail
    assert db.calls[-1] == ("admin_stock_alert_told", {"p_tenant_id": str(T), "p_reason_code": "other", "p_reason_text": OK["reason_text"]})


def test_a_failed_send_keeps_the_business_waiting() -> None:
    client, db = world(send=True, sender=Sink(ok=False))
    r = client.post(TELL, json=OK, headers=auth("a_owner"))
    assert (r.status_code, r.json()["error"]["code"]) == (502, "mail_failed")
    assert "admin_stock_alert_told" not in [c[0] for c in db.calls]


def test_no_sender_or_the_stand_in_sender_sends_nothing() -> None:
    class Fake(Sink):
        name = "fake"

    for sender in (None, Fake()):
        client, db = world(send=True, sender=sender)
        r = client.post(TELL, json=OK, headers=auth("a_owner"))
        assert (r.status_code, r.json()["error"]["code"]) == (503, "mail_unavailable")
        assert "admin_stock_alert_told" not in [c[0] for c in db.calls]


def test_release_checks_then_voicelink_once_then_the_database() -> None:
    log: list[tuple[str, Any]] = []
    vl = FakeVoicelink(log)
    client, db = world(voicelink=vl, log=log)
    r = client.post(RELEASE, json=REL, headers=auth("a_owner"))
    assert r.status_code == 200, r.text
    assert r.json() == {"last4": "0071", "released": True, "refunded_paise": 0}
    assert vl.released == ["+919000000071"]   # exactly once
    assert log == [("db", ("admin_number_release", True)), ("voicelink", "+919000000071"), ("db", ("admin_number_release", False))]
    assert db.calls[0][1] == {"p_tenant_id": str(T), "p_number": "+919000000071", "p_reason_code": "customer_asked", "p_reason_text": REL["reason_text"], "p_confirm": "0071", "p_force_word": None, "p_dry_run": True}


def test_release_by_row_id_and_with_the_force_word() -> None:
    vl = FakeVoicelink([])
    client, db = world(voicelink=vl)
    body = {k: v for k, v in REL.items() if k != "number"} | {"id": str(uuid.UUID(int=3)), "confirm": "0072", "force_word": "RELEASE-ACTIVE"}
    assert client.post(RELEASE, json=body, headers=auth("a_owner")).status_code == 200
    assert db.calls[0] == ("admin_number_of", {"p_tenant_id": str(T), "p_id": str(uuid.UUID(int=3))})
    assert vl.released == ["+919000000072"] and db.calls[1][1]["p_force_word"] == "RELEASE-ACTIVE"


def test_a_voicelink_failure_changes_nothing() -> None:
    log: list[tuple[str, Any]] = []
    client, db = world(voicelink=FakeVoicelink(log, VoicelinkError("server")), log=log)
    r = client.post(RELEASE, json=REL, headers=auth("a_owner"))
    assert (r.status_code, r.json()["error"]["code"]) == (502, "number_provider_unavailable")
    assert [c[1]["p_dry_run"] for c in db.calls if c[0] == "admin_number_release"] == [True]   # only the check: nothing written


def test_a_refused_check_never_reaches_voicelink() -> None:
    vl = FakeVoicelink([])
    client, _ = world(voicelink=vl, fail={"admin_number_release": InvalidValueError("22023")})
    r = client.post(RELEASE, json=REL, headers=auth("a_owner"))
    assert (r.status_code, r.json()["error"]["code"]) == (422, "number_release_refused")
    assert vl.released == []


def test_without_a_voicelink_login_nothing_changes() -> None:
    client, db = world(voicelink=None)
    r = client.post(RELEASE, json=REL, headers=auth("a_owner"))
    assert (r.status_code, r.json()["error"]["code"]) == (503, "number_provider_unavailable")
    assert [c[1]["p_dry_run"] for c in db.calls if c[0] == "admin_number_release"] == [True]


def test_release_bodies_are_checked_before_anything_runs() -> None:
    vl = FakeVoicelink([])
    client, db = world(voicelink=vl)
    for bad in ({**REL, "reason_text": "owner asked"}, {**REL, "number": "9000000071"}, {**REL, "id": str(uuid.UUID(int=3))}, {**REL, "force_word": "X" * 30}, {**REL, "extra": 1}):
        assert client.post(RELEASE, json=bad, headers=auth("a_owner")).status_code == 422, bad
    assert db.calls == [] and vl.released == []


def test_mask_matches_the_databases() -> None:
    assert mask("ravi@example.test") == "r***@example.test" and mask("@x") == "***"
