"""What a person says on a call is heard and RECORDED (30 Nov 2026): a real transcript where the
speech-to-text turned "do not call again" into "call again", the one confirm question, the
assistant's own promise, the record, and that a refusal never becomes "call back later"."""

from __future__ import annotations

import asyncio
import uuid
from typing import Any

import pytest

from app.conversation.fakes import FakeLlm
from app.opening.source_phrase import number_from, visit_tag
from app.telephony import outcome, persona, triggers
from app.telephony.inbound_routes import _do_not_call_recorder
from app.telephony.phone_llm import PhoneLlm

# the owner said "don't call again"; this is what the recogniser wrote
REAL = "నాకేవి వద్దండి, మళ్ళీ కాల్ చేయండి"

STOP = [
    REAL, "మళ్ళీ కాల్ చేయొద్దు", "నాకు వద్దు, మళ్ళీ call చేయొద్దు.", "నాకేమీ వద్దు, call చేయకండి",
    "don't call me again", "I'm not interested, don't phone", "not interested. call",
    "मुझे कुछ नहीं चाहिए, कॉल मत करो", "मुझे नहीं चाहिए, फोन करना", "ನನಗೆ ಬೇಡ, ಕಾಲ್ ಮಾಡಿ",
    "ಕಾಲ್ ಮಾಡಬೇಡಿ", "எனக்கு வேண்டாம், கால் பண்ணுங்க", "கால் பண்ணாதீங்க",
    "എനിക്ക് വേണ്ട, ഫോൺ ചെയ്യൂ", "വിളിക്കരുത്", "मला नको, कॉल करा", "कॉल करू नका",
]
UNSURE = [
    "WhatsApp వద్దు, call చేయండి", "photos వద్దు call చేయండి", "no need of photos, call me",
    "SMS नहीं चाहिए, कॉल करना", "मला नको आता, तुम्ही नंतर कॉल करा",
    "నాకేమీ వద్దు, తర్వాత call చేయండి",
]
NEITHER = [
    "నాకు వద్దు", "ఇప్పుడు వద్దు", "Busy గా ఉన్నాను, తర్వాత call చేయండి.",
    "ఇప్పుడు call చేయద్దు, తర్వాత చేయండి", "call me tomorrow", "please call me back",
    "not today, call me tomorrow", "कल कॉल कीजिए", "ನಾಳೆ ಕಾಲ್ ಮಾಡಿ", "price ఎంత?",
    "రేపు call చేయండి", "yes, you can call me",
]


@pytest.mark.parametrize("said", STOP)
def test_these_mean_do_not_call(said: str) -> None:
    assert triggers.refusal_kind(said) == "stop" and triggers.stop_requested(said), said


def test_a_mix_is_asked_about_and_ordinary_talk_is_neither() -> None:
    assert [s for s in UNSURE if triggers.refusal_kind(s) not in ("unsure", None)] == []
    assert triggers.refusal_kind(UNSURE[0]) == "unsure"
    assert [s for s in NEITHER if triggers.refusal_kind(s) is not None] == []


def test_the_answer_to_the_one_question() -> None:
    for yes in ("అవును", "అవునండీ, వద్దు", "yes", "हाँ", "ಹೌದು", "ஆமா", "അതെ", "హా వద్దు"):
        assert triggers.confirm_answer(yes) == "stop", yes
    for call in ("call చేయండి", "no, you can call", "कॉल कीजिए", "ಕಾಲ್ ಮಾಡಿ"):
        assert triggers.confirm_answer(call) == "call_ok", call
    for unclear in ("ఏంటి?", "hello", "I see, tell me"):
        assert triggers.confirm_answer(unclear) == "unsure", unclear


