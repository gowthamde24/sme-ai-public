"""A "half" number beside a part of the day ("రాత్రి పదిన్నర") is a time only when nothing points to money; and the festivals in the spellings people use (24 Dec 2026)."""
# ruff: noqa: E501
from __future__ import annotations

from collections.abc import AsyncIterator
from datetime import date
from typing import Any

import pytest

from app.talk_training.guard import GuardedTts
from app.telephony import clock_words, hours_guard
from app.telephony.fact_pack import FactPack


class Voice:
    sample_rate = 24000

    def __init__(self) -> None:
        self.said: list[str] = []

    async def _none(self) -> AsyncIterator[bytes]:
        yield b"\0\0"

    def stream(self, text: str, language: str, *args: Any, **kwargs: Any) -> AsyncIterator[bytes]:
        self.said.append(text)
        return self._none()


HALF = {"te": "రాత్రి పదిన్నర అండీ.", "hi": "शाम को साढ़े सात जी।", "kn": "ರಾತ್ರಿ ಹತ್ತೂವರೆ ರೀ.", "en": "Ten and a half in the evening."}
PRICE_Q = {"te": "ధర ఎంత?", "hi": "दाम कितना है?", "kn": "ಬೆಲೆ ಎಷ್ಟು?", "en": "How much is it?"}
HOURS_Q = {"te": "ఎప్పుడు మూసేస్తారు?", "hi": "दुकान कब बंद होती है?", "kn": "ಎಷ್ಟು ಗಂಟೆಗೆ ಮುಚ್ಚುತ್ತೀರಿ?", "en": "When do you close?"}
SMALL = {"te": "మెరూన్ ది", "hi": "लाल वाली", "kn": "ಕೆಂಪು ಸೀರೆ", "en": "the maroon one"}
LANGUAGES = ("te", "hi", "kn", "en")


def spoken(callers: list[str], line: str, language: str) -> bool:
    voice = Voice()
    tts = GuardedTts(voice, [], allowed_paise=frozenset({125000}))
    for caller in callers:
        tts.note_caller(caller)
    tts.stream(line, language)
    assert (voice.said == [line]) is (tts.amounts_blocked == 0)
    return voice.said == [line]


@pytest.mark.parametrize("language", LANGUAGES)
def test_after_an_hours_question_or_none_it_is_a_time(language: str) -> None:
    assert spoken([HOURS_Q[language]], HALF[language], language)
    assert spoken(["hello"], HALF[language], language)
    after_the_price = HALF[language] if language != "en" else "Half past ten in the evening."   # ("ten and a half" is no clock time in English: one turn after a price it stays unclear)
    assert spoken([PRICE_Q[language], HOURS_Q[language]], after_the_price, language), "the last question was about the hours"


@pytest.mark.parametrize("language", LANGUAGES)
def test_after_a_price_question_it_is_unclear(language: str) -> None:
    assert not spoken([PRICE_Q[language]], HALF[language], language)
    assert not spoken([PRICE_Q[language], SMALL[language]], HALF[language], language), "the last question was still the price"
    assert not spoken([f"{PRICE_Q[language]} {HOURS_Q[language]}"], HALF[language], language), "both were asked: the answer does not say which it means"


@pytest.mark.parametrize(("line", "language"), [
    ("ధర ఉదయం పదిన్నర.", "te"), ("రేటు రాత్రి పదిన్నర అండీ.", "te"), ("ఖరీదు ఉదయం పదిన్నర అండీ.", "te"), ("दाम सुबह साढ़े दस जी।", "hi"), ("रेट शाम को साढ़े सात है।", "hi"), ("ಬೆಲೆ ಬೆಳಿಗ್ಗೆ ಹತ್ತೂವರೆ ರೀ.", "kn"), ("ರೇಟ್ ರಾತ್ರಿ ಹತ್ತೂವರೆ ರೀ.", "kn"),
    ("The price is ten and a half in the morning.", "en"), ("The rate is ten and a half in the evening.", "en"), ("The cost is ten and a half in the morning.", "en"), ("పదిన్నర రూపాయలు ఉదయం.", "te"),
])
def test_a_price_word_in_the_sentence_makes_it_unclear_whatever_was_asked(line: str, language: str) -> None:
    for caller in ("hello", HOURS_Q[language], PRICE_Q[language]):
        assert not spoken([caller], line, language), caller


@pytest.mark.parametrize(("line", "language"), [("ఉదయం పదిన్నర గంటలకి తెరుస్తాం అండీ.", "te"), ("सुबह साढ़े दस बजे खुलता है जी।", "hi"), ("ಬೆಳಿಗ್ಗೆ ಹತ್ತೂವರೆ ಗಂಟೆಗೆ ತೆರೆಯುತ್ತೇವೆ ರೀ.", "kn"), ("We open at half past ten in the morning.", "en"),
                                               ("Half past ten in the evening.", "en")])   # ("half past" is said of a clock only)
