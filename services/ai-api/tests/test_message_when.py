"""When does my message go, and did it go? (owner, 25 Dec 2026, 23:44 India time: "Sending ... in 30 seconds" for a message the quiet hours hold until 9:00, and "when will that message reaches him?" answered "I have not looked
anything up".) The first answer says the real time, the question is answered from the message's own state, "send now" makes exactly one message and never skips the night."""

# ruff: noqa: E501

from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from app.assistant.honest import NOTHING_DONE
from app.browser_voice.session import VoiceSession
from app.outbox import night
from app.outbox.adapter import LocalFakeAdapter
from app.outbox.service import message_out
from app.turns import act
from app.turns import message_when as mw
from app.whatsapp.not_sent import explain
from tests.dr_tasks_fakes import FakeOutbox, plan_answer
from tests.fakes import auth, make_client
from tests.outbox_fakes import FakeOutbox as RouteOutbox
from tests.outbox_fakes import message_row
from tests.suppression_fakes import RING, FakeSuppression
from tests.test_act_now import world
from tests.test_ea_turns import done, events, names, text_of, turn
from tests.test_outbox_routes import BASE as OUTBOX_BASE

NOW = datetime(2026, 12, 25, 18, 14, tzinfo=UTC)          # 23:44 in India
NINE = datetime(2026, 12, 26, 3, 30, tzinfo=UTC)          # 9:00 in India
OWNER_ASKS = "when will that message reaches him?"        # the owner's own words
SEND = plan_answer(channel="whatsapp", selectors=[{"name": "Babu Rao"}], goal="Say hello", message_text="How are you?", questions=[], template="custom")


def next_nine() -> str:
    """A real coming 9:00 in India: the turn reads the real clock."""
    local = datetime.now(night.IST)
    at = local.replace(hour=9, minute=0, second=0, microsecond=0)
    return (at if at > local else at + timedelta(days=1)).astimezone(UTC).isoformat()


# ============================================================================ the time, in words
def test_the_time_is_said_in_india_time_and_today_after_midnight() -> None:
    assert night.said(NINE, "en", NOW) == "tomorrow at 9:00 in the morning"
    assert night.said(NINE, "en", NOW + timedelta(hours=1)) == "today at 9:00 in the morning", "00:44 in India"
    assert night.said(NINE, "te", NOW) == "రేపు ఉదయం 9:00 గంటలకు"
    assert night.said(NINE, "hi", NOW) == "कल सुबह 9:00 बजे"
    assert night.said(NINE, "kn", NOW) == "ನಾಳೆ ಬೆಳಿಗ್ಗೆ 9:00 ಗಂಟೆಗೆ"
    assert night.said(NINE, "ta", NOW) == night.said(NINE, "en", NOW)
    assert night.said(NOW, "en", NOW) == "today at 11:44 at night" and night.said(NOW - timedelta(days=9), "en", NOW).startswith("on 16 December at ")


@pytest.mark.parametrize(("status", "at", "expected"), [
    ("queued", NINE, NINE), ("queued", NINE.isoformat(), NINE), ("queued", NINE + timedelta(seconds=30), None), ("queued", NOW + timedelta(seconds=30), None),
    ("queued", NOW - timedelta(hours=14, minutes=44), None), ("sent", NINE, None), ("needs_approval", NINE, None), ("queued", None, None), ("queued", "soon", None),
])
def test_only_a_queued_message_on_the_morning_hour_waits_for_the_morning(status: str, at: Any, expected: Any) -> None:
    assert night.goes_at(status, at, NOW) == expected


# ============================================================================ (1) the first answer
def test_by_night_the_first_answer_says_when_it_goes_and_not_thirty_seconds() -> None:
    box = FakeOutbox(status="needs_approval")
    box.night_until = next_nine()
    client, _, _ = world(SEND, outbox=box)
    evs = events(turn(client, "send a message to Babu Rao and ask How are you?"))
    said = text_of(evs)
    card = next(d["card"] for n, d in evs if n == "work_card")
    assert said.startswith(f"It is night in India, so this goes to {card['recipient']['name']} ") and " at 9:00 in the morning: \"How are you?\"" in said and said.endswith("Tap Undo to stop it.") and "30" not in said
    assert card["state"] == "queued" and card["goes_at"] == night.iso(datetime.fromisoformat(box.night_until)) and card["undo"]["until"] < card["goes_at"]