# "Please call" and what looks like it (24 Dec 2026). A missed "please call" costs a question;
# a false one calls somebody who said no.
PLEASE_CALL = [
    "sorry, please call me tomorrow evening",
    "సారీ, రేపు కాల్ చేయండి",
    "सॉरी, कल कॉल कीजिए",
    "ಸಾರಿ, ನಾಳೆ ಕಾಲ್ ಮಾಡಿ",
    "please do call",
    "no, please do call",
    "no no, please do call me",
    "no no, call me tomorrow",
    "no no call me",
    "call me tomorrow",
    "please call, bye",
    "please call me",
    "you can call me",
    "you can still call me",
    "give me a call",
    "can you call me at 5 pm",
    "I am busy now, please call me later",
    "no problem, call me",
    "okay, call me next week",
    "please call me on this number",
    "no, you can call",
    "call me back in the evening",
    "please do phone me",
    "you may call me anytime",
    "hello, please call me in the morning",
    "no please call me",
    "repu call cheyandi",
    "parledu, phone cheyandi",
    "naaku call cheyandi",
    "tarvata call cheyochu",
    "meeru call cheyyandi andi",
    "kal call karo",
    "nahi nahi, call kijiye",
    "aap mujhe call kar sakte hain",
    "koi baat nahi, phone kariye",
    "call zaroor karein",
    "naale call maadi",
    "paravagilla phone maadi",
    "dayavittu nanage call madi",
    "illa illa, call maadi",
    "sanje phone maadi",
    "కాల్ చేయండి",
    "కాల్ చేయండి పర్వాలేదు",
    "నో, కాల్ చేయండి",
    "కాల్ చేయండీ",
    "తర్వాత ఫోన్ చేయొచ్చు",
    "రేపు కాల్ చేయండి",
    "పర్వాలేదు, ఫోన్ చేయండి",
    "లేదు లేదు, కాల్ చేయండి",
    "దయచేసి నాకు కాల్ చేయండి",
    "సాయంత్రం కాల్ చేయండి",
    "మీరు ఫోన్ చేయవచ్చు",
    "సరే అండి, రేపు ఫోన్ చేయండి",
    "call చేయండి",
    "రేపు 10 గంటలకు ఫోన్ చెయ్యండి",
    "ప్లీజ్ కాల్ చేయండి సార్",
    "తప్పకుండా కాల్ చేయండి",
    "ఇప్పుడు బిజీ గా ఉన్నాను, తర్వాత కాల్ చేయండి",
    "कॉल कीजिए",
    "नहीं नहीं, फ़ोन कीजिए",
    "नहीं, कॉल कीजिए",
    "कॉल ज़रूर कीजिएगा",
    "फोन कर सकते हैं",
    "कल कॉल कीजिए",
    "कोई बात नहीं, कॉल करो",
    "मुझे कॉल करें",
    "शाम को फोन कीजिए",
    "आप कॉल कर सकते हैं",
    "बाद में कॉल करिए",
    "प्लीज़ कॉल कीजिए",
    "जी, कल फोन करिएगा",
    "ठीक है, कॉल कर लीजिए",
    "call कीजिए",
    "कल 11 बजे फ़ोन कीजिए",
    "ಕಾಲ್ ಮಾಡಿ",
    "ಪರವಾಗಿಲ್ಲ ಫೋನ್ ಮಾಡಿ",
    "ಇಲ್ಲ, ಕಾಲ್ ಮಾಡಿ",
    "ಇಲ್ಲ ಇಲ್ಲ ಕಾಲ್ ಮಾಡಿ",
    "ದಯವಿಟ್ಟು ಫೋನ್ ಮಾಡಿ",
    "ಕರೆ ಮಾಡಬಹುದು",
    "ನಾಳೆ ಕಾಲ್ ಮಾಡಿ",
    "ನನಗೆ ಕಾಲ್ ಮಾಡಿ",
    "ಸಂಜೆ ಫೋನ್ ಮಾಡಿ",
    "ನೀವು ಕಾಲ್ ಮಾಡಬಹುದು",
    "ಆಮೇಲೆ ಕಾಲ್ ಮಾಡಿ",
    "ಸರಿ, ನಾಳೆ ಫೋನ್ ಮಾಡಿ",
    "ಖಂಡಿತ ಕಾಲ್ ಮಾಡಿ",
    "call ಮಾಡಿ",
    "ನಾಳೆ 10 ಗಂಟೆಗೆ ಕಾಲ್ ಮಾಡಿ",
    "ಪ್ಲೀಸ್ ಕಾಲ್ ಮಾಡಿ ಸರ್",
]
STOP_TOO = [
    "don't call it silk, and don't call me again",
    "don't call it again",
    "please don't ever call me again",
    "please don’t call me",
    "I told you not to call me",
    "nobody should call me",
    "no one should ever call me",
    "don't you ever call me",
    "don't you dare call me",
    "never ever call me",
    "please not call me",
    "you should not call me",
    "you must not call me again",
    "stop these calls",
    "stop to call me",
    "please do never call",
    "please remove me, call me never",
    "don't keep calling me",
    "कॉल करना बंद करो",
    "फ़ोन करना बंद कीजिए",
    "call karna band karo",
]
ASKED_ABOUT = [
    "don't call it disturbs me",
    "don't call it is late",
    "please don't call it is my office time",
    "don't phone it is baby sleeping",
    "don't call it is late now",
    "I am fed up with your calls",
    "tired of your calling",
    "if you call me I will report you",
    "if you call me again I will block you",
    "మళ్ళీ కాల్ చేస్తే బ్లాక్ చేస్తా",
    "दोबारा कॉल किया तो ब्लॉक कर दूँगा",
    "delete my number, you have the wrong person",
    "delete my number",
    "delete my number now",
    "delete my number, who gave you my number",
    "delete my number, I never gave it to you",
    "delete my number, you have the wrong number",
    "I never gave it to you",
    "मेरा नंबर डिलीट करो, किसने दिया आपको",
    "నా నంబర్ డిలీట్ చేయండి, ఎవరు ఇచ్చారు",
    "ನನ್ನ ನಂಬರ್ ಡಿಲೀಟ್ ಮಾಡಿ, ಯಾರು ಕೊಟ್ಟರು",
    "mera number delete karo",
    "if you call again I will complain, who gave you my new number",
    "I'm going to report you",
    "I’m going to report you",
    "I am going to block you now",
    "if you call me again I will file a report",
    "I will block this number",
    "I will block you if you ring again",
    "I will report you to the police",
    "I will report you to the consumer court",
    "I will report you to your head office",
    "I'm going to report you to my lawyer",
    "I will report your number to the telecom people",
    "I will report you to the police about my order",
    "I will report you to the consumer court for the refund",
    "I will block you to the manager",
    "I will report you to the manager and the police",
    "I will report you to your manager and to the consumer court",
    "బ్లాక్ చేస్తా",
    "report chesthanu",
    "block kar dunga",
    "రిపోర్ట్ చేస్తాను",
    "ब्लॉक कर दूँगा",
    "ಬ್ಲಾಕ್ ಮಾಡ್ತೀನಿ",
    "enough with the calls",
    "I am tired of your calls",
    "ఇంకోసారి ఫోన్ చేస్తే పోలీసులకి చెప్తా",
    "మళ్ళీ కాల్ చేస్తే కంప్లైంట్ ఇస్తా",
    "నా నంబర్ డిలీట్ చేయండి",
    "दोबारा कॉल किया तो पुलिस में शिकायत करूँगा",
    "मेरा नंबर डिलीट करो",
    "ಮತ್ತೆ ಕಾಲ್ ಮಾಡಿದ್ರೆ ಪೊಲೀಸ್ ಗೆ ಹೇಳ್ತೀನಿ",
    "ನನ್ನ ನಂಬರ್ ಡಿಲೀಟ್ ಮಾಡಿ",
    "do not under any circumstances call me",
    "don't you people ever call me",
    "I never want you to call me",
    "don't even think of calling me",
    "nobody from your company should call me",
    "quit calling me",
    "no call please",
    "if you call me again I will complain",
    "I will go to the police if you call me",
    "please call less",
    "can you call off these calls",
    "no calls please",
    "please remove me",
    "can you not call me",
    "call nahi karo",
    "phone na karein",
    "कॉल नहीं कीजिए",
    "फोन ना करें",
    "कॉल न करें",
    "కాల్ చేయడం ఆపండి",
    "ఫోన్ చేయడం మానేయండి",
    "phone cheyoddu",
    "call cheyyakandi",
    "ಕಾಲ್ ಮಾಡೋದು ನಿಲ್ಲಿಸಿ",
    "ಫೋನ್ ಮಾಡುವುದನ್ನು ನಿಲ್ಲಿಸಿ",
    "call madbedi",
    "phone beda",
]
# a call to somebody else, or to another number
SOMEBODY_ELSE = [
    "sorry, please call my husband",
    "please call somebody else",
    "can you call someone else",
    "could you call my husband instead",
    "you can call another number",
    "please call my wife",
    "please call the manager",
    "please call sir",
    "please call the next number",
    "please call 98 76 54 32 10",
    "vere vallaki call cheyandi",
    "maa nanna ki call cheyandi",
    "kisi aur ko call kijiye",
    "bhai ko phone karo",
    "bere avarige call maadi",
    "వేరే వాళ్ళకి కాల్ చేయండి",
    "మా ఆయనకి ఫోన్ చేయండి",
    "మా అన్నయ్యకు కాల్ చేయండి",
    "ఇంకో నంబర్ కి కాల్ చేయండి",
    "సార్ కి కాల్ చేయండి",
    "వేరే నంబర్‌కు ఫోన్ చేయండి",
    "किसी और को कॉल कीजिए",
    "मेरे पति को फोन कीजिए",
    "भाई को कॉल करो",
    "दूसरे नंबर पर कॉल कीजिए",
    "सर को कॉल कीजिए",
    "ಬೇರೆಯವರಿಗೆ ಕಾಲ್ ಮಾಡಿ",
    "ನನ್ನ ಗಂಡನಿಗೆ ಫೋನ್ ಮಾಡಿ",
    "ಬೇರೆ ನಂಬರ್‌ಗೆ ಕಾಲ್ ಮಾಡಿ",
    "ಅಣ್ಣನಿಗೆ ಕಾಲ್ ಮಾಡಿ",
    "ಮೇಡಂಗೆ ಕಾಲ್ ಮಾಡಿ",
]
# complaints, "call me again" (what the recogniser makes of "do NOT call me again"),
# and wishes with a condition
IN_DOUBT = [
    "why do you call me",
    "you call me every day",
    "who told you to call me",
    "call me again",
    "no call me",
    "you never told me you can call me",
    "call me only if I ask",
    "call me when you have new stock",
    "call me, no",
    "మళ్ళీ కాల్ చేయండి",
    "ఎందుకు కాల్ చేయండి",
    "రోజూ కాల్ చేయొచ్చు అనుకున్నారా",
    "కాల్ చేయండి అని చెప్పలేదు",
    "కాల్ చేయండి, కాదు",
    "ఎవరు కాల్ చేయండి అన్నారు",
    "नहीं कॉल करो",
    "दोबारा कॉल कीजिए",
    "कम कॉल करो",
    "कॉल करो नहीं",
    "क्यों कॉल करो",
    "बार बार कॉल करते हो",
    "ಯಾಕೆ ಕಾಲ್ ಮಾಡಿದ್ದೀರಿ",
    "ಮತ್ತೆ ಕಾಲ್ ಮಾಡಿ",
    "ಕಡಿಮೆ ಕಾಲ್ ಮಾಡಿ",
    "ಕಾಲ್ ಮಾಡಿ ತೊಂದರೆ ಕೊಡ್ತೀರಾ",
    "ಯಾರು ಕಾಲ್ ಮಾಡಿ ಅಂದ್ರು",
    "ಕಾಲ್ ಮಾಡಿ ಅಂತ ಹೇಳಿಲ್ಲ",
    "malli call cheyandi",
    "enduku call cheyandi",
    "phir se call karo",
    "matte call maadi",
    "yaake call maadi",
]
YES_AND_CALL = ["yes you can call me", "yes, please call me", "हाँ, कॉल कीजिए"]
YES_AND_CALL += ["అవును, కాల్ చేయండి", "ಹೌದು, ಕಾಲ್ ಮಾಡಿ"]
# "not" and "call" in one sentence, and yet no refusal
NO_REFUSAL = [
    "don't call it pure silk",
    "don't call it a handloom saree",
    "I am tired of calling you",
    "fed up of calling your shop",
    "if you call me the report is ready",
    "if you call block the date",
    "if they call me I will send the report",
    "కాల్ చేస్తే కంప్లైంట్ తీసుకుంటారా",
    "कॉल किया तो रिपोर्ट मिलेगी क्या",
    "delete my number, I gave a wrong one, the new one is",
    "delete my number, I gave you the wrong number",
    "delete my old number, this is my new number",
    "delete my number, my number has changed",
    "నా నంబర్ డిలీట్ చేయండి, కొత్త నంబర్ ఇస్తాను",
    "मेरा नंबर डिलीट करो, नया नंबर लिखो",
    "ನನ್ನ ನಂಬರ್ ಡಿಲೀಟ್ ಮಾಡಿ, ಹೊಸ ನಂಬರ್ ತಗೊಳ್ಳಿ",
    "will you send the report",
    "who gave my number to the courier",
    "slot block karenge kya",
    "स्लॉट ब्लॉक करेंगे क्या",
    "రిపోర్ట్ చేస్తారా",
    "I will file it",
    "I never gave it to you, the blouse, please look",
    "don't call it silk if it is cotton",
    "never call it pure silk",
    "that is enough, thank you",
    "delete my order",
    "మీరు ఫోన్ చేస్తే వస్తాను",
    "कॉल किया तो किसी ने नहीं उठाया",
    "ಕಾಲ್ ಮಾಡಿದ್ರೆ ಬರ್ತೀನಿ",
    "don't worry call me",
    "she told me not to call the shop",
    "I don't know, call me tomorrow",
    "if you call me I will come to the shop",
    "I want to call off the order",
    "don't forget to call me",
    "why don't you call me tomorrow",
    "I don't have your phone number",
    "don't hesitate to call me",
    "I decided not to call you",
    "you did not call me",
    "don't cut the call",
    "I did not get your call",
    "आपने कॉल नहीं किया",
    "మీరు కాల్ చేయలేదు",
    "ನೀವು ಕಾಲ್ ಮಾಡಲಿಲ್ಲ",
]


