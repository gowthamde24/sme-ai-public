"""CALL_VISIT_CHANGES (27 Dec 2026): a caller moves or cancels a visit they have. The question, the answer, a whole call, the database doors. Made-up people and numbers only."""

# ruff: noqa: E501

from __future__ import annotations

import asyncio
import logging
import re
import time
import uuid
from datetime import date, datetime, timedelta
from typing import Any

import pytest

from app.config import Settings
from app.jobs import needs
from app.telephony import caller_memory, gate, hours_guard, inbound, inbound_routes
from app.telephony import visit_change as vc
from app.telephony.inbound_store import InboundStore
from app.telephony.outcome import CallOutcome, mark_follow_up
from app.telephony.shop_hours import IST
from app.today import service as today_service
from tests.fakes import TENANT_A, auth, make_client
from tests.test_call_back_number import inbound_plan
from tests.test_dv_browser_voice import arun, until
from tests.test_ph_call import Call, parts_for
from tests.test_ph_inbound import OWNER, SECRET, TENANT, FakeStore, service
from tests.test_ph_inbound import _call as ring
from tests.visits_fakes import LEAD, FakeVisits, visit_row

TODAY = date(2026, 12, 27)   # a Sunday
LANGS = ("te", "hi", "kn", "en")


def at(day: int, hour: int, minute: int = 0) -> datetime:
    return datetime(2026, 12, day, hour, minute, tzinfo=IST)


MON, WED = vc.Visit(uuid.UUID(int=1), at(28, 11)), vc.Visit(uuid.UUID(int=2), at(30, 16))
FREE = [at(d, h, m) for d in range(28, 32) for h in range(10, 20) for m in (0, 30)]


def cancel_q(language: str, visit: vc.Visit = MON) -> str:
    return vc.ASK_CANCEL[language].format(old=vc.spoken(visit.at, language, TODAY))


def move_q(language: str, to: datetime, visit: vc.Visit = MON) -> str:
    return re.sub(r"<[^>]*>", vc.spoken(to, language, TODAY), vc.ASK_MOVE[language].format(old=vc.spoken(visit.at, language, TODAY)))


def call(*lines: str) -> list[dict[str, Any]]:
    """Lines in turn, the caller first."""
    return [{"who": "assistant" if n % 2 else "caller", "text": text} for n, text in enumerate(lines)]


def got(*lines: str, visits: tuple[vc.Visit, ...] = (MON,)) -> vc.Read:
    return vc.read(call(*lines), visits, FREE, TODAY)


def one(read: vc.Read) -> tuple[str, datetime | None, bool]:
    assert len(read.changes) == 1, read
    return read.changes[0].wish, read.changes[0].to, read.changes[0].clear


YES = {"te": ("అవును", "అవునండీ, క్యాన్సిల్ చేయండి", "హా", "avunu", "అవును అండి"), "hi": ("हाँ", "हाँ जी, कैंसल कर दीजिए", "haan", "जी हाँ"), "kn": ("ಹೌದು", "ಹೌದು, ಕ್ಯಾನ್ಸಲ್ ಮಾಡಿ", "ಹಾಂ", "ಹೌದು ರೀ"), "en": ("Yes", "Yes please", "Yeah.", "Yes, cancel it", "Yes, please cancel my visit", "Yes yes")}
MOVE_IT = {"te": "అవును, మార్చండి", "hi": "हाँ, बदल दीजिए", "kn": "ಹೌದು, ಬದಲಾಯಿಸಿ", "en": "Yes, change it"}
OKAY = {"te": ("సరే", "ఓకే అండీ"), "hi": ("ठीक है",), "kn": ("ಸರಿ", "ಆಯ್ತು"), "en": ("Okay", "Sure", "Fine")}
NO = {"te": ("వద్దు", "లేదు అండీ", "క్యాన్సిల్ చేయకండి", "ఉంచండి"), "hi": ("नहीं", "कैंसल मत करो", "रहने दो"), "kn": ("ಬೇಡ", "ಇಲ್ಲ ರೀ", "ಕ್ಯಾನ್ಸಲ್ ಮಾಡಬೇಡಿ", "ಇರಲಿ"), "en": ("No", "Don't cancel it", "Never mind, leave it", "No, keep it")}
# not a yes and not a plain no: a person asks
OTHER = {
    "te": ("ఏంటి?", "మంగళవారం", "అవును, ధర ఎంత?", "చూస్తాను", "మళ్ళీ కాల్ చేస్తాను", "అవును, కానీ చూసి చెప్తాను", "అవును కాదు", "కన్ఫర్మ్", "అవును కన్ఫర్మ్ చేయండి", "అవును వస్తాను", "చేయండి", "అవును ఉంచండి", "అవును ఇంకోటి", "అవును మంగళవారం ది", "హా చెప్పండి", "అవును నేనే", "అవును ఉంది", "అవును వద్దు", "అవును క్యాన్సిల్ చేయొద్దు", "avunu cheppandi"),
    "hi": ("क्या?", "मंगलवार को", "हैलो", "सोचकर बताता हूँ", "बाद में", "फिर से कॉल करूँगा", "हाँ नहीं", "कन्फ़र्म", "हाँ कन्फ़र्म कर दो", "हाँ मैं आऊँगी", "हाँ रहने दो", "हाँ दूसरी वाली", "सही है", "हाँ बोलिए", "हाँ मैं ही हूँ", "हाँ है", "हाँ मत करो", "हाँ कैंसल ना करें", "haan boliye"),
    "kn": ("ಏನು?", "ಮಂಗಳವಾರ", "ಹಲೋ", "ಆಮೇಲೆ ಹೇಳ್ತೀನಿ", "ನೋಡ್ತೀನಿ", "ಹೌದು ಬೇಡ", "ಕನ್ಫರ್ಮ್", "ಹೌದು ಕನ್ಫರ್ಮ್ ಮಾಡಿ", "ಹೌದು ಬರ್ತೀನಿ", "ಹೌದು ಇರಲಿ", "ಹೌದು ಇನ್ನೊಂದು", "ಹೌದು ಹೇಳಿ", "ಹೌದು ನಾನೇ", "ಹೌದು ಇದೆ", "ಹೌದು ಕ್ಯಾನ್ಸಲ್ ಬೇಡ", "houdu heli"),
    "en": ("What?", "Tuesday", "Hello?", "Yes, Tuesday at four", "Mm", "Yes, and how much is the blue one?", "Maybe", "I'll call again", "Yes... no, keep it", "Let me think", "Not sure", "Confirm", "Yes, confirm", "Yes, confirm it", "Yes, confirm my visit", "Correct", "Right",
           "Yes, I will come", "Yes, keep it", "Yes?", "Yes, but not today", "Yes, the other one", "Yes, Monday", "Yes, both", "Go ahead", "Do it", "Yes I have a visit", "Yes, that is my visit", "No no, please cancel it", "Yes or no", "Yes, wait", "Yes, actually no", "I said yes to coming", "Yes I think so", "Yes if it is possible", "Yes cancel the Wednesday one", "Yes speaking", "Yes I am here", "Yes, who is this", "Yes one second", "Yes cancel cheyakandi", "Yes cancelled already", "Yes, hello", "Okay yes but later"),
}


# ---- a cancel: only after a plain yes to the ready question
@pytest.mark.parametrize("language", LANGS)
def test_a_cancel_needs_a_plain_yes_to_the_ready_question(language: str) -> None:
    ask = cancel_q(language)
    for text in YES[language]:
        assert one(got("cancel my visit", ask, text)) == ("cancel", None, True), text
    for text in OKAY[language] + OTHER[language] + (MOVE_IT[language],):
        read = got("cancel my visit", ask, text)
        assert read.changes == [] and read.open is not None, f"{text}: not a yes; a person asks"
    for text in NO[language]:
        read = got("cancel my visit", ask, text)
        assert read.changes == [] and read.open is None and read.refused, f"{text}: nothing changes"


@pytest.mark.parametrize("language", LANGS)
def test_okay_counts_only_when_the_same_was_asked_twice(language: str) -> None:
    for ask, wish in ((cancel_q(language), "cancel"), (move_q(language, at(29, 16)), "move")):
        for text in OKAY[language]:
            assert got("my visit", ask, text).changes == [], text
            assert one(got("my visit", ask, text, ask, text))[::2] == (wish, True), text
            assert got("my visit", ask, "What?", ask, text).changes == [], text
            assert got("my visit", ask, text, "Shall I do it?", text).changes == [], text
            assert got("my visit", ask, text, move_q(language, at(29, 17)), text).changes == [], "another question than the first"


