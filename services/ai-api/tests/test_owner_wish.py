"""24 Dec 2026: "let me talk to the owner" in everyday words. On an OUTGOING goal call the wish was lost (the model may promise nothing there and no to-do is written), so the code hears it: the fixed hand-over line,
the call ends, Today shows it. A match ends the call, so only a clear wish counts, never "I'll ask my owner and tell you". An INCOMING call hears exactly what it heard before. All sentences are invented."""

# ruff: noqa: E501

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator

import pytest

from app.telephony import persona, triggers
from app.telephony.phone_llm import PhoneLlm

YES = {
    "en": """let me talk to the owner
okay, let me talk to the owner
can I speak to the manager
Can I talk to the owner please?
could I speak with your manager?
may I speak to the owner?
I want to talk to the owner
I want to speak to the owner directly
I'd like to speak with the owner
I would like to talk to your boss
I need to talk to your owner
let me speak to your manager
give the phone to the owner
please give the phone to your manager
hand the phone to the owner
pass the call to the manager
connect me to the owner
please connect me with the manager
put me through to the owner
transfer me to your manager
put the owner on the phone
get me the owner
let me talk to the shop owner
No. I want to talk to the owner about the price.
Hello, can I speak to the owner now?""",
    "te": """owner తో మాట్లాడాలి
owner గారితో మాట్లాడాలి
ఓనర్ గారితో మాట్లాడాలి
ఓనర్‌తో మాట్లాడాలి
నేను ఓనర్ గారితో మాట్లాడాలి అండి
యజమానితో మాట్లాడాలి
యజమాని గారితో మాట్లాడాలండి
మీ ఓనర్‌తో మాట్లాడతాను
మీ owner గారితో ఒకసారి మాట్లాడాలి
మేనేజర్ గారితో మాట్లాడాలి
manager తో మాట్లాడొచ్చా?
ఓనర్ గారితో మాట్లాడవచ్చా?
owner గారితో మాట్లాడించండి
ఓనర్ గారితో మాట్లాడిస్తారా?
ఓనర్‌కి ఇవ్వండి
ఓనర్ గారికి ఫోన్ ఇవ్వండి
owner కి phone ఇవ్వండి
యజమానికి ఫోన్ ఇస్తారా?
మేనేజర్ గారికి కాల్ ఇవ్వండి
ఓనర్ గారికి కనెక్ట్ చేయండి
owner కి connect చేస్తారా?
ఓనర్ గారిని పిలవండి
సరే, owner గారితో మాట్లాడాలి
ధర గురించి ఓనర్ గారితో మాట్లాడాలి
నాకు ఓనర్ గారితో మాట్లాడాలని ఉంది""",
    "hi": """owner से बात करनी है
मालिक से बात करनी है
मालिक से मुझे बात करनी है
मुझे मालिक से बात करनी है
मुझे ओनर से बात करना है
मुझे आपके मालिक से बात करनी है
मालिक को फोन दीजिए
मालिक को फ़ोन दे दीजिए
owner को phone दो
मैनेजर को फोन दीजिए
मुझे मालिक से मिलाइए
मुझे owner से मिला दीजिए
मालिक से बात कराइए
मालिक से मेरी बात करवा दीजिए
मेरी बात मालिक से कराइए
ओनर से बात करवा दो
मैनेजर साहब से बात करनी है
क्या मैं मालिक से बात कर सकता हूँ?
क्या मालिक से बात हो सकती है?
मैं owner से बात करना चाहती हूँ
मुझे मालिक से कनेक्ट कीजिए
मालिक को बुलाइए
ठीक है, मालिक से बात करनी है
दाम के बारे में मालिक से बात करनी है
जी, दुकान के मालिक से बात करनी है""",
    "kn": """owner ಜೊತೆ ಮಾತಾಡಬೇಕು
ಓನರ್ ಜೊತೆ ಮಾತಾಡಬೇಕು
ಓನರ್ ಹತ್ತಿರ ಮಾತಾಡಬೇಕು
ಓನರ್ ಹತ್ರ ಮಾತಾಡಬೇಕು
ಮಾಲೀಕರ ಜೊತೆ ಮಾತಾಡಬೇಕು
ಮಾಲೀಕರ ಹತ್ತಿರ ಮಾತಾಡಬೇಕು
ಮಾಲೀಕರ ಜೊತೆ ಮಾತನಾಡಬೇಕು
ನಾನು ಓನರ್ ಜೊತೆ ಮಾತಾಡಬೇಕು
ನಿಮ್ಮ ಓನರ್ ಜೊತೆ ಮಾತಾಡಬೇಕು
ನಿಮ್ಮ ಮಾಲೀಕರ ಹತ್ರ ಮಾತಾಡಬೇಕು
ಮ್ಯಾನೇಜರ್ ಜೊತೆ ಮಾತಾಡಬೇಕು
manager ಜೊತೆ ಮಾತಾಡಬಹುದಾ?
ಓನರ್ ಜೊತೆ ಮಾತಾಡಬಹುದಾ?
ಮಾಲೀಕರ ಜೊತೆ ಮಾತನಾಡಬಹುದಾ?
ಓನರ್‌ಗೆ ಫೋನ್ ಕೊಡಿ
ಮಾಲೀಕರಿಗೆ ಫೋನ್ ಕೊಡಿ
owner ಗೆ phone ಕೊಡಿ
ಓನರ್ ಗೆ ಕಾಲ್ ಕೊಡ್ತೀರಾ?
ಓನರ್‌ಗೆ ಕನೆಕ್ಟ್ ಮಾಡಿ
owner ಗೆ connect ಮಾಡಿ
ಓನರ್ ಜೊತೆ ಮಾತಾಡಿಸಿ
ಮಾಲೀಕರನ್ನು ಕರೀರಿ
ಸರಿ, ಓನರ್ ಜೊತೆ ಮಾತಾಡಬೇಕು
ಬೆಲೆ ಬಗ್ಗೆ ಮಾಲೀಕರ ಜೊತೆ ಮಾತಾಡಬೇಕು
ರೀ, ಅಂಗಡಿ ಮಾಲೀಕರ ಜೊತೆ ಮಾತಾಡಬೇಕು""",
}
NO = {
    "en": """I'll ask my owner and tell you
I'll talk to the owner and tell you
I will speak to my manager and let you know
let me talk to my owner first
let me talk to the owner and tell you
I have to talk to the owner
I must speak to our manager
I want to talk to my owner first
is the owner a woman?
are you the owner?
what is the owner's number?
who is the owner?
is the owner there?
when does the owner come?
I am the owner
the owner is not here now
I talked to the owner yesterday
did you talk to the owner?
the owner told me to call
I don't want to talk to the owner
no need to talk to the owner
my husband will talk to the owner
give the money to the owner
the manager already gave me the price
can I talk to the owner tomorrow after I ask my wife and tell you?""",
    "te": """మా ఓనర్‌ని అడిగి చెప్తాను
మా owner గారితో మాట్లాడి చెప్తాను
ఓనర్ గారితో మాట్లాడి మీకు చెప్తాను
ఓనర్‌తో మాట్లాడతాను
మా ఓనర్‌తో మాట్లాడాలి
నా మేనేజర్‌తో మాట్లాడాలి
ముందు ఓనర్ గారితో మాట్లాడాలి, తర్వాత చెప్తాను
owner తో మాట్లాడి, తర్వాత చెప్తాను
ఓనర్ ఆడవారా?
మీరు ఓనరా?
ఓనర్ నంబర్ ఏంటి?
ఓనర్ గారు ఉన్నారా?
ఓనర్ ఎవరు?
ఓనర్ గారు ఎప్పుడు వస్తారు?
నేనే ఓనర్‌ని
ఓనర్ గారు ఇప్పుడు లేరు
నిన్న ఓనర్ గారితో మాట్లాడాను
ఓనర్ గారితో మాట్లాడారా?
ఓనర్ గారితో మాట్లాడక్కర్లేదు
ఓనర్ గారితో మాట్లాడాలని లేదు
డబ్బులు ఓనర్ గారికి ఇవ్వండి
మా ఆయన ఓనర్ గారితో మాట్లాడతారు
ఓనర్ గారు చెప్పారు
మేనేజర్ ధర చెప్పారు
యజమాని పేరు ఏంటి?""",
    "hi": """मैं अपने मालिक से पूछकर बताता हूँ
मैं मालिक से बात करके बताऊँगा
मालिक से बात करके बताती हूँ
हमारे मालिक से बात करनी पड़ेगी
मुझे अपने मालिक से बात करनी है
मेरे मैनेजर से बात करनी है
मालिक से पूछना पड़ेगा
मैं मालिक से बात करूँगा
मालिक से बात हो गई
कल मालिक से बात हुई थी
मालिक से बात कर ली
क्या मालिक औरत हैं?
क्या आप मालिक हैं?
मालिक का नंबर क्या है?
मालिक कौन है?
मालिक हैं क्या?
मालिक कब आएँगे?
मैं ही मालिक हूँ
मालिक अभी नहीं हैं
मालिक से बात नहीं करनी है
मालिक से बात करने की ज़रूरत नहीं
पैसे मालिक को दीजिए
मालिक ने दाम बताया था
मेरे पति मालिक से बात करेंगे
मुझे मकान मालिक से बात करनी है""",
    "kn": """ನಮ್ಮ ಓನರ್ ಹತ್ರ ಕೇಳಿ ಹೇಳ್ತೀನಿ
ನಮ್ಮ ಮಾಲೀಕರ ಜೊತೆ ಮಾತಾಡಿ ಹೇಳ್ತೀನಿ
ಓನರ್ ಜೊತೆ ಮಾತಾಡಿ ಹೇಳ್ತೀನಿ
ನಮ್ಮ ಓನರ್ ಜೊತೆ ಮಾತಾಡಬೇಕು
ನನ್ನ ಮ್ಯಾನೇಜರ್ ಜೊತೆ ಮಾತಾಡಬೇಕು
ಓನರ್ ಜೊತೆ ಮಾತಾಡ್ತೀನಿ
ಮನೆ ಓನರ್ ಜೊತೆ ಮಾತಾಡಬೇಕು
ಓನರ್ ಹೆಂಗಸಾ?
ನೀವು ಓನರಾ?
ಓನರ್ ನಂಬರ್ ಏನು?
ಓನರ್ ಯಾರು?
ಓನರ್ ಇದ್ದಾರಾ?
ಓನರ್ ಯಾವಾಗ ಬರ್ತಾರೆ?
ನಾನೇ ಓನರ್
ಓನರ್ ಈಗ ಇಲ್ಲ
ನಿನ್ನೆ ಓನರ್ ಜೊತೆ ಮಾತಾಡಿದೆ
ಓನರ್ ಜೊತೆ ಮಾತಾಡಿದ್ರಾ?
ಓನರ್ ಜೊತೆ ಮಾತಾಡೋದು ಬೇಡ
ಓನರ್ ಜೊತೆ ಮಾತಾಡಬೇಕಾಗಿಲ್ಲ
ದುಡ್ಡು ಓನರ್‌ಗೆ ಕೊಡಿ
ಮಾಲೀಕರು ಹೇಳಿದ್ರು
ಮ್ಯಾನೇಜರ್ ಬೆಲೆ ಹೇಳಿದ್ರು
ನಮ್ಮ ಯಜಮಾನರು ಓನರ್ ಜೊತೆ ಮಾತಾಡ್ತಾರೆ
ಮಾಲೀಕರ ಹೆಸರು ಏನು?
ಓನರ್ ಹತ್ರ ಕೇಳಬೇಕು""",
}
LANGS = tuple(YES)
CASES_YES = [(lang, s) for lang in LANGS for s in YES[lang].split("\n")]
CASES_NO = [(lang, s) for lang in LANGS for s in NO[lang].split("\n")]


