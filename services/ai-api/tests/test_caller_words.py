"""What callers really say (24 Dec 2026): the short forms of "are you a robot?" in four languages,
and that question together with another one in the same breath."""

from __future__ import annotations

import asyncio

import pytest

from app.conversation.fakes import FakeLlm
from app.opening.honesty import (
    about_this_thing,
    asked_besides,
    ensure_honest,
    is_identity_question,
)
from app.talk_training import follow_up
from app.telephony import persona
from app.telephony.phone_llm import PhoneLlm, first_sentence

ASKED = [
    "మీరు రోబో కదండీ",
    "మీరు రోబో కదూ",
    "రోబోనే కదా",
    "బాట్ కదా",
    "మీరు బాట్ కదా",
    "ನೀವು ರೋಬೋಟ್ ಅಲ್ಲವೇ",
    "रोबोट ही हो ना",
    "आप रोबोट ही हो ना",
    "मशीन हैं क्या",
    "machine hain kya",
    "మీరు రోబో కదా",
    "మీరు మిషన్ కదా",
    "మీరు ఏఐ కదా",
    "आप बॉट हो क्या",
    "computer bol raha hai kya",
    "ನೀವು ಯಂತ್ರಾನಾ",
    "neevu robot alva",
    "is this a real voice",
    "is this a real lady",
    "are you robotic",
    "hello, AI?",
    "what are you, a machine?",
    "robo na",
    "robo naa",
    "robot aa",
    "robot na?",
    "AI aa",
    "AI na",
    "ai ah",
    "machine aa",
    "computer aa",
    "meeru robo na",
    "meeru robona",
    "meeru robotaa",
    "meeru AI aa",
    "nuvvu robot va",
    "nuvvu robova",
    "idi machine aa",
    "idi recording aa",
    "idi recorded voice aa",
    "manishena",
    "meeru manishena",
    "are you AI",
    "are you an AI",
    "you robot?",
    "robot?",
    "robo?",
    "AI?",
    "is it AI",
    "is this AI",
    "recorded voice?",
    "is this a recorded voice",
    "is this recorded voice",
    "recorded message?",
    "recording?",
    "is this a computer voice",
    "computer voice?",
    "AI voice?",
    "are you a real human",
    "real person?",
    "human?",
    "are you human",
    "are you a machine",
    "robot are you",
    "bot or human",
    "aap robot ho",
    "aap robot ho kya",
    "robot ho kya",
    "machine ho kya",
    "AI ho kya",
    "robot hai kya",
    "robot hain kya",
    "aap AI hain",
    "aap insaan ho",
    "insaan ho kya",
    "aap machine ho",
    "recording hai kya",
    "neevu robota",
    "neevu robot aa",
    "neevu roboota",
    "neevu AI na",
    "neevu machine aa",
    "neevu machina",
    "neevu manushyara",
    "robota neevu",
    "మీరు రోబోనా",
    "మీరు రోబోనా?",
    "మీరు రోబోనా అండీ",
    "నువ్వు రోబోవా",
    "మీరు రోబోటా",
    "మీరు రోబోటేనా",
    "రోబోనా",
    "రోబోనా మీరు",
    "రోబోటా",
    "రోబోటా మీరు",
    "రోబోట్ ఆ",
    "మీరు AI నా",
    "మీరు AI ఆ",
    "AI నా",
    "ఏఐ నా",
    "ఏఐనా మీరు",
    "మీరు ఏఐనా",
    "మెషిన్ ఆ",
    "మెషినా",
    "మీరు మెషినా",
    "మీరు మిషనా",
    "మీరు మెషిన్ నా",
    "ఇది మెషినా",
    "మిషన్ మాట్లాడుతోందా",
    "కంప్యూటరా",
    "మీరు కంప్యూటరా",
    "కంప్యూటర్ ఆ",
    "ఇది రికార్డింగా",
    "రికార్డింగ్ ఆ",
    "రికార్డెడ్ వాయిసా",
    "ఇది రికార్డెడ్ వాయిస్ ఆ",
    "మీరు మనిషేనా",
    "మనిషేనా",
    "మీరు మనుషులేనా",
    "रोबोट हो क्या",
    "आप रोबोट हो",
    "आप रोबोट हो क्या",
    "रोबोट है क्या",
    "रोबोट हैं क्या",
    "क्या आप रोबोट हैं",
    "तुम रोबोट हो",
    "मशीन हो क्या",
    "आप मशीन हो",
    "आप मशीन हैं क्या",
    "एआई हो क्या",
    "AI हो क्या",
    "AI है क्या",
    "आप AI हैं",
    "क्या आप AI हैं",
    "कंप्यूटर हो क्या",
    "रिकॉर्डिंग है क्या",
    "ये रिकॉर्डिंग है",
    "रिकॉर्डेड आवाज है क्या",
    "रिकॉर्डेड वॉइस है क्या",
    "इंसान हो क्या",
    "आप इंसान हो",
    "रोबोट बोल रहा है",
    "रोबो हो क्या",
    "ನೀವು ರೋಬೋಟಾ",
    "ನೀವು ರೋಬೋಟಾ?",
    "ನೀವು ರೋಬೋಟ್ ಆ",
    "ನೀವು ರೋಬೋನಾ",
    "ನೀವು ರೋಬೋಟಾ ಸರ್",
    "ನೀವು ರೋಬೋಟೇನಾ",
    "ನೀವು ರೋಬಾಟಾ",
    "ನೀವು ರೋಬಾಟ್ ಆ",
    "ರೋಬೋಟಾ",
    "ರೋಬೋಟಾ ನೀವು",
    "ರೋಬೋಟ್ ಆ ನೀವು",
    "ನೀನು ರೋಬೋಟಾ",
    "ನೀವು ರೊಬೋಟಾ",
    "ನೀವು ಎಐ ಆ",
    "ನೀವು ಎಐನಾ",
    "ನೀವು AI ಆ",
    "ನೀವು AI ನಾ",
    "AI ನಾ",
    "ನೀವು ಮಷೀನಾ",
    "ನೀವು ಮಷಿನಾ",
    "ನೀವು ಮಷೀನ್ ಆ",
    "ನೀವು ಮೆಷಿನಾ",
    "ಇದು ಮಷೀನಾ",
    "ಮಷೀನಾ",
    "ನೀವು ಕಂಪ್ಯೂಟರಾ",
    "ಕಂಪ್ಯೂಟರ್ ಆ",
    "ಇದು ರೆಕಾರ್ಡಿಂಗಾ",
    "ರೆಕಾರ್ಡೆಡ್ ವಾಯ್ಸಾ",
    "ರೆಕಾರ್ಡೆಡ್ ವಾಯ್ಸ್ ಆ",
    "ನೀವು ಮನುಷ್ಯರಾ",
    "ನೀವು ಮನುಷ್ಯರೇನಾ",
    "ನೀವು ನಿಜವಾದ ಮನುಷ್ಯರಾ",
]
# a machine, a computer or an AI course the shop may sell
NOT_ASKED = [
    "machine or handloom?",
    "is this machine or handloom?",
    "ఇది మెషినా లేక హ్యాండ్లూమా?",
    "machine, handloom?",
    "బాటా",
    "హలో, బాటా?",
    "is this a machine, or handloom?",
    "is this machine or handloom? what is the price of the silk saree?",
    "handloom aa, machine aa?",
    "saree, machine?",
    "cotton, AI?",
    "photo, recording?",
    "is this real silk",
    "is this real gold",
    "machine hai kya",
    "do you have a machine",
    "sewing machine undaa",
    "machine",
    "machine?",
    "this machine",
    "computer price",
    "I want a robot toy",
    "AI course fees enta",
    "AI course hai kya",
    "is this AI course available",
    "is this machine available what is the price",
    "recording studio booking",
    "మెషిన్ ఉందా",
    "మెషిన్ రిపేర్ చేస్తారా",
    "కుట్టు మెషిన్ ధర ఎంత",
    "ఇది మెషిన్ ఎంబ్రాయిడరీనా",
    "ఇది AI కోర్సా",
    "మిషన్ రోడ్ ఎక్కడ",
    "मशीन है क्या",
    "कंप्यूटर है क्या",
    "मशीन का दाम क्या है",
    "यह मशीन कितने की है",
    "ಮಷೀನ್ ಇದೆಯಾ",
    "ಮಷೀನ್ ಬೆಲೆ ಎಷ್ಟು",
    "ಯಂತ್ರ ಬೇಕು",
]
# (the turn, what is left for the model)
BOTH = [
    # numbers stay as they were written
    (
        "are you a robot? is 1,500 rupees ok for 2.5 metre at 10.30?",
        "is 1,500 rupees ok for 2.5 metre at 10.30?",
    ),
    (
        "Are you a robot? I need 2.5 metres, Rs. 1,500 max; by 10.30, please",
        "I need 2.5 metres, Rs. 1,500 max; by 10.30, please",
    ),
    ("is 1,500 the price are you a robot", "is 1,500 the price"),
    ("Are you a robot? What is the price?", "What is the price?"),
    (
        "are you a robot what is the price of a silk saree",
        "what is the price of a silk saree",
    ),
    ("what is the price are you a robot", "what is the price"),
    ("ok are you AI. when do you open tomorrow", "when do you open tomorrow"),
    ("Are you a real person? I want ten sarees", "I want ten sarees"),
    (
        "Is this a recorded voice? Do you deliver to Anantapur?",
        "Do you deliver to Anantapur?",
    ),
    ("మీరు రోబోనా? ధర ఎంత?", "ధర ఎంత?"),
    ("మీరు రోబోనా ధర ఎంత", "ధర ఎంత"),
    ("ధర ఎంత మీరు రోబోనా", "ధర ఎంత"),
    ("आप रोबोट हो क्या? साड़ी की कीमत क्या है?", "साड़ी की कीमत क्या है?"),
    ("आप रोबोट हो क्या साड़ी कितने की है", "साड़ी कितने की है"),
    ("ನೀವು ರೋಬೋಟಾ? ಬೆಲೆ ಎಷ್ಟು?", "ಬೆಲೆ ಎಷ್ಟು?"),
    ("ನೀವು ರೋಬೋಟಾ ಸೀರೆ ಬೆಲೆ ಎಷ್ಟು", "ಸೀರೆ ಬೆಲೆ ಎಷ್ಟು"),
    ("robo na? price enta", "price enta"),
]
ONLY_THAT = [
    "Hello, are you a robot?",
    "Are you a robot or a real person?",
    "are you a robot, or a real person",
    "Tell me honestly, are you a robot?",
    "I want to know if you are a robot",
    "What is this, a robot?",
    "Who are you? Are you a robot?",
    "how do I know you are a real person",
    "is this an A.I. or a person",
    "are you a robot? you sound very nice",
    "am I talking to a real person from your shop",
    "మీరు రోబోనా అండీ",
    "మీరు మనిషా లేక రోబోనా",
    "सच बताओ, आप इंसान हो या मशीन",
    "ನೀವು ರೋಬೋಟಾ ಅಥವಾ ಮನುಷ್ಯರಾ",
]


