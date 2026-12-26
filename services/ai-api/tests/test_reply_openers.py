"""No "yes" after a statement or a what / when question, and no same acknowledgement in two replies running (a real call, 26 Dec 2026)."""

# ruff: noqa: E501
from __future__ import annotations

import asyncio
import logging
from types import SimpleNamespace
from typing import Any

import pytest

from app.browser_voice.session import VoiceSession
from app.conversation.chunker import ClauseBuffer
from app.telephony import openers, persona, tone
from tests.test_call_language_ear import Phone
from tests.test_general_rules import FACTS
from tests.test_price_when_asked import call
from tests.yes_no_questions import QUESTIONS


def reply(caller: str, text: str, before: str = "") -> str:
    """`text` as it is spoken after `caller`; `before`: our reply before it."""
    o = openers.Openers()
    if before:
        o.heard("")
        o.said(before)
    o.heard(caller)
    return o.checked(text)


WH = [   # clearly a question for more than yes or no: the yes goes, also the first time
    ("saree ధర ఎంత?", "అవునండీ, రెండు వేలు అండీ.", "రెండు వేలు అండీ."),
    ("మీ shop ఎక్కడ ఉంది?", "అవును, గాంధీ రోడ్ లో ఉంది.", "గాంధీ రోడ్ లో ఉంది."),
    ("ఏ colours ఉన్నాయి", "అవునండీ, red, blue ఉన్నాయ్.", "Red, blue ఉన్నాయ్."),
    ("ఎన్ని రోజులు పడుతుంది", "అవునండి సార్, మూడు రోజులు.", "మూడు రోజులు."),
    ("साड़ी कितने की है?", "जी हाँ, दो हज़ार की है।", "दो हज़ार की है।"),
    ("इसका price क्या है?", "हाँ जी, दो हज़ार।", "दो हज़ार।"),
    ("कब तक मिलेगा", "जी हाँ — सोमवार तक।", "सोमवार तक।"),
    ("ಅಂಗಡಿ ಎಲ್ಲಿದೆ?", "ಹೌದು, ಗಾಂಧಿ ರಸ್ತೆಯಲ್ಲಿ ಇದೆ.", "ಗಾಂಧಿ ರಸ್ತೆಯಲ್ಲಿ ಇದೆ."),
    ("ಸೀರೆ ಎಷ್ಟು", "ಹೌದು ರೀ, ಎರಡು ಸಾವಿರ.", "ಎರಡು ಸಾವಿರ."),
    ("How much is the consultation?", "Yes, it is five hundred rupees.", "It is five hundred rupees."),
    ("What do you have?", "Yes, we have fans and lights.", "We have fans and lights."),
    ("so what time you're open on sunday", "Yes — from ten.", "From ten."),
    ("where is your shop", "Yes, sir, on Gandhi Road.", "Sir, on Gandhi Road."),
    ("which banks do you work with", "Yes Bank, HDFC and ICICI.", "Yes Bank, HDFC and ICICI."),
    ("what do you repair", "Yes, iPhone and Samsung.", "iPhone and Samsung."),
]


@pytest.mark.parametrize(("caller", "text", "said"), WH)
def test_no_yes_after_a_question_for_more_than_yes(caller: str, text: str, said: str) -> None:
    assert openers.asked(caller) == openers.MORE and reply(caller, text) == said


STATEMENTS = [   # a yes may stand once; right after a reply that opened with a yes or an okay it goes
    ("నాకు పెళ్ళి కాదు", "అవునండీ, అర్థమైంది. మరి చీర ఏ function కోసమండీ?", "అర్థమైంది. మరి చీర ఏ function కోసమండీ?"),
    ("నేను రేపు వస్తా.", "అవునండీ, రండి.", "రండి."),
    ("ఆ.", "అవునండీ, చెప్పండి.", "చెప్పండి."),
    ("मेरी शादी नहीं है।", "जी हाँ, समझ गई।", "समझ गई।"),
    ("मुझे साड़ी चाहिए", "हाँ जी, बताइए।", "बताइए।"),
    ("ನನಗೆ ಮದುವೆ ಆಗಿಲ್ಲ", "ಹೌದು ರೀ, ಅರ್ಥ ಆಯ್ತು.", "ಅರ್ಥ ಆಯ್ತು."),
    ("I am not married.", "Yes, understood. What is it for?", "Understood. What is it for?"),
    ("హలో", "అవునండీ, చెప్పండి.", "చెప్పండి."), ("", "అవునండీ, చెప్పండి.", "చెప్పండి."), ("saree ఉందండీ", "అవునండీ, ఉంది.", "ఉంది."), ("ధర ఎంతో చెప్తారా?", "అవునండీ, రెండు వేలు.", "రెండు వేలు."),
    ("आपके पास साड़ी है", "जी हाँ, है।", "है।"), ("so i can come tomorrow", "Yes — come.", "Come."), ("you have sarees", "Yes, we do.", "We do."),
]


