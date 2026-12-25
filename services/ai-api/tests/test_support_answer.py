"""The owner asks for STACK19's own support, or says the app is broken (25 Dec 2026, live): one fixed answer, typed and spoken, and nothing about the shop's own customers is caught."""

# ruff: noqa: E501

from __future__ import annotations

import asyncio
import json
import uuid
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from app.assistant.language import NO_RECORD_HELP, reply_matches
from app.browser_voice.limits import Limits
from app.browser_voice.llm import MAX_SPOKEN_CHARS, AskLlm, AskTurns
from app.turns.support import (
    ASK_LABEL,
    HELP_LABEL,
    SUPPORT_MAIL_ONLY,
    SUPPORT_NO_MEETING,
    SUPPORT_WHERE,
    help_card,
    is_support_request,
    support_words,
    wants_meeting,
)
from tests.dr_tasks_fakes import FakeOutbox, FakeTasksRepository, Scripted, plan_answer
from tests.ea_fakes import FakeTurnDb, chat
from tests.fakes import TENANT_A, make_client
from tests.test_dv_browser_voice import FakeSocket, fake_parts, session_of
from tests.test_ea_turns import done, events, names, text_of, turn

ADDRESS = "help@shop.example.test"   # MAIL_REPLY_TO of the installation
MAIL = "I got an issue uh I want to mail to support team."
MEET = "My app is not working. So schedule and Google Meet or something like that so that we can call and sort out the issue."