OLD = "Monday at 11 in the morning"
NOT_READY = (   # a yes to any of these changes nothing by itself
    "Shall I cancel it?", "Shall I cancel your visit on Monday?", "Shall I cancel your visit on Tuesday at 11 in the morning?", "Shall I cancel your visit on Monday at 12 noon?", f"I will cancel your visit on {OLD}.",
    f"Do you want to cancel your visit on {OLD}, or move it?", f"So I should not cancel your visit on {OLD}?", f"Shall I cancel your visit on {OLD}? Or anything else?", f"Shall I cancel your visit on {OLD} or keep it?", f"Shall I keep your visit on {OLD}?",
    f"Shall I cancel or keep your visit on {OLD}?", f"Shall I confirm your visit on {OLD}?", f"Why do you want to cancel your visit on {OLD}?", f"Do you want me to cancel your visit on {OLD}?", f"Are you sure you want to cancel your visit on {OLD}?", f"May I know why you cancel your visit on {OLD}?",
    f"You have a visit on {OLD}. Shall I cancel it?", f"Do you want to keep it? Shall I cancel your visit on {OLD}?", f"I can also keep it. Shall I cancel your visit on {OLD}?", f"If not I will confirm it. Shall I cancel your visit on {OLD}?", f"Shall I not cancel your visit on {OLD}?",
    f"You are free on Tuesday. Shall I cancel your visit on {OLD}?", f"Shall I cancel your visit on {OLD}, and is another day better?", f"Shall I cancel your order and your visit on {OLD}?", f"Shall I move your visit from {OLD}?", f"Shall I move your visit from {OLD} to another day?",
    f"Shall I move your visit from {OLD} to Tuesday at 4 in the afternoon or Tuesday at 5 in the evening?", f"Shall I move your visit from {OLD} to Tuesday at 4 in the afternoon or cancel it?", f"Shall I move your visit from {OLD} to Tuesday?", f"Shall I move your visit from {OLD} to 4 in the afternoon?",
    f"Shall I move your visit from {OLD} to Tuesday at 4 in the afternoon, or keep it?", f"Shall I move your visit from {OLD} to not Tuesday at 4 in the afternoon?", f"Shall I move your visit from {OLD} to Tuesday at 9 in the evening?", f"Shall I move your visit from {OLD} to {OLD}?",
    "సోమవారం ఉదయం పదకొండు గంటలకి ఉన్న మీ విజిట్ క్యాన్సిల్ చేయాలా ఉంచాలా?", "సోమవారం ఉదయం పదకొండు గంటలకి ఉన్న మీ విజిట్ కన్ఫర్మ్ చేయమంటారా అండీ?", "సోమవారం ఉదయం పదకొండు గంటలకి ఉన్న మీ విజిట్ ఎందుకు క్యాన్సిల్ చేయమంటారా అండీ?",
    "सोमवार सुबह ग्यारह बजे वाली आपकी विज़िट कैंसल कर दूँ या रहने दूँ?", "सोमवार सुबह ग्यारह बजे वाली आपकी विज़िट कन्फ़र्म कर दूँ?", "ಸೋಮವಾರ ಬೆಳಿಗ್ಗೆ ಹನ್ನೊಂದು ಗಂಟೆಗೆ ಇರೋ ನಿಮ್ಮ ವಿಸಿಟ್ ಕ್ಯಾನ್ಸಲ್ ಮಾಡ್ಲಾ ಇರಲಾ ರೀ?", "ಸೋಮವಾರ ಬೆಳಿಗ್ಗೆ ಹನ್ನೊಂದು ಗಂಟೆಗೆ ಇರೋ ನಿಮ್ಮ ವಿಸಿಟ್ ಕನ್ಫರ್ಮ್ ಮಾಡ್ಲಾ ರೀ?",
)


@pytest.mark.parametrize("ask", NOT_READY)
def test_a_yes_to_any_other_question_changes_nothing(ask: str) -> None:
    for yes in ("Yes", "అవును", "Yes, cancel it", "Yes, change it"):
        read = got("cancel my visit", ask, yes)
        assert not any(c.clear for c in read.changes) and (read.open or read.changes), "it stays a request"


def test_what_may_stand_before_the_ready_question() -> None:
    for first in ("Okay.", "Sure, I can help with that.", f"You have a visit on {OLD}.", "Okay,"):
        assert one(got("cancel please", f"{first} {cancel_q('en')}", "Yes")) == ("cancel", None, True), first
    assert one(got("move it", f"Tuesday at 4 in the afternoon is free. {move_q('en', at(29, 16))}", "Yes")) == ("move", at(29, 16), True)
    assert one(got("cancel please", "సరే అండీ, " + cancel_q("te").replace(" అండీ", ""), "అవును")) == ("cancel", None, True), "a title that the voice left out"


# ---- after the yes: only the closed list keeps it
SAFE = {
    "en": ("Thank you", "Okay, thank you, bye", "Okay", "Yes", "Bye", "That's all, thanks", "How much is the green saree?", "What is the price of a cotton saree?", "Do you have cotton sarees?"), "te": ("థాంక్యూ అండి", "సరే అండి, థాంక్స్", "బై", "చీర ధర ఎంత?", "పట్టు చీరలు ఉన్నాయా?"),
    "hi": ("धन्यवाद जी", "ठीक है, शुक्रिया", "साड़ी कितने की है?"), "kn": ("ಥ್ಯಾಂಕ್ಸ್ ರೀ", "ಸರಿ, ಧನ್ಯವಾದ", "ಸೀರೆ ಬೆಲೆ ಎಷ್ಟು?"),
}
TAKES_BACK = {
    "en": ("No", "No no", "No, leave it", "Actually, wait", "Hmm", "I will come on Monday", "I'll come", "Monday is okay", "Oh, my husband says we can come on Monday", "No no I meant Tuesday", "Don't", "Don't do that", "Not that one", "The other one", "I meant the other one", "Wait", "Stop",
           "One minute", "Can you keep it?", "Can I still come?", "Can I come on Tuesday?", "Is it possible to undo that?", "What did you cancel?", "What?", "Really?", "Sorry?", "Why?", "Are you sure?", "What time do you close?", "Are you open on Monday?", "Is it done already?", "Do you have a slot on Tuesday?",
           "Let it be", "Keep it as it is", "Never mind", "My visit is on Wednesday", "Is that the Wednesday one?", "I changed my mind", "I want to come", "We are on the way", "Okay but I will come", "Thank you, see you Monday", "Okay, see you", "I did not say cancel", "I said confirm", "Leave it",
           "How much is it?", "Can you call my husband?", "Hello?", "And then?", "Thank you, but no", "Yes, I will be there", "Okay, Monday", "Then I'll come tomorrow", "Which one did you cancel?", "Can we go back?", "Is there still a place for me?", "Do not cancel", "What do you mean by cancel?",
           "Could we meet anyway?", "Can we drop by anyway?", "How do we reach you?", "Where is your shop?", "Can I speak to a person?", "Can you put it back?", "Do you still have me down?", "Do you have a place for us?", "How about the same day?", "Tell him to be ready", "My son will come instead", "So Monday right", "Sorry I pressed wrong",
           "I was joking", "We will be there at 11", "Please remind me", "Thank you, I will visit", "mm", "later"),
    "te": ("వద్దు", "వద్దు వద్దు", "ఆగండి", "సరే, వస్తాను", "సోమవారం వస్తాను", "ఉండనివ్వండి", "అలాగే ఉంచండి", "అది కాదు", "ఇంకోటి", "నేను ఇంకోటి అన్నాను", "ఏంటి?", "ఎందుకు?", "క్యాన్సిల్ చేయకండి", "మళ్ళీ చెప్పండి", "సోమవారం ఓపెన్ ఉంటుందా?", "మంగళవారం రావచ్చా?", "అది ఉంచగలరా?", "చూస్తాను", "తర్వాత చెప్తాను", "బుధవారం ది", "రేపు వస్తా",
           "vaddu", "vasthanu", "రావాలి అనుకుంటున్నా", "లేదు నేను వస్తున్నాను", "పొరపాటున అన్నాను", "అయ్యో వద్దండి", "ఓకే సోమవారం కలుద్దాం", "కాదండీ నేను అడిగింది వేరేది", "ఉండనీ లెండి", "పర్వాలేదు వస్తా", "ఖాళీ ఎంత సేపు ఉంటుంది?", "sare vasthanu"),
    "hi": ("नहीं", "नहीं नहीं", "रुकिए", "रहने दो", "मैं आऊँगी", "ठीक है, आ जाऊँगा", "सोमवार को आती हूँ", "वो नहीं", "दूसरी वाली", "क्या?", "क्यों?", "कैंसल मत करो", "फिर से बोलिए", "सोमवार को खुला है?", "मंगलवार को आ सकती हूँ?", "क्या उसे रख सकते हैं?", "सोचकर बताती हूँ", "बाद में", "कल आऊँगी", "nahi", "mat karo", "अरे नहीं जी", "गलती से बोला", "ठीक है मिलते हैं", "धन्यवाद, आती हूँ", "छोड़िए रहने दीजिए", "अच्छा सोमवार को ही", "हम कितने बजे आएँ?", "theek hai aaungi"),
    "kn": ("ಬೇಡ", "ಬೇಡ ಬೇಡ", "ನಿಲ್ಲಿ", "ಇರಲಿ", "ಸರಿ, ಬರ್ತೀನಿ", "ಸೋಮವಾರ ಬರ್ತೀನಿ", "ಅದು ಅಲ್ಲ", "ಇನ್ನೊಂದು", "ಏನು?", "ಯಾಕೆ?", "ಕ್ಯಾನ್ಸಲ್ ಮಾಡಬೇಡಿ", "ಮತ್ತೆ ಹೇಳಿ", "ಸೋಮವಾರ ಓಪನ್ ಇರುತ್ತಾ?", "ಮಂಗಳವಾರ ಬರಬಹುದಾ?", "ಅದನ್ನ ಇಟ್ಕೊಳ್ಳಬಹುದಾ?", "ಆಮೇಲೆ ಹೇಳ್ತೀನಿ", "ನಾಳೆ ಬರ್ತೀನಿ", "beda", "bartini", "ಅಯ್ಯೋ ಬೇಡ ರೀ", "ಸರಿ ಸಿಗೋಣ", "ಥ್ಯಾಂಕ್ಸ್, ಬರ್ತೀವಿ", "ಬಿಡಿ ಇರಲಿ", "ತಪ್ಪಾಯ್ತು", "ಎಷ್ಟು ಹೊತ್ತಿಗೆ ಬರಲಿ?", "sari bartivi"),
}


