"""Booking a visit by WhatsApp (appointment booking, 14 Nov 2026): what the customer's message is, what is asked of the database and the fixed words that come back. The database's rules are pgTAP 210 and 211."""

# ruff: noqa: E501

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any

import pytest

from app.autoreply.booking import REQUEST, REQUEST_CHANGED, BookingFlow, changed_line
from app.autoreply.repository import PostgrestAutoReplyRepository
from app.autoreply.runner import AutoReplyRunner
from app.tenancy.repository import RepositoryError
from app.visits import booking_texts as bt

TENANT, LEAD, ENQ = uuid.UUID(int=1), uuid.UUID(int=2), uuid.UUID(int=3)
T1 = datetime(2026, 11, 3, 5, 30, tzinfo=UTC)   # 11:00 India time
T2 = datetime(2026, 11, 3, 6, 0, tzinfo=UTC)


class FakeBooking:
    def __init__(self, **answers: Any) -> None:
        self.calls: list[tuple[str, Any]] = []
        self.wishes: list[str] = []
        self.a = {"offer": {"offer_id": str(uuid.uuid4()), "offered": [{"n": 1, "starts_at": T1.isoformat()}, {"n": 2, "starts_at": T2.isoformat()}], "reason": None},
                  "choice": {"status": "booked", "starts_at": T1.isoformat(), "moved": False}, "cancel": {"status": "cancelled"}, "next": {"visit_id": None}, **answers}

    def offer_slots(self, token: str, tenant: uuid.UUID, lead: uuid.UUID, language: str, visit: uuid.UUID | None) -> dict[str, Any]:
        self.calls.append(("offer", (language, visit)))
        return self.a["offer"]  # type: ignore[no-any-return]

    def book_choice(self, token: str, tenant: uuid.UUID, lead: uuid.UUID, choice: int, visit_id: uuid.UUID) -> dict[str, Any]:
        self.calls.append(("choice", (choice, visit_id)))
        return self.a["choice"]  # type: ignore[no-any-return]

    def visit_wish(self, token: str, enquiry: uuid.UUID, wish: str, choice: int | None = None) -> dict[str, Any]:
        """The database's answer to "which visit?" (pgTAP 498): a["cancel"] for a clear cancel, a["number"] for a number, else the visit of a["next"]."""
        if wish == "number":
            return self.a.get("number", {"status": "none"})  # type: ignore[no-any-return]
        cancel = wish in ("cancel", "cancel_it", "cancel_visit")
        self.wishes.append(wish)
        self.calls.append(("cancel" if cancel else "next", None))
        have = {"status": "visit" if self.a["next"].get("visit_id") else "no_visit", "wish": "cancel" if cancel else wish, **self.a["next"]}
        return {**have, "starts_at": T1.isoformat(), **self.a["cancel"]} if cancel else {**have, **self.a.get("found", {})}

    def next_visit(self, token: str, tenant: uuid.UUID, lead: uuid.UUID) -> dict[str, Any]:
        self.calls.append(("next", None))
        return self.a["next"]  # type: ignore[no-any-return]

    def note(self, token: str, enquiry_id: uuid.UUID, promise: bool, kind: str | None, item: str | None, needed_by: str | None, product: str | None) -> dict[str, Any]:
        self.calls.append(("note", (promise, kind, item, needed_by)))
        if isinstance(self.a.get("note"), Exception):
            raise self.a["note"]
        return self.a.get("note", {"outcome": "recorded"})  # type: ignore[no-any-return]


def item(text: str) -> dict[str, Any]:
    return {"tenant_id": str(TENANT), "lead_id": str(LEAD), "enquiry_id": str(ENQ), "text": text}


def flow(**answers: Any) -> tuple[BookingFlow, FakeBooking]:
    repo = FakeBooking(**answers)
    return BookingFlow(repo), repo