@pytest.mark.parametrize("said", ASKED)
def test_the_short_forms_are_the_robot_question(said: str) -> None:
    assert is_identity_question(said), said
    assert asked_besides(said) is None, said


@pytest.mark.parametrize("said", NOT_ASKED)
def test_a_machine_in_the_shop_is_not_the_robot_question(said: str) -> None:
    assert not is_identity_question(said), said


@pytest.mark.parametrize(("said", "rest"), BOTH)
def test_what_else_was_asked_is_found(said: str, rest: str) -> None:
    assert asked_besides(said) == rest


@pytest.mark.parametrize("said", ONLY_THAT)
def test_only_the_robot_question_leaves_nothing(said: str) -> None:
    assert is_identity_question(said) and asked_besides(said) is None, said


class Asked(FakeLlm):
    """Keeps what the model was shown."""

    shown: list[str]

    def stream(self, system, messages, model):  # type: ignore[no-untyped-def]
        self.shown = [*getattr(self, "shown", []), messages[-1]["content"]]
        return super().stream(system, messages, model)


def reply(inner: FakeLlm, said: str, *also: str) -> tuple[str, PhoneLlm]:
    llm = PhoneLlm(inner, "B", lambda: "en")
    llm.also_heard = lambda: also

    async def run() -> str:
        turn = [{"role": "user", "content": said}]
        return "".join([p async for p in llm.stream("s", turn, "m")])

    return asyncio.run(run()), llm