@pytest.mark.parametrize("before", ["అవునండీ, ఉంది.", "Okay, noted.", "ठीक है जी, आइए।"])
@pytest.mark.parametrize(("caller", "text", "rest"), STATEMENTS)
def test_after_anything_else_the_yes_goes_only_when_the_reply_before_opened_so_too(caller: str, text: str, rest: str, before: str) -> None:
    assert openers.asked(caller) == openers.UNSURE
    assert reply(caller, text) == text == reply(caller, text, before="చెప్పండి.") and reply(caller, text, before=before) == rest


@pytest.mark.parametrize(("language", "caller"), [(lang, q) for lang, qs in QUESTIONS.items() for q in qs])
def test_a_yes_or_no_question_without_its_mark_is_never_taken_for_another_one(language: str, caller: str) -> None:
    for text in ("అవునండీ, ఉంది.", "जी हाँ, है।", "ಹೌದು ರೀ, ಇದೆ.", "Yes, it is."):
        assert reply(caller, text) == text


@pytest.mark.parametrize("caller", [q for qs in QUESTIONS.values() for q in qs if any(w in q for w in ("robot", "AI", "machine", "రోబో", "ఏఐ", "మనిషి", "మిషన్", "కంప్యూటర", "रोबोट", "एआई", "मशीन", "इंसान", "ರೋಬೋ", "ಎಐ", "ಮನುಷ್ಯ", "ಮಷೀನ", "real person", "human"))]
                         + ["am I talking to a computer", "nuvvu manishiva", "are you a person", "insaan ho", "yantrama", "ye recording hai", "neenu manushya na", "ఇది యంత్రమా"])
def test_asked_about_a_machine_the_yes_always_stays(caller: str) -> None:
    for text in ("Yes, how can I help you?", "అవునండీ, చెప్పండి.", "जी हाँ, बताइए।", "ಹೌದು, ಹೇಳಿ."):
        assert reply(caller, text, before=text) == text


TRUE_YES = [
    ("saree ఉందా?", "అవునండీ, ఉంది."), ("saree ఉందా", "అవునండీ, ఉన్నాయ్."), ("మీరు ఓపెన్ ఉన్నారా?", "అవునండీ, ఓపెన్ ఉన్నాం."), ("హలో, ఇది shop ఆ?", "అవునండీ, చెప్పండి."),
    ("రేపు రావచ్చా", "అవునండీ, రావచ్చు."), ("నాకు పెళ్ళి కాదు. Blouse కూడా కుడతారా?", "అవునండీ, కుడతాం."), ("పట్టు చీరలు ఏమైనా ఉన్నాయా", "అవునండీ, ఉన్నాయ్."), ("ఈ నంబరేనా", "అవునండీ, ఇదే."),
    ("మీరు మాట్లాడుతున్నారా", "అవునండీ, చెప్పండి."), ("ఆదివారం ఓపెన్ కదా", "అవునండీ, ఓపెన్."), ("హలో వినిపిస్తుందా", "అవునండీ, వినిపిస్తుంది."), ("మీరు robot ఆ?", "అవునండీ, నేను shop వాళ్ళ AI assistant ని."),
    ("क्या आज दुकान खुली है", "जी हाँ, खुली है।"), ("साड़ी है?", "हाँ जी, है।"), ("आप robot हो क्या", "जी हाँ, मैं AI assistant हूँ।"), ("मेरी आवाज़ सुनाई दे रही है", "जी हाँ, आ रही है।"),
    ("ಸೀರೆ ಇದೆಯಾ", "ಹೌದು ರೀ, ಇದೆ."), ("ನಾಳೆ ಬರಬಹುದಾ?", "ಹೌದು ರೀ, ಬರಬಹುದು."), ("ನೀವು robot ಆ?", "ಹೌದು, ನಾನು shop ನ AI assistant."), ("ಏನಾದ್ರೂ offer ಇದೆಯಾ", "ಹೌದು ರೀ, ಇದೆ."),
    ("Are you a robot?", "Yes, I'm an AI assistant."), ("hello are you there", "Yes, I'm here."), ("Can you hear me?", "Yes, I can hear you."), ("Is this Lakshmi Sarees?", "Yes, it is."), ("do you have parking", "Yes, we do."),
    ("When I come on Sunday, will you be open?", "Yes, we are open."), ("How much is it and do you deliver?", "Yes, we deliver."), ("am I audible", "Yes, clearly."), ("Can you tell me what it costs?", "Yes, it is five hundred."),
]


