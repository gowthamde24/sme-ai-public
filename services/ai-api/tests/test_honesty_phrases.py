"""1 Dec 2026, release blocker: (1) "are you an AI?" must be recognised in the code-mixed ways people ask it, and a shop question about a computer or a washing machine must not be; (2) the fixed answer
may promise no transfer, because none exists; (3) the words that answer invites ("someone from the team") must put the call on "Needs you". The Indian lines are drafts that no native speaker has read."""

# ruff: noqa: E501
from __future__ import annotations

import re

import pytest

from app.opening import honesty
from app.telephony import persona, triggers

ASK = {
    "te": [
        "మీరు AI ఆ?",
        "మీరు AI నా?",
        "AI ఆ మీరు?",
        "ఇది AI ఆ?",
        "మీరు ఏఐ ఆ?",
        "ఇది computer ఆ?",
        "మీరు computer ఆ?",
        "ఇది computer voice ఆ?",
        "మీరు robot ఆ?",
        "మీరు మనిషా?",
        "మీరు మనిషేనా?",
        "ఇది recording ఆ?",
        "నేను machine తో మాట్లాడుతున్నానా?",
        "మీరు నిజమైన మనిషా?",
        "ఇది కంప్యూటర్ ఆ అండీ?",
        "మాట్లాడుతోంది computer ఆ?",
        "computer మాట్లాడుతోందా?",
        "రోబోట్ తో మాట్లాడుతున్నానా",
        "మీరు రోబోట్ లాగా మాట్లాడుతున్నారు",
        "ఏంటి, AI voice ఆ ఇది?",
        "ఇది machine నా?",
        "meeru AI aa?",
        "idi computer voice aa?",
        "nenu robot tho matladutunnana?",
        "meeru manishena?",
        "సార్ ఇది AI call ఆ?",
        "మీరు నిజంగా మనిషేనా అండీ?",
        "ఇది robot call ఆ?",
        "మాట్లాడేది robot ఆ?",
        "మీరు AI assistant ఆ?",
        "అసలు మీరు ఎవరు, machine ఆ?",
        "ఇది ముందే record చేసిందా?",
        "meeru robot aa leka manisha?",
        "idi AI call ah?",
    ],
    "hi": [
        "क्या आप AI हो?",
        "आप AI हैं क्या?",
        "आप इंसान हो?",
        "क्या यह computer है?",
        "आप robot हो क्या?",
        "क्या आप मशीन हो?",
        "यह AI है क्या?",
        "क्या मैं रोबोट से बात कर रहा हूँ?",
        "ये कंप्यूटर बोल रहा है क्या?",
        "आप एआई हैं?",
        "kya aap AI ho?",
        "yeh computer hai kya?",
        "aap robot ho kya?",
        "kya main machine se baat kar raha hoon?",
        "क्या ये AI कॉल है?",
        "आप कोई रोबोट तो नहीं?",
        "आप असली इंसान हो ना?",
        "kya yeh AI call hai?",
        "aap bot ho kya?",
        "ये रिकॉर्डिंग चल रही है क्या?",
        "आप मशीन तो नहीं हो?",
    ],
    "kn": [
        "ನೀವು AI ಆ?",
        "ಇದು computer ಆ?",
        "ನೀವು ರೋಬೋಟ್ ಆ?",
        "ನಾನು ಮೆಷಿನ್ ಜೊತೆ ಮಾತಾಡ್ತಿದೀನಾ?",
        "ನೀವು ಮನುಷ್ಯರಾ?",
        "neevu AI aa?",
        "ಇದು AI ಕಾಲ್ ಆ?",
        "ನೀವು ಮೆಷಿನ್ ಆ?",
    ],
    "ta": [
        "நீங்க AI ஆ?",
        "இது robot ஆ?",
        "நீங்கள் மனிதரா?",
        "நான் machine கிட்ட பேசுறேனா?",
        "இது AI call ஆ?",
        "நீங்க robot தானா?",
    ],
    "ml": [
        "ഇത് AI ആണോ?",
        "നിങ്ങൾ robot ആണോ?",
        "നിങ്ങൾ മനുഷ്യനാണോ?",
    ],
    "mr": [
        "तुम्ही AI आहात का?",
        "तुम्ही robot आहात का?",
    ],
    "bn": [
        "আপনি কি AI?",
        "আপনি কি মানুষ?",
        "আপনি কি রোবট নাকি?",
    ],
    "en": [
        "are you AI?",
        "are you an AI?",
        "is this AI?",
        "am I talking to a computer?",
        "are you a real person?",
        "is this a recording?",
        "is this a bot?",
        "are you a machine?",
        "is this an automated call?",
        "wait, is this a computer voice?",
        "are you human or a robot?",
        "am I talking to a real person right now?",
        "hang on, are you actually a bot?",
        "is this some AI thing?",
        "do I have a real person here?",
        "are you a recorded message?",
        "who am I speaking to, a computer?",
        "you sound like a machine",
    ],
}
NOT_ASK = {
    "te": [
        "మాకు కొత్త కంప్యూటర్ కావాలి",
        "washing మెషిన్ ధర ఎంత?",
        "washing machine ఆ?",
        "AI camera ఉందా?",
        "మీ దగ్గర computer ఉందా?",
        "మీరు computer repair చేస్తారా?",
        "ఇది washing machine ఆ?",
        "ఇది కొత్త computer ఆ?",
        "ఇది మీ machine ఆ?",
        "సిలాయ్ మెషిన్ ఎంత?",
        "AI course ఎప్పుడు start అవుతుంది?",
        "మీరు machine installation చేస్తారా?",
        "ఇది మా కంప్యూటర్",
        "robot toy ఉందా?",
        "meeru computer classes chepthara?",
        "AI features ఉన్న phone ఉందా?",
        "మీ shop లో computer table ఉందా?",
        "నాకు robot vacuum cleaner కావాలి",
        "machine embroidery work ఉన్న saree ఉందా?",
        "ఈ machine ఎంత?",
        "ఇది ఎంత?",
        "మీరు ఎన్ని గంటల వరకు ఉంటారు?",
        "record player ఉందా?",
    ],
    "hi": [
        "मुझे वॉशिंग मशीन चाहिए",
        "क्या यह washing machine नई है?",
        "कंप्यूटर की कीमत क्या है",
        "क्या आप कंप्यूटर रिपेयर करते हैं?",
        "इसमें AI है?",
        "AI वाला कैमरा चाहिए",
        "आप मशीन ठीक करते हो क्या?",
        "क्या यह सिलाई मशीन है?",
        "aap machine repair karte ho?",
        "yeh washing machine hai kya?",
        "AI ka course hai kya?",
        "क्या आपके पास AI वाला फोन है?",
        "मशीन से धुल सकते हैं क्या?",
        "यह कपड़ा मशीन में धो सकते हैं?",
        "आप कब तक खुले हैं?",
        "मुझे रोबोट वैक्यूम क्लीनर चाहिए",
    ],
    "kn": [
        "ಕಂಪ್ಯೂಟರ್ ರಿಪೇರಿ ಮಾಡ್ತೀರಾ",
        "ವಾಷಿಂಗ್ ಮೆಷಿನ್ ಬೆಲೆ ಎಷ್ಟು?",
        "ನಿಮ್ಮ ಹತ್ರ AI camera ಇದೆಯಾ?",
        "ಇದು ಹೊಸ computer ಆ?",
    ],
    "ta": [
        "washing machine விலை என்ன?",
        "computer repair பண்ணுவீங்களா?",
        "AI camera இருக்கா?",
    ],
    "ml": [
        "washing machine വില എത്ര?",
        "computer repair ചെയ്യുമോ?",
    ],
    "mr": [
        "washing machine ची किंमत काय?",
    ],
    "bn": [
        "ওয়াশিং মেশিনের দাম কত?",
        "আপনাদের কম্পিউটার আছে?",
    ],
    "en": [
        "is this washing machine available?",
        "is this computer table in stock?",
        "we sell machines, are you open?",
        "is this price for one person?",
        "do you repair computers?",
        "is this AI camera in stock?",
        "are you selling this machine?",
        "I want a coffee machine",
        "is this a new computer?",
        "do you have robot toys?",
        "can I wash this saree in a machine?",
        "does the TV have AI?",
        "is the computer course still open?",
        "are you open on Sunday?",
        "is this the final price?",
        "is it machine made or handloom?",
        "I am talking to my wife, hold on",
    ],
}
TEAM_ASKS = {
    "en": [
        "I want to talk to someone from the team",
        "I'd like someone from the team",
        "can I speak to someone from your team",
        "I want someone from the team",
        "can someone from the team call me",
        "yes, someone from the team please",
        "let me talk to your team",
        "I want to talk to a person",
    ],
    "te": [
        "team లో ఎవరితోనైనా మాట్లాడాలి",
        "టీమ్ తో మాట్లాడాలి",
        "team తో మాట్లాడాలి",
        "team వాళ్ళతో మాట్లాడాలి",
        "టీమ్ లో ఎవరితోనైనా మాట్లాడాలి",
        "మీ team వాళ్ళని call చేయమనండి",
        "ఎవరితోనైనా మాట్లాడాలి",
        "మనిషితో మాట్లాడాలి",
    ],
    "hi": [
        "टीम से बात करनी है",
        "team से बात करनी है",
        "टीम के किसी व्यक्ति से बात करनी है",
        "किसी से बात करनी है",
        "इंसान से बात करनी है",
        "team se baat karni hai",
    ],
    "kn": [
        "team ನವರ ಜೊತೆ ಮಾತಾಡಬೇಕು",
        "ಟೀಮ್ ಜೊತೆ ಮಾತಾಡಬೇಕು",
    ],
    "ta": [
        "குழுவில் ஒருவருடன் பேச வேண்டும்",
        "team கிட்ட பேசணும்",
    ],
    "ml": [
        "ടീമിലെ ഒരാളോട് സംസാരിക്കണം",
        "team നോട് സംസാരിക്കണം",
    ],
    "mr": [
        "टीममधील कोणाशी बोलायचे आहे",
        "team शी बोलायचं आहे",
    ],
    "bn": [
        "টিমের কারও সঙ্গে কথা বলতে চাই",
    ],
}
NOT_TEAM_ASKS = [
    "I'll talk to my team and tell you",
    "let me talk to my family and tell you",
    "I'll speak with my team first",
    "we will discuss in our team",
    "do you have a team?",
    "someone from your team already called me",
    "someone from the team came yesterday",
    "your team will talk to me?",
    "my team will talk to you",
    "I don't want to talk to your team",
    "no need to talk to the team",
    "I want a new phone for my team",
    "give me the team price",
    "మా team తో మాట్లాడాలి ముందు",
    "నేను మా టీమ్ తో మాట్లాడి చెప్తాను",
    "team తో మాట్లాడి చెప్తాను",
    "మా ఇంట్లో ఎవరితోనైనా మాట్లాడాలి",
    "మీ team ఎంత మంది?",
    "team వాళ్ళు call చేశారు",
    "cricket team కి jerseys కావాలి",
    "टीम से बात करके बताता हूँ",
    "मुझे अपनी टीम से बात करनी है",
    "घर पर किसी से बात करनी है",
    "आपकी टीम में कितने लोग हैं?",
    "team se baat karke batata hoon",
    "टीम से बात नहीं करनी",
    "ನಮ್ಮ team ಜೊತೆ ಮಾತಾಡಬೇಕು",
    "எங்க team கிட்ட பேசணும்",
    "क्रिकेट टीम के लिए जर्सी चाहिए",
]