def test_by_day_nothing_changes() -> None:
    client, _, _ = world(SEND)
    evs = events(turn(client, "send Babu Rao: How are you?"))
    card = next(d["card"] for n, d in evs if n == "work_card")
    assert text_of(evs).startswith(f"Sending to {card['recipient']['name']} in 30 seconds") and card["goes_at"] is None


def test_every_language_has_the_night_words_and_names_the_buttons_own_label() -> None:
    label = json.loads((Path(__file__).resolve().parents[3] / "apps/web/i18n/strings/app.json").read_text("utf-8"))["bv.work.msg.undo"]
    for lang in ("en", "te", "hi", "kn"):
        assert label[lang] in act.NIGHT_UNDO[lang] and label[lang] in act.QUEUED[lang]
        line = act.NIGHT[lang].format(name="Babu Rao", text="Hi", when=night.said(NINE, lang, NOW))
        assert "Babu Rao" in line and "9:00" in line and "{" not in line
        assert "{when}" in act.NIGHT_MANY[lang]


def test_a_message_to_several_people_says_it_on_the_plan_and_at_the_ok() -> None:
    box = FakeOutbox(status="needs_approval")
    box.night_until = next_nine()
    client, _, _ = world(plan_answer(channel="whatsapp", selectors=[{"segment": "all_leads"}], message_text="We are open today.", questions=[], template="custom"), outbox=box)
    first = events(turn(client, "send a whatsapp to all the leads: We are open today."))
    card = next(d for n, d in first if n == "confirm_action")
    assert any("no message goes before" in s and "9:00 in the morning" in s for s in card["steps"])
    conversation = next(d["conversation_id"] for n, d in first if "conversation_id" in d)
    assert "no message goes before" in text_of(events(turn(client, "ok", conversation=conversation)))


# ============================================================================ a time at which it is sure to fail is never promised (review, 25 Dec 2026)
def _acted(**state: Any) -> tuple[str, dict[str, Any], FakeOutbox]:
    box = FakeOutbox(status=state.pop("status", "needs_approval"))
    for k, v in state.items():
        setattr(box, k, v)
    client, _, _ = world(SEND, outbox=box)
    evs = events(turn(client, "send Babu Rao: How are you?"))
    return text_of(evs), next(d["card"] for n, d in evs if n == "work_card"), box


def test_the_window_is_open_now_and_closed_in_the_morning() -> None:
    said, card, box = _acted(night_until=next_nine(), stopped="template_required", window_now=True)
    assert said.startswith("This did not go to ") and "by the morning more than 24 hours will have passed since they wrote" in said and "wait until they write" in said
    assert "9:00" not in said and "30 seconds" not in said and "Undo" not in said
    assert card["state"] == "failed" and card["goes_at"] is None and card["undo"] is None and card["hold_reason"] == "window_closed"


def test_the_window_is_closed_already_by_day_and_by_night() -> None:
    for until in (None, next_nine()):
        said, card, _ = _acted(night_until=until, stopped="template_required")
        assert "More than 24 hours have passed since they wrote" in said and "30 seconds" not in said and "9:00" not in said
        assert card["state"] == "failed" and card["goes_at"] is None and card["hold_reason"] == "window_closed"


def test_it_still_can_go_now_so_send_now_is_offered() -> None:
    said, card, _ = _acted(stopped="template_required", window_now=True, send_now_ok=True)
    assert "only for a few seconds more" in said and mw.wants_send_now("send it now") and '"send it now"' in said
    assert card["state"] == "queued" and card["undo"] is not None and card["goes_at"] is None, "the button is there"
    for lang, words in (("te", "ఇప్పుడే పంపు"), ("hi", "अभी भेजो"), ("kn", "ಈಗಲೇ ಕಳುಹಿಸು")):
        assert words in act.LAST_CHANCE[lang] and mw.wants_send_now(words)


@pytest.mark.parametrize("status", ["needs_approval", "queued"])
def test_a_message_stopped_for_billing_names_no_time(status: str) -> None:
    said, card, _ = _acted(status=status, night_until=next_nine(), stopped="billing")
    assert "Your plan does not allow messages now" in said and "9:00" not in said and "30 seconds" not in said
    assert card["state"] == "queued" and card["goes_at"] is None and card["undo"] is None and card["hold_reason"] is None


def test_a_message_the_policy_let_through_is_looked_at_too() -> None:
    said, card, box = _acted(status="queued", stopped="template_required")
    assert "More than 24 hours" in said and not box.approved and card["hold_reason"] == "window_closed"


