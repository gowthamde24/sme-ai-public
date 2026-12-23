"""Job EA: the turn router (app/turns/intent.py). Every example is pinned: the same words always give the same kind, in English, Telugu, Hindi and Kannada."""

from __future__ import annotations

import pytest

from app.turns import intent
from app.turns.intent import Kind, classify, is_yes_no

SMALLTALK = ["how are you", "I'm tired today", "tell me a joke", "thanks", "Thank you!", "hello", "good morning", "who are you", "what's your name", "bye", "lol",
             "నమస్కారం", "ఎలా ఉన్నారు", "ధన్యవాదాలు", "नमस्ते", "आप कैसे हैं", "धन्यवाद", "ಹೇಗಿದ್ದೀರಿ", "ಧನ್ಯವಾದ", "ela unnaru", "bagunnara"]
GENERAL = ["explain GST on sarees", "write a Diwali offer message", "how do I price paver blocks", "translate this to Telugu: hello", "what is a margin", "give me ideas for a Sankranti sale",
           "capital of France", "make it shorter and friendlier", "दीपावली ऑफर मैसेज लिखो", "దీపావళి ఆఫర్ మెసేజ్ రాయండి", "ಈ ಸಂದೇಶವನ್ನು ಬರೆ", "tips to attract more shoppers"]
BUSINESS = ["how many enquiries today?", "who didn't reply", "what's the price of paver blocks", "write a follow-up for Ramesh", "show my unpaid orders", "which customers are overdue",
            "what needs me today", "message from Ramesh", "Is Ramesh coming", "ఈరోజు ఎంతమంది ఎంక్వైరీ చేశారు", "आज कितने ऑर्डर आए", "ಇಂದು ಎಷ್ಟು ಲೀಡ್ ಬಂದಿವೆ", "send the quote to Ramesh"]
ACTION = ["call the new leads", "call", "please message everyone who didn't pay", "Can you WhatsApp all pending customers", "remind Ramesh about the quote", "follow up with yesterday's leads",
          "కొత్త లీడ్స్‌కి కాల్ చేయండి", "నిన్నటి కస్టమర్లకు మెసేజ్ పంపండి", "नए लीड को कॉल करो", "ग्राहकों को व्हाट्सऐप भेजो", "ಹೊಸ ಲೀಡ್‌ಗಳಿಗೆ ಕಾಲ್ ಮಾಡಿ"]


@pytest.mark.parametrize(("kind", "examples"), [("smalltalk", SMALLTALK), ("general", GENERAL), ("business", BUSINESS), ("action", ACTION)])
def test_every_example_is_routed_to_its_kind(kind: str, examples: list[str]) -> None:
    wrong = {text: classify(text).kind for text in examples if classify(text).kind != kind}
    assert not wrong, f"expected {kind}: {wrong}"


# owner bug 31 Oct 2026: a QUESTION that mentions calling or messaging got a "Plan to approve". Only an explicit request to reach people is an action.
QUESTIONS_ABOUT_REACHING_PEOPLE = [
    "ఈ రోజు ఎన్ని విచారణలు వచ్చాయి, నేను ఎవరికి ముందు కాల్ చేయాలి", "ఎవరికి కాల్ చేయాలి", "ముందు ఎవరికి కాల్ చేయాలి?", "నేను రవికి కాల్ చేయాలా", "ఈరోజు ఎవరికి మెసేజ్ పంపాలి", "ఎంతమందికి కాల్ చేశాం",
    "who should I call first", "who do I call first today", "should I call Ravi", "how many enquiries came today and who should I call first", "which leads should I message first", "whom to call first",
    "today ki evariki call cheyyali", "evariki call cheyali",
    "आज कितनी पूछताछ आई, पहले किसे कॉल करूँ", "पहले किसको कॉल करना चाहिए", "ಇಂದು ಎಷ್ಟು ವಿಚಾರಣೆ ಬಂದಿವೆ, ಯಾರಿಗೆ ಮೊದಲು ಕಾಲ್ ಮಾಡಬೇಕು", "ಯಾರಿಗೆ ಕಾಲ್ ಮಾಡಲಿ?",
]
EXPLICIT_REQUESTS_TO_REACH_PEOPLE = [
    "call Ravi", "please call Ravi now", "send a WhatsApp to the pending customers", "message everyone who didn't pay", "Ravi ki call cheyyi", "customers ki message pampu",
    "రవికి కాల్ చేయండి", "రవికి కాల్ చేయి", "ఆ ఎంక్వైరీలకు వాట్సాప్ పంపండి", "रवि को कॉल कीजिए", "ಅವರಿಗೆ ಕಾಲ್ ಮಾಡು", "ರವಿಗೆ ಮೆಸೇಜ್ ಕಳುಹಿಸಿ",
]