ASKS: dict[str, tuple[str, ...]] = {
    "en": (
        MAIL, MEET, "How do I contact Stack19 support?", "can i talk to your support team", "The app keeps crashing", "Please call support, the app is stuck", "there is a problem with the app",
        "Write a mail to the support team about this problem", "I want to schedule a call with support", "what is the support email", "Stack 19 is not working", "app not working",
        "hello, my app is not opening since morning", "Why is the app not loading?", "send a mail to support@stack19.com", "send mail to the support team", "I need support", "connect me to support", "my app gives an error",
    ),
    "te": (
        "సపోర్ట్ టీమ్‌కి మెయిల్ చేయాలి", "నా యాప్ పని చేయడం లేదు", "యాప్ ఓపెన్ అవ్వట్లేదు, ఒక మీటింగ్ కావాలి", "Stack19 సపోర్ట్‌తో మాట్లాడాలి", "యాప్‌లో ఏదో సమస్య వస్తోంది", "సపోర్ట్‌కి కాల్ చేయాలి", "app పనిచేయట్లేదు", "సపోర్ట్ కావాలి", "నాకు సపోర్ట్ కావాలి",
    ),
    "hi": (
        "मुझे सपोर्ट टीम को मेल करना है", "मेरा ऐप काम नहीं कर रहा है", "ऐप नहीं खुल रहा, एक मीटिंग चाहिए", "Stack19 सपोर्ट से बात करनी है", "ऐप में कुछ दिक्कत आ रही है", "सपोर्ट को कॉल करना है", "ऐप सुबह से बंद हो जाता है", "सपोर्ट चाहिए", "मुझे सपोर्ट चाहिए",
    ),
    "kn": (
        "ಸಪೋರ್ಟ್ ಟೀಮ್‌ಗೆ ಮೇಲ್ ಮಾಡಬೇಕು", "ನನ್ನ ಆ್ಯಪ್ ಕೆಲಸ ಮಾಡುತ್ತಿಲ್ಲ", "ಆ್ಯಪ್ ಓಪನ್ ಆಗ್ತಿಲ್ಲ, ಒಂದು ಮೀಟಿಂಗ್ ಬೇಕು", "Stack19 ಸಪೋರ್ಟ್ ಜೊತೆ ಮಾತನಾಡಬೇಕು", "ಆ್ಯಪ್‌ನಲ್ಲಿ ಏನೋ ಸಮಸ್ಯೆ ಇದೆ", "ಸಪೋರ್ಟ್‌ಗೆ ಕಾಲ್ ಮಾಡಬೇಕು", "ಸಪೋರ್ಟ್ ಬೇಕು", "ನನಗೆ ಸಪೋರ್ಟ್ ಬೇಕು",
    ),
}
OTHERS = (
    # the second review of 25 Dec 2026: every word is an everyday one, and still it is the shop's own work
    "set the support number", "set my number for support calls", "call support tomorrow", "don't call support tomorrow", "connect the support call to me", "write a support message", "call mobile support", "the software is down, call",
    "book a support meeting", "send a support mail", "do not mail support", "when support calls, connect me", "I got a support call", "I got a mail from support", "the support call is not working", "our app is not working", "call back support",
    "if the app is not working call me", "mail support tomorrow morning", "my support is not working", "set up a call with support", "draft a mail to support", "call, the app is not working", "I can't call support", "what is my support number",
    "సపోర్ట్ నంబర్ పెట్టండి", "సపోర్ట్‌కి కాల్ వచ్చింది", "రేపు సపోర్ట్‌కి కాల్ చేయాలి", "సపోర్ట్‌కి కాల్ చేయకండి", "సపోర్ట్ మెసేజ్ రాయండి", "సపోర్ట్ మీటింగ్ బుక్ చేయండి", "సపోర్ట్ నుంచి కాల్ వచ్చింది", "సపోర్ట్ నంబర్ కావాలి", "సపోర్ట్ అవసరం లేదు",
    "सपोर्ट का नंबर मेरा नंबर रखो", "सपोर्ट का नंबर रखो", "कल सपोर्ट को कॉल करना है", "सपोर्ट को कॉल मत करो", "सपोर्ट को कॉल नहीं करना है", "सपोर्ट का मैसेज लिखो", "सपोर्ट मीटिंग बुक करो", "सपोर्ट से कॉल आया", "सपोर्ट नहीं चाहिए",
    "ಸಪೋರ್ಟ್ ಕಾಲ್ ಬಂದಿದೆ", "ಸಪೋರ್ಟ್ ನಂಬರ್ ಇಡಿ", "ನಾಳೆ ಸಪೋರ್ಟ್‌ಗೆ ಕಾಲ್ ಮಾಡಬೇಕು", "ಸಪೋರ್ಟ್‌ಗೆ ಕಾಲ್ ಮಾಡಬೇಡಿ", "ಸಪೋರ್ಟ್ ಮೆಸೇಜ್ ಬರೆಯಿರಿ", "ಸಪೋರ್ಟ್ ಮೀಟಿಂಗ್ ಬುಕ್ ಮಾಡಿ", "ಸಪೋರ್ಟ್‌ನಿಂದ ಕಾಲ್ ಬಂತು", "ಸಪೋರ್ಟ್ ಬೇಡ",
    # the review of 25 Dec 2026
    "call back the lady who asked for support", "schedule a meeting with support for lakshmi", "when lakshmi calls, give the support number", "remind me to call support tomorrow at 10", "remind me to call support", "call customer care of hdfc bank",
    "లక్ష్మి గారు సపోర్ట్ నంబర్ అడిగారు", "లక్ష్మి యాప్ పని చేయడం లేదు అంటోంది", "लक्ष्मी ने सपोर्ट नंबर मांगा", "एयरटेल कस्टमर केयर को कॉल करो", "ಲಕ್ಷ್ಮಿ ಸಪೋರ್ಟ್ ನಂಬರ್ ಕೇಳಿದರು", "ಲಕ್ಷ್ಮಿ ಅವರ ಆ್ಯಪ್ ಓಪನ್ ಆಗ್ತಿಲ್ಲ", "lakshmi ki support number pampu",
    # names in small letters, as the first word, and in the Indian scripts
    "ravi wants to talk to support", "suresh my app is not working", "lakshmi's app is not working", "anita called, the app is not working", "meet wants a call with support", "call meet, the app is not working", "kiran needs support, call",
    "mail support team details to ramesh", "tell priya the app is not working", "schedule a call with sunita about the app problem", "contact manoj from the support team", "write to geetha that the app is not working",
    "support ravi with the call", "call the team, the app is not working", "send a message that the app is not working", "send the support number", "jio support call me",
    "రమేష్ యాప్ పని చేయడం లేదు", "సునీత సపోర్ట్‌కి కాల్ చేయాలి", "కిరణ్‌కి కాల్ చేయండి, యాప్ పని చేయడం లేదు", "సపోర్ట్ నంబర్ పంపండి", "అనిత సపోర్ట్ టీమ్‌తో మాట్లాడాలి", "రేపు సపోర్ట్‌కి కాల్ చేయాలని గుర్తు చేయి",
    "रमेश का ऐप काम नहीं कर रहा है", "सुनीता को सपोर्ट से बात करनी है", "किरण को कॉल करो, ऐप नहीं खुल रहा", "अनिता सपोर्ट टीम को मेल करो", "मुझे कल सपोर्ट को कॉल करने की याद दिलाना", "जियो सपोर्ट को कॉल करो",
    "ರಮೇಶ್ ಆ್ಯಪ್ ಕೆಲಸ ಮಾಡುತ್ತಿಲ್ಲ", "ಸುನೀತಾ ಸಪೋರ್ಟ್ ಜೊತೆ ಮಾತನಾಡಬೇಕು", "ಕಿರಣ್‌ಗೆ ಕಾಲ್ ಮಾಡಿ, ಆ್ಯಪ್ ಓಪನ್ ಆಗ್ತಿಲ್ಲ", "ಅನಿತಾ ಸಪೋರ್ಟ್ ಟೀಮ್‌ಗೆ ಮೇಲ್ ಮಾಡಿ", "ನಾಳೆ ಸಪೋರ್ಟ್‌ಗೆ ಕಾಲ್ ಮಾಡಲು ನೆನಪಿಸಿ",
    "Mail this customer", "Schedule a call with Ravi", "A customer has a problem with a saree", "schedule a google meet with ravi tomorrow", "call ravi, the app is not working", "Send Kalyani: my app is not working",
    "ask ravi to contact support", "Ask Suresh to call the support team", "customer says the app is not working", "tell him that the app is not working", "Call Suresh from support", "send the customer care number to Ravi",
    "call airtel customer care", "contact Samsung support", "our support team needs a phone number", "Did anyone call support?", "my whatsapp app is not working", "the payment app is not working",
    "translate: the app is not working", "The app is working fine", "The mixer is not working", "I have a problem", "I got an issue", "I need help", "Can you support Telugu?", "Book a visit for Ravi tomorrow at 11",
    "send a mail to all customers about the new app", "What is Stack19?", "What can you do?", "who should I call first?", "How many calls came today?", "I need customer support staff for my shop", "a student says the app is not working", "my brother told me the app is not working", "message the team that the app is not working", "send a mail to ravi, the app is not working", "write a message to support local weavers",
    "ఈ కస్టమర్‌కి మెయిల్ చేయి", "రవితో కాల్ షెడ్యూల్ చేయి", "కస్టమర్‌కి చీరతో సమస్య ఉంది", "రవికి సపోర్ట్ నంబర్ పంపు", "రవికి మెసేజ్ పంపు: యాప్ పని చేయడం లేదు", "వాట్సాప్ పని చేయడం లేదు", "యాప్ బాగా పని చేస్తోంది",
    "इस ग्राहक को मेल करो", "रवि के साथ कॉल रखो", "एक ग्राहक को साड़ी में दिक्कत है", "रवि को सपोर्ट नंबर भेजो", "रवि को मैसेज भेजो: ऐप काम नहीं कर रहा", "व्हाट्सऐप काम नहीं कर रहा", "ऐप अच्छा चल रहा है",
    "ಈ ಗ್ರಾಹಕರಿಗೆ ಮೇಲ್ ಮಾಡಿ", "ರವಿ ಜೊತೆ ಕಾಲ್ ಇಡಿ", "ಗ್ರಾಹಕರಿಗೆ ಸೀರೆಯಲ್ಲಿ ಸಮಸ್ಯೆ ಇದೆ", "ರವಿಗೆ ಸಪೋರ್ಟ್ ನಂಬರ್ ಕಳುಹಿಸಿ", "ರವಿಗೆ ಮೆಸೇಜ್ ಕಳುಹಿಸಿ: ಆ್ಯಪ್ ಕೆಲಸ ಮಾಡುತ್ತಿಲ್ಲ", "ವಾಟ್ಸಾಪ್ ಕೆಲಸ ಮಾಡುತ್ತಿಲ್ಲ", "ಆ್ಯಪ್ ಚೆನ್ನಾಗಿ ಕೆಲಸ ಮಾಡುತ್ತಿದೆ",
)