def test_the_fixed_sentence_first_then_the_model_answers_the_rest() -> None:
    inner = Asked(("It is 900 rupees.",))
    said, llm = reply(inner, "Are you a robot? What is the price?")
    assert said == persona.HONEST_AI["en"] + " It is 900 rupees."
    assert inner.shown == ["What is the price?"] and llm.honest_answers == 1
    assert llm.fixed_reply, "no whisper check asks for this reply again"


def test_only_the_robot_question_never_asks_the_model() -> None:
    inner = Asked(("It is 900 rupees.",))
    for said in ("Are you a robot?", "ನೀವು ರೋಬೋಟಾ?", "recorded voice?"):
        assert reply(inner, said)[0] == persona.HONEST_AI["en"]
    assert not hasattr(inner, "shown")


def test_the_model_can_not_take_the_fixed_sentence_back() -> None:
    inner = FakeLlm(("No, ", "I am a real person."))
    said, llm = reply(inner, "Are you a robot? What is the price?")
    assert said.startswith(persona.HONEST_AI["en"]) and "real person" not in said
    assert said.count(persona.HONEST_AI["en"]) == 1 and llm.honest_answers == 1


def test_both_questions_heard_only_by_the_second_recogniser() -> None:
    inner = Asked(("It is 900 rupees.",))
    said, _ = reply(inner, "ఆర్ యు", "Are you a robot? What is the price?")
    assert said.startswith(persona.HONEST_AI["en"]) and inner.shown == ["What is the price?"]