def test_several_people_and_billing_no_time() -> None:
    from types import SimpleNamespace

    box = FakeOutbox()
    box.night_until, box.stopped = next_nine(), "billing"
    for lang in ("en", "te", "hi", "kn"):
        assert act.night_line(SimpleNamespace(outbox=box), "t", uuid.uuid4(), lang) == act.BILLING_MANY[lang]


@pytest.mark.parametrize("word", ["billing", "template_required", "window_closed"])
def test_the_question_and_the_outbox_tell_no_time_either(word: str) -> None:
    row = _row("Babu Rao", status="queued", scheduled_for=NINE.isoformat())
    for lang in ("en", "te", "hi", "kn"):
        said = mw.state_words(row, [], lang, NOW, stopped=word)
        assert "9:00" not in said and "Babu Rao" in said and "{" not in said
    client, box, mid = _sendable(scheduled_for=next_nine())
    box.stopped[mid] = word
    got = client.get(f"{OUTBOX_BASE}/outbox/messages/{mid}", headers=auth("a_owner")).json()
    assert got["goes_at"] is None and got["hold_reason"] == (None if word == "billing" else "window_closed") and got["reason"] == "owner_approved"
    del box.stopped[mid]
    got = client.get(f"{OUTBOX_BASE}/outbox/messages/{mid}", headers=auth("a_owner")).json()
    assert got["goes_at"] is not None and got["hold_reason"] == "quiet_hours"


# ============================================================================ (2) the question
ASKED = [
    OWNER_ASKS, "When will it reach him?", "did it go?", "did the message go", "was it sent?", "has it been read?", "Has he read it?", "did she get the message", "is the message delivered?", "when will the message go to Babu Rao?",
    "అది ఎప్పుడు వెళ్తుంది?", "ఆ మెసేజ్ అతనికి ఎప్పుడు చేరుతుంది?", "మెసేజ్ వెళ్ళిందా?", "ఆమె మెసేజ్ చదివిందా?", "మెసేజ్ పంపావా?",
    "वह मैसेज उसे कब मिलेगा?", "मैसेज कब जाएगा?", "क्या मैसेज चला गया?" , "क्या उसने मैसेज पढ़ा?", "क्या मैसेज पहुँच गया?",
    "ಆ ಮೆಸೇಜ್ ಅವರಿಗೆ ಯಾವಾಗ ತಲುಪುತ್ತದೆ?", "ಅದು ಹೋಯ್ತಾ?", "ಮೆಸೇಜ್ ಹೋಯಿತಾ?", "ಅವರು ಮೆಸೇಜ್ ಓದಿದ್ದಾರಾ?", "ಮೆಸೇಜ್ ಯಾವಾಗ ಹೋಗುತ್ತದೆ?",
]
NOT_ASKED = [
    "send a message to Babu Rao", "Did Babu go?", "when will he come?", "did she send the message?", "did Asha send a message?", "did I get any message from Asha?", "when did they message us", "read my messages", "show the messages",
    "how do I send a message?", "send it now", "is my order delivered and paid by the bank and packed", "when will the shop open?", "how many messages did we send today?", "will you send a message to all customers tomorrow?",
    "ఆమె మెసేజ్ పంపారా?", "మెసేజ్ పంపు", "क्या उसने मैसेज भेजा?", "मैसेज भेजो", "ಅವರು ಮೆಸೇಜ್ ಕಳಿಸಿದ್ರಾ?", "ಮೆಸೇಜ್ ಕಳುಹಿಸು", "",
]


@pytest.mark.parametrize("text", ASKED)
def test_a_question_about_our_message_is_known(text: str) -> None:
    assert mw.asked(text) is not None


@pytest.mark.parametrize("text", NOT_ASKED)
def test_anything_else_goes_on_as_before(text: str) -> None:
    q = mw.asked(text)
    assert q is None or (q.name and mw.find([_row("Babu Rao")], [], q) is None), q


def _row(name: str, body: str = "How are you?", **kw: Any) -> dict[str, Any]:
    return {"id": str(uuid.uuid4()), "contact_id": str(uuid.uuid5(uuid.NAMESPACE_DNS, name)), "status": "sent", "reason": None, "scheduled_for": None, "claimed_at": None, "sent_at": "2026-12-25T09:05:00+00:00", "failure_code": None, "body": body, "created_at": datetime.now(UTC).isoformat(), "contact": {"full_name": name}, **kw}


