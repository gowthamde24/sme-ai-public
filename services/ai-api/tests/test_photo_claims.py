"""No call says that photos were sent, or will be sent, when nothing goes (25 Dec 2026): the voice's guard says the true line, and "have you sent them?" is answered by code. For every business type."""

# ruff: noqa: E501

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from typing import Any

import pytest

from app.conversation.chunker import ClauseBuffer
from app.talk_training import follow_up
from app.talk_training.guard import GuardedTts
from app.telephony import photo_claims
from app.telephony.phone_llm import PhoneLlm

OURS = [
    "Yes, I have sent the photos to your WhatsApp.", "I've just sent you the pictures.", "I'm sending the photos now.", "Sure, I will send you the photos on WhatsApp.", "I'll share the catalogue on WhatsApp right away.",
    "The photos are on their way to you.", "You will get the photos on this number.", "The pictures have been sent to your phone.", "Let me send you some photos.", "I can send you photos on WhatsApp.",
    "We will send the photos of the 2 BHK flats to you.", "Your photos were shared on WhatsApp.", "I will WhatsApp you the menu card.", "I'm sending the samples on WhatsApp.", "We have sent you photos, please have a look.",
    "No problem, I have sent the photos.", "Please check your WhatsApp for the photos.", "The team has already sent the photos.",
    "Done, the photos are on your WhatsApp.", "The photos went to your WhatsApp.",
    "అవునండీ, photos మీ WhatsApp కి పంపించాను.", "ఫోటోలు పంపాను అండీ.", "ఫోటోలు ఇప్పుడే పంపిస్తాను అండీ.", "Photos మీ WhatsApp కి పంపిస్తున్నాను.", "సరే అండీ, photos పంపుతాను.", "WhatsApp లో photos పెట్టాను అండీ.",
    "Photos మీ WhatsApp కి వస్తాయి అండీ.", "Photos share చేశాను అండీ.", "మీకు ఫోటోలు పంపిస్తాం అండీ.",
    "जी, मैंने photos भेज दिए हैं।", "मैं फोटो अभी भेज रही हूँ।", "फ़ोटो आपके WhatsApp पर भेज दूँगी।", "Photos आपके WhatsApp पर आ जाएँगे।", "मैंने तस्वीरें शेयर कर दी हैं।",
    "ಫೋಟೋಸ್ ನಿಮ್ಮ ವಾಟ್ಸಾಪ್ ಗೆ ಕಳಿಸಿದ್ದೀನಿ.", "ಫೋಟೋ ಕಳಿಸ್ತೀನಿ.", "ಫೋಟೋಸ್ ಕಳುಹಿಸುತ್ತೇನೆ.", "ಫೋಟೋಸ್ ವಾಟ್ಸಾಪ್ ಗೆ ಬರುತ್ತೆ.",
]
FINE = [
    "Would you like to see photos?", "Shall I send you photos on WhatsApp?", "I cannot send photos on this call.", "I have not sent any photos.", "You can send us a photo of the design on WhatsApp.",
    "Please share the photo with us.", "We have three photos of that flat.", "We will show you the photos in the shop.", "If you message us on WhatsApp, we will send the photos there.", "Did you see the photos on our page?",
    "We deliver the edited photos within two weeks.", "We take passport photos too.", "I will send you the address.", "The wedding photos will come out well.", "The sample is sent to the lab the same day.", "We have sent the parcel.", "I have forwarded your request for photos to the owner.", "Thank you for sending the photos.", "I will ask the team to send the photos.", "Photos కావాలని owner గారికి చెప్తాను.", "You will get a better idea from the photos.", "We have shared photos on our Instagram page.",
    "ఈ call నుంచి photos నేను పంపలేను అండీ.", "Photos పంపలేదు అండీ.", "మీరు photo పంపిస్తే చూస్తాం అండీ.", "Photos పంపమంటారా?", "మా shop కి వస్తే photos చూపిస్తాం అండీ.", "ఆ చీర ఉంది అండీ.",
    "मैं photos नहीं भेज सकती।", "आप photo भेज दीजिए।", "क्या photos भेज दूँ?", "ಫೋಟೋ ಕಳಿಸೋಕೆ ಆಗಲ್ಲ.", "ಫೋಟೋ ಕಳಿಸಲಾ?", "ನೀವು ಫೋಟೋ ಕಳಿಸಿ.",
]
THEIRS = ["The team will send you the photos on WhatsApp.", "Our owner will share the photos with you.", "మా team మీకు photos పంపిస్తారు అండీ.", "हमारी team आपको photos भेज देंगे।", "ನಮ್ಮ ಟೀಮ್ ಫೋಟೋಸ್ ಕಳಿಸ್ತಾರೆ."]


@pytest.mark.parametrize("line", OURS)
def test_a_line_that_says_photos_go_is_heard(line: str) -> None:
    assert photo_claims.claims(line) == "ours", line