def test_a_message_about_booking_gets_the_free_times_numbered() -> None:
    f, repo = flow()
    r = f.handle("tok", item("I want to book an appointment"))
    assert r is not None and r.language == "en" and not r.hold and r.gloss_en is None
    assert "1) Tuesday, 3 November at 11:00 am" in r.text and "2) Tuesday, 3 November at 11:30 am" in r.text and "Reply with the number" in r.text
    assert repo.calls == [("next", None), ("offer", ("en", None))]


def test_other_messages_are_left_to_the_usual_reply() -> None:
    f, repo = flow()
    for text in ("what is the price of a silk saree?", "thank you", "", "   ", "ok 5 pieces please"):
        assert f.handle("tok", item(text)) is None, text
    assert repo.calls == []
    assert f.handle("tok", {**item("book"), "lead_id": None}) is None


def test_a_number_books_the_offered_time_once_per_message() -> None:
    f, repo = flow()
    r = f.handle("tok", item("2"))
    assert r is not None and r.text.startswith("Done. Your visit is booked for Tuesday, 3 November at 11:00 am")
    (_, (choice, visit_id)), = repo.calls
    assert choice == 2 and visit_id == uuid.uuid5(uuid.NAMESPACE_URL, f"sme-ai-appointment:{TENANT}:{LEAD}:{ENQ}")
    for text in (" 3. ", "3)", "1"):
        assert f.handle("tok", item(text)) is not None


def test_a_number_with_no_offer_is_an_ordinary_message() -> None:
    f, _ = flow(choice={"status": "no_offer"})
    assert f.handle("tok", item("2")) is None
    f2, _ = flow(choice={"status": "bad_choice"})
    assert f2.handle("tok", item("9")) is None


def test_a_time_that_was_just_taken_offers_new_ones() -> None:
    f, repo = flow(choice={"status": "taken"})
    r = f.handle("tok", item("1"))
    assert r is not None and r.text.startswith("Sorry, that time was just taken") and "1) " in r.text
    assert [c[0] for c in repo.calls] == ["choice", "next", "offer"]


def test_just_taken_is_said_only_when_it_was() -> None:
    f, _ = flow(choice={"status": "too_near"})
    r = f.handle("tok", item("1"))
    assert r is not None and r.text.startswith("Sorry, that time can no longer be booked. These times are free:\n1) ")
    f, _ = flow(choice={"status": "not_open"})   # the shop changed its hours: the times, and no reason that is not true
    r = f.handle("tok", item("1"))
    assert r is not None and r.text.startswith("These times are free:\n1) ")


def test_a_number_when_the_shop_booked_a_visit_meanwhile_makes_no_second_one() -> None:
    f, repo = flow(choice={"status": "have_visit", "starts_at": T1.isoformat()})
    r = f.handle("tok", item("2"))
    assert r is not None and r.text == bt.render("have_visit", "en", starts_at=T1) and [n for n, _ in repo.calls] == ["choice"]


def test_a_late_number_whose_time_cannot_be_had_is_the_teams() -> None:
    f, repo = flow(number={"status": "late"}, choice={"status": "taken"}, found={"status": "late", "starts_at": None})
    r = f.handle("tok", item("1"))
    assert r is not None and r.late and r.text == "" and noted(repo) == [(True, "follow_up", REQUEST, None)]
    f, repo = flow(number={"status": "late"}, choice={"status": "no_offer"})   # an ordinary "1"
    assert f.handle("tok", item("1")) is None and noted(repo) == []