def test_a_clock_or_opening_word_or_half_past_still_makes_it_a_time(line: str, language: str) -> None:
    for callers in ([HOURS_Q[language]], [PRICE_Q[language]], [f"{PRICE_Q[language]} {HOURS_Q[language]}"], [PRICE_Q[language], SMALL[language]]):
        assert spoken(callers, line, language), callers


SPELLINGS = [
    ["Diwali", "Deepavali", "Deepawali", "దీపావళి", "దివాళి", "దీవాళి", "దివాలి", "दिवाली", "दीवाली", "दीपावली", "ದೀಪಾವಳಿ", "ದಿವಾಳಿ"],
    ["Dasara", "Dussehra", "Dasra", "Dushera", "Vijayadashami", "దసరా", "విజయదశమి", "విజయ దశమి", "दशहरा", "दसरा", "विजयदशमी", "विजय दशमी", "ದಸರಾ", "ದಸರ", "ವಿಜಯದಶಮಿ"],
    ["Ugadi", "Yugadi", "Ugaadi", "ఉగాది", "యుగాది", "उगादि", "उगादी", "युगादि", "ಯುಗಾದಿ", "ಉಗಾದಿ"],
    ["Sankranti", "Sankranthi", "Pongal", "సంక్రాంతి", "పొంగల్", "संक्रांति", "संक्रान्ति", "संक्रांती", "पोंगल", "ಸಂಕ್ರಾಂತಿ", "ಪೊಂಗಲ್"],
    ["Holi", "హోలీ", "హోలి", "होली", "ಹೋಳಿ", "ಹೋಲಿ"],
    ["Eid", "Ramzan", "Ramadan", "Ramzaan", "Bakrid", "Moharram", "ఈద్", "రంజాన్", "రమజాన్", "బక్రీద్", "మొహర్రం", "ముహర్రం", "ईद", "रमज़ान", "रमजान", "रमदान", "बकरीद", "बक़रीद", "मुहर्रम", "मोहर्रम", "ಈದ್", "ರಂಜಾನ್", "ರಮಜಾನ್", "ಬಕ್ರೀದ್", "ಮೊಹರಂ"],
    ["Good Friday", "గుడ్ ఫ్రైడే", "గుడ్\u200cఫ్రైడే", "गुड फ्राइडे", "गुडफ्राइडे", "ಗುಡ್ ಫ್ರೈಡೇ", "ಗುಡ್ ಫ್ರೈಡೆ"],
    ["Ganesh Chaturthi", "Ganesha Chaturthi", "Vinayaka Chavithi", "Vinayak Chaturthi", "వినాయక చవితి", "వినాయకచవితి", "గణేష్ చతుర్థి", "गणेश चतुर्थी", "विनायक चतुर्थी", "ಗಣೇಶ ಚತುರ್ಥಿ", "ಗಣೇಶ ಚೌತಿ", "ಗಣೇಶ ಹಬ್ಬ"],
    ["Navratri", "Navaratri", "నవరాత్రి", "నవరాత్రులు", "नवरात्रि", "नवरात्र", "ನವರಾತ್ರಿ"],
    ["Shivaratri", "Shivratri", "Sivaratri", "Maha Shivarathri", "శివరాత్రి", "शिवरात्रि", "शिवरात्री", "ಶಿವರಾತ್ರಿ"],
    ["Ram Navami", "Rama Navami", "Sri Ramanavami", "శ్రీరామ నవమి", "రామనవమి", "राम नवमी", "रामनवमी", "ರಾಮ ನವಮಿ", "ರಾಮನವಮಿ"],
    ["Janmashtami", "Krishnashtami", "కృష్ణాష్టమి", "జన్మాష్టమి", "जन्माष्टमी", "कृष्णाष्टमी", "ಜನ್ಮಾಷ್ಟಮಿ", "ಕೃಷ್ಣಾಷ್ಟಮಿ"],
    ["Rakhi", "Raksha Bandhan", "Rakshabandhan", "రాఖీ", "రాఖి", "రక్షాబంధన్", "राखी", "रक्षाबंधन", "रक्षा बंधन", "ರಾಖಿ", "ರಕ್ಷಾ ಬಂಧನ", "ರಕ್ಷಾಬಂಧನ"],
    ["Onam", "ఓణం", "ఓనం", "ओणम", "ओनम", "ಓಣಂ"],
    ["Varalakshmi Vratam", "Varamahalakshmi", "వరలక్ష్మి వ్రతం", "వరలక్ష్మీ వ్రతం", "वरलक्ष्मी व्रत", "ವರಮಹಾಲಕ್ಷ್ಮಿ ಹಬ್ಬ", "ವರಮಹಾಲಕ್ಷ್ಮೀ ಹಬ್ಬ", "ವರಲಕ್ಷ್ಮಿ ವ್ರತ"],
    ["Akshaya Tritiya", "Akshay Tritiya", "అక్షయ తృతీయ", "అక్షయ తదియ", "अक्षय तृतीया", "ಅಕ್ಷಯ ತೃತೀಯ", "ಅಕ್ಷಯ ತದಿಗೆ"],
]