class Model:
    async def stream(self, system: str, messages: list[dict[str, str]], model: str) -> AsyncIterator[str]:
        yield "The model's own answer."


def turn(language: str, text: str, *, goal_call: bool) -> tuple[str, list[str]]:
    events: list[str] = []
    llm = PhoneLlm(Model(), "Shop", lambda: language, on_event=events.append)
    llm.goal_call = goal_call

    async def go() -> str:
        return "".join([p async for p in llm.stream("S", [{"role": "assistant", "content": "Hello"}, {"role": "user", "content": text}], "m")])

    return asyncio.run(go()), events


def test_twenty_five_of_each() -> None:
    assert all(len(table[lang].split("\n")) == 25 for table in (YES, NO) for lang in LANGS)


@pytest.mark.parametrize(("language", "text"), CASES_YES)
def test_on_a_goal_call_a_wish_for_the_owner_is_a_hand_over(language: str, text: str) -> None:
    said, events = turn(language, text, goal_call=True)
    assert events == ["handover"] and said == persona.HANDOVER_ACK[language], "the fixed line there was, no new one"


@pytest.mark.parametrize(("language", "text"), CASES_NO)
def test_on_a_goal_call_anything_else_about_an_owner_goes_to_the_model(language: str, text: str) -> None:
    said, events = turn(language, text, goal_call=True)
    assert events == [] and said == "The model's own answer."


