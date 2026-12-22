"""The plain ways of asking for each of the six team members, in four languages, and the times in them (the owner's fault of 21 Dec 2026)."""

# ruff: noqa: E501, RUF001

from __future__ import annotations

from typing import Any

import pytest

from app.jobs.describe import KINDS_IN_WORDS, build_request, check
from app.jobs.plain_words import kind_of, times_of

OWNER = "When a new enquiry comes from my website, call them back the same day, between 10 am and 6 pm."
SAID: dict[str, dict[str, list[str]]] = {
    "speed_to_lead": {
        "en": [OWNER, "Call every new enquiry right away", "Call new leads within 5 minutes", "whenever someone sends an enquiry, phone them", "call each new business enquiry as soon as it comes"],
        "te": ["కొత్త ఎంక్వైరీ రాగానే కాల్ చెయ్యి", "ప్రతి కొత్త ఎంక్వైరీకి వెంటనే ఫోన్ చెయ్యండి", "website నుంచి వచ్చిన enquiry కి అదే రోజు కాల్ చేయండి"],
        "hi": ["नई पूछताछ आते ही कॉल करो", "हर नई इन्क्वायरी को तुरंत फोन करो", "website से जब enquiry आए तो उसी दिन कॉल करना"],
        "kn": ["ಹೊಸ ವಿಚಾರಣೆ ಬಂದ ತಕ್ಷಣ ಕಾಲ್ ಮಾಡಿ", "ಪ್ರತಿ ಹೊಸ ಎಂಕ್ವೈರಿಗೆ ಫೋನ್ ಮಾಡಿ"],
    },
    "answer_calls": {
        "en": ["Answer my phone calls", "answer the phone when I am busy", "Pick up calls from customers", "When customers call, talk to them"],
        "te": ["నా కాల్స్ ఎత్తండి", "ఫోన్ కి ఆన్సర్ చెయ్యి", "కస్టమర్ల కాల్స్ అటెండ్ చేయి"],
        "hi": ["मेरे कॉल उठाओ", "ग्राहकों के फोन का जवाब दो"],
        "kn": ["ನನ್ನ ಕಾಲ್ ಎತ್ತಿ", "ಗ್ರಾಹಕರ ಕರೆಗಳಿಗೆ ಉತ್ತರಿಸಿ"],
    },
    "followups": {
        "en": ["Follow up with customers who went quiet", "do the follow-ups for me", "Send follow up messages to old enquiries"],
        "te": ["కస్టమర్లతో ఫాలో అప్ చెయ్యి", "పాత ఎంక్వైరీలకు follow up చేయండి"],
        "hi": ["ग्राहकों का फॉलो अप करो", "पुरानी पूछताछ पर follow up करो"],
        "kn": ["ಗ್ರಾಹಕರಿಗೆ ಫಾಲೋ ಅಪ್ ಮಾಡಿ"],
    },
    "store_visits": {
        "en": ["Remind customers about their visit", "Book appointments for me", "remind them one day before the demo class"],
        "te": ["విజిట్ గురించి కస్టమర్లకు గుర్తు చెయ్యి", "appointment బుక్ చెయ్యండి"],
        "hi": ["ग्राहकों को विजिट याद दिलाओ", "अपॉइंटमेंट बुक करो"],
        "kn": ["ಗ್ರಾಹಕರಿಗೆ ಭೇಟಿ ನೆನಪಿಸಿ", "ಅಪಾಯಿಂಟ್ಮೆಂಟ್ ಬುಕ್ ಮಾಡಿ"],
    },
    "offers": {
        "en": ["Send a Diwali offer to customers who said yes", "Tell customers about the new arrivals", "send a festival greeting"],
        "te": ["కస్టమర్లకు పండగ ఆఫర్ పంపండి", "కొత్త కలెక్షన్ గురించి మెసేజ్ పంపు"],
        "hi": ["ग्राहकों को दिवाली ऑफर भेजो", "नया कलेक्शन सबको बताओ"],
        "kn": ["ಗ್ರಾಹಕರಿಗೆ ಹಬ್ಬದ ಆಫರ್ ಕಳಿಸಿ"],
    },
    "researcher": {
        "en": ["Find new customers near me", "find shops in Vijayawada that buy sarees", "search for new buyers"],
        "te": ["కొత్త కస్టమర్లను వెతుకు", "కొత్త షాపులు వెతకండి"],
        "hi": ["नए ग्राहक ढूंढो", "नए कस्टमर खोजो"],
        "kn": ["ಹೊಸ ಗ್ರಾಹಕರನ್ನು ಹುಡುಕಿ"],
    },
}
CASES = [(kind, language, text) for kind, by in SAID.items() for language, texts in by.items() for text in texts]


@pytest.mark.parametrize(("kind", "language", "text"), CASES)
def test_the_plain_ways_of_saying_each_helper(kind: str, language: str, text: str) -> None:
    assert kind_of(text) == kind, language