def world(*answers: Any, help_on: bool = True) -> tuple[Any, Scripted, FakeTurnDb, FakeOutbox]:
    from app.tasks.dialer import FakeDialer
    from app.tasks.knowledge import FixedKnowledge
    from app.tasks.service import TasksService

    llm, db, outbox = Scripted(*answers), FakeTurnDb(), FakeOutbox()
    agents = SimpleNamespace(assistant_db=lambda token, run_id: db, assistant_llm=lambda: llm, llm_for=lambda job: (lambda: llm), unavailable=None)
    client, _ = make_client(agents=agents, tasks=TasksService(FakeTasksRepository(), FakeDialer(), FixedKnowledge([])), outbox=outbox, help_tickets=object() if help_on else None, mail_reply_to=ADDRESS)  # type: ignore[arg-type]
    return client, llm, db, outbox


# ============================================================================ the words
@pytest.mark.parametrize("text", [t for asks in ASKS.values() for t in asks])
def test_asking_for_our_support_or_a_broken_app_is_caught(text: str) -> None:
    assert is_support_request(text)


@pytest.mark.parametrize("text", OTHERS)
def test_the_shops_own_people_and_other_things_are_not(text: str) -> None:
    assert not is_support_request(text)


@pytest.mark.parametrize("somebody", ["lakshmi", "Ravi", "he", "customer", "hdfc", "10", "not", "tomorrow", "set", "రేపు", "कल", "नहीं", "ನಾಳೆ", "లక్ష్మి", "రవికి", "लक्ष्मी", "रवि", "ಲಕ್ಷ್ಮಿ", "ರವಿಗೆ"])
def test_one_unknown_word_anywhere_in_a_caught_sentence_lets_it_go(somebody: str) -> None:
    for text in (t for asks in ASKS.values() for t in asks):
        words = text.split()
        for at in range(len(words) + 1):
            changed = " ".join([*words[:at], somebody, *words[at:]])
            assert not is_support_request(changed), changed