@pytest.mark.parametrize("line", FINE)
def test_an_offer_a_question_and_the_truth_are_no_claim(line: str) -> None:
    assert photo_claims.claims(line) is None, line


@pytest.mark.parametrize("line", THEIRS)
def test_what_the_team_will_send_is_a_promise_of_the_business(line: str) -> None:
    assert photo_claims.claims(line) == "theirs", line


@pytest.mark.parametrize("line", ["Yes, I have sent them.", "I've sent it to your WhatsApp.", "They are on the way.", "అవునండీ, పంపించాను.", "పంపేశాను అండీ, చూడండి.", "जी, भेज दिए हैं।", "ಹೌದು, ಕಳಿಸಿದ್ದೀನಿ."])
def test_without_the_word_photos_it_counts_only_after_photos_were_spoken_of(line: str) -> None:
    assert photo_claims.claims(line, about=True) == "ours" and photo_claims.claims(line) is None


@pytest.mark.parametrize("line", ["I will send you the address.", "We will get the blue one ready.", "It costs two thousand rupees.", "You will get a discount on two.", "మీ order పంపించాం అండీ.", "Can you send me your name?",
                                  "పదిహేను వేలకు వస్తుంది.", "We will deliver it.", "Our team will get back to you on WhatsApp or with a call.", "ఇంటికి పంపిస్తాం అండీ.", "घर पर साड़ी भेज देंगे।", "The blue one will come on Sunday.", "మేము షాప్ పెట్టాం."])
def test_other_answers_after_photos_were_spoken_of_are_left_alone(line: str) -> None:
    assert photo_claims.claims(line, about=True) is None, line


class Voice:
    sample_rate = 8000

    def __init__(self) -> None:
        self.said: list[str] = []

    async def stream(self, text: str, language: str, *_: Any, **__: Any) -> AsyncIterator[bytes]:
        self.said.append(text)
        yield b""


def speak(lines: list[str], language: str = "en", caller: str = "Can you send me some photos?", gate: bool | None = True, **kw: Any) -> tuple[list[str], GuardedTts, list[str]]:
    voice, written = Voice(), []
    tts = GuardedTts(voice, [], **kw)
    tts.follow_up = follow_up.FollowUp("owner")
    if gate is not None:
        async def write() -> bool:
            written.append("to-do")
            return gate
        tts.follow_up_gate = write
    tts.note_caller(caller)

    async def go() -> None:
        for line in lines:
            async for _ in tts.stream(line, language):
                pass
    asyncio.run(go())
    return voice.said, tts, written


@pytest.mark.parametrize(("language", "line"), [("en", OURS[0]), ("te", "అవునండీ, photos మీ WhatsApp కి పంపించాను."), ("hi", "जी, मैंने photos भेज दिए हैं।"), ("kn", "ಫೋಟೋಸ್ ನಿಮ್ಮ ವಾಟ್ಸಾಪ್ ಗೆ ಕಳಿಸಿದ್ದೀನಿ.")])
def test_the_true_line_is_said_instead_and_the_business_gets_a_to_do(language: str, line: str) -> None:
    said, tts, written = speak([line], language)
    assert said == [follow_up.photo_line(language, follow_up.FollowUp("owner"))] and written == ["to-do"] and tts.photo_claims_replaced == 1 and tts.last_said == said[0]


def test_without_a_to_do_nothing_is_promised() -> None:
    said, _, _ = speak([OURS[0]], gate=False)
    assert said == ["I can't arrange that on this call."]


def test_the_rest_of_the_reply_stays_and_the_true_line_comes_once() -> None:
    said, _, _ = speak(["The maroon one is twelve thousand rupees. I have sent the photos.", "They are on the way to your WhatsApp.", "Would you like to visit?"])
    assert said == ["The maroon one is twelve thousand rupees. " + follow_up.photo_line("en", follow_up.FollowUp("owner")), "Would you like to visit?"]


def test_the_real_state_is_said_where_the_call_can_send() -> None:
    voice = Voice()
    tts = GuardedTts(voice, [])
    tts.photo_state = lambda language: "Those photos are already on their way to you on WhatsApp." if language == "en" else None
    tts.note_caller("did you send them?")

    async def go() -> None:
        async for _ in tts.stream("Yes, I have sent the photos.", "en"):
            pass
    asyncio.run(go())
    assert voice.said == ["Those photos are already on their way to you on WhatsApp."]


