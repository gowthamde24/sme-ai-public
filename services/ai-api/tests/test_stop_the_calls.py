"""29 Dec 2026: a final "do not call" blocks a customer for good, so a sentence with "stop", "end" or "close" in it is final only when it is one clear stop for us and nothing else. The table: harmless sentences (never final) and
real stops (at least asked about), per language. No native speaker has read the Indian lines."""

# ruff: noqa: E501
from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from typing import Any

import pytest

from app.telephony import persona
from app.telephony.phone_llm import PhoneLlm
from app.telephony.triggers import confirm_answer, refusal_kind
from tests import our_question_answers
from tests import stop_the_calls_new as new

HARMLESS = {
    "en": """don't stop the calls|please don't stop calling|how to stop these calls|i told the bank to stop the calls|do you stop calls at night|stop call forwarding|never stop calling your customers|do not stop the calls please|
        when do you stop the calls|why did you stop calling|did you stop calling me|my son told them to stop calling|the bank should stop these calls|can I stop call waiting on my phone|one minute, stop the call|please stop the calls from the bank|
        how do I stop spam calls|my husband wants to stop the calls from the school|do you stop taking calls at eight|the calls stop at nine|my calls stop after one minute|the call stopped in the middle|please stop the order and call me|
        stop the delivery, I will call you|call me before you close|do you close on Sunday, I will call|at the end of the call tell me the price|call me at the end of the month|the shop was closed when I called|end of the month I will call|
        should I stop calling the other shop|stop at the bus stop and call me|I will stop there and call you|she said stop calling her|they never stop calling|you should not stop calling me|everybody told you to stop calling|
        the doctor asked me to stop the tablets, call me|is there a way to stop calls at night|stop the calls tomorrow|stop calls after ten at night|we do not want to stop the calls""",
    "te": """కాల్స్ ఆపకండి|కాల్స్ ఆపొద్దు|కాల్స్ ఆపేయకండి|కాల్స్ ఆపవద్దు|బ్యాంక్ వాళ్ళకి కాల్స్ ఆపండి అని చెప్పాను|నాన్న కాల్స్ ఆపండి అన్నారు|కాల్స్ ఎలా ఆపాలి|ఈ కాల్స్ ఎలా ఆపండి|రాత్రి కాల్స్ ఆపేస్తారా|కాల్ ఫార్వార్డింగ్ ఆపండి|
        ఒక్క నిమిషం కాల్ ఆపండి|ఒక్క నిమిషం కాల్స్ ఆపండి|పాప ఏడుస్తుంది కాల్ ఆపండి|మా బాబు ఫోన్ ఆపండి|ఫోన్ ఆపేయండి|ఫోన్ ఆఫ్ చేయండి|కాల్స్ ఆపేస్తారా?|కాల్స్ ఆపేశారా|మీరు కాల్స్ ఎందుకు ఆపారు|అందరూ కాల్స్ ఆపండి అంటున్నారు|
        అమ్మకి కాల్స్ ఆపండి|మా అన్నకి కాల్స్ ఆపండి|రేపటి నుంచి కాల్స్ ఆపండి|షాప్ బంద్ చేయండి కాల్ చేస్తాను|షాప్ ఎప్పుడు బంద్ చేస్తారు|ఆటో ఆపండి నేను కాల్ చేస్తాను|బస్ ఇక్కడ ఆపండి|ఆర్డర్ ఆపండి కాల్ చేయండి|మందులు ఆపండి అని డాక్టర్ చెప్పారు|
        డెలివరీ ఆపండి, నేను ఫోన్ చేస్తాను|కాల్ మధ్యలో ఆగిపోయింది|కాల్స్ వస్తున్నాయి|కాల్స్ రావడం లేదు|కాల్ కట్ అయింది|స్పామ్ కాల్స్ ఆపడం ఎలా|బ్యాంక్ కాల్స్ ఆపండి|కాల్స్ స్టాప్ చేయకండి|కాల్స్ స్టాప్ చేయొద్దు|కాల్స్ బంద్ చేయకండి|
        nanna calls aapandi annaru|bank vallaki calls aapandi ani cheppanu|calls aapakandi|andaru calls aapandi antunnaru|calls ela aapali""",
    "hi": """कॉल करना बंद करो मत|कॉल करना बंद मत करो|कॉल्स बंद मत करो|कॉल्स बंद मत कीजिए|कॉल्स बंद नहीं करना|बैंक को बोला कॉल करना बंद करो|मैंने बैंक से कहा कॉल्स बंद करो|पापा ने कहा कॉल करना बंद करो|कॉल्स कैसे बंद करें|ये कॉल्स कैसे बंद करो|
        रात को कॉल करना बंद करते हो क्या|कॉल फॉरवर्डिंग बंद करो|एक मिनट कॉल बंद करो|एक मिनट कॉल्स बंद करो|बच्चा रो रहा है कॉल बंद करो|फोन बंद करो|फोन बंद कर दो बेटा|मेरा फोन बंद हो गया|फोन बंद था|कॉल बंद हो गई थी|सब बोलते हैं कॉल करना बंद करो|
        मम्मी को कॉल करना बंद करो|भाई को कॉल्स बंद करो|कल से कॉल्स बंद करो|दुकान कब बंद करते हो, कॉल करना है|दुकान बंद करो तो कॉल करो|ऑटो रोको मैं कॉल करता हूँ|बस यहाँ रोक दो|ऑर्डर रोक दो और कॉल करो|डॉक्टर ने दवा बंद करने को कहा|
        डिलीवरी रोक दो, मैं फोन करूँगा|कॉल बीच में बंद हो गया|कॉल्स आ रही हैं|कॉल्स नहीं आ रही|कॉल कट गया|स्पैम कॉल्स कैसे बंद करें|बैंक वाले कॉल्स बंद करो|क्या आप कॉल करना बंद करोगे|आपने कॉल करना बंद क्यों किया|फोन मत काटो|
        bank ko bola calls band karo|papa ne kaha call karna band karo|calls band mat karo|ek minute call band karo""",
    "kn": """ಕಾಲ್ಸ್ ನಿಲ್ಲಿಸಬೇಡಿ|ಕರೆಗಳನ್ನು ನಿಲ್ಲಿಸಬೇಡಿ|ಕಾಲ್ ಮಾಡೋದು ನಿಲ್ಲಿಸಬೇಡಿ|ಕಾಲ್ಸ್ ಬಂದ್ ಮಾಡಬೇಡಿ|ಕಾಲ್ಸ್ ಸ್ಟಾಪ್ ಮಾಡಬೇಡಿ|ಬ್ಯಾಂಕ್ ಅವರಿಗೆ ಕಾಲ್ಸ್ ನಿಲ್ಲಿಸಿ ಅಂತ ಹೇಳಿದೆ|ಅಪ್ಪ ಕಾಲ್ಸ್ ನಿಲ್ಲಿಸಿ ಅಂದರು|ಕಾಲ್ಸ್ ಹೇಗೆ ನಿಲ್ಲಿಸೋದು|ಈ ಕಾಲ್ಸ್ ಹೇಗೆ ನಿಲ್ಲಿಸಬೇಕು|
        ರಾತ್ರಿ ಕಾಲ್ಸ್ ನಿಲ್ಲಿಸ್ತೀರಾ|ಕಾಲ್ ಫಾರ್ವರ್ಡಿಂಗ್ ನಿಲ್ಲಿಸಿ|ಒಂದು ನಿಮಿಷ ಕಾಲ್ ನಿಲ್ಲಿಸಿ|ಒಂದು ನಿಮಿಷ ಕಾಲ್ಸ್ ನಿಲ್ಲಿಸಿ|ಮಗು ಅಳ್ತಿದೆ ಕಾಲ್ ನಿಲ್ಲಿಸಿ|ಫೋನ್ ಬಂದ್ ಮಾಡಿ|ಫೋನ್ ಆಫ್ ಮಾಡಿ|ನನ್ನ ಫೋನ್ ಬಂದ್ ಆಯ್ತು|ಕಾಲ್ಸ್ ನಿಲ್ಲಿಸ್ತೀರಾ?|ಕಾಲ್ಸ್ ನಿಲ್ಲಿಸಿದ್ರಾ|
        ಯಾಕೆ ಕಾಲ್ಸ್ ನಿಲ್ಲಿಸಿದ್ರಿ|ಎಲ್ಲರೂ ಕಾಲ್ಸ್ ನಿಲ್ಲಿಸಿ ಅಂತಾರೆ|ಅಮ್ಮನಿಗೆ ಕಾಲ್ಸ್ ನಿಲ್ಲಿಸಿ|ನಮ್ಮ ಅಣ್ಣನಿಗೆ ಕಾಲ್ಸ್ ನಿಲ್ಲಿಸಿ|ನಾಳೆಯಿಂದ ಕಾಲ್ಸ್ ನಿಲ್ಲಿಸಿ|ಅಂಗಡಿ ಬಂದ್ ಮಾಡಿ ಕಾಲ್ ಮಾಡ್ತೀನಿ|ಅಂಗಡಿ ಯಾವಾಗ ಬಂದ್ ಮಾಡ್ತೀರಾ|ಆಟೋ ನಿಲ್ಲಿಸಿ ಕಾಲ್ ಮಾಡ್ತೀನಿ|ಬಸ್ ಇಲ್ಲಿ ನಿಲ್ಲಿಸಿ|
        ಆರ್ಡರ್ ನಿಲ್ಲಿಸಿ ಕಾಲ್ ಮಾಡಿ|ಡಾಕ್ಟರ್ ಔಷಧಿ ನಿಲ್ಲಿಸಿ ಅಂದ್ರು|ಡೆಲಿವರಿ ನಿಲ್ಲಿಸಿ, ನಾನು ಫೋನ್ ಮಾಡ್ತೀನಿ|ಕಾಲ್ ಮಧ್ಯದಲ್ಲಿ ನಿಂತು ಹೋಯ್ತು|ಕಾಲ್ಸ್ ಬರ್ತಿದೆ|ಕಾಲ್ಸ್ ಬರ್ತಿಲ್ಲ|ಕಾಲ್ ಕಟ್ ಆಯ್ತು|ಸ್ಪ್ಯಾಮ್ ಕಾಲ್ಸ್ ನಿಲ್ಲಿಸೋದು ಹೇಗೆ|ಬ್ಯಾಂಕ್ ಕಾಲ್ಸ್ ನಿಲ್ಲಿಸಿ|
        nanna phone band aytu|bank avarige calls nillisi anta helide|appa calls nillisi andru|calls nillisabedi|ondu nimisha call nillisi""",
}
# final (one clear stop and nothing else), then asked about
STOPS = {
    "en": ("""stop calling|stop calling me|please stop calling me|stop the calls|stop these calls|please stop the calls|stop all calls|stop your calls|stop calling me again|kindly stop these calls|stop calling me now|ok stop calling""",
           """please make the calls stop|stop phoning me please|I want you to stop calling me|can you stop calling me|stop calling my number at night|stop the call|you must stop calling us now|end the calls right now|the calls have to stop"""),
    "te": ("""కాల్స్ ఆపండి|కాల్స్ ఆపేయండి|ఈ కాల్స్ ఆపండి|దయచేసి కాల్స్ ఆపండి|కాల్స్ అన్నీ ఆపండి|ఫోన్లు ఆపండి|calls ఆపండి|కాల్స్ బంద్ చేయండి|కాల్స్ స్టాప్ చేయండి|calls stop cheyandi""",
           """కాల్ ఆపండి|కాల్స్ రావొద్దు|phone cheyadam aapandi|కాల్ చేయడం ఆపండి|ఫోన్ చేయడం మానేయండి|కాల్స్ ఆపేస్తారా|మీరు కాల్స్ ఆపండి ఇంక చాలు|కాల్స్ వద్దు|నాకు మీ కాల్స్ వద్దు|ఇలాంటి కాల్స్ ఆపేయండి"""),
    "hi": ("""कॉल करना बंद करो|कॉल करना बंद कीजिए|फोन करना बंद करो|कॉल करना बंद कर दो|कॉल्स बंद करो|ये कॉल्स बंद कीजिए|प्लीज कॉल्स बंद करो|कॉल्स बंद कर दीजिएगा|calls बंद करो|call karna band karo""",
           """कॉल बंद करो|कॉल बंद कर दो|call बंद करो|फोन मत किया करो|कॉल रोक दो|कॉल आना बंद करो|कॉल्स नहीं चाहिए|तुम लोग कॉल करना बंद करो|अब कॉल करना बंद करो|ऐसे कॉल्स बंद करो"""),
    "kn": ("""ಕಾಲ್ಸ್ ನಿಲ್ಲಿಸಿ|ಈ ಕಾಲ್ಸ್ ನಿಲ್ಲಿಸಿ|ಕರೆಗಳನ್ನು ನಿಲ್ಲಿಸಿ|ಈ ಕರೆಗಳನ್ನು ನಿಲ್ಲಿಸಿ|ದಯವಿಟ್ಟು ಕಾಲ್ಸ್ ನಿಲ್ಲಿಸಿ|calls ನಿಲ್ಲಿಸಿ|ಕಾಲ್ಸ್ ಬಂದ್ ಮಾಡಿ|ಕಾಲ್ಸ್ ಸ್ಟಾಪ್ ಮಾಡಿ|ಎಲ್ಲಾ ಕಾಲ್ಸ್ ನಿಲ್ಲಿಸಿ|calls stop maadi""",
           """ಕರೆ ನಿಲ್ಲಿಸಿ|ಕಾಲ್ ನಿಲ್ಲಿಸಿ|ಕರೆಗಳು ಬೇಡ|ಕಾಲ್ಸ್ ಬೇಡ|ಕಾಲ್ ಮಾಡೋದು ನಿಲ್ಲಿಸಿ|ಫೋನ್ ಮಾಡೋದು ನಿಲ್ಲಿಸಿ|ಕರೆ ಮಾಡುವುದನ್ನು ನಿಲ್ಲಿಸಿ|ನನಗೆ ಕರೆಗಳು ಬೇಡ|ಇಂಥ ಕಾಲ್ಸ್ ನಿಲ್ಲಿಸಿ|ನೀವು ಕಾಲ್ಸ್ ನಿಲ್ಲಿಸಿ ಸಾಕು"""),
}