def test_a_call_or_a_meeting_is_answered_as_one_that_cannot_be_booked() -> None:
    for text in (MEET, "I want to schedule a call with support", ASKS["te"][2], ASKS["hi"][2], ASKS["kn"][2]):
        assert wants_meeting(text), text
    for text in (MAIL, "The app keeps crashing", ASKS["te"][0], ASKS["hi"][0], ASKS["kn"][0]):
        assert not wants_meeting(text), text


# ============================================================================ the answer
def with_address(text: str) -> str:
    return text.replace("{mail}", ADDRESS)


def test_without_an_address_only_the_help_page_is_named_and_without_both_nothing_is_said() -> None:
    for lang in ("en", "te", "hi", "kn"):
        said = support_words(MAIL, lang, help_page=True, mail=None)
        assert said and "{mail}" not in said and SUPPORT_WHERE[lang].startswith(said) and f'"{ASK_LABEL[lang]}"' in said and said[-1] in ".।", lang
        assert support_words(MAIL, lang, help_page=False, mail=None) is None


def test_the_answer_uses_the_apps_own_labels_promises_nothing_and_fits_the_voice() -> None:
    strings = json.loads((Path(__file__).parents[3] / "apps/web/i18n/strings/app.json").read_text())
    for lang in ("en", "te", "hi", "kn"):
        assert HELP_LABEL[lang] == strings["help.title"][lang] and ASK_LABEL[lang] == strings["help.req.card.t"][lang]
        assert f'"{HELP_LABEL[lang]}"' in SUPPORT_WHERE[lang] and f'"{ASK_LABEL[lang]}"' in SUPPORT_WHERE[lang] and ASK_LABEL[lang] not in SUPPORT_MAIL_ONLY[lang]
        for table in (SUPPORT_WHERE, SUPPORT_MAIL_ONLY):
            assert table[lang].count("{mail}") == 1
            whole = with_address(f"{table[lang]} {SUPPORT_NO_MEETING[lang]}")
            assert ADDRESS in whole and len(whole) <= MAX_SPOKEN_CHARS and reply_matches(whole, lang), lang
    assert support_words(MAIL, "ta", help_page=True, mail=ADDRESS) == with_address(SUPPORT_WHERE["en"]) and help_card("ta")["screen"] == {"label": "Help", "href": "/help"}


# ============================================================================ the written chat
@pytest.mark.parametrize("text", [MAIL, MEET])
def test_the_two_live_sentences_get_the_fixed_answer_with_the_link_and_no_model_call(text: str) -> None:
    client, llm, db, outbox = world()
    evs = events(turn(client, text))
    expected = with_address(SUPPORT_WHERE["en"]) + (f" {SUPPORT_NO_MEETING['en']}" if text == MEET else "")
    assert text_of(evs) == expected and done(evs)["kind"] == "answer" and NO_RECORD_HELP["en"] not in text_of(evs)
    assert [d["card"]["screen"] for n, d in evs if n == "work_card"] == [{"label": "Help", "href": "/help"}]
    assert llm.requests == [] and "reserve_cost" not in db.names() and "confirm_action" not in names(evs) and not getattr(outbox, "submitted", [])
    assert next(kw for n, kw in db.calls if n == "begin_message")["light"] is True, "it does not use up the hour's allowance"