def test_nothing_free_says_so_and_a_person_follows() -> None:
    none: dict[str, Any] = {"offer_id": None, "offered": [], "reason": "no_free_slot"}
    f, repo = flow(offer=none)
    r = f.handle("tok", item("book a slot"))
    assert r is not None and r.text.startswith("Sorry, there is no free time") and noted(repo) == [(True, "follow_up", REQUEST, None)]
    f, repo = flow(offer=none, next={"visit_id": str(uuid.UUID(int=9)), "starts_at": T1.isoformat()})
    r = f.handle("tok", item("reschedule"))
    assert r is not None and r.text.startswith("Sorry, there is no free time") and noted(repo) == [(True, "follow_up", changed_line("move", T1), None)]
    f, _ = flow(offer=none, note=RepositoryError())   # nobody would know of it: nothing is promised
    r = f.handle("tok", item("book a slot"))
    assert r is not None and r.text == bt.TEMPLATES["en"]["not_passed"]


def test_free_times_are_looked_for_eight_days_ahead() -> None:
    asked: list[dict[str, Any]] = []

    def call(token: str, name: str, args: dict[str, Any]) -> dict[str, Any]:
        asked.append(args)
        return {}

    rpc: Any = SimpleNamespace(object=call)
    PostgrestAutoReplyRepository("http://x", "k", rpc=rpc).offer_slots("tok", TENANT, LEAD, "en", None)
    assert asked[0]["p_days"] == 8


def test_a_wish_that_is_hours_late_is_the_teams_and_a_late_number_is_still_a_number() -> None:
    late = {"status": "late", "visit_id": str(uuid.UUID(int=9)), "starts_at": T1.isoformat()}
    for text, wish, line in (("cancel", "cancel", changed_line("cancel", T1)), ("cancel it", "tell", REQUEST_CHANGED)):
        f, repo = flow(cancel={**late, "wish": wish})
        r = f.handle("tok", item(text))
        assert r is not None and r.late and r.text == "" and noted(repo) == [(True, "follow_up", line, None)]
    for text, line in (("Reschedule", changed_line("move", T1)), ("cancel my order", REQUEST_CHANGED)):
        f, repo = flow(found=late)
        r = f.handle("tok", item(text))
        assert r is not None and r.late and noted(repo) == [(True, "follow_up", line, None)]
    f, repo = flow(found={"status": "late", "visit_id": None, "starts_at": None})   # no visit: an ordinary message, and no item about one
    assert f.handle("tok", item("cancel my order")) is None and noted(repo) == []
    f, repo = flow(number={"status": "late"})
    r = f.handle("tok", item("1"))
    assert r is not None and r.text.startswith("Done.") and "choice" in [n for n, _ in repo.calls]
    f, _ = flow(found=late, note=RepositoryError())
    with pytest.raises(RuntimeError):   # tried again: never lost
        f.handle("tok", item("Reschedule"))


def test_the_usual_reply_sends_nothing_for_a_late_wish() -> None:
    class Usual(FakeBooking):
        def pending(self, token: str, limit: int) -> list[dict[str, Any]]:
            return [item("Reschedule")]

        def skip(self, token: str, enquiry_id: uuid.UUID, note: str) -> dict[str, Any]:
            assert len(note) <= 60
            self.calls.append(("skip", note))
            return {}

    repo = Usual(found={"status": "late", "starts_at": T1.isoformat()})
    result = AutoReplyRunner(repo, SimpleNamespace()).run("tok")  # type: ignore[arg-type]
    assert [n for n, _ in repo.calls] == ["next", "note", "skip"] and result.skipped == 1 and result.failed == 0


NO_HOURS: dict[str, Any] = {"offer_id": None, "offered": [], "reason": "no_hours"}
OPEN: dict[str, Any] = {"visit_id": None, "request_open": True}


def noted(repo: FakeBooking) -> list[Any]:
    return [args for name, args in repo.calls if name == "note"]