def test_which_message_is_meant() -> None:
    asha, babu = _row("Asha Devi", "Your saree is ready"), _row("Babu Rao")
    said = [{"role": "assistant", "body": "Sending to Babu Rao in 30 seconds: \"How are you?\". Tap Undo to stop it."}]
    it, message = mw.asked("did it go?"), mw.asked("did the message go?")
    assert it and message
    assert mw.find([asha, babu], said, it) is babu and mw.find([asha, babu], said, message) is babu, "the one of this talk, not the newest"
    assert mw.find([asha, babu], [], it) is None, "without a message in the talk, \"it\" can be a parcel or a payment"
    assert mw.find([asha, babu], [], message) is asha
    assert mw.find([_row("Asha Devi", created_at="2026-01-01T00:00:00+00:00")], [], message) is None
    named = mw.asked("did the message reach Babu?")
    assert named and named.name == "babu" and mw.find([asha, babu], [], named) is babu
    parcel = mw.asked("did it reach Asha?")
    assert parcel and mw.find([asha, babu], said, parcel) is None, "the talk's message went to somebody else"


def _said(name: str, text: str) -> dict[str, str]:
    return {"role": "assistant", "body": f'Sending to {name} in 30 seconds: "{text}". Tap Undo to stop it.'}


LONG = "Hello, thank you for visiting us last week. We have kept your papers ready and "


def test_two_customers_whose_messages_start_the_same_are_never_mixed_up() -> None:
    """The review of 25 Dec 2026: only the first letters were compared, so "send it now" could take another customer's message."""
    clinic, gym = _row("Asha Devi", LONG + "your report is here."), _row("Babu Rao", LONG + "your membership card is here.")
    for rows in ([clinic, gym], [gym, clinic]):
        assert mw._of_this_talk(rows, [_said("Asha Devi", clinic["body"])]) is clinic and mw._of_this_talk(rows, [_said("Babu Rao", gym["body"])]) is gym
    ravi, kumar = _row("Ravi"), _row("Ravi Kumar")
    for rows in ([ravi, kumar], [kumar, ravi]):
        assert mw._of_this_talk(rows, [_said("Ravi Kumar", "How are you?")]) is kumar, "the same words to both: the whole name decides"
    twin = _row("Ravi", contact_id=str(uuid.uuid4()))
    assert mw._of_this_talk([ravi, twin], [_said("Ravi", "How are you?")]) is None, "two people of one name: never a guess"
    assert mw._of_this_talk([gym], [_said("Asha Devi", gym["body"])]) is None and mw._of_this_talk([_row("Asha Devi", "How are you? Come soon.")], [_said("Asha Devi", "How are you?")]) is None
    line = "\n\nThis message is from the business's AI assistant."
    cut = _row("Asha Devi", "x" * 400 + line)
    assert mw._of_this_talk([cut], [_said("Asha Devi", "x" * 300)]) is cut
    two = _row("Asha Devi", "Hello.\n\nWe are open." + line)
    assert mw._of_this_talk([two], [_said("Asha Devi", "Hello.\n\nWe are open.")]) is two


def test_send_it_now_takes_only_the_message_the_last_answer_is_about() -> None:
    from types import SimpleNamespace

    box, asha = RouteOutbox(), _row("Asha Devi", status="queued", reason="owner_approved", scheduled_for=next_nine())
    box.messages[asha["id"]] = asha
    box.stopped[asha["id"]] = "billing"
    ctx = SimpleNamespace(principal=SimpleNamespace(token="t"), tenant=SimpleNamespace(id=uuid.uuid4()))  # noqa: S106
    runtime = SimpleNamespace(outbox=box)
    elsewhere = [_said("Asha Devi", "How are you?"), {"role": "assistant", "body": "Babu Rao has no visit this week."}]
    assert mw.send_now(runtime, ctx, elsewhere, "en") is None and "outbox_send_now" not in box.names()