@pytest.mark.parametrize("text", ["call Ravi", "Call everyone who enquired last month", "పోయిన నెల ఎంక్వైరీ చేసిన అందరికీ కాల్ చెయ్యి", "पिछले महीने की सभी पूछताछ को कॉल करो", "ಕಳೆದ ತಿಂಗಳ ಎಲ್ಲರಿಗೂ ಕಾಲ್ ಮಾಡಿ", "blah blah blah", "what is the price", "make my shop famous", ""])
def test_a_named_person_a_one_off_list_and_nonsense_are_none_of_them(text: str) -> None:
    assert kind_of(text) is None


@pytest.mark.parametrize(("text", "times"), [
    (OWNER, {"within_minutes": 0, "from_minute": 600, "to_minute": 1080}), ("call new leads in 5 minutes from 10 to 6", {"within_minutes": 5, "from_minute": 600, "to_minute": 1080}), ("Call every new enquiry right away", {"within_minutes": 0}),
    ("call them between 11:30 am and 7 pm", {"from_minute": 690, "to_minute": 1140}), ("కొత్త ఎంక్వైరీకి ఉదయం 10 నుంచి సాయంత్రం 6 లోపు కాల్ చెయ్యి", {"from_minute": 600, "to_minute": 1080}), ("10 నిమిషాల్లో కాల్ చెయ్యి", {"within_minutes": 10}),
    ("सुबह 10 से शाम 6 के बीच कॉल करो", {"from_minute": 600, "to_minute": 1080}), ("१० मिनट में कॉल करो", {"within_minutes": 10}), ("ಬೆಳಿಗ್ಗೆ 10 ರಿಂದ ಸಂಜೆ 6 ರವರೆಗೆ", {"from_minute": 600, "to_minute": 1080}), ("ತಕ್ಷಣ ಕಾಲ್ ಮಾಡಿ", {"within_minutes": 0}),
    ("Call every new enquiry", {}), ("I have 10 to 12 shops", {}), ("call after 500 minutes", {}),
    # hours (22 Dec 2026: "within an hour" was lost); only the forms that mean WITHIN, never a clock hour, and never more than a rule can wait (120 minutes)
    ("call every new enquiry within an hour", {"within_minutes": 60}), ("call them in 2 hours", {"within_minutes": 120}), ("within half an hour please", {"within_minutes": 30}), ("in one hour", {"within_minutes": 60}),
    ("కొత్త ఎంక్వైరీకి ఒక గంటలో కాల్ చేయండి", {"within_minutes": 60}), ("రెండు గంటల్లో కాల్ చేయండి", {"within_minutes": 120}), ("అర గంటలో", {"within_minutes": 30}),
    ("हर नई enquiry को एक घंटे में कॉल करें", {"within_minutes": 60}), ("दो घंटे के अंदर", {"within_minutes": 120}), ("ಒಂದು ಗಂಟೆಯೊಳಗೆ ಕಾಲ್ ಮಾಡಿ", {"within_minutes": 60}), ("ಎರಡು ಗಂಟೆಯೊಳಗೆ", {"within_minutes": 120}),
    ("between 10 and 6, within an hour", {"within_minutes": 60, "from_minute": 600, "to_minute": 1080}), ("call within 3 hours", {}), ("ఉదయం 10 గంటల నుంచి సాయంత్రం 6 గంటల వరకు", {"from_minute": 600, "to_minute": 1080})])
def test_the_times_are_kept_only_when_they_were_said(text: str, times: dict[str, int]) -> None:
    assert times_of(text) == times


ITEMS = [{"id": "speed", "kind": "speed_to_lead", "goal": "answer_every_enquiry", "title": "Call every new enquiry right away"}]


def test_the_model_is_told_what_each_helper_does_and_may_name_one_when_no_idea_fits() -> None:
    request = build_request("d", OWNER, ITEMS, {})
    said = "\n".join(b.text for b in request.blocks)
    assert all(f"- {k}: {v}" in said for k, v in KINDS_IN_WORDS.items()) and "ONE named person" in said


@pytest.mark.parametrize(("answer", "understood", "template", "kind"), [
    ({"template_id": "speed", "kind": "speed_to_lead"}, True, "speed", "speed_to_lead"), ({"template_id": None, "kind": "speed_to_lead"}, True, "speed", "speed_to_lead"), ({"template_id": "made_up", "kind": "offers"}, True, None, "offers"),
    ({"template_id": None, "kind": None}, False, None, None), ({"template_id": None, "kind": "delete_everything"}, False, None, None), (None, False, None, None)])
def test_the_models_answer_is_checked_against_the_six(answer: dict[str, Any] | None, understood: bool, template: str | None, kind: str | None) -> None:
    got = check({**answer, "settings": [], "unclear": []} if answer else None, ITEMS, OWNER)
    assert (got["understood"], got["template_id"], got["kind"]) == (understood, template, kind)