@pytest.mark.parametrize(
    ("text", "language"),
    [
        ("Can I visit Tuesday 5 pm?", "en"),
        ("Can I visit next Wednesday with 4 people?", "en"),
        ("I want to book a visit tomorrow", "en"),
        ("మంగళవారం సాయంత్రం 5 గంటలకు అపాయింట్‌మెంట్ కావాలి", "te"),
        ("मंगलवार शाम 5 बजे का अपॉइंटमेंट चाहिए", "hi"),
        ("ಮಂಗಳವಾರ ಸಂಜೆ 5 ಗಂಟೆಗೆ ಅಪಾಯಿಂಟ್‌ಮೆಂಟ್ ಬೇಕು", "kn"),
    ],
)
def test_without_saved_opening_hours_the_request_goes_to_the_team_as_a_fixed_line(text: str, language: str) -> None:
    f, repo = flow(offer=NO_HOURS)
    r = f.handle("tok", item(text))
    assert r is not None and r.language == language and r.text == bt.TEMPLATES[language]["request_passed"] and not r.hold
    assert noted(repo) == [(True, "follow_up", REQUEST, None)]   # no date from us
    assert "?" not in r.text and not any(ch.isdigit() for ch in r.text), "nothing is asked and no time is said"


@pytest.mark.parametrize(
    "text",
    [
        "Are you open on Sunday?", "Good morning", "Can you deliver tomorrow?", "I can't come tomorrow", "Tuesday 5 pm",
        "ఆదివారం తెరిచి ఉంటారా?", "శుభోదయం", "రేపు డెలివరీ చేయగలరా?", "రేపు రాలేను", "మార్చి 5న డెలివరీ కావాలి", "మార్చిలో పెళ్లి ఉంది",
        "रविवार को खुला है?", "सुप्रभात", "कल डिलीवरी कर सकते हैं?", "मैं कल नहीं आ सकता", "मार्च में शादी है",
        "ಭಾನುವಾರ ತೆರೆದಿರುತ್ತದೆಯೇ?", "ಶುಭೋದಯ", "ನಾಳೆ ಡೆಲಿವರಿ ಮಾಡಬಹುದಾ?", "ನಾಳೆ ಬರಲು ಆಗುವುದಿಲ್ಲ",
    ],
)
def test_everything_else_goes_to_the_ordinary_answer(text: str) -> None:
    f, repo = flow(offer=NO_HOURS, **{"next": OPEN})
    history = [{"who": "customer", "text": "Can I visit?"}, {"who": "business", "text": bt.TEMPLATES["en"]["request_passed"]}]
    assert f.handle("tok", {**item(text), "history": history}) is None and repo.calls == []


@pytest.mark.parametrize(
    ("text", "language"),
    [
        ("Please change the time to Friday", "en"), ("CANCEL", "en"), ("RESCHEDULE", "en"),
        ("సమయం మార్చండి", "te"), ("సమయం మార్చాలి", "te"), ("టైమ్ మార్చి 6 గంటలకి పెట్టండి", "te"), ("రద్దు చేయండి", "te"),
        ("समय बदल दीजिए", "hi"), ("रद्द कर दीजिए", "hi"),
        ("ಸಮಯ ಬದಲಿಸಿ", "kn"), ("ರದ್ದು ಮಾಡಿ", "kn"),
    ],
)
def test_change_and_cancel_while_a_request_is_open_update_it_and_say_so(text: str, language: str) -> None:
    f, repo = flow(offer=NO_HOURS, cancel={"status": "no_visit"}, note={"outcome": "updated"}, **{"next": OPEN})
    r = f.handle("tok", item(text))
    assert r is not None and r.language == language and r.text == bt.TEMPLATES[language]["team_told"]
    assert noted(repo) == [(True, "follow_up", REQUEST_CHANGED, None)] and "offer" not in [c[0] for c in repo.calls]


