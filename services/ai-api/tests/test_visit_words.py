"""RESCHEDULE and CANCEL after our own visit message are always answered (27 Dec 2026; app/autoreply/visit_words.py). Made-up data. What the database hands over and refuses is pgTAP 498."""

# ruff: noqa: E501

from __future__ import annotations

import uuid
from types import SimpleNamespace
from typing import Any

import pytest

from app.autoreply.booking import REQUEST_CHANGED, BookingFlow, changed_line, wish_of
from app.autoreply.runner import AutoReplyRunner
from app.autoreply.visit_words import VisitWordsRunner
from app.autoreply.wiring import build_visit_words
from app.scheduler.worker import Worker
from app.tenancy.repository import RepositoryError, TokenRejected
from app.visits import booking_texts as bt
from app.visits import confirm_texts
from app.visits.confirm_send import send_args
from tests.test_appointment_chat import ENQ, LEAD, NO_HOURS, T1, TENANT, FakeBooking, noted

VISIT = uuid.UUID(int=9)
OFF: dict[str, Any] = {"offer_id": None, "offered": [], "reason": "off"}
HAVE: dict[str, Any] = {"visit_id": str(VISIT), "starts_at": T1.isoformat()}
SENT = {"outcome": "submitted", "message": {"status": "queued"}}


class Repo(FakeBooking):
    """Every reply switch of the business is off: only the visit door hands a message over."""

    def __init__(self, items: list[dict[str, Any]], **answers: Any) -> None:
        super().__init__(**{"next": HAVE, "submit": SENT, **answers})
        self.items = items

    def visit_words_pending(self, token: str, limit: int) -> list[dict[str, Any]]:
        return self.items

    def visit_words_seen(self, token: str, enquiry_id: uuid.UUID) -> dict[str, Any]:
        self.calls.append(("seen", enquiry_id))
        return {"outcome": "seen"}

    def visit_words_submit(self, token: str, enquiry_id: uuid.UUID, text: str, language: str, gloss_en: str | None, hold: bool) -> dict[str, Any]:
        self.calls.append(("submit", (text, language, hold)))
        if isinstance(self.a["submit"], Exception):
            raise self.a["submit"]
        return self.a["submit"]  # type: ignore[no-any-return]

    def claim_failed(self, token: str, kind: str, ref: uuid.UUID) -> dict[str, Any]:
        self.calls.append(("put_back", (kind, ref)))
        return {}

    def said(self) -> list[Any]:
        return [args for name, args in self.calls if name == "submit"]


def msg(text: str, *, ours: str | None = None, move_offer: bool = False) -> dict[str, Any]:
    history = [{"who": "business", "text": ours if ours is not None else confirm_texts.render("en", T1, business="City Dental")}]
    return {"tenant_id": str(TENANT), "lead_id": str(LEAD), "enquiry_id": str(ENQ), "text": text, "visit_at": T1.isoformat(), "move_offer": move_offer, "history": history}


def run(text: str, **answers: Any) -> tuple[Repo, dict[str, int]]:
    extra = {k: answers.pop(k) for k in ("ours", "move_offer") if k in answers}
    repo = Repo([msg(text, **extra)], **answers)
    return repo, VisitWordsRunner(repo).run("tok")


def test_the_owners_test_reschedule_gets_the_free_times() -> None:
    repo, done = run("Reschedule")
    (text, language, hold), = repo.said()
    assert "1) Tuesday, 3 November" in text and language == "en" and hold is False and done == {"answered": 1, "team": 0, "other": 0, "failed": 0}
    assert ("offer", ("en", VISIT)) in repo.calls and noted(repo) == []


@pytest.mark.parametrize("language", ["en", "te", "hi", "kn"])
def test_one_word_is_answered_in_the_language_of_our_message(language: str) -> None:
    ours = confirm_texts.render(language, T1, business="City Dental", address="12 Test Street, Testville", maps_url="https://maps.app.goo.gl/test")
    for text, kind in (("Reschedule", "offer"), ("CANCEL", "cancelled")):
        repo, _ = run(text, ours=ours)
        assert repo.said()[0][1] == language and repo.said()[0][0].startswith(bt.TEMPLATES[language][kind].split("\n")[0])