@pytest.mark.parametrize(("language", "text"), [
    ("en", "let me talk to the owner"), ("te", "owner గారితో మాట్లాడాలి")])
def test_an_incoming_call_learns_no_new_words_for_the_wish(language: str, text: str) -> None:
    assert turn(language, text, goal_call=False) == ("The model's own answer.", []), "there the model answers and its promise makes the to-do"


@pytest.mark.parametrize(("language", "text"), [("hi", "ओनर से बात करनी है"), ("hi", "owner से बात करनी है"), ("kn", "ಓನರ್ ಜೊತೆ ಮಾತಾಡಬೇಕು"), ("kn", "owner ಜೊತೆ ಮಾತಾಡಬೇಕು"), ("te", "ఓనర్ తో మాట్లాడాలి"), ("te", "owner తో మాట్లాడాలి")])
def test_an_incoming_call_hears_owner_the_same_in_both_scripts(language: str, text: str) -> None:
    """(26 Dec 2026: a recogniser in codemix writes the Latin one for the same sound)"""
    assert turn(language, text, goal_call=False) == (persona.HANDOVER_ACK[language], ["handover"])


# they talk to somebody THEMSELVES and come back: said on any call, it held the words of a wish and ended the call
COMES_BACK = [
    ("hi", "मैं मालिक से बात करके बताऊँगा"), ("hi", "मालिक से बात करके बताती हूँ"), ("hi", "मैनेजर से बात करके आपको फोन करूँगा"), ("hi", "किसी आदमी से बात करके बता दूँगी"), ("hi", "manager se baat karke bataunga"),
    ("te", "మేనేజర్ తో మాట్లాడి చెప్తాను"), ("te", "ఓనర్ తో మాట్లాడి, రేపు చెప్తాను"),
    ("kn", "ಓನರ್ ಜೊತೆ ಮಾತಾಡಿ ಹೇಳ್ತೀನಿ"), ("kn", "ಮಾಲೀಕರ ಜೊತೆ ಮಾತಾಡಿ ನಾಳೆ ಹೇಳ್ತೀನಿ"), ("kn", "ಮ್ಯಾನೇಜರ್ ಜೊತೆ ಮಾತಾಡಿ ಕಾಲ್ ಮಾಡ್ತೀನಿ"),
    ("en", "I'll talk to manager and tell you"), ("en", "I will speak to someone and let you know"), ("en", "let me talk to owner and then I will call you back"), ("en", "I'll talk with my boss and get back to you"),
]