@pytest.mark.parametrize("names", SPELLINGS, ids=lambda names: names[0])
def test_every_common_spelling_is_the_same_festival(names: list[str]) -> None:
    for name in names:
        found = [i for i, rx in enumerate(hours_guard._FESTIVALS[:-1]) if rx.search(clock_words.nfc(name))]
        assert found == [next(i for i, rx in enumerate(hours_guard._FESTIVALS) if rx.search(names[0]))], name


@pytest.mark.parametrize("name", ["Christmas", "Xmas", "క్రిస్మస్", "క్రిస్\u200cమస్", "క్రిస్టమస్", "क्रिसमस", "क्रिस्मस", "ಕ್ರಿಸ್ಮಸ್", "ಕ್ರಿಸ್\u200cಮಸ್"])
def test_christmas_is_the_25th_of_december_in_every_spelling(name: str) -> None:
    assert [d for _, _, d in clock_words.dates(name, date(2026, 12, 20))] == [date(2026, 12, 25)]


@pytest.mark.parametrize("name", ["New Year", "న్యూ ఇయర్", "న్యూఇయర్", "కొత్త సంవత్సరం", "नया साल", "नए साल", "नये साल", "न्यू ईयर", "न्यू इयर", "ನ್ಯೂ ಇಯರ್", "ಹೊಸ ವರ್ಷ", "ಹೊಸವರ್ಷ"])
def test_new_year_is_the_first_of_january_in_every_spelling(name: str) -> None:
    assert [d for _, _, d in clock_words.dates(name, date(2026, 12, 20))] == [date(2027, 1, 1)]


@pytest.mark.parametrize("text", ["Where is the holistic oil?", "the president saree", "కంచి పట్టు చీర ఉందా?", "ఓనర్ ఉన్నారా?", "हमें लाल साड़ी चाहिए", "ಕೆಂಪು ಸೀರೆ ಇದೆಯಾ?", "Varalakshmi garu is here", "I want deep wine colour", "Shivarama Traders"])
def test_other_words_are_no_festival(text: str) -> None:
    assert not hours_guard._FESTIVAL.search(clock_words.nfc(text))


# ------------------------------------------------------------------------------------------------ coming and staying; an item's name (review of 3939fe66)
NAMES = frozenset({"kanchi saree", "కంచి చీర", "कांची साड़ी", "ಕಂಚಿ ಸೀರೆ"})
COME_Q = {"te": "రేపు రావచ్చా?", "hi": "क्या मैं कल आऊँ?", "kn": "ನಾಳೆ ಬರಬಹುದಾ?", "en": "can I come tomorrow?"}


def spoken_with_items(callers: list[str], line: str, language: str) -> bool:
    voice = Voice()
    tts = GuardedTts(voice, [], allowed_paise=frozenset({1500000}))
    tts.knows(FactPack((), frozenset({1500000}), 0, names=NAMES, own_numbers=frozenset()))
    for caller in callers:
        tts.note_caller(caller)
    tts.stream(line, language)
    return voice.said == [line]


@pytest.mark.parametrize("question", ["ಎಷ್ಟು ಗಂಟೆಗೆ ಬರಲಿ?", "ನಾಳೆ ಎಷ್ಟು ಗಂಟೆಗೆ ಬರಬೇಕು?"])
@pytest.mark.parametrize("line", ["ಹನ್ನೊಂದೂವರೆಗೆ ಬನ್ನಿ.", "ನಾಳೆ ಹನ್ನೊಂದೂವರೆಗೆ ಬನ್ನಿ ರೀ.", "ನಾಲ್ಕೂವರೆಗೆ ಬನ್ನಿ.", "ಹನ್ನೊಂದೂವರೆ."])
def test_at_how_many_hours_is_no_price_question(question: str, line: str) -> None:
    assert spoken([question], line, "kn") and spoken_with_items([question], line, "kn")