@pytest.mark.parametrize(("text", "wish"), [("Reschedule", "Wants another time"), ("CANCEL", "Wants to cancel")])
def test_where_customers_may_not_move_visits_the_team_gets_the_visit_and_the_wish(text: str, wish: str) -> None:
    repo, done = run(text, offer=OFF, cancel={"status": "off"})
    assert repo.said() == [(bt.TEMPLATES["en"]["team_told"], "en", False)] and done["answered"] == 1
    assert noted(repo) == [(True, "follow_up", f"{REQUEST_CHANGED}. {wish}. Visit: Tue 3 Nov, 11:00 am", None)]


def test_no_saved_hours_goes_to_the_team_as_before() -> None:
    repo, _ = run("Reschedule", offer=NO_HOURS)
    assert repo.said()[0][0] == bt.TEMPLATES["en"]["team_told"] and noted(repo) == [(True, "follow_up", REQUEST_CHANGED, None)]


def test_the_number_after_the_offer_moves_the_visit() -> None:
    repo, _ = run("2", move_offer=True, choice={"status": "booked", "starts_at": T1.isoformat(), "moved": True})
    assert repo.said()[0][0].startswith("Done. Your visit is moved to")
    for status in ("no_offer", "bad_choice", "taken"):   # too old, not in the offer, just taken: the times again, never silence and never "you already have a visit"
        repo, _ = run("7", move_offer=True, choice={"status": status})
        assert "1) Tuesday, 3 November" in repo.said()[0][0], status


def test_everything_else_is_left_to_the_usual_reply_and_its_switches() -> None:
    for text in ("2", "What does it cost?", "I want to book an appointment", "please do not cancel my visit", "cancel my order", "thank you"):
        repo, done = run(text)
        assert repo.calls == [("seen", ENQ)] and done["other"] == 1, text


@pytest.mark.parametrize("answer", [{"outcome": "submitted", "message": {"status": "blocked", "reason": "stopped"}}, {"outcome": "skipped", "sqlstate": "22023"}, RepositoryError()])
def test_an_answer_that_cannot_go_is_an_open_item(answer: Any) -> None:
    repo, done = run("Reschedule", submit=answer)
    assert noted(repo) == [(True, "follow_up", f"{REQUEST_CHANGED}. Wants another time. Visit: Tue 3 Nov, 11:00 am", None)] and done["answered"] == 0
    failed = isinstance(answer, Exception)
    assert (("put_back", ("auto_reply", ENQ)) in repo.calls) is failed and done["failed" if failed else "team"] == 1
    repo, _ = run("CANCEL", submit=answer)
    assert "Wants to cancel" in noted(repo)[0][2]


def test_held_and_answered_elsewhere_make_no_item() -> None:
    for answer in ({"outcome": "submitted", "message": {"status": "needs_approval"}}, {"outcome": "not_pending"}):
        repo, _ = run("Reschedule", submit=answer)
        assert noted(repo) == []


def test_one_bad_message_does_not_stop_the_others_and_nothing_personal_is_logged(caplog: pytest.LogCaptureFixture) -> None:
    repo = Repo([{**msg("Reschedule, I am Asha"), "lead_id": "broken"}, msg("Reschedule")])
    done = VisitWordsRunner(repo).run("tok")
    assert done["failed"] == 1 and done["answered"] == 1 and "Asha" not in caplog.text
    with pytest.raises(TokenRejected):
        run("Reschedule", submit=TokenRejected())


def test_the_teams_line_is_fixed_and_fits() -> None:
    for wish in ("cancel", "move"):
        assert changed_line(wish, T1).startswith(REQUEST_CHANGED) and len(changed_line(wish, T1)) <= 120  # type: ignore[arg-type]
    assert wish_of(msg("1")) is None and wish_of(msg("1", move_offer=True)) == "move" and wish_of(msg("రద్దు చేయండి")) == "cancel"


def test_a_new_booking_is_still_the_businesss_choice() -> None:
    repo = FakeBooking(offer=OFF)
    assert BookingFlow(repo).handle("tok", msg("book")) is None and noted(repo) == []


