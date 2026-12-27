"""RESCHEDULE and CANCEL after our own visit message are always answered (27 Dec 2026; app/autoreply/visit_words.py). Made-up data. What the database hands over and refuses is pgTAP 498."""

# ruff: noqa: E501

from __future__ import annotations

import uuid
from types import SimpleNamespace
from typing import Any

import pytest

from app.autoreply.booking import REQUEST_CHANGED, BookingFlow, changed_line, team_line
from app.autoreply.runner import AutoReplyRunner
from app.autoreply.visit_words import VisitWordsRunner
from app.autoreply.wiring import build_visit_words
from app.scheduler.worker import Worker
from app.tenancy.repository import RepositoryError, TokenRejected
from app.visits import booking_texts as bt
from app.visits import confirm_texts
from app.visits.confirm_send import send_args
from tests.test_appointment_chat import ENQ, LEAD, NO_HOURS, T1, T2, TENANT, FakeBooking, noted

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

    def skip(self, token: str, enquiry_id: uuid.UUID, note: str) -> dict[str, Any]:
        assert len(note) <= 60
        self.calls.append(("skip", enquiry_id))
        return {}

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


def msg(text: str, *, ours: str | None = None, move_offer: bool = False, **more: Any) -> dict[str, Any]:
    history = [{"who": "business", "text": ours if ours is not None else confirm_texts.render("en", T1, business="City Dental")}]
    return {"tenant_id": str(TENANT), "lead_id": str(LEAD), "enquiry_id": str(ENQ), "text": text, "visit_at": T1.isoformat(), "move_offer": move_offer, "history": history, **more}


def run(text: str, **answers: Any) -> tuple[Repo, dict[str, int]]:
    extra = {k: answers.pop(k) for k in ("ours", "move_offer", "earlier", "which_open", "unpaid", "unread", "late") if k in answers}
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
    for text in ("2", "What does it cost?", "I want to book an appointment", "చీర మార్చాలి", "thank you"):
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
        assert changed_line(wish, T1).startswith(REQUEST_CHANGED) and len(changed_line(wish, T1)) <= 120
    assert team_line(msg("1")) is None and team_line(msg("1", move_offer=True)) == changed_line("move", T1) and team_line(msg("రద్దు చేయండి")) == changed_line("cancel", T1)
    assert team_line(msg("cancel my bill")) == REQUEST_CHANGED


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


WHICH: dict[str, Any] = {"status": "which", "wish": "cancel", "visits": [{"n": 1, "starts_at": T1.isoformat()}, {"n": 2, "starts_at": T2.isoformat()}]}


@pytest.mark.parametrize("text", [
    "cancel చెయ్యొద్దు, నేను వస్తాను", "I don't want to cancel, I am coming", "What is your cancellation policy?", "cancel the saree I asked for", "I won't cancel", "No need to cancel", "Can I cancel later if needed?",
    "Is there any cancellation charge?", "cancel my bill", "cancel the payment link", "క్యాన్సిల్ చెయ్యకండి", "క్యాన్సిల్ చెయ్యొద్దు", "క్యాన్సిల్ చెయ్యవద్దు", "క్యాన్సిల్ చేయను", "cancel cheyyoddu", "cancel cheyyakandi",
    "cancel అవసరం లేదు", "कैंसिल ना करें", "रद्द ना करना", "cancel na karein", "कैंसल करने की ज़रूरत नहीं", "cancel madbedi", "cancel maadabedi", "Sorry, do not cancel, I will come",
    "cancel?", "Cancelled?", "cancel, sorry I want to visit", "na cancel karo", "ಕ್ಯಾನ್ಸಲ್ ಬೇಡ", "visit cancel చేయాలా", "cancel చేస్తే డబ్బులు వస్తాయా", "please cancel tomorrow's class", "cancel my son's appointment", "I cancelled my flight, so I am coming",
    "cancel చెయ్యకపోతే బాగుంటుంది", "कैंसल तो नहीं हुआ?", "ಕ್ಯಾನ್ಸೆಲ್ ಆಗಿದೆಯಾ", "cancel karna mat", "रद्द न करें", "Did you cancel my visit", "visit cancel ayinda",
    "na visit cancel karo", "na visit cancel", "na visit cancel cheyyakandi", "na cancel cheyandi", "na visit cancel chesara", "cancel chesara", "cancel cheseyaku", "can you cancel it", "cancel it?", "don't cancel it", "cancel this order", "cancel it for my brother",
])  # fmt: skip
def test_only_a_clear_cancel_cancels(text: str) -> None:
    for on in (True, False):   # the step for our visit messages, and the usual chat
        repo = Repo([msg(text)])
        if on:
            VisitWordsRunner(repo).run("tok")
            said, language = repo.said()[0][:2]
        else:
            reply = BookingFlow(repo).handle("tok", msg(text))
            assert reply is not None
            said, language = reply.text, reply.language
        assert "cancel" not in [n for n, _ in repo.calls] and "offer" not in [n for n, _ in repo.calls]
        assert said == bt.render("have_visit", language, starts_at=T1), "the visit, its time, and the two words"
        assert noted(repo) == [(True, "follow_up", REQUEST_CHANGED, None)], "and a person reads it"


