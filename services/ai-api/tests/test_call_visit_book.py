"""22 Dec 2026: "Book this visit" from an incoming call. The Calls screens say what the caller asked for (`visit_asked`) and whether a person can book it; ONE press (POST /calls/{id}/book-visit) asks the
database (call_visit_book, pgTAP 446) to find or make the contact and the lead from the number it keeps and to save the visit. The API never sends the number; it sends the number's keyed scramble only."""

# ruff: noqa: E501

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

import pytest

from app.telephony.live import LiveCalls
from app.telephony.repository import (
    AlreadyBookedError,
    DoNotCallError,
    NoNumberError,
    SandboxCallError,
    VisitCancelledError,
)
from app.telephony.service import CallsService, visit_asked
from app.visits.errors import PastDateError, ShopClosedError, SlotFullError, SlotInvalidError
from tests.fakes import TENANT_A, auth, make_client
from tests.suppression_fakes import RING
from tests.test_ph_calls_api import NOW, FakeCallsRepo, row
from tests.visits_fakes import FakeVisits, visit_row

NUMBER = "+00987650001"
ASKED_ID, PLAIN_ID = uuid.uuid4(), uuid.uuid4()
VISIT_ID, LEAD_ID, CONTACT_ID = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
URL = f"/v1/tenants/{TENANT_A.id}/calls"


class BookRepo(FakeCallsRepo):
    """The calls repository of tests/test_ph_calls_api.py, with an incoming call that asked for a visit, the numbers, the states and the press."""

    def __init__(self) -> None:
        super().__init__()
        self.rows[ASKED_ID] = row(ASKED_ID, direction="inbound", purpose="inbound", contact_id=None, lead_id=None, contact_name=None, contact_phone=None, sandbox=False, provider="voicelink",
                                  category="visit_booked", captured={"name": "Ravi Fake", "visit_day": "Tuesday", "visit_time": "evening"})
        self.rows[PLAIN_ID] = row(PLAIN_ID, direction="inbound", purpose="inbound", category="interested", captured={}, contact_id=None, lead_id=None, sandbox=False)
        self.states: dict[str, dict[str, Any]] = {str(ASKED_ID): {"call_id": str(ASKED_ID), "visit_id": None, "has_number": True, "on_do_not_call": False}}
        self.state_asks: list[list[uuid.UUID]] = []
        self.states_fail = False
        self.numbers = [{"call_id": str(ASKED_ID), "phone": NUMBER, "on_do_not_call": False, "expires_at": datetime(2026, 11, 17, tzinfo=UTC).isoformat()}]
        self.booked: list[dict[str, Any]] = []
        self.book_raises: Exception | None = None

    def call_visit_states(self, token: str, tenant_id: uuid.UUID, call_ids: list[uuid.UUID]) -> list[dict[str, Any]]:
        self.state_asks.append(list(call_ids))
        if self.states_fail:
            raise RuntimeError("down")
        return [v for k, v in self.states.items() if uuid.UUID(k) in call_ids]

    def call_back_numbers_for(self, token: str, tenant_id: uuid.UUID, call_ids: list[uuid.UUID]) -> list[dict[str, Any]]:
        return [r for r in self.numbers if uuid.UUID(str(r["call_id"])) in call_ids]

    def book_visit(self, token: str, tenant_id: uuid.UUID, call_id: uuid.UUID, day: str, slot_start: str, name: str | None, keys: dict[str, Any] | None, also: dict[str, Any] | None = None) -> dict[str, Any]:
        self.booked.append({"call_id": call_id, "day": day, "slot_start": slot_start, "name": name, "keys": keys, "also": also})
        if self.book_raises is not None:
            raise self.book_raises
        return {"visit": {"id": str(VISIT_ID), "status": "booked", "staff_id": None}, "lead_id": str(LEAD_ID), "contact_id": str(CONTACT_ID), "replayed": len(self.booked) > 1, "handled": True}


def client(repo: BookRepo, *, key_ring: Any = RING, visits: FakeVisits | None = None) -> Any:
    if visits is None:
        visits = FakeVisits()
        visits.rows[str(VISIT_ID)] = visit_row(VISIT_ID, lead_id=str(LEAD_ID), contact_id=str(CONTACT_ID), party_size=1, purpose=None)
    c, _ = make_client(calls=CallsService(repo, clock=lambda: NOW, takeover_allowed=True), live_calls=LiveCalls(), visits=visits, key_ring=key_ring)
    return c