def _of(text: str) -> list[str]:
    return [s.strip() for s in text.split("|") if s.strip()]


@pytest.mark.parametrize("language", HARMLESS)
def test_the_table(language: str) -> None:
    harmless, (final, asked) = _of(HARMLESS[language]), map(_of, STOPS[language])
    assert len(harmless) >= 40 and len(final) + len(asked) >= 20
    for end in ("", ".", "!"):
        assert [s for s in harmless if refusal_kind(s + end) == "stop"] == [], "a customer is blocked"
        assert [s for s in final if refusal_kind(s + end) != "stop"] == []
        assert [(s, refusal_kind(s + end)) for s in asked if refusal_kind(s + end) != "unsure"] == []
    assert [s for s in final if refusal_kind(s + "?") == "stop"] == [], "a question is never final"


# harmless ones that are asked about all the same: a stop from tomorrow on is one, and these few cannot be told apart
ASKED_ANYWAY = {"stop the calls tomorrow", "stop calls after ten at night", "కాల్స్ ఆపేస్తారా?", "రేపటి నుంచి కాల్స్ ఆపండి", "कल से कॉल्स बंद करो", "ಕಾಲ್ಸ್ ನಿಲ್ಲಿಸ್ತೀರಾ?", "ನಾಳೆಯಿಂದ ಕಾಲ್ಸ್ ನಿಲ್ಲಿಸಿ",
                "do your calls stop after six", "ದಯವಿಟ್ಟು ಕಾಲ್ ಕಟ್ ಮಾಡಬೇಡಿ", "వాళ్ళకి కాల్ చేయడం ఆపేశాను"}