@pytest.mark.parametrize(("caller", "text"), TRUE_YES)
def test_a_yes_to_a_clear_yes_or_no_question_stays_also_twice_running(caller: str, text: str) -> None:
    assert openers.asked(caller) == openers.YES_NO
    assert reply(caller, text) == text == reply(caller, text, before=text)


@pytest.mark.parametrize(("before", "text", "said"), [
    ("సరేనండీ, రండి.", "సరే అండీ, మీ పేరు?", "మీ పేరు?"), ("అలాగేనండీ, పంపుతాం.", "అలాగేనండీ, మీ పేరు?", "మీ పేరు?"), ("ठीक है जी, आइए।", "ठीक है, आपका नाम?", "आपका नाम?"), ("अच्छा, बताइए।", "अच्छा जी, कब?", "कब?"),
    ("ಸರಿ ರೀ, ಬನ್ನಿ.", "ಸರಿ, ನಿಮ್ಮ ಹೆಸರು?", "ನಿಮ್ಮ ಹೆಸರು?"), ("Okay, noted.", "Okay, what is your name?", "What is your name?"), ("Okay అండీ, noted.", "Okay అండీ, మీ పేరు?", "మీ పేరు?"),
])
def test_the_same_acknowledgement_does_not_open_two_replies_running(before: str, text: str, said: str) -> None:
    assert reply("నేను రేపు వస్తాను.", text, before=before) == said
    assert reply("నేను రేపు వస్తాను.", text, before="రండి.") == text and reply("నేను రేపు వస్తాను.", text) == text


# the review: what must not be cut to, whatever was said before
@pytest.mark.parametrize("text", [
    "Yes, sir.", "Yes, madam.", "Yes, ma'am.", "Yes, please.", "అవునండీ, సార్.", "అవునండీ, మేడం.", "जी हाँ, सर।", "हाँ, जी।", "ಹೌದು, ಸರ್.", "ಹೌದು, ರೀ.", "Okay, sir.", "సరేనండీ, సార్.", "ठीक है, सर।", "ಸರಿ, ಸರ್.", "Sure, sir.",
    "Yes Bank, HDFC and ICICI.", "Yes Bank loans are handled here.", "हाँ ना, चलेगा।", "हाँ ना, आइए।", "Yes. No.", "అవును, లేదు.", "Yes, no need to pay.", "हाँ, नहीं देना पड़ेगा।", "Yes (of course).", "అవును అమ్మా, రండి.", "అవునమ్మా, రండి.", "Yeah sure, come.",
])
def test_no_name_no_title_and_no_no_is_left_over(text: str) -> None:
    assert reply("so i can come tomorrow", text, before=text) == text


@pytest.mark.parametrize(("text", "said"), [
    ("Yes — we have it.", "We have it."), ("Yes – we have it.", "We have it."), ("Yes—we have it.", "We have it."), ("Yes: we have it.", "We have it."), ("Yes; we have it.", "We have it."), ("Yes! We have it.", "We have it."),
    ("Yes, iPhone repair is there.", "iPhone repair is there."), ("Yes, you can.", "You can."), ("Yes, yes, come.", "Come."), ("Yes sir, come.", "Come."), ("Yes ma’am, come.", "Come."), ("అవునండీ — ఉంది.", "ఉంది."), ("అవునండి సార్, రండి.", "రండి."),
    ("जी हाँ — खुली है।", "खुली है।"), ("जी हाँ जी, आइए।", "आइए।"), ("ಹೌದು ಸರ್, ಬನ್ನಿ.", "ಬನ್ನಿ."), ("ಹೌದು — ಇದೆ.", "ಇದೆ."), ("Yes, “tomorrow” is fine.", "“tomorrow” is fine."),
])
def test_what_is_left_reads_as_a_sentence(text: str, said: str) -> None:
    assert reply("so i can come tomorrow", text, before="Yes, come.") == said