# ---- what the screens show --------------------------------------------------------------------------------------------------------------------------
def test_the_list_and_the_call_say_visit_asked_for_and_offer_the_press() -> None:
    repo = BookRepo()
    c = client(repo)
    items = {i["id"]: i for i in c.get(URL, headers=auth("a_sales")).json()["items"]}
    asked = items[str(ASKED_ID)]
    assert asked["visit_asked"] == {"at": None, "day_text": "Tuesday", "time_text": "evening", "bookable": True, "reason": None}
    assert asked["outcome_sentence"] == "Visit asked for" and asked["outcome_code"] == "visit_asked", "no visit yet: never 'Visit booked'"
    assert items[str(PLAIN_ID)]["visit_asked"] is None, "a call that asked for no visit has none"
    assert repo.state_asks and str(PLAIN_ID) not in {str(i) for ids in repo.state_asks for i in ids}, "only the calls that asked are looked up"
    assert NUMBER not in c.get(URL, headers=auth("a_owner")).text, "the list never carries the number"
    detail = c.get(f"{URL}/{ASKED_ID}", headers=auth("a_owner")).json()
    assert detail["visit_asked"]["bookable"] is True and detail["outcome_sentence"] == "Visit asked for"


def test_a_call_with_its_visit_says_visit_booked_and_offers_no_press() -> None:
    repo = BookRepo()
    repo.states[str(ASKED_ID)]["visit_id"] = str(VISIT_ID)
    body = client(repo).get(f"{URL}/{ASKED_ID}", headers=auth("a_owner")).json()
    assert body["outcome_sentence"] == "Visit booked" and body["outcome_code"] == "category_visit_booked"
    assert body["visit_asked"]["bookable"] is False and body["visit_asked"]["reason"] == "already_booked"


def test_a_database_that_cannot_answer_offers_nothing_and_never_says_booked() -> None:
    repo = BookRepo()
    repo.states_fail = True
    r = client(repo).get(f"{URL}/{ASKED_ID}", headers=auth("a_owner"))
    assert r.status_code == 200
    assert r.json()["visit_asked"] == {"at": None, "day_text": "Tuesday", "time_text": "evening", "bookable": False, "reason": None} and r.json()["outcome_sentence"] == "Visit asked for"


@pytest.mark.parametrize(("over", "state", "reason"), [
    ({"sandbox": True}, {"has_number": True}, "test_call"),
    ({"simulated": True}, {"has_number": True}, "test_call"),
    ({}, {"has_number": False}, "no_number"),
    ({}, {"has_number": True, "visit_id": str(VISIT_ID)}, "already_booked"),
    ({}, {"has_number": True, "visit_id": str(VISIT_ID), "visit_status": "cancelled"}, "visit_cancelled"),
    ({}, {"has_number": True, "on_do_not_call": True}, "do_not_call"),
    ({"direction": "outbound"}, {"has_number": False}, "no_number"),
])
def test_why_a_visit_cannot_be_booked_from_the_call(over: dict[str, Any], state: dict[str, Any], reason: str) -> None:
    r = {"id": str(ASKED_ID), "direction": "inbound", "state": "completed", "sandbox": False, "captured": {"visit_day": "Friday"}, **over}
    out = visit_asked(r, state)
    assert out is not None and out.bookable is False and out.reason == reason


def test_at_comes_only_from_a_clear_time_never_from_the_words() -> None:
    clear = visit_asked({"direction": "inbound", "state": "completed", "captured": {"visit_at": "2026-11-03T15:00:00+05:30", "visit_day": "Tuesday"}}, {"has_number": True})
    assert clear is not None and clear.at == datetime.fromisoformat("2026-11-03T15:00:00+05:30") and clear.bookable
    for bad in ("tomorrow at 5", "2026-11-03T15:00:00", "", None):
        out = visit_asked({"direction": "inbound", "state": "completed", "category": "visit_booked", "captured": {"visit_at": bad}}, {"has_number": True})
        assert out is not None and out.at is None, bad
    assert visit_asked({"direction": "inbound", "state": "completed", "category": "interested", "captured": {"visit_day": "  "}}, {"has_number": True}) is None
    assert visit_asked({"direction": "inbound", "state": "in_progress", "captured": {"visit_day": "Monday"}}, {"has_number": True}).bookable is False, "a call still on: not yet"  # type: ignore[union-attr]