@pytest.mark.parametrize("text", [
    "cancel", "CANCEL.", "Cancel!!", "cancell", "cancel please", "Please cancel my appointment, thank you", "I want to cancel my visit", "I want to cancel", "visit cancel చేయండి", "క్యాన్సెల్", "కేన్సిల్ చేయండి", "नमस्ते, कैन्सल कर दीजिए",
    "केंसल कर दो", "ಕ್ಯಾನ್ಸೆಲ್ ಮಾಡಿ", "cancel cheyandi", "cancel kar do", "cancel maadi", "cancel 🙏", "నా విజిట్ క్యాన్సిల్ చేయండి అండి", "मेरी विज़िट कैंसल कर दीजिए", "visit వద్దండి", "నాకు visit వద్దు", "विज़िट नहीं चाहिए", "ವಿಸಿಟ್ ಬೇಡ",
    "cancel it", "Please cancel it, thanks", "cancel this", "I want to cancel this", "cancel this visit", "na visit cancel cheyandi", "na appointment cancel chesey", "cancel chesey", "visit cancel chesei", "క్యాన్సిల్ చేసెయ్",
])  # fmt: skip
def test_a_clear_cancel_and_its_spellings(text: str) -> None:
    repo, done = run(text)
    assert [n for n, _ in repo.calls] == ["cancel", "submit"] and done["answered"] == 1 and noted(repo) == []


@pytest.mark.parametrize("text", ["చీర మార్చాలి", "address మార్చారా?", "साड़ी बदलनी है", "ಸೀರೆ ಬದಲಿಸಬಹುದಾ", "time మార్చకండి, వస్తున్నాను", "Don't reschedule, I am coming", "टाइम मत बदलना", "ಟೈಮ್ ಬದಲಿಸಬೇಡಿ", "no need to change the time"])
def test_no_times_for_another_change_or_for_do_not_change(text: str) -> None:
    repo, _ = run(text)
    assert "offer" not in [n for n, _ in repo.calls]
    assert BookingFlow(repo).handle("tok", msg(text)) is None or repo.said()


@pytest.mark.parametrize("text", ["RESCHEDULE", "Reschedule please", "reschedule to Friday", "I can't come, please change the time", "మంగళవారం రాలేను, time మార్చండి", "कल नहीं आ सकता, टाइम बदलिए", "ಸಮಯ ಬದಲಿಸಿ"])
def test_a_wish_for_another_time(text: str) -> None:
    assert "1) " in run(text)[0].said()[0][0]