TURNS = {
    "te": (["నాకు పెళ్ళి కాదు", "మా అక్క కోసం చూస్తున్నాను", "ఎరుపు రంగు కావాలి", "పట్టు అయితే బాగుంటుంది", "పండక్కి కావాలి"], ["అవునండీ, అర్థమైంది.", "అవునండీ, చెప్పండి.", "సరేనండీ, మంచిది.", "అవును అండీ, బాగుంటుంది.", "అవునండీ, మీ పేరు?"]),
    "hi": (["मेरी शादी नहीं है", "बहन के लिए देख रही हूँ", "लाल रंग चाहिए", "सिल्क अच्छा रहेगा", "त्योहार के लिए चाहिए"], ["जी हाँ, समझ गई।", "जी हाँ, बताइए।", "ठीक है जी, अच्छा रंग है।", "हाँ जी, अच्छा रहेगा।", "जी हाँ, आपका नाम?"]),
    "kn": (["ನನಗೆ ಮದುವೆ ಆಗಿಲ್ಲ", "ಅಕ್ಕನಿಗೆ ನೋಡ್ತಿದ್ದೀನಿ", "ಕೆಂಪು ಬಣ್ಣ ಬೇಕು", "ರೇಷ್ಮೆ ಚೆನ್ನಾಗಿರುತ್ತೆ", "ಹಬ್ಬಕ್ಕೆ ಬೇಕು"], ["ಹೌದು ರೀ, ಅರ್ಥ ಆಯ್ತು.", "ಹೌದು ರೀ, ಹೇಳಿ.", "ಸರಿ ರೀ, ಒಳ್ಳೆಯದು.", "ಹೌದು, ಚೆನ್ನಾಗಿರುತ್ತೆ.", "ಹೌದು ರೀ, ನಿಮ್ಮ ಹೆಸರು?"]),
    "en": (["I am not married", "It is for my sister", "I want red", "Silk would be nice", "It is for a festival"], ["Yes, understood.", "Yes, tell me.", "Okay, good choice.", "Yes, it would.", "Yes, what is your name?"]),
}


@pytest.mark.parametrize("language", TURNS)
def test_statement_after_statement_the_yes_is_heard_once(language: str) -> None:
    callers, replies = TURNS[language]
    _, voice, heard = call(language, None, raw=FACTS, business="Test Hotel")
    for caller, text in zip(callers, replies, strict=True):
        voice.note_caller(caller)
        voice.stream(text, language)
    yes = [n for n, said in enumerate(heard.said) if (found := openers._opener(openers._nfc(said))) and found[0] == "yes"]   # noqa: SLF001
    assert len(heard.said) == 5 and yes == [0], heard.said
    _, voice, heard = call(language, None, raw=FACTS, business="Test Hotel")
    for caller in callers:
        voice.note_caller(caller)
        voice.stream(replies[0], language)
    assert heard.said[0] == replies[0] and len(set(heard.said[1:])) == 1 and heard.said[1] != replies[0], "the model opens every reply so: heard once, not every second time"


@pytest.mark.parametrize("text", ["అవునండీ.", "అవునండీ,", "Yes.", "जी हाँ।", "ಹೌದು ರೀ.", "అవునా, ఏ function కి?", "ಹೌದಾ, ಯಾವಾಗ?", "yesterday it was here", "అవునండీ, అని చెప్పారు.", "నేను చెప్తాను.", ""])
def test_never_empty_and_words_that_only_look_like_a_yes_stay(text: str) -> None:
    assert reply("I am not married.", text, before=text) == text


def test_a_calm_goodbye_keeps_its_okay_and_two_openers_go_together() -> None:
    assert reply("సరే", "సరే అండి, thank you.", before="సరేనండీ, రండి.") == "సరే అండి, thank you."
    assert reply("నేను రేపు వస్తాను.", "అవునండీ, సరేనండీ, రండి.", before="సరేనండీ, మీ పేరు?") == "రండి."


def test_two_replies_running_through_the_calls_own_voice(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.INFO)
    _, voice, heard = call("te", None, raw=FACTS, business="Test Hotel")
    for caller, text in (("హలో", "అవునండీ, చెప్పండి."), ("నాకు పెళ్ళి కాదు", "అవునండీ, అర్థమైంది."), ("నాకు room కావాలి", "సరేనండీ, ఎప్పుడు?"), ("రేపు", "సరేనండీ, మీ పేరు?"), ("రవి", "Noted."), ("సరే", "సరేనండీ, noted.")):
        voice.note_caller(caller)
        voice.stream(text, "te")
    assert heard.said == ["అవునండీ, చెప్పండి.", "అర్థమైంది.", "సరేనండీ, ఎప్పుడు?", "మీ పేరు?", "Noted.", "సరేనండీ, noted."] and voice.last_said == "సరేనండీ, noted."
    lines = [r.getMessage() for r in caplog.records if "opener" in r.getMessage()]
    assert lines == ["reply opener taken out: language=te"] * 2, "no words"


def test_an_opening_line_before_any_caller_is_left_alone() -> None:
    _, voice, heard = call("te", None, raw=FACTS, business="Test Hotel")
    voice.stream("అవునండీ, చెప్పండి.", "te")
    voice.note_caller("హలో")
    voice.stream("అవునండీ, చెప్పండి.", "te")
    assert heard.said == ["అవునండీ, చెప్పండి."] * 2