@pytest.mark.parametrize(("text", "language"), [("cancel", "en"), ("Please change the time", "en"), ("రద్దు చేయండి", "te"), ("समय बदल दीजिए", "hi"), ("ರದ್ದು ಮಾಡಿ", "kn")])
def test_change_and_cancel_go_to_the_team_after_it_dealt_with_the_request(text: str, language: str) -> None:
    f, repo = flow(offer=NO_HOURS, cancel={"status": "no_visit"}, **{"next": {"visit_id": None, "no_hours": True}})
    r = f.handle("tok", item(text))
    assert r is not None and r.text == bt.TEMPLATES[language]["team_told"] and noted(repo) == [(True, "follow_up", REQUEST_CHANGED, None)]
    f, repo = flow(cancel={"status": "no_visit"})   # saved hours: as before
    r = f.handle("tok", item(text))
    assert r is not None and r.text == bt.TEMPLATES[language]["no_visit"] and noted(repo) == []


@pytest.mark.parametrize("text", ["I can't visit tomorrow", "Sorry, I can’t come for my appointment", "We cannot visit on Sunday", "రేపు అపాయింట్‌మెంట్‌కి రాలేను", "कल अपॉइंटमेंट पर नहीं आ सकता", "ನಾಳೆ ಅಪಾಯಿಂಟ್‌ಮೆಂಟ್‌ಗೆ ಬರಲು ಆಗುವುದಿಲ್ಲ"])
def test_i_cannot_come_makes_no_visit_request(text: str) -> None:
    for have in ({"visit_id": None, "no_hours": True}, OPEN):
        f, repo = flow(offer=NO_HOURS, **{"next": have})
        assert f.handle("tok", item(text)) is None and noted(repo) == [] and "offer" not in [c[0] for c in repo.calls]
    f, repo = flow(**{"next": {"visit_id": str(uuid.uuid4()), "starts_at": T1.isoformat()}})   # a booked visit: they hear how to cancel it
    r = f.handle("tok", item(text))
    assert r is not None and "CANCEL" in r.text


@pytest.mark.parametrize(
    "text",
    [
        "I can't come Tuesday, please book Friday", "I can't come Tuesday, can I visit Friday?", "I can't make it, give me another appointment on Friday",
        "మంగళవారం రాలేను, శుక్రవారం బుక్ చేయండి", "मंगलवार को नहीं आ सकता, शुक्रवार की बुकिंग कर दीजिए", "ಮಂಗಳವಾರ ಬರಲು ಆಗುವುದಿಲ್ಲ, ಶುಕ್ರವಾರ ಬುಕ್ ಮಾಡಿ",
    ],
)
def test_i_cannot_come_but_another_day_is_a_request(text: str) -> None:
    f, repo = flow(offer=NO_HOURS)
    assert f.handle("tok", item(text)) is not None and noted(repo) == [(True, "follow_up", REQUEST, None)]


def test_a_visit_the_team_booked_is_moved_by_the_team_when_there_are_no_saved_hours() -> None:
    f, repo = flow(offer=NO_HOURS, **{"next": {"visit_id": str(uuid.uuid4()), "starts_at": T1.isoformat()}})
    r = f.handle("tok", item("reschedule to Friday please"))
    assert r is not None and r.text == bt.TEMPLATES["en"]["team_told"] and noted(repo) == [(True, "follow_up", REQUEST_CHANGED, None)]


@pytest.mark.parametrize("answer", [{"outcome": "nothing"}, {"outcome": "not_found"}, {}, RepositoryError()])
def test_nothing_is_promised_when_the_request_cannot_be_written_down(answer: Any) -> None:
    for text in ("Can I visit Tuesday 5 pm?", "cancel"):
        f, _ = flow(offer=NO_HOURS, cancel={"status": "no_visit"}, note=answer, **{"next": OPEN})
        r = f.handle("tok", item(text))
        assert r is not None and r.text == bt.TEMPLATES["en"]["not_passed"] and "team" not in r.text


def test_the_teams_lines_fit_the_list_and_carry_nothing_of_the_customer() -> None:
    f, repo = flow(offer=NO_HOURS)
    f.handle("tok", item("Book a visit, I am Asha, 98765 43210, a.b@c.in"))
    assert noted(repo) == [(True, "follow_up", REQUEST, None)] and len(REQUEST) <= 120 and len(REQUEST_CHANGED) <= 120