@pytest.mark.parametrize("language", HARMLESS)
def test_the_question_is_asked_only_about_our_calls_to_this_caller(language: str) -> None:
    harmless = [*_of(HARMLESS[language]), *_of(new.HARMLESS[language]), *_of(new.HARMLESS_2[language])]
    assert {s for s in harmless if refusal_kind(s) is not None} <= ASKED_ANYWAY
    assert [s for s in harmless if refusal_kind(s) == "stop"] == []


@pytest.mark.parametrize("language", HARMLESS)
def test_a_real_stop_is_never_lost(language: str) -> None:
    lost = [s for s in [*_of(new.STOPS[language]), *_of(new.STOPS_2[language])] if refusal_kind(s) is None]
    assert lost == []


def test_what_is_said_to_us_and_what_is_not() -> None:
    for text in ("I told you to stop calling me", "how do I stop your calls", "can you stop calling me", "కాల్స్ ఆపేస్తారా", "I want you to stop calling me", "కాల్స్ క్లోజ్ చేయండి", "leave me alone", "మీకు కాల్స్ ఆపండి అని చెప్పాను"):
        assert refusal_kind(text) == "unsure", text
    for text in ("how do I stop calls", "I told the bank to stop the calls", "లోన్ కాల్స్ ఆపేయండి అని బ్యాంక్ కి చెప్పాను", "don't stop the calls", "you stopped calling me", "don't leave me alone", "they leave me alone"):
        assert refusal_kind(text) is None, text