# ---- the press ----------------------------------------------------------------------------------------------------------------------------------------
def test_the_press_books_and_answers_with_the_visit_as_the_visits_list_shows_it() -> None:
    repo = BookRepo()
    c = client(repo)
    r = c.post(f"{URL}/{ASKED_ID}/book-visit", json={"date": "2026-11-03", "slot_start": "15:00", "name": "  Ravi  Fake "}, headers=auth("a_sales"))
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["replayed"] is False and body["lead_id"] == str(LEAD_ID) and body["contact_id"] == str(CONTACT_ID) and body["visit"]["id"] == str(VISIT_ID) and body["visit"]["status"] == "booked"
    sent = repo.booked[-1]
    assert sent["day"] == "2026-11-03" and sent["slot_start"] == "15:00" and sent["name"] == "Ravi  Fake"
    assert sent["keys"] == {"version": 1, "phone": RING.key_for("phone", NUMBER)}, "the number's keyed scramble, for the do-not-call check"
    assert sent["also"] is None, "one key version: nothing more to match"
    assert NUMBER not in repr(sent), "the number itself is never sent: the database reads its own"
    again = c.post(f"{URL}/{ASKED_ID}/book-visit", json={"date": "2026-11-03", "slot_start": "15:00"}, headers=auth("a_owner"))
    assert again.status_code == 200 and again.json()["replayed"] is True


@pytest.mark.parametrize(("contact_made", "existed"), [
    ("2026-09-01T10:00:00+00:00", True),    # older than the visit: the number matched a contact the workspace had
    ("2026-10-05T08:30:00+00:00", False),   # the visit's own clock: the press made the contact (one transaction, one now())
    (None, None),                           # the contact cannot be read: nothing is said about it
])
def test_the_answer_says_whether_the_callers_contact_was_already_there(contact_made: str | None, existed: bool | None) -> None:
    from tests.fakes import FakeCrmRepository

    crm = FakeCrmRepository()
    if contact_made is not None:
        crm.seed("contacts", TENANT_A.id, CONTACT_ID, full_name="Ravi Fake", created_at=contact_made)
    visits = FakeVisits()
    visits.rows[str(VISIT_ID)] = visit_row(VISIT_ID, lead_id=str(LEAD_ID), contact_id=str(CONTACT_ID), party_size=1, purpose=None)
    c, _ = make_client(calls=CallsService(BookRepo(), clock=lambda: NOW, takeover_allowed=True), live_calls=LiveCalls(), visits=visits, key_ring=RING, crm=crm)
    r = c.post(f"{URL}/{ASKED_ID}/book-visit", json={"date": "2026-11-03", "slot_start": "15:00"}, headers=auth("a_sales"))
    assert r.status_code == 200, r.text
    assert r.json()["contact_existed"] is existed


def test_without_a_key_ring_no_keys_go_and_the_database_still_checks_its_own_mark() -> None:
    repo = BookRepo()
    assert client(repo, key_ring=None).post(f"{URL}/{ASKED_ID}/book-visit", json={"date": "2026-11-03", "slot_start": "15:00"}, headers=auth("a_owner")).status_code == 200
    assert repo.booked[-1]["keys"] is None


@pytest.mark.parametrize("body", [
    {"date": "2026-11-03"},
    {"date": "2026-11-03", "slot_start": "3 pm"},
    {"date": "2026-11-03", "slot_start": "24:00"},
    {"date": "tomorrow", "slot_start": "15:00"},
    {"date": "2026-11-03", "slot_start": "15:00", "name": "x" * 121},
    {"date": "2026-11-03", "slot_start": "15:00", "phone": NUMBER},
])
def test_a_bad_body_is_refused_before_the_database(body: dict[str, Any]) -> None:
    repo = BookRepo()
    assert client(repo).post(f"{URL}/{ASKED_ID}/book-visit", json=body, headers=auth("a_owner")).status_code == 422
    assert repo.booked == []