STATES = [
    ({"status": "queued", "scheduled_for": NINE.isoformat()}, [], "It has not gone yet. It is night in India, so it goes to Babu Rao tomorrow at 9:00 in the morning."),
    ({"status": "queued", "scheduled_for": (NOW + timedelta(seconds=20)).isoformat()}, [], "It goes to Babu Rao in a few seconds."),
    ({"status": "queued", "scheduled_for": (NOW + timedelta(hours=23, minutes=3)).isoformat()}, [], "I did not send it to Babu Rao."),
    ({"status": "queued"}, [], "It is on its way to Babu Rao."),
    ({"status": "needs_approval"}, [], "It waits for your approval"),
    ({"status": "sent"}, [], "It went to Babu Rao today at 2:35 in the afternoon."),
    ({"status": "sent"}, [{"kind": "delivered", "at": "2026-12-25T09:06:00+00:00"}], "It reached Babu Rao today at 2:36 in the afternoon."),
    ({"status": "sent"}, [{"kind": "delivered", "at": "2026-12-25T09:06:00+00:00"}, {"kind": "read", "at": "2026-12-25T09:10:00+00:00"}], "Babu Rao read it today at 2:40 in the afternoon."),
    ({"status": "sent"}, [{"kind": "delivery_failed", "reason": "unreachable"}], "It did not reach Babu Rao. WhatsApp could not reach their number."),
    ({"status": "blocked", "reason": "owner_rejected"}, [], "It did not go to Babu Rao: it was stopped"),
    ({"status": "blocked", "reason": "stopped"}, [], "They asked us to stop"),
    ({"status": "failed", "failure_code": "window_closed"}, [], "More than 24 hours have passed"),
]


@pytest.mark.parametrize(("state", "evs", "expected"), STATES)
def test_the_answer_comes_from_the_messages_state(state: dict[str, Any], evs: list[dict[str, Any]], expected: str) -> None:
    row = _row("Babu Rao", **state)
    assert expected in mw.state_words(row, evs, "en", NOW)
    for lang in ("te", "hi", "kn"):
        said = mw.state_words(row, evs, lang, NOW)
        assert "{" not in said and "Babu Rao" in said and said != mw.state_words(row, evs, "en", NOW)


def test_the_words_are_complete_in_four_languages() -> None:
    for table in (mw.WORDS, mw.WHY):
        assert {frozenset(v) for v in table.values()} == {frozenset(table["en"])} and set(table) == {"en", "te", "hi", "kn"}
    assert set(mw._GROUP.values()) | {"other"} == set(mw.WHY["en"])


def test_no_payment_method_at_meta_is_said_as_in_the_chat() -> None:
    from app.whatsapp import not_sent

    what, step, _ = not_sent.FAILURE["payment_needed"]
    assert mw.why("payment_needed", "en") == f"{what} {step}"
    assert all("24" not in mw.why("payment_needed", lang) and mw.why("payment_needed", lang) != mw.why("something_new", lang) for lang in ("en", "te", "hi", "kn"))


def test_the_owners_two_sentences_one_after_the_other() -> None:
    box = FakeOutbox(status="needs_approval")
    box.night_until = next_nine()
    client, _, _ = world(SEND, outbox=box)   # ONE model answer: the second turn asks no model
    first = events(turn(client, "send a message to Babu Rao and ask How are you?"))
    row = next(iter(box.rows.values()))
    row.update(body="How are you?\n\nThis message is from the business's AI assistant.", contact={"full_name": "Babu Rao"}, created_at=datetime.now(UTC).isoformat())
    evs = events(turn(client, OWNER_ASKS, conversation=next(d["conversation_id"] for n, d in first if "conversation_id" in d)))
    assert text_of(evs).startswith("It has not gone yet. It is night in India, so it goes to Babu Rao ") and "9:00 in the morning" in text_of(evs)
    assert done(evs)["kind"] == "answer" and "confirm_action" not in names(evs)


# ============================================================================ (5) send now
SEND_NOW = ["send it now", "Send now", "ok send it now", "please send it right away", "ఇప్పుడే పంపు", "అది ఇప్పుడే పంపండి", "अभी भेजो", "इसे अभी भेज दो", "ಈಗಲೇ ಕಳುಹಿಸಿ", "ಅದನ್ನು ಈಗಲೇ ಕಳಿಸಿ"]


def test_send_it_now_is_only_those_words() -> None:
    assert all(mw.wants_send_now(t) for t in SEND_NOW)
    assert not any(mw.wants_send_now(t) for t in ("send it", "ok", "send it tomorrow", "send now to Asha", "send the price list now", "don't send it now", "do not send it now", "పంపు", "भेजो", "ಕಳುಹಿಸು"))