def test_a_question_that_mentions_calling_is_answered_never_planned() -> None:
    wrong = {t: classify(t).kind for t in QUESTIONS_ABOUT_REACHING_PEOPLE if classify(t).kind == "action"}
    assert not wrong, f"a question must get an answer, not a plan to approve: {wrong}"


def test_an_explicit_request_to_reach_people_is_still_an_action() -> None:
    wrong = {t: classify(t).kind for t in EXPLICIT_REQUESTS_TO_REACH_PEOPLE if classify(t).kind != "action"}
    assert not wrong, wrong


def test_a_question_about_calls_is_not_an_instruction() -> None:
    assert classify("how many calls did we make today?").kind == "business"
    assert classify("call log of this week").kind == "business"
    assert classify("ఎన్ని కాల్స్ చేశారు").kind != "action"


def test_a_business_word_beats_a_general_verb_and_small_talk() -> None:
    assert classify("write a follow-up message for the pending leads").kind == "business"
    assert classify("hi, how many orders came in").kind == "business"
    assert classify("I'm tired, what is pending").kind == "business"


def test_a_short_follow_up_continues_the_turn_before() -> None:
    assert classify("and the week before?", previous="business").kind == "business"
    assert classify("make it shorter", previous="general").kind == "general"
    assert classify("ok and?", previous="smalltalk").kind == "smalltalk"
    assert classify("the second one", previous="action").kind == "business", "an action's follow-up is read from the records, the planner continues by its own question"
    assert classify("the second one", previous=None).kind == "general"


def test_unknown_words_choose_the_safe_path() -> None:
    assert classify("Ramesh 9876543210").kind == "business"
    assert classify("ఆ విషయం").kind == "business", "an Indian-script message with no signal goes to the cited path (it can say 'no record')"
    assert classify("random words here").kind == "general"
    assert classify("random words here").reason == "default"


def test_the_same_words_always_give_the_same_answer_and_zero_width_joiners_do_not_matter() -> None:
    assert classify("కాల్‌ చేయండి") == classify("కాల్ చేయండి")
    assert all(classify("how are you") == classify("how are you") for _ in range(3))


def test_a_bare_yes_or_no_is_recognised_for_a_plan_that_waits() -> None:
    for yes in ("yes", "Yes!", "ok", "go ahead", "do it", "no", "cancel", "haan", "avunu"):
        assert is_yes_no(yes), yes
    for other in ("yes please call only the first ten", "maybe", "call Ramesh"):
        assert not is_yes_no(other), other


def test_the_kinds_are_the_four_of_the_contract() -> None:
    assert intent.KINDS == ("smalltalk", "general", "business", "action")


@pytest.mark.parametrize(
    "text",
    [
        "What is Stack19?", "what does this app do?", "Who made you?",
        "స్టాక్19 అంటే ఏమిటి? మీరు ఎవరు?", "నువ్వు ఎవరు? ఈ యాప్ ఏం చేస్తుంది?", "Stack19 అంటే ఏమిటి?", "స్టాక్ 19 అంటే ఏమిటి",
        "आप कौन हैं?", "स्टैक19 क्या है?", "यह ऐप क्या करता है?",
        "ನೀವು ಯಾರು?", "ಸ್ಟ್ಯಾಕ್19 ಅಂದರೆ ಏನು?", "ಈ ಆಪ್ ಏನು ಮಾಡುತ್ತದೆ?",
    ],
)
def test_who_are_you_and_what_is_stack19_go_to_the_chat_path_in_every_language(text: str) -> None:
    """Owner, 19 Nov 2026: "స్టాక్19" holds the business word "stock", and "who are you" in Telugu fell to the records ("nothing to show")."""
    got = classify(text)
    assert got.kind == "general" and got.reason == "about_assistant", (text, got)


@pytest.mark.parametrize("text", ["WhatsApp chats दिखाइए", "WhatsApp messages చూపించండి", "whatsapp templates ತೋರಿಸಿ", "WhatsApp chats", "please whatsapp settings", "WhatsApp connection status"])
def test_words_about_whatsapp_itself_are_not_an_order_to_message(text: str) -> None:
    assert classify(text).kind != "action", text