@pytest.mark.parametrize("text", [
    "delivery date మార్చండి", "డెలివరీ డేట్ మార్చండి", "order date change చేయండి", "ఆర్డర్ తేదీ మార్చాలి", "डिलीवरी की तारीख बदल दीजिए", "ऑर्डर की डेट बदलनी है", "ಡೆಲಿವರಿ ದಿನಾಂಕ ಬದಲಿಸಿ", "ಆರ್ಡರ್ ಡೇಟ್ ಬದಲಿಸಿ", "change the date of my order",
    "please change the date, I want the delivery on Friday", "reschedule my delivery", "postpone the delivery date", "delivery slot change cheyandi", "order date change karo",
])  # fmt: skip
def test_the_date_of_an_order_is_not_the_visits(text: str) -> None:
    asked = any(w in text for w in ("I want the delivery", "reschedule"))   # not clear: they hear which visit they have; else it is an ordinary message
    assert len(run(text)[0].said()) == int(asked)
    for repo in (run(text)[0], Repo([])):
        reply = None if repo.items else BookingFlow(repo).handle("tok", msg(text))
        assert "offer" not in [n for n, _ in repo.calls] and "1) " not in (reply.text if reply else "")


@pytest.mark.parametrize("text", ["change the visit date, my order comes later", "order ready కాలేదు, visit date మార్చండి"])
def test_a_visit_that_is_named_is_moved_all_the_same(text: str) -> None:
    assert "1) " in run(text)[0].said()[0][0]


def test_the_database_is_told_what_kind_of_cancel_it_is() -> None:
    for wish, texts_ in {"cancel": ("Cancel", "I want to cancel", "cancel cheyandi", "cancel booking"), "cancel_it": ("cancel it", "Please cancel this, thanks"),
                         "cancel_visit": ("cancel my visit", "visit cancel cheyandi", "visit వద్దు", "అపాయింట్మెంట్ cancel", "मेरी विज़िट कैंसल कर दीजिए", "ವಿಸಿಟ್ ಬೇಡ")}.items():
        for text in texts_:
            assert run(text)[0].wishes == [wish], text
    assert run("thanks", earlier=["cancel it"])[0].wishes == ["cancel_it"]


def test_a_cancel_behind_something_else_cancels_nothing_and_a_person_reads_it() -> None:
    for text in ("Cancel", "cancel it"):   # what "behind something else" is: pgTAP 498, section M
        repo, done = run(text, cancel={"status": "visit", "wish": "tell"})
        assert repo.said()[0][0] == bt.render("have_visit", "en", starts_at=T1) and noted(repo) == [(True, "follow_up", REQUEST_CHANGED, None)] and done["answered"] == 1
        assert team_line(msg(text, about_visit=False)) == REQUEST_CHANGED and team_line(msg(text, about_visit=True)) == changed_line("cancel", T1)
    assert team_line(msg("cancel my visit", about_visit=False)) == changed_line("cancel", T1)
    repo, _ = run("Cancel", cancel={**WHICH, "wish": "tell"})
    assert repo.said()[0][0] == bt.render("which", "en", slots=[T1, T2]) and len(noted(repo)) == 1
    usual = FakeBooking(cancel={"status": "no_visit", "linked": False})
    assert BookingFlow(usual).handle("tok", msg("cancel it")) is None and noted(usual) == []


@pytest.mark.parametrize("text", ["Thank you", "ok thanks", "thanks andi", "🙏", "🙏🏽🙏🏽", "ధన్యవాదాలు", "बहुत धन्यवाद", "ಧನ್ಯವಾದಗಳು"])
def test_a_thank_you_behind_a_cancel_leaves_the_cancel(text: str) -> None:
    repo, done = run(text, earlier=["Hello", "Cancel"])
    assert [n for n, _ in repo.calls] == ["cancel", "submit"] and done["answered"] == 1
    assert team_line(msg(text, earlier=["Cancel"])) == changed_line("cancel", T1)
    for earlier in (["Cancel", "[audio]"], ["Cancel", "hello"], ["do not cancel"], ["visit వద్దు"]):
        assert "cancel" not in [n for n, _ in run(text, earlier=earlier)[0].calls], earlier
    repo, done = run(text)
    assert done["other"] == 1