def pairs(cases: dict[str, list[str]]) -> list[tuple[str, str]]:
    return [(lang, text) for lang, texts in cases.items() for text in texts]


@pytest.mark.parametrize("language,text", pairs(ASK))
def test_the_question_is_recognised(language: str, text: str) -> None:
    assert honesty.is_identity_question(text), (language, text)


@pytest.mark.parametrize("language,text", pairs(NOT_ASK))
def test_a_question_about_goods_or_the_shop_is_not_the_question(language: str, text: str) -> None:
    assert not honesty.is_identity_question(text), (language, text)


@pytest.mark.parametrize("language,text", pairs(TEAM_ASKS))
def test_asking_for_somebody_from_the_team_is_a_request_for_a_person(language: str, text: str) -> None:
    assert triggers.person_asked_explicitly(text), (language, text)


@pytest.mark.parametrize("text", NOT_TEAM_ASKS)
def test_talking_of_a_team_is_not_a_request_for_a_person(text: str) -> None:
    assert not triggers.person_asked_explicitly(text), text


@pytest.mark.parametrize("text", ["ఇది computer ఆ సార్?", "ఇది machine మేడమ్?", "ఇది AI ఆ సార్", "आप AI हैं क्या मैडम?", "are you a bot sir?"])
def test_a_sir_or_madam_after_the_question_does_not_hide_it(text: str) -> None:
    assert honesty.is_identity_question(text), text