@pytest.mark.parametrize("text", ["WhatsApp Ravi: the order is ready", "whatsapp kalyani", "WhatsApp customers: Diwali offer", "रवि को WhatsApp करें"])
def test_an_order_to_whatsapp_a_person_is_still_one(text: str) -> None:
    assert classify(text).kind == "action", text


@pytest.mark.parametrize("text", ["ಏನ್ ಮಾಡ್ತಿದ್ದೀರಾ?", "ಏನು ಮಾಡ್ತಿದ್ದೀಯ", "ಏನು ಮಾಡುತ್ತಿದ್ದೀರಿ?", "ಏನ್ ಮಾಡ್ತಾ ಇದ್ದೀರಾ", "నువ్వు ఏం చేస్తున్నావు?", "आप क्या कर रहे हो?"])
def test_what_are_you_doing_to_the_assistant_is_small_talk_in_every_language(text: str) -> None:
    assert classify(text).kind == "smalltalk", text


@pytest.mark.parametrize("text", ["ರವಿ ಏನ್ ಮಾಡ್ತಿದ್ದಾನೆ?", "ಆರ್ಡರ್ ಬಗ್ಗೆ ಏನ್ ಮಾಡ್ತಿದ್ದೀರಾ?", "what are you doing about the orders?"])
def test_a_person_or_the_business_named_stays_on_the_records(text: str) -> None:
    assert classify(text).kind != "smalltalk", text


# 23 Dec 2026 (review): "what are you doing" is talk only when it is nearly the whole message
DOING_TALK = [
    "ಏನ್ ಮಾಡ್ತಿದ್ದೀರಾ", "ಹಲೋ, ಈಗ ಏನು ಮಾಡುತ್ತಾ ಇದ್ದೀರಿ?", "ನೀನು ಏನ್ ಮಾಡ್ತಾ ಇದ್ದೀಯ ಹೇಳಿ", "ನಮಸ್ಕಾರ, ಏನ್ ಮಾಡ್ತಿದ್ದೀರಿ?",
    "ఏం చేస్తున్నావ్", "హలో, మీరు ఇప్పుడు ఏం చేస్తున్నారు?", "ఏమి చేస్తున్నావు చెప్పు", "కాఫీ తాగారా, ఏం చేస్తున్నారు?", "nuvvu em chestunnav",
    "क्या कर रहे हो", "नमस्ते, आप अभी क्या कर रही हैं?", "अरे यार क्या कर रहे हो",
]
DOING_RECORDS = [
    "ಪೇಮೆಂಟ್ ಬಗ್ಗೆ ಏನ್ ಮಾಡ್ತಿದ್ದೀರಾ?", "ರವಿಗೆ ಏನ್ ಮಾಡ್ತಿದ್ದೀರಾ?", "ಡೆಲಿವರಿ ಬಗ್ಗೆ ಏನು ಮಾಡ್ತಿದ್ದೀರಿ?", "ಕಾಲ್ ಬ್ಯಾಕ್ ಬಗ್ಗೆ ಏನ್ ಮಾಡ್ತಾ ಇದ್ದೀರಾ?", "ಯಾರಿಗೆ ವಾಪಸ್ ಕಾಲ್ ಮಾಡಬೇಕು?", "ಯಾವ ಪೇಮೆಂಟ್ ಬಂದಿಲ್ಲ?",
    "పేమెంట్ గురించి ఏం చేస్తున్నారు?", "రవికి ఏం చేస్తున్నారు?", "రవి ఏం చేస్తున్నారు?", "డెలివరీ గురించి ఏం చేస్తున్నావు?", "ఎవరికి తిరిగి కాల్ చేయాలి?", "Ravi ki em chestunnaru",
    "पेमेंट के बारे में क्या कर रहे हो?", "रवि के लिए क्या कर रहे हो?", "रवि क्या कर रहे हैं?", "डिलीवरी का क्या कर रहे हो?", "किसको वापस कॉल करना है?",
]


@pytest.mark.parametrize("previous", [None, "smalltalk", "general", "business"])
def test_what_are_you_doing_is_talk_alone_and_a_question_about_the_records_with_a_subject(previous: Kind | None) -> None:
    wrong = {t: classify(t, previous).kind for t in DOING_TALK if classify(t, previous).kind != "smalltalk"}
    wrong |= {t: classify(t, previous).kind for t in DOING_RECORDS if classify(t, previous).kind != "business"}
    assert not wrong, wrong