@pytest.mark.parametrize(("caller", "said"), [("ఏ చీర మంచిది", "అర్థమైంది. మరి చీర ఏ function కోసమండీ?"), ("saree ఉందా?", "అవునండీ, అర్థమైంది. మరి చీర ఏ function కోసమండీ?")])
def test_a_reply_that_arrives_in_small_pieces(caller: str, said: str) -> None:
    _, voice, heard = call("te", None, raw=FACTS, business="Test Hotel")
    voice.note_caller(caller)
    buf = ClauseBuffer(hold=voice.holds_piece)
    pieces = [p for ch in "అవునండీ, అర్థమైంది. మరి చీర ఏ function కోసమండీ?" for p in buf.feed(ch)] + buf.flush()
    for piece in pieces:
        voice.stream(piece, "te")
    assert " ".join(heard.said) == said and len(heard.said) == len(pieces) >= 2, "no piece waits and none is lost"


def test_only_the_first_piece_is_looked_at_and_a_lone_yes_is_spoken() -> None:
    _, voice, heard = call("en", None, raw=FACTS, business="Test Hotel")
    voice.note_caller("What do you have?")
    for piece in ("Yes,", "Yes, understood."):
        voice.stream(piece, "en")
    assert heard.said == ["Yes,", "Yes, understood."]


@pytest.mark.parametrize("language", ["te", "hi", "kn", "en"])
def test_the_instructions_say_it_for_every_business(language: str) -> None:
    told = call(language, None, raw=FACTS, business="Test Hotel")[0]
    assert told.count("opens a reply ONLY when they asked a yes/no question") == 1 and persona.YES_WORD[language] in told
    assert not any(w in persona.ACKS[language].split(" / ") for w in ("అవునండీ", "हाँ जी", "ಹೌದು ರೀ", "yes")) and "అవును అండి" not in "".join(tone.ACKS_TE.values())


def test_an_outgoing_goal_call_loses_the_wrong_yes_and_keeps_its_okay() -> None:
    o = openers.Openers()
    o.heard("")
    o.said("Okay, noted.")
    o.heard("I am busy now.")
    assert o.checked("Yes, understood.", only_yes=True) == "Understood." and o.checked("Okay, noted.", only_yes=True) == "Okay, noted."


@pytest.mark.parametrize("only_yes", [False, True])
@pytest.mark.parametrize(("sound", "text", "said"), [
    ("సరేనండీ.", "సరే అండీ, మీ పేరు?", "మీ పేరు?"), ("సరే సార్.", "సరేనండీ, రండి.", "రండి."), ("అలాగేనండీ.", "సరేనండీ, రండి.", "సరేనండీ, రండి."), ("अच्छा.", "अच्छा जी, कब?", "कब?"), ("ಸರಿ.", "ಸರಿ ರೀ, ಬನ್ನಿ.", "ಬನ್ನಿ."),
    ("Okay.", "Okay, what is your name?", "What is your name?"), ("Hmm.", "Okay, noted.", "Okay, noted."), ("సరేనండీ.", "సరేనండీ.", "సరేనండీ."), ("", "సరేనండీ, రండి.", "సరేనండీ, రండి."),
])
def test_a_reply_does_not_repeat_the_listening_sound_just_heard(sound: str, text: str, said: str, only_yes: bool) -> None:
    o = openers.Openers()
    o.line = SimpleNamespace(listening_word=sound)
    o.heard("నేను రేపు వస్తాను.")
    assert o.checked(text, only_yes=only_yes) == said
    o.said(said)
    assert o.line.listening_word == "", "it counts for one reply"


def test_the_call_tells_the_voice_which_listening_sound_was_heard(monkeypatch: pytest.MonkeyPatch) -> None:
    said: list[str] = []

    async def answer(self: Any, text: str, tm: Any) -> None:
        said.append(self.parts.tts.openers.checked("సరేనండీ, మీ పేరు?"))

    monkeypatch.setattr(VoiceSession, "_answer", answer)

    async def go() -> None:
        session = Phone().session
        session.socket._line.listening_word = "సరేనండీ."
        session._heard_text, session.invite_open, session._taken_over = None, False, lambda: False
        session.parts = SimpleNamespace(tts=call("te", None, raw=FACTS, business="Test Hotel")[1])
        await session._answer_once("నేను రేపు వస్తాను.", SimpleNamespace())

    asyncio.run(go())
    assert said == ["మీ పేరు?"]