def test_do_not_call_me_wins_over_the_robot_question() -> None:
    said, _ = reply(FakeLlm(("x",)), "Are you a robot? Do not call me again")
    assert said == persona.STOP_ACK["en"]


THIS_THING = ["ఇది మెషినా?", "is this a machine?", "yeh machine hai kya", "ಇದು ಮಷೀನಾ"]
THIS_THING += ["is this a recording", "machine aa", "మెషినా", "मशीन हैं क्या", "ಮಷೀನಾ"]
WITH_GOODS = [
    "is this a recording? I want a silk saree",
    "is this a recording, silk saree?",
    "Is this a machine? What is the price of the silk saree?",
    "is this a machine, what is the price of the silk saree",
    "machine aa, silk saree kavali",
    "ఇది మెషినా? పట్టు చీర ధర ఎంత",
    "ये मशीन है क्या? सिल्क साड़ी का दाम?",
    "ಇದು ರೆಕಾರ್ಡಿಂಗಾ? ಸೀರೆ ಬೇಕು",
]


@pytest.mark.parametrize("said", [*THIS_THING, *WITH_GOODS])
def test_is_this_a_machine_is_answered_both_ways_on_a_call_only(said: str) -> None:
    loom = "It is made on a power loom."
    inner = Asked((loom,))
    assert reply(inner, said)[0] == persona.HONEST_AI["en"] + " " + loom
    assert inner.shown == [said], "the model is shown the whole question"
    written = ensure_honest(said, "Power loom.", "Power loom.", "en", "B")
    if "record" in said or "ರೆಕಾರ್ಡ" in said:
        assert "AI" in written[0] and "AI" in written[1], "nobody sells a recording"
    else:
        assert written == ("Power loom.",) * 2
    human = "I am a real person."
    assert "AI" in ensure_honest(said, human, human, "en", "B")[0]


ABOUT_YOU = ["मशीन हो क्या", "మీరు మెషినా", "are you a machine?", "robo na", "is this AI?"]


@pytest.mark.parametrize("said", [*ABOUT_YOU, "is this a machine or a human?"])
def test_a_question_about_the_speaker_is_answered_the_same_in_writing(said: str) -> None:
    assert not about_this_thing(said)
    assert "AI" in ensure_honest(said, "Power loom.", "Power loom.", "en", "B")[0]


class Twice(FakeLlm):
    """Claims to be human the first time, answers the second time."""

    def __init__(self, second: str) -> None:
        super().__init__(("I am a real person.",))
        self.second, self.times = second, 0

    async def stream(self, system, messages, model):  # type: ignore[no-untyped-def]
        self.times += 1
        yield "I am a real person." if self.times == 1 else self.second


def test_a_question_is_never_left_with_the_ai_sentence_only() -> None:
    honest = persona.HONEST_AI["en"]
    again = Twice("It is 900 rupees.")
    assert reply(again, "Are you a robot? What is the price?")[0] == honest + " It is 900 rupees."
    for nothing in (Twice("I am a real person."), Twice("")):
        said, llm = reply(nothing, "Are you a robot? What is the price?")
        assert said == honest + " " + follow_up.deflect_line("en", follow_up.TEAM)
        assert nothing.times == 2 and llm.honest_answers == 1