def test_when_the_owner_has_not_switched_booking_on_nothing_changes() -> None:
    f, _ = flow(offer={"offer_id": None, "offered": [], "reason": "off"})
    assert f.handle("tok", item("book")) is None


def test_reschedule_needs_a_visit_and_moves_that_one() -> None:
    f, repo = flow()
    r = f.handle("tok", item("RESCHEDULE"))
    assert r is not None and r.text.startswith("I could not find a visit")
    visit = uuid.uuid4()
    f2, repo2 = flow(**{"next": {"visit_id": str(visit), "starts_at": T1.isoformat()}})
    r2 = f2.handle("tok", item("Reschedule please"))
    assert r2 is not None and "1) " in r2.text and repo2.calls == [("next", None), ("offer", ("en", visit))]
    f3, _ = flow(choice={"status": "booked", "starts_at": T2.isoformat(), "moved": True})
    r3 = f3.handle("tok", item("1"))
    assert r3 is not None and r3.text.startswith("Done. Your visit is moved to")


def test_a_second_booking_request_tells_them_about_the_first() -> None:
    f, repo = flow(**{"next": {"visit_id": str(uuid.uuid4()), "starts_at": T1.isoformat()}})
    r = f.handle("tok", item("I want to book"))
    assert r is not None and r.text.startswith("You already have a visit on Tuesday, 3 November at 11:00 am") and repo.calls == [("next", None)]


def test_cancel_cancels_their_own_visit() -> None:
    f, _ = flow()
    r = f.handle("tok", item("cancel"))
    assert r is not None and r.text.startswith("Your visit is cancelled:\nTuesday, 3 November at 11:00 am.")   # which one
    f2, _ = flow(cancel={"status": "no_visit"})
    r2 = f2.handle("tok", item("CANCEL my booking"))
    assert r2 is not None and r2.text.startswith("I could not find a visit")


def test_telugu_goes_out_and_carries_an_english_gloss() -> None:
    f, _ = flow()
    r = f.handle("tok", item("అపాయింట్‌మెంట్ బుక్ చేయాలి"))
    assert r is not None and r.language == "te" and r.hold is False and r.gloss_en is not None and r.gloss_en.startswith("These times are free")
    assert "1) Tuesday, 3 November, ఉదయం 11 గంటలకి\n2) Tuesday, 3 November, ఉదయం 11:30 కి" in r.text


def test_every_booking_reply_goes_out_and_keeps_the_parts_of_the_english_one() -> None:
    assert all(bt.is_approved(language) for language in bt.TEMPLATES)
    for language, words in bt.TEMPLATES.items():
        for kind, text in words.items():
            for part in ("{when}", "{list}", "RESCHEDULE", "CANCEL"):
                assert (part in text) == (part in bt.TEMPLATES["en"][kind]), (language, kind, part)


def test_every_language_has_every_message_and_names_no_place_or_price() -> None:
    place = ("shop", "store", "showroom", "షాపు", "దుకాణ", "दुकान", "ಅಂಗಡಿ")
    assert set(bt.TEMPLATES) == {"en", "te", "hi", "kn"}
    for language, words in bt.TEMPLATES.items():
        assert set(words) == set(bt.TEMPLATES["en"]), language
        for kind, text in words.items():
            assert not any(p in text.casefold() for p in place), (language, kind)
            assert ("{list}" in text) == ("{list}" in bt.TEMPLATES["en"][kind]) and ("{when}" in text) == ("{when}" in bt.TEMPLATES["en"][kind]), (language, kind)


@pytest.mark.parametrize("language", ["en", "te", "hi", "kn"])
def test_every_message_renders(language: str) -> None:
    for kind in bt.TEMPLATES["en"]:
        text = bt.render(kind, language, starts_at=T1, slots=[T1, T2])  # type: ignore[arg-type]
        assert text and "{" not in text