@pytest.mark.parametrize("lang", ["te", "hi", "kn"])
def test_each_language_is_answered_in_itself(lang: str) -> None:
    client, llm, _, _ = world()
    evs = events(turn(client, ASKS[lang][0]))
    assert text_of(evs) == with_address(SUPPORT_WHERE[lang]) and done(evs)["language"] == lang and llm.requests == []


def test_where_the_help_page_takes_no_questions_only_the_address_is_given() -> None:
    client, _, _, _ = world(help_on=False)
    evs = events(turn(client, MAIL))
    assert text_of(evs) == with_address(SUPPORT_MAIL_ONLY["en"]) and "work_card" not in names(evs)


def test_sales_who_cannot_write_there_gets_the_address() -> None:
    from app.tenancy.models import Role
    from app.turns import service

    said: list[Any] = []
    runner = SimpleNamespace(finish_with=lambda reply, message_id, emit, extra=(): said.append((reply.text, extra)))
    ctx = SimpleNamespace(role=Role.SALES, tenant=TENANT_A)
    body = SimpleNamespace(text=MAIL, attachment_ids=[])
    service._dispatch(SimpleNamespace(help_tickets=object(), mail_reply_to=ADDRESS), ctx, None, body, "en", [], None, runner, lambda name, data: None, uuid.uuid4())  # type: ignore[arg-type]
    assert said == [(with_address(SUPPORT_MAIL_ONLY["en"]), ())]


def test_an_answer_to_a_waiting_question_stays_that_answer() -> None:
    client, _, _, _ = world(plan_answer(clarifying_question="What should I tell them?"), plan_answer())
    conversation = uuid.uuid4()
    first = events(turn(client, "call", conversation=conversation))
    assert done(first)["kind"] == "clarify" and "clarify" in names(first)
    second = events(turn(client, "the app is not working", conversation=conversation))
    assert second[0][1]["kind"] == "action" and done(second)["kind"] == "confirm_action" and ADDRESS not in text_of(second)


def test_a_new_message_that_is_no_answer_to_the_waiting_question_gets_the_support_words() -> None:
    client, _, _, _ = world(plan_answer(clarifying_question="What should I tell them?"))
    conversation = uuid.uuid4()
    events(turn(client, "call", conversation=conversation))
    second = events(turn(client, "my app is not working today", conversation=conversation))   # (the turn already reads a sentence like this as a new request and closes the question)
    assert text_of(second) == with_address(SUPPORT_WHERE["en"]) and done(second)["kind"] == "answer"


def test_an_ordinary_request_still_goes_on_as_before() -> None:
    client, llm, _, _ = world(chat("Try a clean cloth and mild soap."))
    evs = events(turn(client, "how do i clean the mixer"))
    assert text_of(evs) == "Try a clean cloth and mild soap." and len(llm.requests) == 1


# ============================================================================ Talk live
def routed(text: str, *, live: bool) -> tuple[str, bool]:
    async def go() -> tuple[str, bool]:
        parts = fake_parts()
        parts.one_thread, parts.fast_smalltalk = live, True
        session = session_of(FakeSocket(), parts, Limits(greeting=False))
        out = session._route(text, True, 1), session._can_speculate(text)
        await asyncio.sleep(0)
        return out

    return asyncio.run(go())


@pytest.mark.parametrize("text", [MAIL, MEET, *(asks[0] for asks in ASKS.values())])
def test_spoken_words_go_to_the_written_chats_turn(text: str) -> None:
    assert routed(text, live=True) == ("strong", False)


def test_a_phone_call_routes_exactly_as_before() -> None:
    assert routed(MAIL, live=False) == ("fast", True)


def test_a_spoken_question_hears_the_same_answer() -> None:
    client, llm, _, _ = world()

    def open_stream(conversation_id: uuid.UUID, message_id: uuid.UUID, text: str) -> Any:
        r = turn(client, text, conversation=conversation_id, message=message_id)
        return iter([f"{block}\n\n" for block in r.text.strip().split("\n\n")])

    async def go() -> list[str]:
        return [p async for p in AskLlm(AskTurns(open_stream), lambda kind, data: None).stream("", [{"role": "user", "content": MEET}], "ask")]

    assert asyncio.run(go()) == [with_address(f"{SUPPORT_WHERE['en']} {SUPPORT_NO_MEETING['en']}")] and llm.requests == []