@pytest.mark.parametrize("language", LANGS)
def test_thanks_goodbye_or_another_question_keeps_the_yes_and_everything_else_does_not(language: str) -> None:
    for ask, will in ((cancel_q(language), vc.WILL_CANCEL[language]), (move_q(language, at(29, 16)), re.sub(r"<[^>]*>", vc.spoken(at(29, 16), language, TODAY), vc.WILL_MOVE[language]))):
        for later in SAFE[language]:
            assert one(got("my visit", ask, "Yes", will, later))[2] is True, later
            assert one(got("my visit", ask, "Yes", will, later, "Thank you for calling.", "Bye"))[2] is True, later
        for later in TAKES_BACK[language]:
            for lines in ((will, later), (will, later, "Okay.", "Thank you, bye"), (will + " Anything else?", later) if not re.fullmatch(r"(?:No|No no|వద్దు|నహీ|नहीं|नहीं नहीं|ಬೇಡ|వద్దు వద్దు|ಬೇಡ ಬೇಡ|vaddu|nahi|beda|అయ్యో వద్దండి|अरे नहीं जी)", later) else (will, later)):
                read = got("my visit", ask, "Yes", *lines)
                assert not any(c.clear for c in read.changes) and (read.changes or read.open), f"{later}: {lines}"


@pytest.mark.parametrize(("ask", "no"), [("Anything else?", "No"), ("Anything else?", "No that's all"), ("Anything else?", "Nothing, thank you"), ("ఇంకేమైనా కావాలా అండీ?", "లేదు అండీ, థాంక్యూ"), ("और कुछ चाहिए?", "नहीं जी, धन्यवाद"), ("ಇನ್ನೇನಾದ್ರೂ ಬೇಕಾ?", "ಇಲ್ಲ ಥ್ಯಾಂಕ್ಸ್")])
def test_a_no_to_anything_else_takes_nothing_back(ask: str, no: str) -> None:
    assert one(got("cancel", cancel_q("en"), "Yes", f"Okay, I'll cancel it. {ask}", no)) == ("cancel", None, True)
    assert one(got("cancel", cancel_q("en"), "Yes", f"Okay, I'll cancel it. Is that right? {ask}", no))[2] is False


@pytest.mark.parametrize("ours", ["Shall I keep the visit?", "So you will come on Monday?", "Are you sure?", "Do you want another day?", "Your visit stays as it is.", "Shall I confirm it?", "Your visit is confirmed.", "Okay, see you on Monday at 11.", "Or shall I move it to Tuesday?", "Our team will confirm.", "Which day suits you?",
                                  "మీ విజిట్ ఉంచమంటారా?", "सोमवार को आ रहे हैं न?", "ಸೋಮವಾರ ಬರ್ತೀರಾ?", "Shall I cancel it now?", "Okay, I'll confirm it."])
def test_any_later_word_of_ours_about_the_visit_leaves_it_to_a_person(ours: str) -> None:
    for answer in ("Yes", "No", "Okay", "Thank you", ""):
        read = got("cancel", cancel_q("en"), "Yes", ours, answer)
        assert [c.clear for c in read.changes] == [False], answer


def test_the_newest_answer_wins() -> None:
    ask, to = cancel_q("en"), move_q("en", at(29, 16))
    assert one(got("cancel", ask, "Yes", "Okay, I'll cancel it.", "Can I come on Tuesday at four instead?", to, "Yes")) == ("move", at(29, 16), True)
    assert one(got("cancel", ask, "Yes", "Okay, I'll cancel it.", "wait", ask, "Yes")) == ("cancel", None, True)
    read = got("cancel", ask, "Yes", "Okay, I'll cancel it.", "wait", ask, "No")
    assert read.changes == [] and read.refused
    assert one(got("move", to, "Yes", "Okay, I'll change it to Tuesday at 4 in the afternoon.", "cancel it", ask, "Hmm")) == ("move", at(29, 16), False)
    assert one(got("move", to, "Yes", "Okay, I'll change it to Tuesday at 5 in the evening.", "Thank you")) == ("move", at(29, 16), False), "we said another time than we asked about"
    assert one(got("cancel", ask, "Yes", ask, "")) == ("cancel", None, False), "asked again and no answer"
    assert one(got("cancel", ask, "Yes", to, "No")) == ("cancel", None, False)