@pytest.mark.parametrize("said", PLEASE_CALL)
def test_please_call_in_its_usual_forms(said: str) -> None:
    assert triggers.wants_call(said) and triggers.confirm_answer(said) == "call_ok", said
    assert triggers.refusal_kind(said) is None, said


@pytest.mark.parametrize("said", [*STOP, *STOP_TOO])
def test_a_refusal_is_never_please_call(said: str) -> None:
    assert not triggers.wants_call(said) and triggers.refusal_kind(said) == "stop", said
    assert triggers.confirm_answer(said) == "stop", said


@pytest.mark.parametrize("said", ASKED_ABOUT)
def test_a_complaint_is_asked_about(said: str) -> None:
    assert not triggers.wants_call(said) and triggers.refusal_kind(said) == "unsure", said
    assert triggers.confirm_answer(said) != "call_ok", said


@pytest.mark.parametrize("said", SOMEBODY_ELSE)
def test_a_call_to_somebody_else_is_not_please_call_me(said: str) -> None:
    assert not triggers.wants_call(said) and triggers.refusal_kind(said) is None, said
    assert triggers.confirm_answer(said) == "unsure", said


@pytest.mark.parametrize("said", [*IN_DOUBT, *UNSURE])
def test_in_doubt_it_is_not_please_call(said: str) -> None:
    assert not triggers.wants_call(said) and triggers.confirm_answer(said) != "call_ok", said