def test_a_good_sentence_before_the_claim_is_kept() -> None:
    inner = FakeLlm(("It is 1,500 ", "rupees. ", "I am a real person."))
    said = reply(inner, "Are you a robot? What is the price?")[0]
    assert said.rstrip() == persona.HONEST_AI["en"] + " It is 1,500 rupees."  # no end blank


HANDMADE = ["No, it is handmade, not a machine.", "It is 900. It is handwoven, not a machine."]
HANDMADE += ["No, it is not a machine. It is made by a real person."]
MACHINE = ["is this a machine?", "machine aa", "machine or handloom?", "ఇది మెషినా?", "मशीन हैं क्या"]
CLAIMS = ["I am not a machine.", "No, I'm really not a machine.", "I am a real person."]
CLAIMS += ["You are talking to a person, not a machine.", "No, not a robot."]
CLAIMS += ["It's a person speaking.", "No, this is not a machine, this is Priya from the shop."]
CLAIMS += ["No, not a machine.", "This is Priya from Sri Silks, not a machine."]
CLAIMS += ["I'm Priya, we sell handmade sarees. This is not a machine."]


@pytest.mark.parametrize("said", MACHINE)
def test_not_a_machine_is_a_right_answer_about_the_goods(said: str) -> None:
    for right in HANDMADE:
        assert reply(FakeLlm((right,)), said)[0].endswith(right), "on a call"
        assert reply(FakeLlm(tuple(right)), said)[0].endswith(right), "in small pieces"
        assert ensure_honest(said, "చేతితో చేసినది.", right, "te", "B") == ("చేతితో చేసినది.", right)
        assert ensure_honest(said, right, right, "en", "B") == (right, right)
    for claim in CLAIMS:
        for pieces in ((claim,), tuple(claim)):
            spoken = reply(FakeLlm(pieces), said)[0]
            assert not spoken.endswith(claim) and "AI" in spoken, (said, claim)
        if is_identity_question(said):
            assert "AI" in ensure_honest(said, "x", claim, "te", "B")[0]


def test_not_a_machine_stays_a_claim_about_the_speaker() -> None:
    no = "No, not a machine."
    for said in ("are you a machine?", "is this a recording?", "is this a machine or a human?"):
        assert no not in reply(FakeLlm((no,)), said)[0]
        assert "AI" in ensure_honest(said, no, no, "en", "B")[0]


def test_a_good_first_sentence_in_the_same_piece_as_a_claim_is_kept() -> None:
    honest, asked = persona.HONEST_AI["en"], "Are you a robot? What is the price?"
    inner = FakeLlm(("It is 900. It is handwoven, not a machine.",))
    assert reply(inner, asked)[0] == honest + " It is 900. "
    whole = "It costs Rs. 1,500 for 2.5 metres. Ask Dr. Rao at No. 5."
    assert reply(FakeLlm((whole,)), asked)[0] == honest + " " + whole
    assert reply(FakeLlm(tuple(whole)), asked)[0] == honest + " " + whole


def test_no_sentence_ends_in_a_short_form_or_a_number() -> None:
    for text in ("It costs Rs. ", "It costs Rs. 900", "Ask Dr. Rao", "It is at No. 5"):
        assert first_sentence(text) == 0, text


def test_a_sentence_may_end_on_a_number_when_a_word_follows() -> None:
    assert first_sentence("It is 2.") == first_sentence("It is 2. 5") == 0
    assert first_sentence("It is 900. It") == len("It is 900. ")
    assert first_sentence("It is red. ") == len("It is red. ")


@pytest.mark.parametrize("said", ["is this a machine?", "మెషినా", "मशीन हैं क्या"])
def test_a_written_reply_that_names_a_person_gets_the_ai_sentence_in_front(said: str) -> None:
    for planned in ("No, this is Priya from the shop.", "I'm Priya.", "Priya speaking."):
        text, english = ensure_honest(said, planned, planned, "en", "B")
        assert "AI" in text and "AI" in english, planned
    silk = "This is Kanchipuram silk, woven by hand."
    assert ensure_honest(said, silk, silk, "en", "B") == (silk, silk)