# ---- second review (27 Dec 2026): more ordinary yeses count, and fewer questions keep one
YES_CANCEL = {"en":["Yes","Yes please","Yeah","Yep","Yes, cancel it","Yes, please cancel","Yes cancel my visit","Yeah go ahead","Yes, go ahead","Yes, do it","Yes please do","Yes, thank you","Yes, cancel it, thank you","Okay yes","Yes okay","Yes sure","Yes yes","Yes please go ahead and cancel it","Yes, please cancel the appointment","Sure, yes","Yes thanks","Yes madam","Yes, you can cancel it","Yes, Monday at 11, cancel it","Haan, cancel it"],
"te":["అవును","అవునండి","అవునండీ","అవును క్యాన్సిల్ చేయండి","అవును చేయండి","అవును చేసేయండి","హా","హా చేయండి","హా క్యాన్సిల్ చేయండి","హా అండి","హా సరే","హా సరే అండీ","సరే అవును","అవును, థాంక్యూ","అవును ప్లీజ్","avunu","avunu cheyandi","avunandi cancel cheyandi","ఔను","ఎస్","ఎస్ క్యాన్సిల్ చేయండి","అవును మేడం","హా క్యాన్సిల్ చేసేయండి","అవును విజిట్ క్యాన్సిల్ చేయండి","అవునండి చేసేయండి"],
"hi":["हाँ","हाँ जी","जी हाँ","हाँ कर दो","हाँ कर दीजिए","हाँ जी कर दीजिए","हाँ कैंसल कर दो","हाँ, कैंसल कर दीजिए","haan","haan kar do","haan ji cancel kar do","जी हाँ, कर दीजिए","हाँ ठीक है","हाँ, धन्यवाद","हां","हां कर दें","हाँ प्लीज़","ठीक है हाँ","हाँ मैडम कर दीजिए","हाँ विज़िट कैंसल कर दीजिए","haan theek hai","हाँ हाँ","हाँ हाँ कर दो"],
"kn":["ಹೌದು","ಹೌದು ರೀ","ಹೌದು ಮಾಡಿ","ಹೌದು, ಕ್ಯಾನ್ಸಲ್ ಮಾಡಿ","ಹಾಂ","ಹಾಂ ಮಾಡಿ","ಹೌದು ಮಾಡಿಬಿಡಿ","houdu","houdu madi","houdu cancel madi","ಹೌದು, ಥ್ಯಾಂಕ್ಸ್","ಹೌದು ಸರಿ","ಸರಿ ಹೌದು","ಹೌದು ವಿಸಿಟ್ ಕ್ಯಾನ್ಸಲ್ ಮಾಡಿ"]}
YES_MOVE = {"en":["Yes","Yes please","Yes, change it","Yes, move it","Yes go ahead","Yes, do it","Yes, thank you","Yes please change it","Okay yes","Yes okay","Yes, change the time","Yes please move my visit","Yeah go ahead","Yes, Tuesday at 4"],
"te":["అవును","అవును మార్చండి","అవును చేయండి","హా","హా మార్చండి","హా మార్చేయండి","అవునండి","avunu marchandi","హా సరే","అవును, థాంక్యూ","అవును చేంజ్ చేయండి","అవును టైమ్ మార్చండి","హా చేయండి","అవునండీ మార్చండి"],
"hi":["हाँ","हाँ कर दो","हाँ कर दीजिए","हाँ बदल दीजिए","हाँ जी","haan kar do","haan badal do","हाँ ठीक है","हाँ, धन्यवाद","जी हाँ कर दीजिए","हाँ बदल दो","हाँ चेंज कर दो","हां कर दें","हाँ शिफ्ट कर दीजिए"],
"kn":["ಹೌದು","ಹೌದು ಮಾಡಿ","ಹೌದು ಬದಲಾಯಿಸಿ","ಹಾಂ ಮಾಡಿ","ಹೌದು ಚೇಂಜ್ ಮಾಡಿ","houdu madi","ಹೌದು ರೀ","ಹೌದು, ಥ್ಯಾಂಕ್ಸ್","ಹೌದು ಸರಿ","ಹಾಂ","houdu","ಹೌದು ಟೈಮ್ ಚೇಂಜ್ ಮಾಡಿ","ಹೌದು ಮಾಡಿಬಿಡಿ","ಹೌದು ಶಿಫ್ಟ್ ಮಾಡಿ","ಹೌದು ಬದಲಾಯಿಸಿ ರೀ"]}
DAY_IN_IT = ("Yes, Monday at 11, cancel it", "Yes, Tuesday at 4")   # a day or a time in the answer is always for a person
NO_YES = ("जी", "ఆ", "ji", "హా వస్తా", "Yes do come", "yes you can come", "yes go on Monday", "हाँ मत कर दो", "అవును చేయొద్దు", "ಹೌದು ಮಾಡ್ಬೇಡಿ", "yes don't do it", "yes, do not", "yes thank you I will come", "హా చేయకండి", "yes go ahead with Monday", "yes go ahead and confirm", "yes go ahead and keep it", "चलो", "go ahead", "చేయండి", "कर दो", "ಮಾಡಿ")
STILL_COMING = ["कितना लेट चलेगा?","How much delay is okay?","कितने मिनट में पहुँचें?","कितने लोग ला सकते हैं?","ఫీజు ఎంత తేవాలి?","Do you have parking?","दुकान कितनी दूर है?","How many people can come?","How much time do I have?","How late can I be?","ఎంత లేట్ అయినా పర్లేదా?","ఎంత మంది రావచ్చు?","ఎంత దూరం?","ఎంతసేపు పడుతుంది?","పార్కింగ్ ఉందా?","ಎಷ್ಟು ಲೇಟ್ ಆಗಬಹುದು?","ಎಷ್ಟು ಜನ ಬರಬಹುದು?","ಎಷ್ಟು ದೂರ?","ಪಾರ್ಕಿಂಗ್ ಇದೆಯಾ?","ಫೀಸ್ ಎಷ್ಟು ತರಬೇಕು?","कितनी देर लगेगी?","कितने पैसे लाऊँ?","फीस कितनी लानी है?","क्या पार्किंग है?","How much should I bring?","How much is the fee?","How many kids can I bring?","Do you have a lift?","Do you have a waiting hall?","How far is it?","How much is an auto to your shop?","What is the rate for the auto?","What's the price if I'm late?","kitna late chalega?","kitne baje?","entha late ayina parledha?","eshtu late agabahudu?","kitne log aa sakte hain?","do you have valet?","రేటు చూసి తీసుకుంటా ఎంత?","How much cash?","How many sarees will you show us?","ఎంతమంది?","How much is it to park the car?","Do you have a car park?","రేటు తెలుసు, చీరలు చూపిస్తారా?","कितने की साड़ी दिखाएँगे आप?","ಸೀರೆ ತೋರಿಸ್ತೀರಾ?","रखता हूँ","रखती हूँ उसे","ఉంటాను","నేను ఉంటాను","ಇಡ್ತೀನಿ","ठीक है रखते हैं","ठीक है रखो","ठीक है रख लो","సరే ఉంటాం అక్కడ","సరే వస్తాను","సరే అండి వస్తాను","ಸರಿ ಬರ್ತೀನಿ","ठीक है आता हूँ","sare vastanu","No no","లేదు లేదు","ಇಲ್ಲ ಇಲ್ಲ","नहीं नहीं","No, no, thank you","వద్దు వద్దు","ledu ledu","nahi nahi","No nope","లేదండి లేదు","No problem","పర్లేదు","कोई बात नहीं","No problem, I'll come","పర్లేదు వస్తా","ठीक है उसे रखता हूँ","థాంక్యూ ఉంటాను సోమవారం"]
OTHER_WORDS = {"en":["Shall I cancel your visit on Monday at 11 AM?","Shall I cancel your visit on Monday at 11 am?","No problem, shall I cancel your visit on Monday at 11 AM?","No problem. Shall I cancel your visit on Monday at 11 in the morning?","Shall I cancel your visit on Monday, 28 December at 11 AM?","Okay, shall I cancel your visit on Monday at eleven in the morning?"],
"te":["సోమవారం 11 గంటలకి ఉన్న మీ విజిట్ క్యాన్సిల్ చేయమంటారా అండీ?","సోమవారం ఉదయం 11 గంటలకు ఉన్న మీ విజిట్ క్యాన్సిల్ చెయ్యమంటారా?","పర్లేదు అండీ, సోమవారం ఉదయం పదకొండు గంటలకి ఉన్న మీ విజిట్ క్యాన్సిల్ చేయమంటారా?","పర్లేదు అండీ. సోమవారం ఉదయం పదకొండు గంటలకు ఉన్న మీ విజిట్ క్యాన్సల్ చేయమంటారా?"],
"hi":["कोई बात नहीं, सोमवार सुबह ग्यारह बजे वाली आपकी विज़िट कैंसिल कर दूँ?","सोमवार सुबह 11 बजे वाली आपकी विज़िट कैंसल कर दूं?","कोई बात नहीं जी। सोमवार सुबह ग्यारह बजे वाली आपकी विज़िट कैंसिल कर दूँ?"],
"kn":["ಸೋಮವಾರ ಬೆಳಿಗ್ಗೆ 11 ಗಂಟೆಗೆ ಇರೋ ನಿಮ್ಮ ವಿಸಿಟ್ ಕ್ಯಾನ್ಸಲ್ ಮಾಡ್ಲಾ ರೀ?","ಸೋಮವಾರ ಬೆಳಿಗ್ಗೆ ಹನ್ನೊಂದು ಗಂಟೆಗೆ ಇರೋ ನಿಮ್ಮ ವಿಸಿಟ್ ಕ್ಯಾನ್ಸಲ್ ಮಾಡಲಾ?"]}
NOT_THE_SAME = ["Shall I cancel your visit on Monday at 12 PM?","Shall I cancel your visit on Tuesday at 11 AM?","Shall I cancel your visit on Monday at 11 PM?","Shall I cancel your visit at 11 AM?","Shall I not cancel your visit on Monday at 11 AM?","Shall I confirm your visit on Monday at 11 AM?","Shall I cancel your visit on Monday at 11 AM or 12 PM?","Shall I cancel your order on Monday at 11 AM?","Shall I cancel the visit on Monday at 11 AM?","Shall I cancel your visit on Monday at 11 AM or Tuesday at 4 PM?",
"Shall I move your visit to Monday at 11 AM from Tuesday at 4 PM?","Shall I move your visit from Tuesday at 4 PM to Monday at 11 AM?","Shall I move your visit from Monday at 11 AM to Tuesday at 9 PM?","Shall I move your visit from Monday at 11 AM to Tuesday?","Shall I move your visit from Monday at 11 AM to 4 PM?","Shall I move your visit from Monday at 11 AM or Tuesday at 4 PM?","No, shall I cancel your visit on Monday at 11 AM?","No problem to come? Shall I cancel your visit on Monday at 11 AM?","No problem, you can come. Shall I keep your visit on Monday at 11 AM?","సోమవారం 11 గంటలకి ఉన్న మీ విజిట్ క్యాన్సిల్ చేయకూడదా?","सोमवार सुबह 11 बजे वाली आपकी विज़िट कैंसल ना कर दूँ?","ಸೋಮವಾರ ಬೆಳಿಗ್ಗೆ 11 ಗಂಟೆಗೆ ಇರೋ ನಿಮ್ಮ ವಿಸಿಟ್ ಕ್ಯಾನ್ಸಲ್ ಮಾಡ್ಬೇಡ್ಲಾ?","Shall I cancel your visit on Monday at half past 11?","Shall I cancel your visit on Monday 28 January at 11 AM?"]