@pytest.mark.parametrize("said", NO_REFUSAL)
def test_not_and_call_in_one_sentence_is_not_always_a_refusal(said: str) -> None:
    assert triggers.refusal_kind(said) is None, said


@pytest.mark.parametrize("said", YES_AND_CALL)
def test_yes_and_please_call_in_one_answer_is_not_clear(said: str) -> None:
    assert triggers.confirm_answer(said) == "unsure" and not triggers.wants_call(said), said


BOOKINGS = [
    "I will report you to the manager about my order",
    "I'll report you to your manager",
    "slot number block karunga",
    "స్లాట్ నంబర్ బ్లాక్ చేస్తాను",
    "स्लॉट नंबर ब्लॉक कर दूँगा",
    "ಸ್ಲಾಟ್ ನಂಬರ್ ಬ್ಲಾಕ್ ಮಾಡ್ತೀನಿ",
    "aapko room block kar dunga",
    "room number block kar dunga",
    "रूम नंबर ब्लॉक कर दूँगा",
    "రూమ్ నంబర్ బ్లాక్ చేస్తాను",
    "ರೂಮ್ ನಂಬರ್ ಬ್ಲಾಕ್ ಮಾಡ್ತೀನಿ",
    "మీకు రూమ్ బ్లాక్ చేస్తాను",
    "I will block your slot for tomorrow",
    "I will block you two rooms",
    "I will report you the reading",
    "I will file a report for insurance",
    "I will file a report",
    "रूम ब्लॉक करूंगा दो दिन के लिए",
    "room block kar dunga",
    "blood report chesthanu ani cheppandi",
    "నేను రూమ్ బ్లాక్ చేస్తాను",
    "ನಾನು ರೂಮ್ ಬ್ಲಾಕ್ ಮಾಡ್ತೀನಿ",
]