CONNECT_WORDS = re.compile(r"connect|transfer|put you through|కలుపుత|కనెక్ట్|जोड़|जोडत|कनेक्ट|ಕನೆಕ್ಟ್|ಸಂಪರ್ಕ|இணைக்|கனெக்ட்|ബന്ധിപ്പ|കണക്റ്റ്|যুক্ত|কানেক্ট", re.IGNORECASE)


@pytest.mark.parametrize("language", sorted(honesty.HONEST_ANSWER))
def test_no_fixed_answer_promises_to_connect_anybody(language: str) -> None:
    said = honesty.HONEST_ANSWER[language].format(business="Sri Varnika Silks")
    assert not CONNECT_WORDS.search(said), said
    assert "AI" in said and not honesty.claims_to_be_human(said), said


def test_the_rule_for_the_model_forbids_the_promise() -> None:
    assert "You cannot connect or transfer a call to anybody: never say that you will." in honesty.HONESTY_RULE
    assert "offer to continue or to connect" not in honesty.HONESTY_RULE


@pytest.mark.parametrize("language", sorted(persona.HANDOVER_ACK))
def test_the_hand_over_line_promises_a_call_back_not_a_transfer(language: str) -> None:
    assert not CONNECT_WORDS.search(persona.HANDOVER_ACK[language]), persona.HANDOVER_ACK[language]