@pytest.mark.parametrize("language", LANGS)
def test_an_ordinary_yes_to_our_exact_question_counts_at_once(language: str) -> None:
    for ask, wish, yeses in ((cancel_q(language), "cancel", YES_CANCEL[language]), (move_q(language, at(29, 16)), "move", YES_MOVE[language])):
        for text in yeses:
            read = got("my visit", ask, text)
            assert ([(c.wish, c.clear) for c in read.changes] == [(wish, True)]) is (text not in DAY_IN_IT), text
        for text in (*NO_YES, *STILL_COMING):
            assert got("my visit", ask, text).changes == [], text
    for text in ("जी", "जी जी", "ఆ", "ji"):
        assert one(got("my visit", cancel_q(language), text, cancel_q(language), text)) == ("cancel", None, True), f"{text}: asked twice"


@pytest.mark.parametrize("ours", ["Okay.", "Okay, I'll cancel it.", "Okay, I'll cancel it. Anything else?"])
def test_a_question_about_coming_a_double_no_or_a_promise_to_keep_it_takes_the_yes_back(ours: str) -> None:
    for later in STILL_COMING:
        assert one(got("my visit", cancel_q("en"), "Yes", ours, later))[2] is False, later


@pytest.mark.parametrize("bye", ["సరే అండి ఉంటాను", "ठीक है रखता हूँ", "ಸರಿ ಇಡ್ತೀನಿ", "లేదండి అంతే", "ठीक है जी रखती हूँ", "సరే ఉంటానండి", "థాంక్యూ అండి, ఉంటాను", "No, that's all", "ಸರಿ ರೀ ಇಡ್ತೀನಿ, ಥ್ಯಾಂಕ್ಸ್", "अच्छा रखता हूँ", "sare andi untanu", "theek hai rakhta hoon"])
def test_the_usual_goodbyes_keep_the_yes(bye: str) -> None:
    for ours in ("Okay, I'll cancel it.", "Okay, I'll cancel it. Anything else?"):
        assert one(got("my visit", cancel_q("en"), "Yes", ours, bye)) == ("cancel", None, True), ours


def test_our_own_question_in_harmless_other_words_is_still_ours() -> None:
    for asks in OTHER_WORDS.values():
        for ask in asks:
            assert one(got("cancel my visit", ask, "Yes")) == ("cancel", None, True), ask
    for ask in ("Shall I move your visit from Monday at 11 AM to Tuesday at 4 PM?", "సోమవారం ఉదయం 11 గంటలకి ఉన్న మీ విజిట్‌ని మంగళవారం సాయంత్రం 4 గంటలకు మార్చమంటారా అండీ?", "सोमवार सुबह 11 बजे वाली आपकी विज़िट मंगलवार शाम 4 बजे कर दूँ?", "ಸೋಮವಾರ ಬೆಳಿಗ್ಗೆ 11 ಗಂಟೆಗೆ ಇರೋ ನಿಮ್ಮ ವಿಸಿಟ್ ಅನ್ನು ಮಂಗಳವಾರ ಸಂಜೆ 4 ಗಂಟೆಗೆ ಬದಲಾಯಿಸ್ಲಾ ರೀ?"):
        assert one(got("another day", ask, "Yes")) == ("move", at(29, 16), True), ask
    for ask in NOT_THE_SAME:
        for yes in ("Yes", "Yes, do it", "అవును"):
            assert not any(c.clear for c in got("cancel my visit", ask, yes).changes), ask
    night = vc.Visit(uuid.UUID(int=4), at(28, 23))
    assert got("cancel", "Shall I cancel your visit on Monday at 11?", "Yes", visits=(MON, night)).changes == [], "11 in the morning or at night?"
    assert vc.question("Shall I cancel your visit on Monday at 11 AM?", (MON,), FREE, date(2026, 12, 21)) is None, "this Monday or the next one?"


OWN_STATE = ("मैं बीमार हूँ", "मैं फ्री नहीं हूँ", "मैं थक गई हूँ", "ನಾನು ಊರಲ್ಲಿಲ್ಲ", "ನಾನು ಬ್ಯುಸಿ", "I'm pregnant", "I'm caught up at office", "मैं बिज़ी हूँ", "मैं दिल्ली में हूँ", "నేను ప్రెగ్నెంట్", "ನಾನು ಸುಸ್ತಾಗಿದೀನಿ", "I'm held up at work", "I'm sick", "main bimar hoon", "నేను బిజీగా ఉన్నాను")
SOMEBODY = ("मैं सुनीता हूँ", "मैं बीमार की बहन हूँ", "मैं रमेश हूँ, बीमार हूँ", "मैं बीमार हूँ, सुनीता बोल रही हूँ", "I'm Sunita, I'm sick", "I'm pregnant, this is Sunita", "my husband is sick", "मेरी माँ बीमार है", "ನಾನು ಸುನೀತಾ", "ನಾನು ಬ್ಯುಸಿ, ರಮೇಶ್ ಮಾತಾಡ್ತಾರೆ", "నేను సునీతని, బిజీగా ఉన్నాను")


def test_how_or_where_they_are_is_nobody_else() -> None:
    assert [t for t in OWN_STATE if caller_memory.somebody_else(t, "Lakshmi")] == []
    assert [t for t in SOMEBODY if not caller_memory.somebody_else(t, "Lakshmi")] == []


# ---- a move
@pytest.mark.parametrize("language", LANGS)
def test_a_move_after_the_ready_question_with_both_times(language: str) -> None:
    ask = move_q(language, at(29, 16))
    for text in (YES[language][0], MOVE_IT[language]):
        assert one(got("another day please", ask, text)) == ("move", at(29, 16), True), text
    for text in (*OKAY[language], *OTHER[language], *NO[language], *(y for y in YES[language] if vc._has_cancel(y))):
        assert got("another day please", ask, text).changes == [], text
    dated = ask.replace(vc.spoken(at(29, 16), language, TODAY), vc.spoken(at(29, 16), language, TODAY - timedelta(days=9)))   # "Tuesday, 29 December, at 4 in the afternoon"
    assert dated != ask and one(got("another day please", dated, "Yes")) == ("move", at(29, 16), True)


def test_a_misheard_time_is_put_right_before_anything_changes() -> None:
    wrong, right = move_q("te", at(29, 11)), move_q("te", at(29, 16))
    assert one(got("మంగళవారం నాలుగు గంటలకి మార్చండి", wrong, "కాదు, సాయంత్రం నాలుగు గంటలకి", right, "అవును")) == ("move", at(29, 16), True)
    assert got("మార్చండి", wrong, "కాదు").changes == []
    corrected = got("move it", move_q("en", at(29, 11)), "Yes, Tuesday at 4 in the afternoon")
    assert corrected.changes == [] and corrected.open == "move", "their yes names another hour than we asked about"
    later = got("move it", move_q("en", at(29, 16)), "Yes", "Okay, I'll change it to Tuesday at 4 in the afternoon.", "No, at 5 in the evening instead")
    assert one(later) == ("move", at(29, 16), False)


def test_two_visits_the_one_that_was_named() -> None:
    both = (MON, WED)
    assert got("cancel my visit", cancel_q("en", WED), "Yes", visits=both).changes[0].visit == WED
    assert got("cancel my visit", "Which one shall I cancel: Monday at 11 in the morning or Wednesday at 4 in the afternoon?", "Yes", visits=both).changes == []
    assert got("cancel", "Shall I cancel your visit on Monday at 4 in the afternoon?", "Yes", visits=both).changes == [], "the day of one and the hour of the other"
    assert got("move", move_q("en", WED.at), "Yes", visits=both).changes == [], "onto their own other visit"
    assert [(c.visit, c.clear) for c in got("cancel both", cancel_q("en"), "Yes", cancel_q("en", WED), "Yes", visits=both).changes] == [(MON, True), (WED, True)]
    assert [(c.visit, c.clear) for c in got("cancel both", cancel_q("en"), "Yes", cancel_q("en", WED), "No, the other one", visits=both).changes] == [(MON, False)]


def test_monday_said_on_a_monday_is_not_guessed() -> None:
    today, next_week = date(2026, 12, 28), vc.Visit(uuid.UUID(int=3), datetime(2027, 1, 4, 11, 0, tzinfo=IST))
    assert vc.question("Shall I cancel your visit on Monday at 11 in the morning?", (MON, next_week), FREE, today) is None
    named = f"Shall I cancel your visit on {vc.spoken(next_week.at, 'en', today)}?"
    asked = vc.question(named, (MON, next_week), FREE, today)
    assert asked is not None and asked.visit == next_week and "4 January" in named


def test_a_wish_that_nobody_settled_is_kept_open_and_things_are_no_visits() -> None:
    assert got("I want to cancel my visit").open == "cancel" and got("Tuesday instead, change it").open == "move"
    assert got("I want to cancel my order").open is None and got("Can you change the colour?").open is None and got("Do you have green sarees?").open is None