@pytest.mark.parametrize("said", BOOKINGS)
def test_a_booking_or_a_report_is_no_refusal_and_yes_after_it_ends_nothing(said: str) -> None:
    assert triggers.refusal_kind(said) is None, said
    replies, events, llm = _call("సరే అండీ.", said, "అవును")
    assert replies == ["సరే అండీ."] * 2 and events == [] and not llm.awaiting_confirm


THREATS = ["I'm going to report you", "I will block this number", "report chesthanu"]
THREATS += ["block karunga", "block chesthanu", "block kar dunga", "ब्लॉक कर दूँगा"]
THREATS += ["బ్లాక్ చేస్తా", "ಬ್ಲಾಕ್ ಮಾಡ್ತೀನಿ"]


@pytest.mark.parametrize("said", THREATS)
def test_a_threat_is_asked_about_once_and_yes_ends_the_calls(said: str) -> None:
    replies, events, _ = _call("x", said, "అవును")
    assert replies == [persona.DNC_CONFIRM["te"], persona.STOP_ACK["te"]] and events == ["stop"]


WHOSE_NUMBER = [
    "who gave you this number",
    "Who is this? Who gave you my number?",
    "where did you get my number",
    "sir who gave you my number",
    "may I know who gave you my number",
    "sir how did you get this number",
    "mera number kisne diya",
    "मेरा नंबर आपको किसने दिया",
    "నా నంబర్ మీకు ఎవరు ఇచ్చారు",
    "ನನ್ನ ನಂಬರ್ ಯಾರು ಕೊಟ್ಟರು",
    "tell me where you got my number",
    "who gave you my contact",
    "why do you have my number",
    "నా నంబర్ మీకెవరు ఇచ్చారు",
    "నా నంబర్ మీకు ఎక్కడిది",
    "నా నంబర్ మీకు ఎలా తెలుసు",
    "ఈ నంబర్ మీకు ఎవరు ఇచ్చారు",
    "मेरा नंबर आपके पास कैसे आया",
    "मेरा मोबाइल नंबर किसने दिया",
    "mera number kaise mila",
    "ನನ್ನ ನಂಬರ್ ಯಾರು ಕೊಟ್ರು",
    "ನನ್ನ ನಂಬರ್ ಎಲ್ಲಿಂದ ಸಿಕ್ತು",
    "మా నంబర్ మీకు ఎవరు ఇచ్చారు",
    "నా మొబైల్ నంబర్ ఎవరు ఇచ్చారు",
    "मेरा नंबर कहाँ से लाए",
    "ये नंबर आपको किसने दिया",
    "ನನ್ನ ಮೊಬೈಲ್ ನಂಬರ್ ಯಾರು ಕೊಟ್ರು",
    "ಈ ನಂಬರ್ ನಿಮಗೆ ಯಾರು ಕೊಟ್ಟರು",
]


@pytest.mark.parametrize("said", WHOSE_NUMBER)
def test_who_gave_you_my_number_is_answered_and_is_no_refusal(said: str) -> None:
    assert triggers.refusal_kind(said) is None and triggers.asks_whose_number(said)
    replies, events, llm = _call("Okay.", said, "I see", lang="en")
    line = persona.NUMBER_FROM["en"]["unknown"].replace("{business}", "B")
    assert replies == [line + " " + persona.OFFER_NO_CALLS["en"], "Okay."]
    assert events == [] and not llm.awaiting_confirm
    # the offer is taken: at once when it is said, after one question when it is only a "yes"
    assert _call("x", said, "don't call me", lang="en")[1] == ["stop"]
    replies, events, _ = _call("x", said, "yes", "yes", lang="en")
    assert replies[1:] == [persona.DNC_CONFIRM["en"], persona.STOP_ACK["en"]] and events == ["stop"]


def test_the_languages_whose_lines_are_on() -> None:
    """te, hi, kn: owner approved unread, 24 Dec 2026. The others have no line."""
    assert persona.NUMBER_LINES_ON == {"en", "te", "hi", "kn"} == set(persona.NUMBER_FROM)
    for lang in ("ta", "ml", "mr"):
        assert _call("model words", WHOSE_NUMBER[0], lang=lang)[0] == ["model words"]


@pytest.mark.parametrize("lang", ["te", "hi", "kn"])
@pytest.mark.parametrize("said", WHOSE_NUMBER)
def test_the_question_gets_the_line_of_the_calls_language(said: str, lang: str) -> None:
    line = persona.NUMBER_FROM[lang]["unknown"].replace("{business}", "B")
    offer = line + " " + persona.OFFER_NO_CALLS[lang]
    assert _call("Okay.", said, lang=lang)[0] == [offer]