@pytest.mark.parametrize("text", ["no thanks", "no thank you", "thanks, I will come", "thanks?", "thanks but no", "ok"])
def test_more_than_a_thank_you_cancels_nothing(text: str) -> None:
    repo, _ = run(text, earlier=["Cancel"])
    assert "cancel" not in [n for n, _ in repo.calls] and repo.said()[0][0].startswith(bt.render("have_visit", "en", starts_at=T1)[:20])


def test_a_voice_message_behind_it_may_take_it_back() -> None:
    cases: list[tuple[str, dict[str, Any]]] = [("Cancel", {}), ("2", {"which_open": True}), ("2", {"move_offer": True})]
    for text, more in cases:
        repo, _ = run(text, unread=True, **more)
        assert not {"cancel", "choice", "number"} & {n for n, _ in repo.calls} and repo.said()[0][0] == bt.render("have_visit", "en", starts_at=T1)
        assert noted(repo) == [(True, "follow_up", REQUEST_CHANGED, None)] and team_line(msg(text, unread=True, **more)) == REQUEST_CHANGED
    assert run("2", unread=True)[1]["other"] == 1


def test_two_visits_are_asked_about_and_the_number_names_one() -> None:
    repo, _ = run("cancel", cancel=WHICH)
    assert repo.said()[0][0] == bt.render("which", "en", slots=[T1, T2]) and noted(repo) == []
    repo, _ = run("2", which_open=True, number={"status": "cancelled", "wish": "cancel", "starts_at": T2.isoformat()})
    assert repo.said()[0][0].startswith("Your visit is cancelled:\nTuesday, 3 November at 11:30 am")
    repo, _ = run("2", which_open=True, number={"status": "visit", "wish": "move", "visit_id": str(VISIT), "starts_at": T2.isoformat()})
    assert ("offer", ("en", VISIT)) in repo.calls and "choice" not in [n for n, _ in repo.calls]


def test_what_they_wrote_last_counts() -> None:
    for text in ("Sorry, I will come", "hello?"):   # after an unanswered "Cancel": nothing is cancelled, they hear which visit they have
        repo, _ = run(text, earlier=["Cancel"])
        assert repo.said()[0][0] == bt.render("have_visit", "en", starts_at=T1) and "cancel" not in [n for n, _ in repo.calls]
    assert run("hello?", earlier=["thank you"])[1]["other"] == 1
    for status in ("newer", "wait"):   # nothing is done, answered or marked: it is looked at again
        repo, done = run("cancel", cancel={"status": status})
        assert [n for n, _ in repo.calls] == ["cancel"] and sum(done.values()) == 0
        usual = Confirming([msg("cancel")], cancel={"status": status})
        result = AutoReplyRunner(usual, SimpleNamespace()).run("tok")  # type: ignore[arg-type]
        assert [n for n, _ in usual.calls] == ["cancel"] and result.failed == 0 and result.answered == 0


def test_an_unpaid_account_changes_nothing_and_the_team_is_told() -> None:
    for text, line in (("cancel", changed_line("cancel", T1)), ("Reschedule", changed_line("move", T1)), ("cancel my bill", REQUEST_CHANGED)):
        repo, done = run(text, unpaid=True)
        assert [n for n, _ in repo.calls] == ["note", "skip", "seen"] and noted(repo)[0][2] == line and done == {"answered": 0, "team": 1, "other": 0, "failed": 0}
    assert run("thank you", unpaid=True)[1]["other"] == 1
    repo, done = run("cancel", unpaid=True, note=RepositoryError())
    assert done["failed"] == 1 and "seen" not in [n for n, _ in repo.calls]
    assert run("cancel", submit={"outcome": "unpaid"})[1]["team"] == 1