# ---- the instructions
@pytest.mark.parametrize("language", LANGS)
def test_the_ready_questions_are_read_back_by_the_code(language: str) -> None:
    text = vc.rules((MON, WED), True, language, TODAY)
    for v in (MON, WED):
        assert cancel_q(language, v) in text
        asked = vc.question(cancel_q(language, v), (MON, WED), FREE, TODAY)
        assert asked is not None and asked.visit == v
    assert not any(line[language] in text for line in (vc.WILL_CANCEL, vc.WILL_MOVE, vc.BY_HAND, vc.UNCLEAR)), "the promise comes from the code, when their yes has come"
    assert len(vc.rules((MON,), False, language, TODAY).split()) < 330


class Store(FakeStore):
    def __init__(self, visits: list[vc.Visit] | None = None, *, may: bool = True, who: bool = True, status: str = "done", wait_s: float = 0.0, down: bool = False, name: str | None = "Lakshmi Devi", asked: list[vc.Visit] | None = None) -> None:
        super().__init__()
        self.row = {"one": who, "may": may, "name": name, "visits": [{"id": str(v.id), "at": v.at.isoformat(), "status": "booked"} for v in visits or []], "asked": [{"id": str(v.id), "at": v.at.isoformat(), "name": None} for v in asked or []]}
        self.status, self.wait_s, self.down = status, wait_s, down
        self.reads: list[Any] = []
        self.changed: list[tuple[Any, ...]] = []
        self.closed: list[Any] = []

    def caller_visits(self, tenant_id: uuid.UUID, phone: str) -> dict[str, Any]:
        self.reads.append((tenant_id, phone))
        time.sleep(self.wait_s)
        if self.down:
            raise RuntimeError(f"down for {phone}")
        return self.row

    def change_visit(self, *args: Any) -> dict[str, Any]:
        self.changed.append(args)
        if self.status == "broken":
            raise RuntimeError("no database")
        return {"status": self.status}

    def close_visit_ask(self, *args: Any) -> dict[str, Any]:
        self.closed.append(args)
        return {"status": "closed"}


CALL = uuid.UUID(int=9)


async def ended(store: Store, *lines: str, heard: tuple[str, str] | None = None, **captured: str) -> tuple[CallOutcome, vc.VisitChanges]:
    """The end of a call with these lines: what is written, with the follow-up rule applied after it as in a real call."""
    changes = vc.begin(True, store, TENANT, OWNER)
    assert changes is not None
    await changes.loaded(2)
    if heard is not None:
        changes.for_turn("system", [heard[1]], heard[0], "en")
    result = CallOutcome("completed", "goodbye", "positive", "visit_booked" if "visit_at" in captured else None, captured=dict(captured), transcript=call(*lines))
    await changes.settle(result, CALL, "en", [f.isoformat() for f in FREE], TODAY)
    return mark_follow_up(result, "inbound"), changes


MOVE_YES = ("Can I come on Tuesday at four instead?", move_q("en", at(29, 16)), "Yes", "Okay, I'll change it to Tuesday at 4 in the afternoon.", "Thank you")


@arun
async def test_the_visit_is_moved_once_and_never_booked_a_second_time() -> None:
    store = Store([MON])
    result, changes = await ended(store, *MOVE_YES, visit_at=at(29, 16).isoformat(), visit_day="Tue 29 Dec", product="sarees")
    assert store.changed == [(TENANT, CALL, OWNER, MON.id, "move", MON.at, at(29, 16), "en", True)] and changes.no_booking
    assert result.captured == {"product": "sarees", "visit_change": "moved", "visit_before": "Mon 28 Dec, 11:00", "visit_after": "Tue 29 Dec, 16:00"}


@arun
async def test_a_shop_that_confirms_by_hand_gets_one_item_on_today_not_two() -> None:
    store = Store([MON], may=False, status="open")
    result, _ = await ended(store, *MOVE_YES[:3], "I've noted it. Our team will confirm it; until then your visit stays as it is.", "Okay", visit_at=at(29, 16).isoformat())
    assert result.captured["visit_change"] == "wants_to_move" and "follow_up" not in result.captured and "visit_at" not in result.captured


@arun
async def test_a_new_time_without_the_question_is_a_request_for_a_person() -> None:
    store = Store([MON], status="open")
    result, changes = await ended(store, "I will come on Tuesday at four", "Okay, Tuesday at 4 in the afternoon.", "Thanks", visit_at=at(29, 16).isoformat())
    assert store.changed[0][4:] == ("move", MON.at, at(29, 16), "en", False) and changes.no_booking and result.captured["visit_change"] == "wants_to_move"
    store = Store([MON], status="open")   # the summary heard another hour than the one we repeated
    await ended(store, *MOVE_YES, visit_at=at(29, 17).isoformat())
    assert store.changed[0][8] is False
    store = Store([MON, WED])
    result, changes = await ended(store, "I will come on Tuesday at four", "Okay.", "Thanks", visit_at=at(29, 16).isoformat())
    assert store.changed == [] and changes.no_booking and result.captured["visit_change"] == "which" and "visit_at" in result.captured, "two visits: a person asks which one it replaces; it stays on Today"


@arun
async def test_a_cancel_that_was_said_is_done_and_one_that_was_not_is_asked() -> None:
    store = Store([MON])
    result, _ = await ended(store, "cancel my visit", cancel_q("en"), "Yes", visit_at=MON.at.isoformat())
    assert store.changed[0][4:] == ("cancel", MON.at, None, "en", True) and result.captured["visit_change"] == "cancelled" and "visit_at" not in result.captured and result.category is None
    store = Store([MON], status="open")
    result, _ = await ended(store, "cancel my visit", cancel_q("en"))
    assert store.changed[0][8] is False and result.captured["visit_change"] == "wants_to_cancel", "the line broke before the answer"
    store = Store([MON])
    result, _ = await ended(store, "cancel my visit", cancel_q("en"), "No, leave it")
    assert store.changed == [] and "visit_change" not in result.captured


@arun
async def test_the_visit_they_have_is_no_new_wish_and_a_caller_without_one_books_as_before() -> None:
    result, changes = await ended(Store([MON]), "when is my visit?", "On Monday at 11 in the morning.", "Okay", visit_at=MON.at.isoformat())
    assert result.captured == {} and not changes.no_booking
    result, changes = await ended(Store([]), "I will come on Tuesday at four", "Okay.", "Yes", visit_at=at(29, 16).isoformat())
    assert result.captured["visit_at"] == at(29, 16).isoformat() and not changes.no_booking


@arun
async def test_somebody_else_on_the_number_changes_nothing_and_hears_nothing() -> None:
    for store, heard in ((Store([MON]), ("Who is speaking?", "This is Sunita, cancel the visit")), (Store([MON], who=False), None)):
        result, changes = await ended(store, "This is Sunita, cancel the visit", cancel_q("en"), "Yes", heard=heard)
        assert changes.other and store.changed == [] and changes.no_booking and result.captured["follow_up"] == "question"
        told = changes.for_turn("system", ["hello"], "", "en")
        assert told == "system\n\n" + vc.WHOSE and "Monday" not in told and "28 Dec" not in told


@arun
async def test_a_failure_is_a_question_on_today_never_a_lost_wish() -> None:
    for status in ("broken", "gone"):
        result, changes = await ended(Store([MON], status=status), *MOVE_YES, visit_at=at(29, 16).isoformat())
        assert result.captured["visit_change"] == "not_changed" and result.captured["follow_up"] == "question" and "Tue 29 Dec" in str(result.captured) and changes.no_booking
    _, changes = await ended(Store(down=True), "I will come on Tuesday", "Okay.", "Yes", visit_at=at(29, 16).isoformat())
    assert changes.no_booking, "nobody could say whether they have a visit already: a person books it"


@arun
async def test_a_wish_nobody_booked_yet_is_replaced_not_doubled() -> None:
    old = vc.Visit(uuid.UUID(int=5), at(28, 11), asked=True)
    store = Store(asked=[old], may=False)
    result, _ = await ended(store, *MOVE_YES, visit_at=at(29, 16).isoformat())
    assert store.closed == [(TENANT, CALL, OWNER, old.id)] and store.changed == [] and result.captured["visit_at"] == at(29, 16).isoformat(), "this call's own wish is the one on Today"
    store = Store(asked=[old], may=False)
    result, _ = await ended(store, "cancel it", cancel_q("en"), "Yes")
    assert store.closed and result.captured["visit_change"] == "cancelled" and "follow_up" not in result.captured
    store = Store(asked=[old], may=False)
    result, _ = await ended(store, "I want to move my visit", "Which day?", "I'll tell you")
    assert store.closed == [], "no new time: the older wish stays"


# ---- what the assistant is told to say, turn by turn
def told(changes: vc.VisitChanges, language: str, *lines: str, also: tuple[str, ...] = ()) -> str:
    changes.seen.lines = lambda: call(*lines)
    ours = lines[-2] if len(lines) > 1 else ""
    return changes.for_turn("system", [lines[-1], *also], ours, language)