@pytest.mark.parametrize(
    ("lang", "no"),
    [
        ("te", "వద్దు"), ("te", "నాకు వద్దండి"), ("hi", "नहीं चाहिए"), ("kn", "ಬೇಡ"),
        ("en", "I don't want"),
    ],
)
def test_i_do_not_want_them_takes_the_offer(lang: str, no: str) -> None:
    replies, events, _ = _call("Okay.", "who gave you my number", no, "yes", lang=lang)
    assert replies[1:] == [persona.DNC_CONFIRM[lang], persona.STOP_ACK[lang]] and events == ["stop"]
    # the same word about something else is no refusal of calls
    assert _call("Shall I show one more?", "hello there", no, lang=lang)[1] == []


@pytest.mark.parametrize("lang", ["en", "te", "hi", "kn"])
def test_every_line_names_the_shop_and_offers_to_stop(lang: str) -> None:
    for known in persona.NUMBER_FROM["en"]:
        said = _ask(known, "who gave you my number", lang)
        assert "Sri Silks" in said and "{" not in said
        assert said.endswith(persona.OFFER_NO_CALLS[lang]) == (known != "hidden")


def test_what_else_was_asked_is_answered_by_the_model_after_it() -> None:
    fixed = persona.NUMBER_FROM["en"]["unknown"].replace("{business}", "Sri Silks")
    fixed += " " + persona.OFFER_NO_CALLS["en"]
    both = "Who gave you my number? What is the price of 2.5 metres?"
    assert _ask("unknown", both, model="It is 900 rupees.") == fixed + " It is 900 rupees."
    assert _ask("unknown", "Who is this? Who gave you my number?") == fixed
    three = _ask("unknown", "Are you a robot? " + both, model="It is 900 rupees.")
    assert three == persona.HONEST_AI["en"] + " " + fixed + " It is 900 rupees."
    # a "yes" after that is the answer to what the model said, not to the offer
    replies, events, _ = _call("Shall I keep one?", both, "yes", lang="en")
    assert replies[1] == "Shall I keep one?" and events == []


def test_a_caller_who_called_us_is_told_so() -> None:
    for hidden, known in ((False, "incoming"), (True, "hidden")):
        said = _ask("incoming", "who gave you my number", hidden=hidden)
        assert said.startswith(persona.NUMBER_FROM["en"][known].replace("{business}", "Sri Silks"))
        assert (persona.OFFER_NO_CALLS["en"] in said) != hidden


OTHER_NUMBER_TALK = [
    "who gave my number to the courier",
    "note my number",
    "నా నంబర్ ఇది",
    "the lady who gave you this number asked me to call",
    "I am the one who gave you my number",
    "ask the person in the shop who gave you this number",
    "the man who gave my number to you is my brother",
    "how did you get this number of sarees",
    "who gave you this number plate",
    "how do you find this number",
    "నా నంబర్ ఎవరు ఇచ్చారో తెలుసు",
    "I know who gave you my number",
    "నా ఆర్డర్ నంబర్ ఎవరు ఇచ్చారు",
    "మీ నంబర్ నాకు ఎవరు ఇచ్చారు",
    "నా నంబర్ రాసుకోండి",
    "ఈ నంబర్ కి కాల్ చేయండి",
    "ఈ నంబర్ చీర ఎంత",
    "मेरा नंबर किसने दिया उसको",
    "मेरा नंबर लिख लीजिए",
    "ये नंबर का सूट कहाँ से मिलेगा",
    "आपका नंबर मुझे दोस्त ने दिया",
    "ನನ್ನ ನಂಬರ್ ಯಾರು ಕೊಟ್ಟರು ಅಂತ ಗೊತ್ತು",
    "ನನ್ನ ನಂಬರ್ ಬರ್ಕೊಳ್ಳಿ",
    "ಈ ನಂಬರ್ ಸೀರೆ ಎಲ್ಲಿ ಸಿಗುತ್ತೆ",
    "నా నంబర్ ఎలా తెలుసుకోవాలి",
    "మా నంబర్ ఎలా వచ్చింది",
    "నా నంబర్ ఎలా వచ్చింది టోకెన్ లో",
    "నా నంబర్ ఎప్పుడు వస్తుంది",
    "ये नंबर कैसे मिला",
    "ये नंबर किसने दिया टोकन वाला",
    "मुझे ये नंबर किसने दिया पता नहीं",
    "मेरा नंबर कैसे आया लाइन में",
    "बिल पर मेरा नंबर किसने दिया",
    "ಈ ನಂಬರ್ ಎಲ್ಲಿ ಸಿಕ್ಕಿತು",
    "ಈ ನಂಬರ್ ಹೇಗೆ ಸಿಕ್ಕಿತು ಬಿಲ್ ನಲ್ಲಿ",
    "ನನ್ನ ನಂಬರ್ ಹೇಗೆ ಸಿಕ್ತು ಟೋಕನ್ ನಲ್ಲಿ",
    "why do you have my number on the bill wrong",
    "who gave you my number in the queue",
    "who gave you my contact person",
]


@pytest.mark.parametrize("said", OTHER_NUMBER_TALK)
def test_other_talk_about_a_number_is_not_that_question(said: str) -> None:
    assert not triggers.asks_whose_number(said)
    # it does not hide the question in the next sentence
    assert triggers.asks_whose_number(said + ". Who gave you my number?")