@pytest.mark.parametrize("goal_call", [False, True])
@pytest.mark.parametrize(("language", "text"), COMES_BACK)
def test_who_will_ask_somebody_and_tell_us_is_not_hung_up_on(language: str, text: str, goal_call: bool) -> None:
    assert turn(language, text, goal_call=goal_call) == ("The model's own answer.", [])


@pytest.mark.parametrize("text", ["I'll ask my wife and tell you. Connect me to the owner please.", "मैं पत्नी से पूछकर बताऊँगा। अभी मालिक से बात कराइए।", "ఇంట్లో అడిగి చెప్తాను. ఓనర్ తో మాట్లాడాలి.",
                                  "मालिक से बात कराइए मैं पत्नी से पूछकर बताऊँगी", "connect me to someone and I'll ask my wife and tell you", "I want to talk to manager and confirm my order", "I want to talk to manager and get a call back"])
def test_a_wish_in_another_sentence_still_counts(text: str) -> None:
    assert turn("en", text, goal_call=False)[1] == ["handover"]


LIVE = ("talk to a person", "talk to someone", "speak with a human", "talk to manager", "speak to owner", "connect me to a person", "connect me to someone", "transfer me to the owner", "i want a person", "give me the manager", "get me the owner",
        "manager ko phone", "owner se baat", "manager se baat", "manishi tho matladali", "i want someone from your team", "talk to the team", "team తో మాట్లాడాలి", "team से बात करनी है", "team ಜೊತೆ ಮಾತಾಡಬೇಕು")