def known(may: bool = True) -> tuple[vc.VisitChanges, vc.Visit, datetime]:
    """The day is read from the clock in a call: a visit of tomorrow, and a free time two days later."""
    tomorrow = (datetime.now(IST) + timedelta(days=1)).replace(hour=11, minute=0, second=0, microsecond=0)
    visit, to = vc.Visit(MON.id, tomorrow), tomorrow + timedelta(days=2, hours=5)
    changes = vc.VisitChanges(Store(), TENANT, OWNER)
    changes._take(Store([visit], may=may).row)
    changes.free_times([to.isoformat()])
    return changes, visit, to


@pytest.mark.parametrize("language", LANGS)
def test_i_will_cancel_it_is_said_only_after_a_plain_yes(language: str) -> None:
    today = datetime.now(IST).date()
    changes, visit, to = known()
    ask, move = vc.ASK_CANCEL[language].format(old=vc.spoken(visit.at, language, today)), re.sub(r"<[^>]*>", vc.spoken(to, language, today), vc.ASK_MOVE[language].format(old=vc.spoken(visit.at, language, today)))
    will, moves = vc.WILL_CANCEL[language], re.sub(r"<[^>]*>", vc.spoken(to, language, today), vc.WILL_MOVE[language])
    assert "NOW:" not in told(changes, language, "cancel my visit")
    assert will in told(changes, language, "cancel my visit", ask, "Yes") and moves in told(changes, language, "change my visit", move, "Yes")
    for text in ("Hmm", "Yes, on Monday", "I will come", "Okay", "No"):
        after = told(changes, language, "cancel my visit", ask, text)
        assert will not in after and moves not in after, text
    assert "once more" in told(changes, language, "cancel my visit", ask, "Okay") and "stays" in told(changes, language, "cancel my visit", ask, "No").split("NOW:")[1]
    assert vc.UNCLEAR[language] in told(changes, language, "cancel my visit", ask, "Yes", will, "Wait, I will come") and vc.UNCLEAR[language] in told(changes, language, "cancel my visit", ask, "Hmm")
    assert "is noted" in told(changes, language, "cancel my visit", ask, "Yes", will, "Thank you")
    by_hand, *_ = known(may=False)
    assert vc.BY_HAND[language] in told(by_hand, language, "cancel my visit", ask, "Yes") and will not in told(by_hand, language, "cancel my visit", ask, "Yes")


def test_the_goodbye_says_that_the_shop_will_confirm_when_it_is_not_settled() -> None:
    changes, visit, _ = known()
    ask = vc.ASK_CANCEL["en"].format(old=vc.spoken(visit.at, "en", datetime.now(IST).date()))

    def bye(*lines: str, text: str = "") -> str:
        changes.seen.lines = lambda: call(*lines)
        return changes.before_goodbye("en", text)

    assert bye("cancel my visit", ask, "Yes", "Okay, I'll cancel it.", "Wait, I will come", "Okay.", "Bye") == vc.UNCLEAR["en"]
    assert bye("cancel my visit", ask, "Yes", "Okay, I'll cancel it.", text="Okay, I will come, bye") == vc.UNCLEAR["en"]
    assert bye("cancel my visit", ask, "Hmm bye") == vc.UNCLEAR["en"]
    assert bye("cancel my visit", ask, "Yes", "Okay, I'll cancel it.", "Bye") == "" and bye("cancel my visit", ask, "No") == "" and bye("hello") == "" and bye("cancel my visit", ask, "Hmm", vc.UNCLEAR["en"], "Bye") == ""


@arun
async def test_a_no_that_only_the_second_ear_heard_leaves_it_to_a_person() -> None:
    changes, visit, _ = known()
    ask = vc.ASK_CANCEL["en"].format(old=vc.spoken(visit.at, "en", datetime.now(IST).date()))
    assert vc.WILL_CANCEL["en"] not in told(changes, "en", "cancel my visit", ask, "Yes", also=("వద్దు",)) and changes.doubted


@arun
async def test_do_not_call_me_loses_no_wish_about_the_visit() -> None:
    async def with_no_calls(store: Store, *lines: str) -> CallOutcome:
        changes = vc.begin(True, store, TENANT, OWNER)
        assert changes is not None
        await changes.loaded(2)
        result = CallOutcome("completed", "goodbye", "negative", "do_not_call", do_not_call=True, transcript=call(*lines))
        await changes.settle(result, CALL, "en", [f.isoformat() for f in FREE], TODAY)
        return mark_follow_up(result, "inbound")

    store = Store([MON])
    result = await with_no_calls(store, "cancel my visit", cancel_q("en"), "Yes", "Okay, I'll cancel it. Anything else?", "No, and do not call me again")
    assert result.do_not_call and store.changed[0][4] == "cancel" and store.changed[0][8] is False, "words after the yes: a person decides, and the wish is there"
    store = Store([MON])
    result = await with_no_calls(store, "do not call me again", "I will not. Anything else?", "cancel my visit", cancel_q("en"), "Yes")
    assert result.do_not_call and store.changed[0][8] is True and result.captured["visit_change"] == "cancelled"
    for line in ("Cancel my visit and do not call me again", "Do not call me again, and cancel my visit", "నా విజిట్ క్యాన్సిల్ చేయండి, మళ్ళీ కాల్ చేయకండి", "మళ్ళీ కాల్ చేయకండి విజిట్ క్యాన్సిల్ చేయండి", "मेरी विज़िट कैंसल कर दीजिए और फिर कॉल मत करना", "ನನ್ನ ವಿಸಿಟ್ ಕ್ಯಾನ್ಸಲ್ ಮಾಡಿ, ಮತ್ತೆ ಕಾಲ್ ಮಾಡಬೇಡಿ"):
        store = Store([MON], status="open")
        result = await with_no_calls(store, line)
        assert result.do_not_call and [c[4] for c in store.changed] == ["cancel"] and store.changed[0][8] is False, line
        store = Store([MON, WED], status="open")
        await with_no_calls(store, line)
        assert [(c[3], c[8]) for c in store.changed] == [(MON.id, False), (WED.id, False)], "nobody may call them to ask which one: each is on Today"
    store = Store([MON])
    result = await with_no_calls(store, "This is Sunita, cancel the visit and do not call me again")
    assert store.changed == [] and result.captured["follow_up"] == "question" and result.do_not_call, "another person's wish is a to-do"


# ---- the call
async def started(store: Store, mp: pytest.MonkeyPatch, *, on: bool, **shop: Any) -> dict[str, Any]:
    seen: dict[str, Any] = {}

    async def stub(plan: Any, line: Any, parts: Any, *_a: Any, **kw: Any) -> Any:
        seen.update(system=parts.system_for("en"), changes=kw["visit_change"])
        return CallOutcome("completed", "goodbye", "unclear", None)

    mp.setattr(inbound_routes, "run_call", stub)
    svc = service(store=store)
    svc.visit_changes = on
    if shop:
        svc.gate_settings = gate.Settings(mode="sandbox", sandbox_numbers=frozenset({OWNER}), max_concurrent=2, outbound=False, **shop)
    sim, task = await ring(svc, inbound.mint(SECRET, inbound.monotonic()))
    await asyncio.wait_for(task, 10)
    await sim.close()
    return seen


@arun
async def test_off_reads_nothing_and_a_hidden_caller_is_not_looked_for() -> None:
    with pytest.MonkeyPatch.context() as mp:
        store = Store([MON])
        assert (await started(store, mp, on=False))["changes"] is None and store.reads == []
        assert (await started(store, mp, on=True, shop_numbers=frozenset({OWNER})))["changes"] is None and store.reads == []
        began = time.monotonic()
        slow = Store([MON], wait_s=1.5)
        assert (await started(slow, mp, on=True))["changes"].visits == () and time.monotonic() - began < 1.2, "the call never waits for it"
        await until(lambda: bool(slow.reads))   # (its thread may start late on a slow machine)
        assert slow.reads == [(TENANT, OWNER)]


def test_without_a_visit_the_instructions_are_byte_for_byte_the_same() -> None:
    changes = vc.VisitChanges(Store(), TENANT, OWNER)
    assert changes.for_turn("system " + caller_memory.MOVING, ["hi"], "", "te") == "system " + caller_memory.MOVING
    changes._take(Store([MON]).row)
    # private things are said only when they speak of it: until then the assistant does not know of a visit
    assert changes.for_turn("system " + caller_memory.MOVING, ["hi, do you have green sarees?"], "", "te") == "system " + caller_memory.MOVING
    told = changes.for_turn("system " + caller_memory.MOVING, ["నా విజిట్ మార్చాలి"], "", "te")
    assert caller_memory.MOVING not in told and "ALREADY HAS A VISIT" in told
    assert "ALREADY HAS A VISIT" in changes.for_turn("system", ["okay"], "", "te")