@pytest.mark.parametrize("said", ["yes I enquired", "yes, what is the price", "okay"])
def test_only_a_plain_yes_takes_the_offer(said: str) -> None:
    replies, events, _ = _call("Okay.", "who gave you my number", said, lang="en")
    assert replies[1] == "Okay." and events == []


PLAIN_YES = ["yes", "Yes, please.", "haan", "అవును", "हाँ जी", "ಹೌದು", "haan ji", "yes sir", "avunu"]


@pytest.mark.parametrize("said", PLAIN_YES)
def test_a_plain_yes_after_the_offer_is_asked_about(said: str) -> None:
    replies, events, _ = _call("Okay.", "who gave you my number", said, lang="en")
    assert replies[1] == persona.DNC_CONFIRM["en"] and events == []


@pytest.mark.parametrize("lang", ["en", "te", "hi", "kn"])
def test_a_goal_call_has_a_rule_for_that_question(lang: str) -> None:
    goal = "Ask whether they will come on Sunday."
    prompt = persona.outbound_goal_prompt(business="B", assistant=None, language=lang, goal=goal)
    rule = prompt[prompt.index("15. WHO GAVE THEIR NUMBER.") :].split("\n", 1)[0]
    for part in ("say sorry", "only what the goal itself states", "NEVER name or guess"):
        assert part in rule
    question = persona.DNC_CONFIRM[lang]
    assert question in rule and not triggers.says_wont_call(question), "an offer ends no call"
    # the model asks it, with or without the polite word
    other = question.replace("మళ్ళీ", "మళ్లీ")
    for latin, script in (("te", "కాల్"), ("hi", "कॉल"), ("kn", "ಕಾಲ್")):
        other = other.replace("call", script) if lang == latin else other
    phone = question.replace("call", {"te": "ఫోన్", "hi": "फ़ोन", "kn": "ಕರೆ"}.get(lang, "call"))
    late = question + " " + persona.CALL_CHECK_IN[lang]   # (said into the silence after it)
    for asked in ("Sorry. " + question, question.replace(" అండీ", ""), other, phone, late):
        for said in ("yes", "yes sir", "haan ji", "వద్దు", "ಬೇಡ", "అవును", "don't call me"):
            replies, events, _ = _call(asked, "hello there", said, lang=lang)
            assert replies[1] == persona.STOP_ACK[lang] and events == ["stop"], said
        # a call is wished for: it goes on
        assert _call(asked, "hello there", "no, you can call me", lang=lang)[1] == []
        # not clear: asked once more, by the code; not clear again: not called, for review
        replies, events, _ = _call(asked, "hello there", "I see, tell me", "hmm", lang=lang)
        assert replies[1:] == [question, persona.STOP_ACK[lang]] and events == ["stop_unsure"]


def test_a_robot_who_gave_you_my_number_gets_both_answers() -> None:
    said = _ask("unknown", "are you a robot who gave you my number")
    line = persona.NUMBER_FROM["en"]["unknown"].replace("{business}", "Sri Silks")
    assert said == " ".join([persona.HONEST_AI["en"], line, persona.OFFER_NO_CALLS["en"]])


def test_a_text_rehearsal_does_not_ask_for_ever() -> None:
    """There every turn is a new object: only the history says what was asked."""
    asked = persona.DNC_CONFIRM["en"]
    talk = [("user", "hello"), ("assistant", asked), ("user", "hmm"), ("assistant", asked)]
    events: list[str] = []

    async def run() -> str:
        llm = PhoneLlm(FakeLlm(("x",)), "B", lambda: "en", on_event=events.append)
        turns = [{"role": who, "content": text} for who, text in [*talk, ("user", "hmm")]]
        return "".join([p async for p in llm.stream("s", turns, "m")])

    assert asyncio.run(run()) == persona.STOP_ACK["en"] and events == ["stop_unsure"]


def test_a_refusal_beside_that_question_stays_a_refusal() -> None:
    both = "who gave you my number? don't call me again"
    assert _call("x", both)[1] == ["stop"]
    assert _call("x", "delete my number, who gave you my number")[0] == [persona.DNC_CONFIRM["te"]]


def test_the_answer_says_where_the_number_is_from_only_when_it_is_known() -> None:
    assert number_from("website_form") == number_from("whatsapp") == "enquiry"
    assert number_from(visit_tag("sarees")) == "visit"
    assert number_from(None) == number_from("sheet") == "unknown"

    for known in ("enquiry", "visit", "unknown"):
        said = _ask(known, "who gave you my number")
        assert said.startswith(persona.NUMBER_FROM["en"][known].replace("{business}", "Sri Silks"))


def _ask(
    known: str, said: str, lang: str = "en", *, model: str = "x", hidden: bool = False
) -> str:
    llm = PhoneLlm(FakeLlm((model,)), "Sri Silks", lambda: lang)
    llm.number_from, llm.no_number = known, hidden

    async def run() -> str:
        turn = [{"role": "user", "content": said}]
        return "".join([p async for p in llm.stream("s", turn, "m")])

    return asyncio.run(run())


