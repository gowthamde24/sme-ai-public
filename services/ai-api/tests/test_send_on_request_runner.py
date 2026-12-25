"""Send on request inside the automatic reply (app/autoreply/send_on_request.py): off means off, money and unsaved-price quotes hold the reply for the Owner, nothing is ever claimed as sent, a failing read changes nothing."""

# ruff: noqa: E501

from __future__ import annotations

import uuid
from typing import Any

import pytest

from app.autoreply.drafter import Draft
from app.autoreply.runner import AutoReplyRunner
from app.autoreply.send_on_request import SendOnRequestFlow
from app.tenancy.repository import RepositoryError, TokenRejected
from tests.test_dy_auto_reply import CONTEXT, FakeDrafter, FakeRepo

TENANT, LEAD = str(uuid.uuid4()), str(uuid.uuid4())
DRAFT = Draft("Sure, one moment.", "en", "Sure.", 0.9, False)


class SorRepo:
    def __init__(self, on: tuple[str, ...] = (), sent: int = 0) -> None:
        self.types = {k: {"on": k in on} for k in ("photos", "catalogue", "booking_details", "quote")}
        self.sent, self.logged = sent, []  # type: ignore[var-annotated]
        self.fail: str | None = None
        self.items: list[dict[str, Any]] = []
        self.submitted: list[tuple[str, str, str, str | None, list[str]]] = []
        self.answer: dict[str, Any] = {"outcome": "submitted", "message": {"status": "queued"}}

    def worker_items(self, token: str, tenant: uuid.UUID) -> list[dict[str, Any]]:
        return self.items

    def worker_submit(self, token: str, enquiry: uuid.UUID, kind: str, text: str, language: str, gloss: str | None, photos: list[str]) -> dict[str, Any]:
        if self.fail == "submit":
            raise RepositoryError("down")
        self.submitted.append((kind, text, language, gloss, photos))
        return self.answer

    def worker_settings(self, token: str, tenant: uuid.UUID) -> dict[str, Any]:
        if self.fail == "settings":
            raise RepositoryError("down")
        if self.fail == "token":
            raise TokenRejected("no")
        return {"types": self.types, "daily_limit_per_customer": 5}

    def worker_sent_today(self, token: str, tenant: uuid.UUID, lead: uuid.UUID) -> int:
        return self.sent

    def worker_log(self, token: str, tenant: uuid.UUID, lead: uuid.UUID, kind: str, what: list[str], outcome: str, reason: str | None) -> dict[str, Any]:
        if self.fail == "log":
            raise RepositoryError("down")
        self.logged.append((kind, what, outcome, reason))
        return {"id": str(uuid.uuid4())}


def msg(text: str, lead: str | None = LEAD) -> dict[str, Any]:
    return {**CONTEXT, "enquiry_id": str(uuid.uuid4()), "text": text, "tenant_id": TENANT, "lead_id": lead}


def run(items: list[dict[str, Any]], sor: SorRepo | None) -> tuple[FakeRepo, Any]:
    repo = FakeRepo(items)
    flow = SendOnRequestFlow(sor) if sor is not None else None   # type: ignore[arg-type]
    result = AutoReplyRunner(repo, FakeDrafter(DRAFT), send_on_request=flow).run("tok")
    return repo, result


def test_with_the_flag_off_nothing_changes() -> None:
    repo, result = run([msg("please send photos of the maroon saree")], None)
    assert (result.answered, result.held) == (1, 0) and [s[4] for s in repo.submitted] == [False]
    repo, result = run([msg("Please send a quote for 3 sarees")], None)
    assert result.held == 1, "a quote is a question about money: the standing rule of the automatic reply already holds it for the Owner (the new step is a second guard, with a log row)"


def test_switches_off_means_the_usual_reply_and_a_log_row_that_says_why() -> None:
    sor = SorRepo()
    repo, result = run([msg("please send photos of the maroon saree")], sor)
    assert (result.answered, result.held) == (1, 0) and sor.logged == [("photos", [], "not_sent", "type_off")]


def test_a_quote_request_is_held_for_the_owner_because_no_price_is_resolved_from_saved_prices() -> None:
    sor = SorRepo(on=("quote",))
    repo, result = run([msg("Can you send a quote for 3 sarees")], sor)
    assert (result.answered, result.held) == (0, 1) and [s[4] for s in repo.submitted] == [True]
    assert sor.logged == [("quote", [], "asked_you", "quote_needs_you")]


def test_money_in_the_request_holds_the_reply_and_is_logged_as_money() -> None:
    sor = SorRepo(on=("photos",))
    repo, result = run([msg("send photos and the best price please")], sor)
    assert result.held == 1 and sor.logged == [("photos", [], "asked_you", "money")]