def test_the_opening_line_a_goal_call_and_the_codes_own_lines_are_not_touched() -> None:
    voice = Voice()
    opening = GuardedTts(voice, [])
    line = "We have sent you photos of our new flats."
    code = GuardedTts(voice, [])
    code.note_caller("photos please")
    code.code_says("I am putting the photos on WhatsApp for you now.")

    async def go() -> None:
        async for _ in opening.stream(line, "en"):
            pass
        async for _ in code.stream("I am putting the photos on WhatsApp for you now.", "en"):
            pass
    asyncio.run(go())
    assert voice.said == [line, "I am putting the photos on WhatsApp for you now."]
    said, goal, _ = speak(["The photos are ready."], goal_tone="friendly")
    assert goal.photo_claims_replaced == 0 and said


def test_the_team_will_send_them_only_with_a_to_do() -> None:
    assert speak([THEIRS[0]]) [0] == [THEIRS[0]] and speak([THEIRS[0]])[2] == ["to-do"]
    assert speak([THEIRS[0]], gate=False)[0] == ["I can't arrange that on this call."]


def test_a_half_sentence_waits_only_where_photos_are_the_subject() -> None:
    tts = GuardedTts(Voice(), [])
    tts.note_caller("What are your timings?")
    assert not tts.holds_piece("We are open today,") and not tts.holds_piece("Yes, of course,") and tts.holds_piece("Yes, I have sent")
    tts.note_caller("Can you send photos?")
    assert tts.holds_piece("Yes, of course,")
    buf = ClauseBuffer(hold=tts.holds_piece)
    pieces = [p for part in ["Yes, of course, I have ", "sent the photos to your WhatsApp. ", "Anything else?"] for p in buf.feed(part)] + buf.flush()
    assert pieces[0] == "Yes, of course, I have sent the photos to your WhatsApp."


ASKED = ["Have you sent the photos?", "Did the photos come?", "I didn't get the photos.", "The photos have not come yet", "Photos పంపించారా?", "ఫోటోలు రాలేదు అండీ", "photos pampinchara", "photos भेज दिए क्या?", "फोटो नहीं आए", "photo bheja kya", "ಫೋಟೋ ಕಳಿಸಿದ್ರಾ?", "ಫೋಟೋಸ್ ಬಂದಿಲ್ಲ"]
NOT_ASKED = ["Can you send me photos?", "I have sent you a photo", "Did you get my photo?", "నేను photo పంపించాను", "मैंने photo भेज दिया", "What is the price?", "Have you sent my parcel?", "Send the photos please", "ఫోటోలు పంపండి"]


@pytest.mark.parametrize("text", ASKED)
def test_the_question_whether_they_were_sent_is_heard(text: str) -> None:
    assert photo_claims.asks_if_sent(text), text


@pytest.mark.parametrize("text", NOT_ASKED)
def test_a_wish_and_the_callers_own_photo_are_not_that_question(text: str) -> None:
    assert not photo_claims.asks_if_sent(text), text


def test_did_it_come_counts_after_photos_were_spoken_of() -> None:
    for text in ("Have you sent it?", "it did not come", "పంపించారా?", "భేజా", "भेज दिया क्या?", "ಬಂದಿಲ್ಲ"):
        assert not photo_claims.asks_if_sent(text)
    assert all(photo_claims.asks_if_sent(t, about=True) for t in ("Have you sent it?", "it did not come", "పంపించారా?", "भेज दिया क्या?", "ಬಂದಿಲ್ಲ"))
    assert not photo_claims.asks_if_sent("have you sent my order?", about=True)


class Model:
    def __init__(self, text: str) -> None:
        self.text = text
        self.asked: list[str] = []

    async def stream(self, system: str, messages: list[dict[str, str]], model: str) -> AsyncIterator[str]:
        self.asked.append(messages[-1]["content"])
        yield self.text


def answer(turns: list[str], with_line: bool = True) -> tuple[str, list[str]]:
    model = Model("The maroon one is twelve thousand rupees.")
    llm = PhoneLlm(model, "Test Business", lambda: "en")
    if with_line:
        llm.photo_line = lambda language: follow_up.photo_line(language, follow_up.FollowUp("team"))
    messages = [{"role": "user" if i % 2 == 0 else "assistant", "content": t} for i, t in enumerate(turns)]

    async def go() -> str:
        return "".join([p async for p in llm.stream("system", messages, "m")])
    return asyncio.run(go()).strip(), model.asked


def test_the_code_answers_have_you_sent_it_and_the_model_the_rest() -> None:
    line = follow_up.photo_line("en", follow_up.FollowUp("team"))
    before = ["Send me photos of the maroon one", "One moment."]
    assert answer([*before, "Have you sent it?"]) == (line, [])
    said, asked = answer([*before, "Have you sent it? What is the price of the maroon one?"])
    assert said.startswith(line) and "twelve thousand" in said and len(asked) == 1 and "sent" not in asked[0]
    assert answer(["Have you sent it?"])[1], "nothing about photos before: the model answers"
    assert answer([*before, "Have you sent it?"], with_line=False)[1], "a goal call and an old caller of this class are as before"