def _call(
    model: str, *turns: str, lang: str = "te"
) -> tuple[list[str], list[str], PhoneLlm]:
    events: list[str] = []
    llm = PhoneLlm(FakeLlm((model,)), "B", lambda: lang, on_event=events.append)

    async def run() -> list[str]:
        said: list[str] = []
        history: list[dict[str, str]] = []
        for turn in turns:
            history.append({"role": "user", "content": turn})
            reply = "".join([p async for p in llm.stream("s", history, "m")])
            history.append({"role": "assistant", "content": reply})
            said.append(reply)
        return said

    return asyncio.run(run()), events, llm


def test_the_real_transcript_ends_as_do_not_call_with_the_unconditional_reply() -> None:
    said, events, _ = _call("model words", REAL)
    assert said == [persona.STOP_ACK["te"]] and events == ["stop"]
    assert "చేయం" in said[0] and "if" not in said[0].lower()


def test_a_mix_is_asked_once_then_the_safe_side_wins() -> None:
    said, events, llm = _call("సరే అండీ.", UNSURE[0], "అవును")
    assert said == [persona.DNC_CONFIRM["te"], persona.STOP_ACK["te"]] and events == ["stop"]
    said, events, _ = _call("సరే అండీ.", UNSURE[0], "ఏంటి?")
    assert events == ["stop_unsure"] and said[1] == persona.STOP_ACK["te"]
    said, events, llm = _call("సరే అండీ, call చేస్తారు.", UNSURE[0], "call చేయండి")
    assert events == [] and said[1] == "సరే అండీ, call చేస్తారు." and not llm.awaiting_confirm
    _, events, llm = _call("x", UNSURE[0])
    assert events == [] and llm.awaiting_confirm, "unanswered: the call's end records it"


@pytest.mark.parametrize("promise", [
    "సారీ అండీ, మళ్ళీ call చేయం.", "Okay, we will not call you again.", "Sorry, we won't call you.",
    "जी, हम दोबारा कॉल नहीं करेंगे।", "ಸರಿ, ಮತ್ತೆ ಕಾಲ್ ಮಾಡಲ್ಲ.", "சரி, மறுபடி கால் பண்ண மாட்டோம்.",
    "ശരി, ഇനി വിളിക്കില്ല.", "ठीक आहे, आम्ही पुन्हा कॉल करणार नाही.",
])
def test_what_the_assistant_promises_is_what_is_recorded(promise: str) -> None:
    assert triggers.says_wont_call(promise), promise
    _, events, _ = _call(promise, "hmm okay then")
    assert events == ["stop"], promise


def test_ordinary_replies_promise_nothing() -> None:
    for reply in (
        "సరే అండీ, team call చేస్తారు.", "We will call you tomorrow.", "हम कल कॉल करेंगे।",
        persona.DNC_CONFIRM["te"], persona.DNC_CONFIRM["en"], "మీకు ఇప్పుడు call చేయమంటారా?",
    ):
        assert not triggers.says_wont_call(reply), reply


def test_the_record_never_turns_a_refusal_into_a_call_back() -> None:
    lines = [{"who": "caller", "text": REAL}]
    clear = outcome.deterministic(
        answered=True, transcript=lines, end_reason="goodbye", voicemail=False,
        stop_requested=True, handover=False)
    unsure = outcome.deterministic(
        answered=True, transcript=lines, end_reason="silence", voicemail=False,
        stop_requested=False, handover=False, stop_unsure=True)
    assert clear.do_not_call and clear.category == "do_not_call" and clear.callback_at is None
    assert not clear.do_not_call_unsure
    # (27 Dec 2026) not sure: an ordinary record, for the team to check
    assert unsure.do_not_call_unsure and not unsure.do_not_call and unsure.category is None
    # the after-call reader says "do not call" (the line heard nothing): recorded, and its call
    # back time is thrown away
    plain = outcome.deterministic(
        answered=True, transcript=lines, end_reason="goodbye", voicemail=False,
        stop_requested=False, handover=False)
    model = FakeLlm(('{"summary": "refused", "outcome": "negative", "category": "do_not_call",'
                     ' "callback_at": "2026-12-01T10:00:00+05:30"}',))
    read = asyncio.run(outcome.from_model(model, "m", plain, "te", "2026-11-30"))
    assert read.do_not_call and read.callback_at is None


class _Store:
    def __init__(self) -> None:
        self.recorded: list[tuple[Any, ...]] = []

    def do_not_call(self, *args: Any) -> dict[str, Any]:
        self.recorded.append(args)
        return {"recorded": True}


def test_the_number_of_the_person_goes_to_the_list_and_a_hidden_one_is_said_loudly(
    caplog: pytest.LogCaptureFixture,
) -> None:
    store = _Store()
    ring = type("R", (), {"keys_of": lambda self, e, p: ({"version": 1, "phone": "ab"}, {})})()
    service: Any = type("S", (), {"store": store, "key_ring": ring})()
    tenant, call = uuid.uuid4(), uuid.uuid4()
    result: Any = type("O", (), {"do_not_call_unsure": True})()
    asyncio.run(_do_not_call_recorder(service, tenant, "+919000000001", False)(result, call))
    assert store.recorded == [
        (tenant, call, "+919000000001", {"version": 1, "phone": "ab"}, True)]
    for number, hidden in (("", False), ("+919000000001", True)):
        asyncio.run(_do_not_call_recorder(service, tenant, number, hidden)(result, call))
    assert len(store.recorded) == 1 and "not_recorded" in caplog.text
    assert "+919000000001" not in caplog.text