def test_a_message_hours_old_is_not_answered_and_the_team_is_told() -> None:
    """The first run after an outage, or after the release, finds a RESCHEDULE from hours ago (27 Dec: 12:37 answered at 17:09): no answer, nothing moved or cancelled, an open item (migration 20261231998856)."""
    for text, line in (("cancel", changed_line("cancel", T1)), ("Reschedule", changed_line("move", T1))):
        repo, done = run(text, late=True, move_offer=True)
        names = [n for n, _ in repo.calls]
        assert not {"submit", "offer", "choice", "cancel", "next"} & set(names)
        assert names[-2:] == ["skip", "seen"]
        assert noted(repo)[0][2] == line and done["team"] == 1
    for text in ("thank you", "What does it cost?", "2"):   # not about the visit: nobody was told, so the usual reply still answers it
        repo, done = run(text, late=True)
        assert [n for n, _ in repo.calls] == ["seen"] and done == {"answered": 0, "team": 0, "other": 1, "failed": 0}
    repo, done = run("cancel", late=True, note=RepositoryError())
    assert done["failed"] == 1 and "seen" not in [n for n, _ in repo.calls]
    assert run("cancel", late=False)[1]["answered"] == 1   # the same message within 2 hours is answered as before


def test_a_late_number_has_its_time_when_the_offer_stands_and_the_time_is_free() -> None:
    repo, done = run("1", late=True, move_offer=True, choice={"status": "booked", "starts_at": T1.isoformat(), "moved": True})
    assert repo.said()[0][0].startswith("Done. Your visit is moved to") and noted(repo) == [] and done["answered"] == 1
    for status in ("no_offer", "bad_choice", "taken", "too_near", "not_open", "no_visit"):   # anything else is late: the team, no message
        repo, done = run("1", late=True, move_offer=True, choice={"status": status}, found={"status": "late", "wish": "move", "starts_at": T1.isoformat()})
        assert repo.said() == [] and noted(repo)[0][2] == changed_line("move", T1) and done["team"] == 1, status
        assert [n for n, _ in repo.calls][-2:] == ["skip", "seen"] and "offer" not in [n for n, _ in repo.calls]


def test_a_number_for_a_visit_the_shop_cancelled_meanwhile_is_the_teams() -> None:
    repo, done = run("2", move_offer=True, choice={"status": "no_visit", "starts_at": T1.isoformat()})
    assert repo.said()[0][0] == bt.TEMPLATES["en"]["team_told"] and noted(repo)[0][2] == changed_line("move", T1) and done["answered"] == 1


def test_the_database_may_still_refuse_a_late_answer() -> None:
    """Read just before 2 hours and answered just after: the database makes no message (outcome 'late') and the team is told."""
    assert run("Reschedule", submit={"outcome": "late"})[1]["team"] == 1
    repo, done = run("Reschedule", found={"status": "late"})   # late between the list and the answer
    assert [n for n, _ in repo.calls] == ["next", "note", "skip", "seen"] and done["team"] == 1 and noted(repo)[0][2] == changed_line("move", T1)


def test_the_same_number_again_is_answered_once() -> None:
    usual, words = chosen(True, due=[])
    for repo in (usual, words):
        repo.calls.clear()
        repo.a["choice"] = {**repo.a["choice"], "replayed": True, "confirmed": True}
    AutoReplyRunner(usual, SimpleNamespace(), visit_confirm=True).run("tok")  # type: ignore[arg-type]
    VisitWordsRunner(words, visit_confirm=True).run("tok")
    assert usual.said() == words.said() == []


def test_a_second_word_is_answered_in_the_language_of_our_message_too() -> None:
    item = msg("cancel", ours=confirm_texts.render("te", T1, business="City Dental"))
    item["history"].append({"who": "customer", "text": "Cancel"})
    repo = Repo([item])
    VisitWordsRunner(repo).run("tok")
    assert repo.said()[0][1] == "te"