@pytest.mark.parametrize("line", ["Change it please", "Cancel it", "I can't make it on Monday", "मुझे सोमवार को नहीं आना", "సోమవారం రాలేను", "ಸೋಮವಾರ ಬರೋಕೆ ಆಗಲ್ಲ", "naku somavaram ravadam kudaradu", "main somvar ko nahi aa paungi", "can you shift it to Tuesday"])
def test_a_wish_in_any_language_opens_the_rules(line: str) -> None:
    changes = vc.VisitChanges(Store(), TENANT, OWNER)
    changes._take(Store([MON]).row)
    assert "ALREADY HAS A VISIT" in changes.for_turn("system", [line], "", "en")


@pytest.mark.parametrize("line", ["What time do you close?", "Are you open on Monday?", "సోమవారం ఓపెన్ ఉంటుందా?", "कल कितने बजे खुलेगा?", "attamma visit repu", "Do you have green sarees?"])
def test_a_day_a_time_or_another_persons_visit_tells_nothing(line: str) -> None:
    changes = vc.VisitChanges(Store(), TENANT, OWNER)
    changes._take(Store([MON]).row)
    assert "ALREADY HAS A VISIT" not in changes.for_turn("system", [line], "", "en")


def test_a_line_that_fixed_words_answered_is_looked_at_too() -> None:
    changes = vc.VisitChanges(Store(), TENANT, OWNER)
    changes._take(Store([MON]).row)
    changes.seen.lines = lambda: [{"who": "caller", "text": "I am calling for my sister"}, {"who": "assistant", "text": "One moment."}]
    told = changes.for_turn("system", ["cancel the visit"], "One moment.", "en")
    assert changes.other and "ALREADY HAS A VISIT" not in told and "MOVING OR CANCELLING A VISIT" in told


@pytest.mark.parametrize("line", ["ನಾನು ಸುನೀತಾ. ಲಕ್ಷ್ಮಿ ಅವರ ಸೋಮವಾರದ ವಿಸಿಟ್ ಕ್ಯಾನ್ಸಲ್ ಮಾಡಿ.", "నేను సునీతని. లక్ష్మి గారి సోమవారం విజిట్ క్యాన్సిల్ చేయండి.", "मैं सुनीता बोल रही हूँ। लक्ष्मी जी की सोमवार की विज़िट कैंसल कर दीजिए।", "Cancel my wife's visit", "Wrong number, but cancel it",
                                  "Lakshmi is out, cancel her visit"])
def test_another_person_is_told_of_no_visit(line: str) -> None:
    changes = vc.VisitChanges(Store(), TENANT, OWNER)
    changes._take({**Store([MON]).row, "name": "Lakshmi Devi"})
    assert "ALREADY HAS A VISIT" not in changes.for_turn("system", [line], "", "en") and changes.other


@arun
async def test_a_whole_call_has_the_rules_and_writes_the_change() -> None:
    tomorrow = (datetime.now(IST) + timedelta(days=1)).replace(hour=11, minute=0, second=0, microsecond=0)
    store = Store([vc.Visit(MON.id, tomorrow)], status="open")
    changes = vc.begin(True, store, TENANT, OWNER)
    assert changes is not None
    await changes.loaded(2)
    parts = parts_for("I want to cancel my visit")
    asked: list[str] = []
    inner = parts.llm.stream

    def stream(system: str, messages: Any, model: str) -> Any:
        asked.append(system)
        return inner(system, messages, model)

    parts.llm.stream = stream  # type: ignore[method-assign]
    ringing = await Call(parts, inbound_plan(), visit_change=changes).start()
    await ringing.after_opening()
    await ringing.say()
    await until(lambda: sum(1 for t in ringing.line.transcript if t["who"] == "assistant") >= 2, 5)
    await ringing.sim.hang_up()
    result = await ringing.result()
    assert asked and "THIS CALLER ALREADY HAS A VISIT" in asked[0]
    assert store.changed[0][3:7] == (MON.id, "cancel", tomorrow, None) and store.changed[0][8] is False and result.captured["visit_change"] == "wants_to_cancel"


@arun
async def test_their_own_time_may_be_said_although_it_is_not_free() -> None:
    slots = hours_guard._Slots()
    slots.theirs = ((0, 660),)
    assert slots.days == {0}
    told: list[Any] = []
    changes = vc.begin(True, Store([MON]), TENANT, OWNER)
    assert changes is not None
    changes.tells(told.append)
    await changes.loaded(2)
    assert told == [[MON.at]]


def test_the_logs_have_no_day_name_or_number(caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.INFO):
        for store in (Store([MON]), Store(down=True), Store([MON], status="broken")):
            asyncio.run(ended(store, *MOVE_YES, visit_at=at(29, 16).isoformat()))
    text = " ".join(r.getMessage() for r in caplog.records if "visit_change" in r.getMessage())
    assert "status=done" in text and "why=RuntimeError" in text and not any(w in text for w in (OWNER[3:], "Lakshmi", "28", "29", "Mon", "Tue", str(MON.id)))


def test_the_database_doors() -> None:
    asked: list[Any] = []

    class Fake(InboundStore):
        def __init__(self) -> None: ...

        def _call(self, name: str, args: dict[str, Any]) -> Any:
            asked.append((name, args))
            return None

    assert Fake().caller_visits(TENANT, OWNER) == Fake().change_visit(TENANT, CALL, OWNER, MON.id, "move", MON.at, at(29, 16), "te", True) == Fake().close_visit_ask(TENANT, CALL, OWNER, MON.id) == {}
    assert [n for n, _ in asked] == ["phone_caller_visits", "phone_visit_change", "phone_visit_ask_close"]
    assert asked[1][1] == {"p_tenant_id": str(TENANT), "p_call_id": str(CALL), "p_phone": OWNER, "p_visit_id": str(MON.id), "p_wish": "move", "p_from": MON.at.isoformat(), "p_to": at(29, 16).isoformat(), "p_language": "te", "p_clear": True}


# ---- the shop's side
def test_one_press_decides_and_only_the_right_people_may() -> None:
    db, visit, row = FakeVisits(), str(uuid.UUID(int=21)), str(uuid.UUID(int=22))
    db.rows[visit] = visit_row(visit)
    db.changes = [{"id": row, "visit_id": visit, "call_id": str(CALL), "lead_id": LEAD, "customer": "Asha", "wish": "move", "status": "open", "clear": True, "from_at": MON.at.isoformat(), "to_at": at(29, 16).isoformat(), "created_at": MON.at.isoformat()}]
    client, _ = make_client(visits=db)
    url = f"/v1/tenants/{TENANT_A.id}/visit-changes"
    listed = client.get(url, headers=auth("a_sales")).json()["items"]
    assert len(listed) == 1 and listed[0]["wish"] == "move" and listed[0]["clear"] is True and listed[0]["to_at"]
    answer = client.post(f"{url}/{row}/decision", json={"decision": "accept"}, headers=auth("a_admin"))
    assert answer.status_code == 200 and answer.json()["status"] == "accepted" and answer.json()["visit"]["id"] == visit
    assert client.get(url, headers=auth("a_viewer")).status_code == 403 and client.post(f"{url}/{row}/decision", json={"decision": "accept"}, headers=auth("a_viewer")).status_code == 403
    assert client.get(url, headers=auth("b_owner")).status_code == 404 and client.get(url).status_code == 401
    assert client.post(f"{url}/{row}/decision", json={"decision": "accept", "to_at": "x"}, headers=auth("a_owner")).status_code == 422 and client.post(f"{url}/nothing/decision", json={"decision": "seen"}, headers=auth("a_owner")).status_code == 404


@pytest.mark.parametrize(("ref", "text"), [
    ("move|2026-12-28T05:30:00+00:00|2026-12-29T10:30:00+00:00|clear", "Asha wants to move the visit from Mon 28 Dec, 11:00 to Tue 29 Dec, 16:00."),
    ("move|2026-12-28T05:30:00+00:00||ask", "Asha wants to move the visit from Mon 28 Dec, 11:00 to another time. It was not clear on the call: ask them first."),
    ("cancel|2026-12-28T05:30:00+00:00||clear", "Asha wants to cancel the visit on Mon 28 Dec, 11:00."),
])
def test_today_says_from_and_to(ref: str, text: str) -> None:
    assert today_service._summary("visit_change_requested", ref, None, "Asha") == text and "visit_change_requested" in needs.NEEDS_OF["store_visits"]


def test_the_switch_is_off_unless_it_is_set() -> None:
    assert Settings(_env_file=None).call_visit_changes is False and inbound_routes.InboundService.__dataclass_fields__["visit_changes"].default is False  # type: ignore[call-arg]
    assert vc.begin(False, object(), TENANT, OWNER) is None and vc.begin(True, object(), TENANT, None) is None


def test_a_long_line_is_read_in_no_time() -> None:
    began = time.perf_counter()
    for word in ("yes ", "ok ", "bye ", "thank you ", "cancel my ", "సరే ", "అవును "):
        for text in (word * 25 + "x", word * 600 + "x"):
            assert vc.answered(text, "cancel") == "other" and not vc._harmless(text, "")
    assert time.perf_counter() - began < 2