def test_beside_one_call_a_minute_a_child_or_the_phone_itself_is_nothing() -> None:
    for text in ("ఒక్క నిమిషం కాల్ ఆపండి", "పాప ఏడుస్తుంది కాల్ ఆపండి", "ఫోన్ ఆపేయండి", "एक मिनट कॉल बंद करो", "बच्चा रो रहा है कॉल बंद करो", "फोन बंद करो", "ಒಂದು ನಿಮಿಷ ಕಾಲ್ ನಿಲ್ಲಿಸಿ", "ಫೋನ್ ಬಂದ್ ಮಾಡಿ", "one minute, stop the call"):
        assert refusal_kind(text) is None, text


def test_a_refusal_beside_a_stop_word_still_counts_as_before() -> None:
    for text in ("stop it. Don't call me again", "బస్ ఆపండి. కాల్ చేయకండి", "बस, बंद करो, कॉल मत करना", "don't call me again", "कॉल मत करो", "ಕಾಲ್ ಮಾಡಬೇಡಿ"):
        assert refusal_kind(text) == "stop", text


ANSWERS = {
    "stop": "yes|yes please|yes, stop|yes, don't call me|అవును|అవునండి|అవును, ఆపేయండి|వద్దు|నాకు వద్దు|हाँ|हाँ जी|हाँ, मत कीजिए|कॉल बंद करो|not interested|ಹೌದು|ಹೌದು, ಬೇಡ",
    "unsure": "हाँ जी, साड़ी कितने की है?|yes, how much is it|yes, do you have cotton|అవును, కాటన్ చీరలు ఉన్నాయా?|ಹೌದು, ಕಾಟನ್ ಸೀರೆ ಇದೆಯಾ?|blue వద్దు green చూపించండి|साड़ी कितने की है?|yes, you can call me|yes I enquired|okay|హలో|no|what?|I want a saree|చీర ధర చెప్పండి|don't stop the calls|blue వద్దు",
}