COMING = [
    ("te", "రేపు ఉదయం పదిన్నరకి రండి."), ("te", "పదకొండున్నరకి రండి."), ("te", "నాలుగున్నర తర్వాత రండి."), ("te", "రాత్రి ఎనిమిదిన్నర వరకు ఉంటాం."), ("te", "పదిన్నరకి రావచ్చు అండీ."),
    ("hi", "शाम साढ़े चार के बाद आइए।"), ("hi", "सुबह साढ़े ग्यारह आइए।"), ("hi", "डेढ़ बजे आ जाइए।"), ("hi", "हम रात साढ़े आठ तक रहेंगे।"),
    ("kn", "ಹನ್ನೊಂದೂವರೆಗೆ ಬನ್ನಿ."), ("kn", "ಸಂಜೆ ನಾಲ್ಕೂವರೆ ಮೇಲೆ ಬನ್ನಿ."), ("kn", "ರಾತ್ರಿ ಎಂಟೂವರೆವರೆಗೆ ಇರ್ತೀವಿ."), ("kn", "ಹತ್ತೂವರೆ ನಂತರ ಬರಬಹುದು."),
    ("en", "Come after half past four in the evening."), ("en", "We are here until half past eight."),
]


@pytest.mark.parametrize(("language", "line"), COMING)
def test_a_time_to_come_or_to_stay_is_a_time_whatever_was_asked(language: str, line: str) -> None:
    price, small, come, hours = PRICE_Q[language], SMALL[language], COME_Q[language], HOURS_Q[language]
    for callers in ([price], [price, small], [price, come], [come], [hours], [f"{price} {hours}"]):
        assert spoken(callers, line, language) and spoken_with_items(callers, line, language), callers


@pytest.mark.parametrize(("language", "line"), [("te", "కంచి చీర కోసం పదిన్నరకి రండి."), ("hi", "कांची साड़ी के लिए साढ़े दस बजे आइए।"), ("kn", "ಕಂಚಿ ಸೀರೆಗೆ ಹತ್ತೂವರೆಗೆ ಬನ್ನಿ."), ("en", "Come at half past ten for the kanchi saree.")])
def test_an_item_and_a_time_to_come_the_ending_decides(language: str, line: str) -> None:
    for callers in ([PRICE_Q[language]], [COME_Q[language]], ["hello"]):
        assert spoken_with_items(callers, line, language), callers


@pytest.mark.parametrize(("language", "line"), [
    ("te", "కంచి చీర పదిన్నర అండీ."), ("te", "కంచి చీర రాత్రి పదిన్నర అండీ."), ("te", "కంచి చీర ఉదయం పదిన్నర, రండి."), ("hi", "कांची साड़ी साढ़े दस की है।"), ("hi", "कांची साड़ी शाम को साढ़े सात, आइए।"), ("kn", "ಕಂಚಿ ಸೀರೆ ಹತ್ತೂವರೆ ರೀ."), ("kn", "ಕಂಚಿ ಸೀರೆ ರಾತ್ರಿ ಹತ್ತೂವರೆ ರೀ."),
    ("en", "The kanchi saree is ten and a half."), ("en", "The kanchi saree is ten and a half in the evening."), ("en", "It is ten and a half."),
])
def test_an_item_beside_a_half_number_is_unclear_whether_or_not_a_price_was_asked(language: str, line: str) -> None:
    for callers in (["hello"], [COME_Q[language]], [PRICE_Q[language], SMALL[language], COME_Q[language]], [PRICE_Q[language]]):
        assert not spoken_with_items(callers, line, language), callers


@pytest.mark.parametrize(("language", "line"), [("te", "పదిన్నరకి ఇస్తాం."), ("te", "పదిన్నరకి వస్తుంది."), ("te", "పద్నాలుగున్నరకి రండి."), ("te", "పదిన్నర నుంచి పన్నెండున్నర వరకు ఉంటాయి."), ("hi", "साढ़े आठ में आ जाएगी।"), ("hi", "साढ़े दस में ले आइए।"), ("kn", "ಹತ್ತೂವರೆಗೆ ಬರುತ್ತೆ."), ("kn", "ಹತ್ತೂವರೆಗೆ ಕೊಡ್ತೀವಿ."), ("en", "It comes at ten and a half.")])
def test_what_comes_for_a_price_is_no_visit(language: str, line: str) -> None:
    for callers in ([PRICE_Q[language]], [PRICE_Q[language], SMALL[language]]):
        assert not spoken_with_items(callers, line, language), callers


@pytest.mark.parametrize(("language", "line"), [("te", "కంచి చీర ఐదున్నర మీటర్లు ఉంటుంది."), ("en", "The kanchi saree is five and a half metres."), ("en", "It takes two and a half days."), ("hi", "कांची साड़ी साढ़े पांच मीटर की है।"), ("kn", "ಕಂಚಿ ಸೀರೆ ಐದೂವರೆ ಮೀಟರ್ ಇರುತ್ತೆ.")])
def test_a_length_or_days_beside_an_item_is_no_amount(language: str, line: str) -> None:
    assert spoken_with_items(["hello"], line, language)