def test_a_plain_photo_request_with_the_switch_on_sends_nothing_and_never_says_sent() -> None:
    sor = SorRepo(on=("photos", "catalogue"))
    repo, result = run([msg("please send photos of the maroon saree"), msg("send me your catalogue")], sor)
    assert result.answered == 2 and [s[4] for s in repo.submitted] == [False, False]
    assert sor.logged == [("photos", [], "not_sent", "nothing_to_send"), ("catalogue", [], "not_sent", "nothing_to_send")]
    assert not [row for row in sor.logged if row[2] in ("sent", "queued", "waiting_for_window")]


def test_the_gate_order_nothing_to_send_comes_before_the_daily_limit() -> None:
    sor = SorRepo(on=("photos",), sent=5)
    run([msg("please send photos of the sofa")], sor)
    assert sor.logged[-1][2:] == ("not_sent", "nothing_to_send"), "nothing is resolved to send, so the limit is moot; the order is the gate's (tests/test_send_on_request_gate.py)"


def test_an_ordinary_message_or_a_message_with_no_lead_is_not_looked_at() -> None:
    sor = SorRepo(on=("photos", "quote"))
    run([msg("Do you open on Sunday?"), msg("send a quote please", lead=None)], sor)
    assert sor.logged == []


def test_a_failing_read_or_log_leaves_the_reply_exactly_as_it_would_have_been() -> None:
    sor = SorRepo(on=("photos",))
    sor.fail = "settings"
    repo, result = run([msg("please send photos of the maroon saree")], sor)
    assert (result.answered, result.held, result.skipped) == (1, 0, 0) and sor.logged == [], "a read that fails: the usual reply"
    sor = SorRepo(on=("quote",))
    sor.fail = "log"
    repo, result = run([msg("Can you send a quote for 3 sarees")], sor)
    assert (result.held, result.skipped) == (1, 0), "a log that fails: the decision (held) still stands"


def test_a_refused_token_is_not_swallowed() -> None:
    sor = SorRepo(on=("quote",))
    sor.fail = "token"
    repo = FakeRepo([msg("Can you send a quote for 3 sarees")])
    with pytest.raises(TokenRejected):
        AutoReplyRunner(repo, FakeDrafter(DRAFT), send_on_request=SendOnRequestFlow(sor)).run("tok")  # type: ignore[arg-type]


# ---- sending photos and the catalogue ---------------------------------------------------------------------------------------------------------------
MAROON = {"item_id": "i1", "name": "Kanjivaram Maroon", "fabric": "kanchi_pattu", "colours": ["maroon"], "occasions": [], "photos": ["p1", "p2", "p3", "p4"]}
GREEN = {"item_id": "i2", "name": "Banarasi Green", "fabric": "banarasi", "colours": ["green"], "occasions": [], "photos": ["p5"]}
GREEN2 = {"item_id": "i3", "name": "Mysore Green", "fabric": "mysore_silk", "colours": ["green"], "occasions": [], "photos": ["p6"]}


def sending(text: str, on: tuple[str, ...] = ("photos", "catalogue"), items: list[dict[str, Any]] | None = None) -> tuple[SorRepo, FakeRepo, FakeDrafter, Any]:
    sor = SorRepo(on=on)
    sor.items = [MAROON, GREEN, GREEN2] if items is None else items
    repo = FakeRepo([msg(text)])
    drafter = FakeDrafter(DRAFT)
    result = AutoReplyRunner(repo, drafter, send_on_request=SendOnRequestFlow(sor)).run("tok")  # type: ignore[arg-type]
    return sor, repo, drafter, result


def test_one_clearly_meant_item_goes_as_photos_with_a_fixed_caption_and_nothing_is_drafted() -> None:
    sor, repo, drafter, result = sending("please send photos of the kanjivaram maroon saree")
    assert (result.answered, result.held) == (1, 0) and drafter.asked == [] and repo.submitted == [], "the photos took the place of the model's reply"
    assert sor.submitted == [("photos", "Here are the photos of Kanjivaram Maroon.", "en", None, ["p1", "p2", "p3", "p4"])]
    assert sor.logged == [("photos", ["Kanjivaram Maroon"], "sent", None)]


def test_a_telugu_message_gets_the_telugu_line_with_an_english_gloss_for_the_owner() -> None:
    sor, _, _, _ = sending("kanjivaram maroon saree ఫోటోలు పంపండి")
    kind, line, language, gloss, photos = sor.submitted[0]
    assert (kind, language, photos) == ("photos", "te", ["p1", "p2", "p3", "p4"]) and "Kanjivaram Maroon" in line and gloss == "Here are the photos of Kanjivaram Maroon."


def test_no_single_item_means_the_usual_reply_and_a_log_row_that_says_nothing_to_send() -> None:
    for text in ("please send photos of the green saree", "please send photos", "please send photos of the purple one"):
        sor, repo, drafter, result = sending(text)
        assert sor.submitted == [] and drafter.asked and result.answered == 1, text
        assert sor.logged == [("photos", [], "not_sent", "nothing_to_send")], text