@pytest.mark.parametrize("kind", ANSWERS)
def test_only_a_bare_yes_is_a_yes(kind: str) -> None:
    for text in _of(ANSWERS[kind]):
        assert confirm_answer(text) == kind, text


@pytest.mark.parametrize("language", ["te", "hi", "kn", "en"])
@pytest.mark.parametrize("table", [our_question_answers.TABLE, our_question_answers.FRESH], ids=["table", "fresh"])
def test_every_answer_to_our_question_has_its_reading(table: dict[str, dict[str, tuple[str, ...]]], language: str) -> None:
    wrong = [(want, confirm_answer(text), text) for want, texts in table[language].items() for text in texts if confirm_answer(text) != want]
    assert wrong == []


def test_a_short_answer_counts_only_after_our_question() -> None:
    for text in ("చేయొద్దు", "మళ్ళీ చేయకండి", "मत करो", "नहीं करना", "ಮಾಡಬೇಡಿ", "ಮತ್ತೆ ಮಾಡಬೇಡಿ", "don't", "please don't", "never", "of course"):
        assert refusal_kind(text) is None, text


def test_a_goodbye_beside_it_hides_no_stop() -> None:
    for text in ("కాల్స్ ఆపేస్తారా bye", "calls aapandi bye", "calls band karo bye", "calls nillisi bye", "leave me alone bye", "bye, stop the calls"):
        assert refusal_kind(text) is not None, text
    for text in ("bye", "ok bye", "thank you, bye bye", "బై", "सही है बाय", "ಸರಿ ಬೈ", "good night", "I will stop by tomorrow, bye"):
        assert refusal_kind(text) is None, text


class _Model:
    async def stream(self, system: str, messages: list[dict[str, str]], model: str) -> AsyncIterator[str]:
        yield "It is nine hundred."