AROUND = ("{}", "I don't want to talk to a machine, {}", "I don't understand you, {}", "I don't understand you {}", "I don't want to talk to a machine {}", "I'll tell you later but {}", "I'll ask my wife and tell you, {}", "I'll talk to my husband and tell you but {}",
          "నేను తర్వాత చెప్తాను, ముందు {}", "అడిగి చెప్తాను కానీ {}", "ఇంట్లో అడిగి చెప్తాను {}", "మీతో కాదు, {}", "आपसे बात नहीं करनी, {}", "मुझे मशीन से बात नहीं करनी, {}", "मुझे मशीन से बात नहीं करनी {}", "पूछकर बताऊँगा लेकिन {}",
          "ನಿಮ್ಮ ಜೊತೆ ಮಾತಾಡೋದು ಬೇಡ, {}", "ನಿಮ್ಮ ಜೊತೆ ಮಾತಾಡೋದು ಬೇಡ {}", "ಕೇಳಿ ಹೇಳ್ತೀನಿ ಆದರೆ {}", "{}, I'll tell you the rest later", "{}, తర్వాత చెప్తాను", "{}, बाद में बताऊँगा", "{}, ಆಮೇಲೆ ಹೇಳ್ತೀನಿ", "Hello, {} please")


@pytest.mark.parametrize("goal_call", [False, True])
@pytest.mark.parametrize("around", AROUND)
def test_every_wish_known_before_still_counts_in_a_longer_turn(around: str, goal_call: bool) -> None:
    """The whole list of before (its own words) and every sentence of the older tests, with what annoyed or busy people say around it."""
    from tests.test_ho_handover import ASKS

    def never_heard(text: str) -> bool:   # (the older rules: the team next to "do not", "my" or "at home" is theirs; a refusal next to "phone" is about calling)
        return ("team" in text and any(word in around for word in ("don't", "my ", "ఇంట్లో"))) or ("phone" in text and any(word in around for word in ("don't want", "ಬೇಡ")))

    lost = [text for text in (*LIVE, *triggers._PERSON_INDIAN, *(t for _, t in ASKS)) if not never_heard(text) and turn("en", around.format(text), goal_call=goal_call)[1] != ["handover"]]
    assert lost == []


@pytest.mark.parametrize(("language", "text"), [
    ("en", "I don't want to talk to a machine, let me talk to a person"), ("en", "I don't understand you, connect me to a person"), ("te", "నేను తర్వాత చెప్తాను, ముందు ఓనర్ తో మాట్లాడాలి"), ("hi", "आपसे बात नहीं करनी, मालिक से बात करनी है"),
    ("hi", "मुझे मशीन से बात नहीं करनी, किसी इंसान से बात करनी है"), ("kn", "ನಿಮ್ಮ ಜೊತೆ ಮಾತಾಡೋದು ಬೇಡ, ಓನರ್ ಜೊತೆ ಮಾತಾಡಬೇಕು"), ("en", "My owner is away, let me talk to your manager"), ("en", "I don't want to talk to you, let me talk to the owner")])
def test_annoyed_people_are_heard_on_a_goal_call(language: str, text: str) -> None:
    assert turn(language, text, goal_call=True)[1] == ["handover"]


@pytest.mark.parametrize("goal_call", [False, True])
@pytest.mark.parametrize("text", ["ఇంటి ఓనర్ తో మాట్లాడాలి", "मकान मालिक से बात करनी है", "ಮನೆ ಓನರ್ ಜೊತೆ ಮಾತಾಡಬೇಕು"])
def test_a_landlord_is_not_the_shops_owner(text: str, goal_call: bool) -> None:
    assert turn("te", text, goal_call=goal_call)[1] == []


@pytest.mark.parametrize("text", ["Connect me to the owner.", "मालिक से बात कराइए", "మేనేజర్‌తో మాట్లాడాలి", "I want to speak with someone from your team", "manishi tho matladali", "ಮ್ಯಾನೇಜರ್ ಜೊತೆ ಮಾತಾಡಬೇಕು", "किसी इंसान से बात करनी है"])
def test_the_wishes_a_goal_call_knew_before_still_count(text: str) -> None:
    assert turn("en", text, goal_call=True)[1] == ["handover"]


@pytest.mark.parametrize("text", ["మీతో కాదు, owner గారితో మాట్లాడాలి, తర్వాత చెప్తాను", "मुझे आपके मालिक से बात करनी है, फिर आपको बताऊँगी", "owner ಜೊತೆ ಮಾತಾಡಬೇಕು, ಆಮೇಲೆ ಹೇಳ್ತೀನಿ"])
def test_a_clause_that_is_a_whole_wish_counts_whatever_comes_after_it(text: str) -> None:
    assert turn("te", text, goal_call=True)[1] == ["handover"]