def test_the_worker_looks_at_visit_words_first_and_without_automatic_replies() -> None:
    order: list[str] = []
    worker = object.__new__(Worker)
    worker._visit_words = SimpleNamespace(run=lambda token: order.append("visit"))  # type: ignore[assignment]
    worker._auto_reply = None
    worker._visit_words_pass("tok")
    assert order == ["visit"]

    def boom(token: str) -> None:
        raise RuntimeError

    worker._visit_words = SimpleNamespace(run=boom)  # type: ignore[assignment]
    worker._visit_words_pass("tok")   # never fails the tick
    settings: Any = SimpleNamespace(visit_confirm_whatsapp=True, auto_reply_enabled=False)
    assert isinstance(build_visit_words(settings, "http://x", "k"), VisitWordsRunner), "no model and no automatic replies are needed"
    settings.visit_confirm_whatsapp = False
    assert build_visit_words(settings, "http://x", "k") is None
    settings.auto_reply_enabled = True
    assert build_visit_words(settings, "http://x", "k") is not None


ROW: dict[str, Any] = {"visit_id": str(VISIT), "starts_at": T1.isoformat(), "time_set_at": "2026-11-01T00:00:00+00:00", "language": "te", "business": "City Dental", "address": "12 Test Street", "maps_url": None, "moved": False, "attempt": 1}


class Confirming(Repo):
    def visit_confirmations_due(self, token: str, tenant: uuid.UUID) -> list[dict[str, Any]]:
        return self.a["due"]  # type: ignore[no-any-return]

    def visit_confirmation_send(self, token: str, args: dict[str, Any]) -> dict[str, Any]:
        self.calls.append(("confirmation", args))
        if isinstance(self.a["confirmed"], Exception):
            raise self.a["confirmed"]
        return self.a["confirmed"]  # type: ignore[no-any-return]

    def skip(self, token: str, enquiry_id: uuid.UUID, note: str) -> dict[str, Any]:
        assert len(note) <= 60
        self.calls.append(("skip", enquiry_id))
        return {}

    def pending(self, token: str, limit: int) -> list[dict[str, Any]]:
        return self.items

    def submit(self, *args: Any) -> dict[str, Any]:
        return self.visit_words_submit(*args)


def chosen(moved: bool, confirmed: Any = None, due: Any = None, on: bool = True) -> tuple[Confirming, Confirming]:
    """The number in the usual chat and (for a move) with the replies off."""
    answers: dict[str, Any] = {"choice": {"status": "booked", "visit_id": str(VISIT), "starts_at": T1.isoformat(), "moved": moved}, "due": [ROW] if due is None else due, "confirmed": confirmed or {"status": "queued", "result": "sent"}}
    usual, words = Confirming([msg("1")], **answers), Confirming([msg("1", move_offer=True)], **answers)
    AutoReplyRunner(usual, SimpleNamespace(), visit_confirm=on).run("tok")  # type: ignore[arg-type]
    VisitWordsRunner(words, visit_confirm=on).run("tok")
    return usual, words


def test_a_booking_in_the_chat_is_answered_by_the_confirmation_alone() -> None:
    for moved in (False, True):
        for repo in chosen(moved):
            args = next(a for n, a in repo.calls if n == "confirmation")
            assert repo.said() == [] and ("skip", ENQ) in repo.calls
            assert args["p_body"] == confirm_texts.render("te", T1, business="City Dental", address="12 Test Street", moved=moved) and args["p_language"] == "te"
            assert args["p_message_id"] == send_args(TENANT, ROW)["p_message_id"], "the worker's own pass makes the same message"


@pytest.mark.parametrize("more", [{"confirmed": {"status": "not_sent", "reason": "daily_limit"}}, {"confirmed": {"status": "queued", "result": "held"}}, {"confirmed": {"status": "skipped"}}, {"confirmed": RepositoryError()}, {"due": []}, {"due": [{"visit_id": str(VISIT)}]}, {"on": False}])
def test_the_short_answer_goes_when_the_confirmation_cannot(more: dict[str, Any]) -> None:
    for repo in chosen(True, **more):
        assert len(repo.said()) == 1 and "3 November" in repo.said()[0][0] and ("skip", ENQ) not in repo.calls