@pytest.mark.parametrize(("answer", "also", "events", "look"), [
    ("हाँ जी", (), ["stop"], False), ("नहीं चाहिए", (), ["stop"], False), ("कॉल बंद करो", (), ["stop"], False),
    ("हाँ जी, साड़ी कितने की है?", (), [], True), ("what?", (), [], True), ("okay", (), [], True), ("I want a saree", (), [], True), ("చీర ధర చెప్పండి", (), [], True), ("no", (), [], True),
    ("हाँ जी, साड़ी कितने की है?", ("हाँ जी",), [], True),   # heard both ways
    ("no, you can call me", (), [], False),
])
def test_only_a_yes_or_a_refusal_ends_the_call(answer: str, also: tuple[str, ...], events: list[str], look: bool) -> None:
    async def run() -> tuple[list[str], str, PhoneLlm]:
        got: list[str] = []
        llm = PhoneLlm(_Model(), "Shop", lambda: "hi", on_event=got.append)
        first = "".join([p async for p in llm.stream("s", [{"role": "user", "content": "कॉल बंद करो"}], "m")])
        assert first == persona.DNC_CONFIRM["hi"] and got == [] and not llm.please_check
        llm.also_heard = lambda: also
        said = "".join([p async for p in llm.stream("s", [{"role": "user", "content": "कॉल बंद करो"}, {"role": "assistant", "content": first}, {"role": "user", "content": answer}], "m")])
        return got, said, llm

    got, said, llm = asyncio.run(run())
    assert got == events and llm.please_check is look and not llm.awaiting_confirm
    assert ("nine hundred" in said) is (not events) and (persona.STOP_ACK["hi"] in said) is bool(events)


def test_the_question_is_asked_once_in_a_call() -> None:
    async def again(words: str) -> tuple[list[str], str, bool]:
        got: list[str] = []
        llm = PhoneLlm(_Model(), "Shop", lambda: "en", on_event=got.append)
        asked = [{"role": "user", "content": "stop the call"}, {"role": "assistant", "content": persona.DNC_CONFIRM["en"]}, {"role": "user", "content": "how much is a saree"}, {"role": "assistant", "content": "It is nine hundred."}]
        return got, "".join([p async for p in llm.stream("s", [*asked, {"role": "user", "content": words}], "m")]), llm.please_check

    assert asyncio.run(again("stop the call"))[:2] == (["stop"], persona.STOP_ACK["en"])
    got, said, look = asyncio.run(again("how do I stop your calls"))
    assert got == [] and "nine hundred" in said and look


@pytest.mark.serial   # real time
def test_a_whole_call_goes_on_after_an_unclear_answer_and_the_owner_is_asked_to_look() -> None:
    from tests.test_words_while_thinking import a_call, calls

    def answered(words: str) -> Any:
        return a_call("en", (words, 900, 4500), first="stop the call", reply="It is nine hundred.", after_s=5.0)

    async def run() -> list[Any]:
        return list(await calls(*(answered(words) for words in ("what is the price", "yes", "stop the call"))))

    price, yes, again = asyncio.run(run())
    assert price.replies[:2] == [persona.DNC_CONFIRM["en"], "It is nine hundred."], price.replies
    assert price.out.do_not_call_unsure and not price.out.do_not_call and price.out.end_reason in ("silence", "caller_hung_up")
    for r in (yes, again):
        assert r.out.do_not_call and r.replies[1] == persona.STOP_ACK["en"], (r.replies, r.out.transcript)


@pytest.mark.serial   # real time
def test_a_stop_said_while_a_person_is_being_called_is_recorded(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.telephony import call_session
    from tests.test_words_while_thinking import a_call

    class Events(PhoneLlm):
        also = ""

        async def stream(self, system: str, messages: list[dict[str, str]], model: str) -> AsyncIterator[str]:
            self._event("handover")
            self._event(self.also)
            yield "One moment."

    async def run(also: str) -> Any:
        Events.also = also
        return (await a_call("en", first="how much is it", after_s=1.0)).out

    monkeypatch.setattr(call_session, "PhoneLlm", Events)
    unclear, clear = asyncio.run(run("please_check")), asyncio.run(run("stop"))
    assert unclear.handover and unclear.do_not_call_unsure and not unclear.do_not_call
    assert clear.do_not_call and not clear.do_not_call_unsure