def _sendable(**kw: Any) -> tuple[Any, RouteOutbox, str]:
    box, mid = RouteOutbox(), str(uuid.uuid4())
    box.messages[mid] = message_row(mid, body="Hi", language="en", category="followup", lead_id=str(uuid.uuid4()))
    box.messages[mid].update(status="queued", reason="owner_approved", **kw)
    return make_client(outbox=box, outbox_adapter=LocalFakeAdapter(), suppression=FakeSuppression(), key_ring=RING)[0], box, mid


def test_the_button_by_day_hands_it_over_once() -> None:
    client, box, mid = _sendable()
    r = client.post(f"{OUTBOX_BASE}/outbox/messages/{mid}/send-now", headers=auth("a_owner"))
    assert r.status_code == 200 and set(r.json()) == {"result", "goes_at", "message"} and r.json()["result"] in ("sent", "sending") and r.json()["goes_at"] is None
    assert box.names().count("outbox_claim_due") >= 1, "the usual claim hands it over: one dispatcher gets it"
    box.messages[mid]["status"], claims = "sent", box.names().count("outbox_claim_due")
    again = client.post(f"{OUTBOX_BASE}/outbox/messages/{mid}/send-now", headers=auth("a_owner"))
    assert again.status_code == 200 and again.json()["result"] == "sent" and box.names().count("outbox_claim_due") == claims, "pressed twice: nothing more happens"


def test_the_button_by_night_waits_for_the_morning() -> None:
    client, box, mid = _sendable()
    box.night_until = next_nine()
    r = client.post(f"{OUTBOX_BASE}/outbox/messages/{mid}/send-now", headers=auth("a_owner")).json()
    assert r["result"] == "waiting" and r["goes_at"] == r["message"]["goes_at"] is not None and "outbox_claim_due" not in box.names()


def test_the_button_for_a_message_stopped_for_billing_waits_without_a_time() -> None:
    client, box, mid = _sendable()
    box.stopped[mid] = "billing"
    r = client.post(f"{OUTBOX_BASE}/outbox/messages/{mid}/send-now", headers=auth("a_owner")).json()
    assert r["result"] == "waiting" and r["goes_at"] is None


def test_the_button_has_the_rights_of_undo() -> None:
    client, box, mid = _sendable()
    url = f"{OUTBOX_BASE}/outbox/messages/{mid}/send-now"
    assert client.post(url, headers=auth("a_viewer")).status_code == 403 and client.post(url).status_code == 401
    assert client.post(f"{OUTBOX_BASE}/outbox/messages/{uuid.uuid4()}/send-now", headers=auth("a_owner")).status_code == 404
    assert "outbox_send_now" not in box.names()
    for status, reason in (("blocked", "owner_rejected"), ("needs_approval", "money")):
        box.messages[mid].update(status=status, reason=reason)
        r = client.post(url, headers=auth("a_owner"))
        assert r.status_code == 409 and r.json()["error"]["code"] == "outbox_state"


# ============================================================================ the web's fields, Live talk, the fallback
def test_an_approved_message_that_waits_for_the_morning_says_so_in_the_outbox_and_the_chat() -> None:
    mid = str(uuid.uuid4())
    row = {**message_row(mid, body="Hi", language="en", category="followup", lead_id=str(uuid.uuid4())), "status": "queued", "reason": "owner_approved", "scheduled_for": next_nine()}
    assert message_out(row, {}).goes_at is not None and message_out({**row, "status": "sent"}, {}).goes_at is None
    held = explain({"direction": "out", "status": "queued", "reason": "owner_approved", "goes_at": next_nine()})
    assert held is not None and held["code"] == "quiet_hours" and explain({"direction": "out", "status": "queued", "reason": "owner_approved", "goes_at": None}) != held


def test_live_talk_gives_the_written_chats_answer_and_a_phone_call_does_not() -> None:
    from types import SimpleNamespace

    for text in (OWNER_ASKS, "send it now"):
        assert VoiceSession._asks_our_support(SimpleNamespace(parts=SimpleNamespace(one_thread=True)), text)  # type: ignore[arg-type]
        assert not VoiceSession._asks_our_support(SimpleNamespace(parts=SimpleNamespace(one_thread=False)), text)  # type: ignore[arg-type]


def test_the_fallback_names_nobody() -> None:
    assert set(NOTHING_DONE) == {"en", "te", "hi", "kn", "ta", "ml", "mr"} and not any("Kalyani" in v for v in NOTHING_DONE.values())