def test_the_catalogue_goes_as_the_first_photo_of_up_to_four_items() -> None:
    sor, _, drafter, result = sending("send me your catalogue")
    assert result.answered == 1 and drafter.asked == []
    assert sor.submitted[0][0] == "catalogue" and sor.submitted[0][4] == ["p1", "p5", "p6"] and sor.submitted[0][1].startswith("Here is a look at our catalogue")
    assert sor.logged[0][0] == "catalogue" and sor.logged[0][2] == "sent"


def test_a_switch_that_is_off_or_money_in_the_message_sends_nothing() -> None:
    sor, _, drafter, _ = sending("please send photos of the kanjivaram maroon saree", on=("catalogue",))
    assert sor.submitted == [] and sor.logged == [("photos", [], "not_sent", "type_off")] and drafter.asked
    sor, _, _, result = sending("send photos of the kanjivaram maroon saree and the best price please")
    assert sor.submitted == [] and result.held == 1 and sor.logged[0][2:] == ("asked_you", "money")


def test_an_outbox_that_holds_or_refuses_the_photos_is_logged_and_never_sent_twice() -> None:
    sor = SorRepo(on=("photos",))
    sor.items = [MAROON]
    sor.answer = {"outcome": "submitted", "message": {"status": "needs_approval"}}
    repo = FakeRepo([msg("please send photos of the kanjivaram maroon saree")])
    result = AutoReplyRunner(repo, FakeDrafter(DRAFT), send_on_request=SendOnRequestFlow(sor)).run("tok")  # type: ignore[arg-type]
    assert result.answered == 1 and sor.logged[0][2:] == ("asked_you", None), "held by the outbox for approval: not a money reason"
    sor.answer = {"outcome": "submitted", "message": {"status": "needs_approval", "reason": "money"}}
    sor.logged.clear()
    AutoReplyRunner(FakeRepo([msg("please send photos of the kanjivaram maroon saree")]), FakeDrafter(DRAFT), send_on_request=SendOnRequestFlow(sor)).run("tok")  # type: ignore[arg-type]
    assert sor.logged[0][2:] == ("asked_you", "money")
    sor.answer = {"outcome": "skipped", "sqlstate": "P0001"}
    sor.logged.clear()
    repo = FakeRepo([msg("please send photos of the kanjivaram maroon saree")])
    AutoReplyRunner(repo, FakeDrafter(DRAFT), send_on_request=SendOnRequestFlow(sor)).run("tok")  # type: ignore[arg-type]
    assert sor.logged[0][2:] == ("not_sent", "no_permission")


def test_a_failing_send_leaves_the_usual_reply() -> None:
    sor = SorRepo(on=("photos",))
    sor.items = [MAROON]
    sor.fail = "submit"
    repo = FakeRepo([msg("please send photos of the kanjivaram maroon saree")])
    drafter = FakeDrafter(DRAFT)
    result = AutoReplyRunner(repo, drafter, send_on_request=SendOnRequestFlow(sor)).run("tok")  # type: ignore[arg-type]
    assert result.answered == 1 and drafter.asked and sor.logged == []


# ---- the independent review of 2 Dec: the hand-over rules run BEFORE anything is sent ----
def test_a_photo_request_that_asks_for_a_person_complains_or_asks_a_price_sends_nothing_and_is_held() -> None:
    from app.autoreply import send_on_request as sor

    for text in (
        "please send photos of kanjivaram maroon and ask the owner to call me",
        "you cheated me last time. send photos of kanjivaram maroon",
        "send photos of kanjivaram maroon or I will go to consumer court",
        "kanjivaram maroon photos pampandi, owner tho matladali",
    ):
        flow = sor.SendOnRequestFlow(object()).handle("tok", {"text": text, "lead_id": str(uuid.uuid4()), "tenant_id": str(uuid.uuid4())}, sources=object())   # type: ignore[arg-type]
        assert flow.sent is False and flow.hold is True, text


def test_photos_that_went_because_of_a_phone_call_are_not_sent_or_answered_again() -> None:
    """Migration 20261231998826: the database answers "already" (25 Dec 2026)."""
    sor = SorRepo(on=("photos",))
    sor.items = [MAROON]
    repo = FakeRepo([msg("please send photos of the kanjivaram maroon saree")])
    sor.answer = {"outcome": "already"}
    drafter = FakeDrafter(DRAFT)
    AutoReplyRunner(repo, drafter, send_on_request=SendOnRequestFlow(sor)).run("tok")  # type: ignore[arg-type]
    assert not drafter.asked and sor.logged[0][2:] == ("not_sent", "nothing_to_send")