def test_who_may_press() -> None:
    repo = BookRepo()
    c = client(repo)
    good = {"date": "2026-11-03", "slot_start": "15:00"}
    assert c.post(f"{URL}/{ASKED_ID}/book-visit", json=good, headers=auth("a_viewer")).status_code == 403
    assert c.post(f"{URL}/{ASKED_ID}/book-visit", json=good).status_code == 401
    assert c.post(f"/v1/tenants/{uuid.uuid4()}/calls/{ASKED_ID}/book-visit", json=good, headers=auth("a_owner")).status_code == 404
    assert c.post(f"{URL}/not-an-id/book-visit", json=good, headers=auth("a_owner")).status_code == 404
    assert repo.booked == []
    assert c.post(f"{URL}/{ASKED_ID}/book-visit", json=good, headers=auth("a_admin")).status_code == 200


@pytest.mark.parametrize(("raised", "status", "code"), [
    (SandboxCallError("SM516"), 409, "test_call"),
    (NoNumberError("SM517"), 409, "no_number"),
    (DoNotCallError("SM518"), 409, "do_not_call"),
    (AlreadyBookedError("SM519"), 409, "already_booked"),
    (VisitCancelledError("SM520"), 409, "visit_cancelled"),
    (SlotFullError("SM513"), 409, "slot_full"),
    (ShopClosedError("SM511"), 409, "shop_closed"),
    (SlotInvalidError("SM512"), 409, "slot_invalid"),
    (PastDateError("SM514"), 409, "date_past"),
])
def test_every_refusal_has_its_own_word_and_no_data_layer_text(raised: Exception, status: int, code: str) -> None:
    repo = BookRepo()
    repo.book_raises = raised
    r = client(repo).post(f"{URL}/{ASKED_ID}/book-visit", json={"date": "2026-11-03", "slot_start": "15:00"}, headers=auth("a_owner"))
    assert r.status_code == status and r.json()["error"]["code"] == code
    assert "SM5" not in r.text


def test_the_repository_maps_the_database_codes() -> None:
    from app.telephony.repository import BOOK_VISIT_ERRORS
    from app.visits.errors import CustomerErasedError, VisitStateError

    assert BOOK_VISIT_ERRORS["SM520"] is VisitCancelledError
    assert BOOK_VISIT_ERRORS["SM516"] is SandboxCallError and BOOK_VISIT_ERRORS["SM517"] is NoNumberError and BOOK_VISIT_ERRORS["SM518"] is DoNotCallError and BOOK_VISIT_ERRORS["SM519"] is AlreadyBookedError
    assert BOOK_VISIT_ERRORS["SM513"] is SlotFullError and BOOK_VISIT_ERRORS["SM501"] is VisitStateError and BOOK_VISIT_ERRORS["SM502"] is CustomerErasedError


def test_the_press_is_a_persons_never_the_assistants() -> None:
    from app.assistant_tools import catalog
    from app.config import Settings
    from app.main import create_app

    app = create_app(Settings(_env_file=None, api_env="development"))  # type: ignore[call-arg]
    found = [d for d in catalog.decide(catalog.operations(app.openapi())) if d.op.path.endswith("/book-visit")]
    assert [d.screen_only for d in found] == ["owner_says_so"] and not found[0].tool


def test_after_a_key_rotation_the_previous_key_is_matched_too() -> None:
    from tests.suppression_fakes import ROTATED

    repo = BookRepo()
    assert client(repo, key_ring=ROTATED).post(f"{URL}/{ASKED_ID}/book-visit", json={"date": "2026-11-03", "slot_start": "15:00"}, headers=auth("a_owner")).status_code == 200
    sent = repo.booked[-1]
    assert sent["keys"] == {"version": 2, "phone": ROTATED.key_for("phone", NUMBER)}
    assert sent["also"] == {"phone": [ROTATED.previous_key_for("phone", NUMBER)]}, "a stop recorded under the previous key still counts"


def test_a_cancelled_visit_is_never_visit_booked() -> None:
    repo = BookRepo()
    repo.states[str(ASKED_ID)].update(visit_id=str(VISIT_ID), visit_status="cancelled")
    body = client(repo).get(f"{URL}/{ASKED_ID}", headers=auth("a_owner")).json()
    assert body["outcome_sentence"] == "Visit asked for" and body["visit_asked"]["reason"] == "visit_cancelled" and body["visit_asked"]["bookable"] is False
