"""The 36 synthetic calls of call-quality gate D (24 Dec 2026, fixtures/gate_d_calls.json: what the call's recogniser wrote and what the detector named, turn by turn; invented callers and shop) and the three faults they showed:
a Hindi caller heard as English, "anything else?" in Telugu right after the switch away from Telugu, and "I will speak Telugu now" while the call stayed Kannada."""
# ruff: noqa: E501
from __future__ import annotations

import asyncio
import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from app.conversation import owner_note
from app.talk_training.guard import GuardedTts
from app.telephony import apology, closing, language_rule, persona
from app.telephony.language_ear import asked_for
from app.telephony.phone_llm import PhoneLlm
from tests.test_call_language_ear import KN, TE, Phone, arun, heard
from tests.test_okay_is_an_answer import Talk

CALLS: list[dict[str, Any]] = json.loads((Path(__file__).parent / "fixtures" / "gate_d_calls.json").read_text(encoding="utf-8"))
# the raw log has the detector's word count, not its words: a sentence of that language with as many counted words (0: "okay")
WORDS = {"te": "నాకు ఒక పట్టు చీర కావాలి ఇవాళ చూడాలి అనుకుంటున్నాను ఇక్కడ", "kn": "ನನಗೆ ಒಂದು ರೇಷ್ಮೆ ಸೀರೆ ಬೇಕು ಇವತ್ತು ನೋಡಬೇಕು ಅಂತ ಇದೆ", "hi": "मुझे एक सूती साड़ी चाहिए आज देखनी है दुकान में", "en": "want cotton saree for wedding price today shop please"}
OTHER_END = {"jte-07": "kn", "jkn-04": "te", "jhi-04": "te", "jen-04": "te"}   # they ask for it by name
STAYS = {"jen-03", "jen-06"}   # English callers with one short sentence: known, English never switches alone


TV = "ಇವತ್ತಿನ ಸುದ್ದಿ, ಬೆಂಗಳೂರಿನಲ್ಲಿ ಮಳೆ ಜಾಸ್ತಿಯಾಗಿದೆ"   # the television in two Telugu calls (scripts/call_language_phone.py)


def _said(turn: list[Any]) -> Any:
    language, confidence, words = turn[1], turn[2], turn[3]
    if language == "open":
        return None
    if "బెంగళూరు" in turn[0]:
        return heard("kn", TV, confidence)
    return heard(language, " ".join(WORDS[language].split()[:words]) or "okay", confidence)


def _speaks(call: str) -> str:
    return OTHER_END.get(call) or ("te" if call in STAYS else call[1:3])


@pytest.mark.parametrize("call", CALLS, ids=lambda c: c["call"])
@arun
async def test_every_call_ends_in_the_callers_language_with_the_late_detector_it_had(call: dict[str, Any]) -> None:
    phone = Phone()
    phone.ear._wait_s = 0.0
    for turn in call["turns"]:
        await phone.turn(turn[0], _said(turn), delay=0.02)
        while phone.ear._tasks:
            await asyncio.wait(set(phone.ear._tasks))
    switches = getattr(phone.session, "language_switches", [])
    assert phone.session.language == _speaks(call["call"]), switches
    assert len(switches) <= (2 if call["call"] in ("jkn-04", "jhi-04", "jen-04") else 1), "no ping-pong"
    if call["call"].startswith("jte") and call["call"] != "jte-07":
        assert switches == []


@pytest.mark.parametrize("answers", ["on time", "none", "english"])
@pytest.mark.parametrize("call", [c for c in CALLS if c["call"].startswith("jte") and c["call"] != "jte-07"], ids=lambda c: c["call"])
@arun
async def test_a_telugu_caller_is_never_moved_whatever_the_detector_does(call: dict[str, Any], answers: str) -> None:
    phone = Phone()
    for turn in call["turns"]:
        await phone.turn(turn[0], {"on time": _said(turn), "none": None, "english": heard("en", "okay want saree", 0.85)}[answers])
    assert getattr(phone.session, "language_switches", []) == []


@pytest.mark.parametrize("call", [c for c in CALLS if c["call"].startswith(("jkn", "jhi"))], ids=lambda c: c["call"])
@arun
async def test_a_hindi_or_kannada_caller_is_understood_by_the_second_turn_when_the_detector_is_on_time(call: dict[str, Any]) -> None:
    phone = Phone()
    for turn in call["turns"][:2]:
        if await phone.turn(turn[0], _said(turn)) != "te":
            break   # (from here on another recogniser would have written the words)
    assert phone.session.language == call["call"][1:3]


# ---- the okay after a switch (calls 18 and 26) ----------------------------------------------------------------------------------------------------

NEWS = "ఆదివారం సెలవు అండీ."
TE_OKAY = "సరే అండీ, thank you. [END]"
STATEMENT = "Owner గారు మీకు call చేసి చెప్తారు."


@pytest.mark.parametrize("language", ["kn", "hi", "en"])
@pytest.mark.parametrize("reply", ["సరే అండీ. సరే అండి, thank you. [END]", "సరే అండీ. సరే, ఇంకేమైనా ఉంటే చెప్పండి.", TE_OKAY, "సరే అండీ."])
def test_the_okay_after_a_switch_is_answered_in_the_new_language(language: str, reply: str) -> None:
    talk = Talk("te")
    talk.says("చీర కావాలి", STATEMENT)
    talk.language = language
    assert talk.says("ఓకే.", reply) == persona.ANYTHING_ELSE[language]
    assert talk.events == ["invited"]


def test_a_switch_in_the_first_turn_counts_too() -> None:
    talk = Talk("te", "నమస్కారం అండీ, చెప్పండి.")
    talk.llm.starts_in("te")
    talk.language = "hi"
    assert talk.says("ఓకే.", "సరే అండీ. సరే, ఇంకేమైనా ఉంటే చెప్పండి.") == persona.ANYTHING_ELSE["hi"]


def test_the_new_languages_own_okay_is_spoken_and_an_old_question_is_not_repeated() -> None:
    talk = Talk("te")
    talk.says("చీర కావాలి", "మీరు ఏ రోజు వస్తారు?")
    talk.language = "kn"
    assert talk.says("ఓకే.", "ಸರಿ ರೀ. thank you. [END]") == "ಸರಿ ರೀ. " + persona.ANYTHING_ELSE["kn"]


def test_news_in_the_reply_is_kept_and_the_added_line_is_the_calls() -> None:
    talk = Talk("te")
    talk.says("చీర కావాలి", STATEMENT)
    talk.language = "kn"
    assert talk.says("ఓకే.", "ಭಾನುವಾರ ರಜೆ ಇದೆ ರೀ. ಧನ್ಯವಾದ. [END]") == "ಭಾನುವಾರ ರಜೆ ಇದೆ ರೀ. " + persona.ANYTHING_ELSE["kn"]


@pytest.mark.parametrize(("reply", "want"), [
    ("సరే అండీ. సరే అండి, thank you. [END]", "సరే అండీ. ఇంకేమైనా ఉంటే చెప్పండి."),
    ("సరే అండీ. సరే, ఇంకేమైనా ఉంటే చెప్పండి.", "సరే అండీ. ఇంకేమైనా ఉంటే చెప్పండి."),
    ("ఓకే అండీ, ఆదివారం నాలుగు గంటలకు రాసుకున్నాను. thank you. [END]", "ఓకే అండీ, ఆదివారం నాలుగు గంటలకు రాసుకున్నాను. ఇంకేమైనా ఉంటే చెప్పండి."),
    (TE_OKAY, persona.ANYTHING_ELSE["te"]),
    ("ఆదివారం నాలుగు గంటలకు రాసుకున్నాను. thank you. [END]", "ఆదివారం నాలుగు గంటలకు రాసుకున్నాను. " + persona.ANYTHING_ELSE["te"]),
])
def test_okay_is_said_once_on_a_telugu_call(reply: str, want: str) -> None:
    talk = Talk("te")
    talk.says("చీర కావాలి", STATEMENT)
    assert talk.says("ఓకే.", reply) == want
    assert talk.events == ["invited"] and closing.has_invitation(want)


def test_okay_is_said_once_after_a_question_too() -> None:
    talk = Talk("te")
    assert talk.says("ఆదివారం ఉందా?", "సరే అండీ, ఆదివారం సెలవు. సరే అండి, thank you. [END]") == "సరే అండీ, ఆదివారం సెలవు. ఇంకేమైనా ఉంటే చెప్పండి."


def test_the_invitation_without_its_okay_is_still_known_to_the_voices_guard() -> None:
    """After a refusal "anything else?" becomes the short close (guard.py): also without the okay."""
    guard = GuardedTts(SimpleNamespace(sample_rate=8000), [], goal_tone="friendly")
    guard.refusals = 1
    assert "ఇంకేమైనా" not in guard._refusals("ఇంకేమైనా ఉంటే చెప్పండి.", "te")


# ---- the answer itself after a switch (call 22) ----------------------------------------------------------------------------------------------------

class _Asked(Talk):
    """What the model was really shown."""

    def __init__(self, language: str) -> None:
        super().__init__(language)
        self.shown: list[tuple[str, str]] = []

    async def stream(self, system: str, messages: list[dict[str, str]], model: str) -> Any:
        self.shown.append((system, messages[-1]["content"]))
        yield self.reply


def test_without_a_switch_the_model_is_shown_exactly_what_it_was_shown_before() -> None:
    talk = _Asked("te")
    talk.llm.starts_in("te")
    for said in ("చీర కావాలి", "ధర ఎంత", "ఓకే."):
        talk.says(said, NEWS)
    assert talk.shown == [("S", "చీర కావాలి"), ("S", "ధర ఎంత"), ("S", "ఓకే.")]


@pytest.mark.parametrize(("language", "name"), [("hi", "Hindi"), ("kn", "Kannada"), ("en", "English")])
def test_after_a_switch_the_calls_language_stands_last_and_is_kept_nowhere(language: str, name: str) -> None:
    talk = _Asked("te")
    talk.llm.starts_in("te")
    talk.says("చీర కావాలి", STATEMENT)
    talk.language = language
    for said in ("ధర ఎంత", "Sunday?"):
        talk.says(said, NEWS)
        system, content = talk.shown[-1]
        assert system == "S" and content.startswith(said + "\n\n") and f"Write the whole answer in {name}" in content
        assert owner_note.caller_text(content) == said, "whatever reads the caller's words never sees the note"
    assert "THE CALL'S LANGUAGE" not in str(talk.history)
    talk.language = "te"
    talk.says("ధర ఎంత", NEWS)
    assert "in Telugu" in talk.shown[-1][1], "and back"


def test_the_owners_note_and_the_language_stand_together() -> None:
    both = owner_note.with_language("ధర ఎంత\n\n" + owner_note.MARK + " Ask how they are.]", "Hindi")
    assert owner_note.MARK in both and owner_note.caller_text(both) == "ధర ఎంత"


# ---- asking for a language (call 16) ---------------------------------------------------------------------------------------------------------------

ASKS = [("Telugu ಅಲ್ಲಿ ಮಾತಾಡಿ", "te"), ("ತೆಲುಗು ಅಲ್ಲಿ ಮಾತಾಡಿ", "te"), ("Hindi ಅಲ್ಲಿ ಹೇಳಿ", "hi"), ("Kannada ಅಲ್ಲಿ ಮಾತಾಡಿ ಮೇಡಂ", "kn"), ("ಇಂಗ್ಲೀಷ್ ಅಲ್ಲಿ ಮಾತಾಡಿ", "en"), ("ಹಿಂದಿನಲ್ಲಿ ಮಾತಾಡಿ", "hi"),
        ("Kannada లో మాట్లాడండి", "kn"), ("తెలుగు లో చెప్పండి", "te"), ("English లో చెప్పండి", "en"), ("హిందీ లో చెప్పండి", "hi"),
        ("Telugu में बात कीजिए", "te"), ("तेलुगु में बताइए", "te"), ("कन्नड में बात करो", "kn"), ("English में बोलिए", "en")]
NO_ASK = ["Telugu ಅಲ್ಲಿ ಪುಸ್ತಕ ಇದೆಯಾ?", "హిందీ లో పుస్తకాలు ఉన్నాయా?", "ನನಗೆ ತೆಲುಗು ಮಾತಾಡೋಕೆ ಬರಲ್ಲ", "నాకు కన్నడ మాట్లాడడం రాదు", "मुझे तेलुगु बोलना नहीं आता", "హిందీ వద్దు", "ಹಿಂದಿನ ಬಿಲ್", "ಹಿಂದಿನ ವಾರ ಮಾತಾಡಿದ್ದೆ", "I can't speak Telugu", "don't speak Hindi"]


@pytest.mark.parametrize(("said", "want"), ASKS)
def test_a_language_with_the_in_as_a_word_of_its_own_is_asked_for(said: str, want: str) -> None:
    assert language_rule.requested(said) == want and asked_for(said) == want


@pytest.mark.parametrize("said", NO_ASK)
def test_a_language_that_is_only_named_or_refused_is_not_asked_for(said: str) -> None:
    assert language_rule.requested(said) is None and asked_for(said) is None


@pytest.mark.parametrize(("start", "said", "want"), [("kn", "Telugu ಅಲ್ಲಿ ಮಾತಾಡಿ", "te"), ("te", "Kannada లో మాట్లాడండి", "kn"), ("hi", "తెలుగు లో చెప్పండి", "te"), ("te", "हिंदी में बोलिए", "hi"), ("en", "Hindi ಅಲ್ಲಿ ಹೇಳಿ", "hi")])
@arun
async def test_asking_moves_the_call_both_ways_also_when_the_detector_heard_short_english(start: str, said: str, want: str) -> None:
    phone = Phone(start)
    assert await phone.turn(said, heard("en", "Telugu", 0.89)) == want
    assert phone.session.language_switches[-1]["why"] == "request"


@arun
async def test_asking_for_the_language_the_call_speaks_beats_a_late_switch_away_from_it() -> None:
    """jen-04 with a detector that is late twice: English was about to win in the very turn that asks for Telugu."""
    phone = Phone()
    phone.ear._wait_s = 0.0
    for said, detected in (("హలో, హౌ మచ్", heard("en", "how much is blouse cloth", 1.0)), ("వాట్ టైం డ్యూ యు క్లోజ్", heard("en", "what time do you close", 0.94))):
        assert await phone.turn(said, detected, delay=0.02) == "te"
        while phone.ear._tasks:
            await asyncio.wait(set(phone.ear._tasks))
    assert await phone.turn("Please speak in Telugu", None) == "te"
    assert await phone.turn("ధర ఎంత?", None) == "te"


# ---- "I will speak Telugu now" ---------------------------------------------------------------------------------------------------------------------

SAYS = [("సరే అండీ, ఇప్పుడు తెలుగులో మాట్లాడతాను.", "te"), ("జీ, Telugu లోనే మాట్లాడతాను.", "te"), ("నేను Kannada లో జవాబు ఇస్తాను.", "kn"), ("ಸರಿ ರೀ, ಕನ್ನಡದಲ್ಲೇ ಮಾತಾಡ್ತೀನಿ.", "kn"), ("ತೆಲುಗಿನಲ್ಲಿ ಮಾತನಾಡುತ್ತೇನೆ.", "te"),
        ("जी, अब हिंदी में बात करूँगी।", "hi"), ("ठीक है, तेलुगु में बोलूंगी।", "te"), ("Sure, I'll speak in Telugu.", "te"), ("Okay, let me switch to Hindi.", "hi"), ("I will continue in English.", "en")]
SAYS_NOT = ["మా owner గారు తెలుగులో మాట్లాడతారు.", "నేను తెలుగు మాట్లాడగలను.", "తెలుగులో మాట్లాడాలా?", "తెలుగులో మాట్లాడతాను, సరేనా?", "హిందీలో పుస్తకాల ధర అడిగి చెప్తాను.", "ಹಿಂದಿನ ಬಿಲ್ ಬಗ್ಗೆ ಕೇಳಿ ಹೇಳ್ತೀನಿ.", "I can speak Telugu and Hindi.",
            "The owner will call you in the evening.", "ధర owner గారిని అడిగి చెప్తాను."]


@pytest.mark.parametrize(("line", "want"), SAYS)
def test_our_sentence_that_announces_a_language_is_recognised(line: str, want: str) -> None:
    assert language_rule.announced(line) == want


@pytest.mark.parametrize("line", SAYS_NOT)
def test_a_sentence_that_announces_nothing_is_not(line: str) -> None:
    assert language_rule.announced(line) is None


def _talk(language: str) -> tuple[Talk, list[str]]:
    talk, moved = Talk(language), []

    def speaks(to: str, named: bool) -> bool:
        if named:
            moved.append(to)
        return named

    talk.llm.speaks_now = speaks
    return talk, moved


def test_the_call_follows_when_the_caller_named_that_language_in_words_we_do_not_know() -> None:
    talk, moved = _talk("kn")
    reply = "సరే అండీ, ఇప్పుడు తెలుగులో మాట్లాడతాను. " + NEWS
    assert talk.says("ತೆಲುಗು ಬರುತ್ತಾ ನಿಮಗೆ, ಅದೇ ಸುಲಭ ನನಗೆ", reply) == reply and moved == ["te"]


def test_an_announcement_nobody_asked_for_is_not_spoken_and_the_answer_is() -> None:
    talk, moved = _talk("hi")
    assert talk.says("दाम कितना है", "జీ, Telugu లోనే మాట్లాడతాను. " + NEWS) == NEWS and moved == [] and talk.llm.languages_unsaid == 1


def test_an_announcement_that_was_the_whole_reply_becomes_say_it_again_never_silence() -> None:
    talk, _ = _talk("hi")
    assert talk.says("दाम कितना है", "జీ, Telugu లోనే మాట్లాడతాను.") == apology.lines_of("hi")[0]


@pytest.mark.parametrize("reply", ["నాకు కన్నడ అర్థం అవుతుంది అండీ, కానీ ఇక్కడ తెలుగులోనే మాట్లాడతాను. పెళ్ళికి ఏ రకం చీర కావాలి అండీ?", "Rs. 900 అండీ. అది cotton. కొంచెం పెద్ద వాక్యం ఇది, అరవై అక్షరాలకన్నా ఎక్కువ ఉంటుంది కదా అండీ, అందుకే వెంటనే వెళ్తుంది."])
def test_a_reply_in_the_calls_language_is_spoken_letter_for_letter(reply: str) -> None:
    talk, moved = _talk("te")
    assert talk.says("ధర ఎంత", reply) == reply and moved == []


async def _reply_that_says(phone: Phone, language: str, named: bool, *, played: bool = True) -> tuple[bool, str]:
    s: Any = phone.session
    may: list[bool] = []

    async def once(text: str, tm: Any) -> None:
        may.append(s.reply_says(language, named))

    s._answer_once = once
    await s._answer("", SimpleNamespace(first_audio_at=1.0 if played else None, interrupted=False, spoken_text="x"))
    return may[0], str(s.language)


@arun
async def test_the_call_moves_after_the_reply_that_said_so() -> None:
    phone = Phone("kn")
    assert await _reply_that_says(phone, "te", True) == (True, "te")
    assert phone.session.language_switches == [{"from": "kn", "to": "te", "why": "reply_says"}] and phone.locked[-1] == "te"


@arun
async def test_the_call_stays_when_nobody_asked_or_nothing_was_played() -> None:
    phone = Phone()
    await phone.turn(TE, heard("te", TE, 0.9))
    assert await _reply_that_says(phone, "kn", False) == (False, "te")
    assert await _reply_that_says(phone, "kn", True, played=False) == (True, "te")


@arun
async def test_a_caller_heard_in_that_language_backs_it_without_naming_it() -> None:
    phone = Phone()
    await phone.turn("హలో", heard("kn", KN, 0.5))
    assert await _reply_that_says(phone, "kn", False) == (True, "kn")


def test_both_ways_of_calling_wire_it() -> None:
    root = Path(__file__).parents[1] / "app"
    for file, session in (("telephony/call_session.py", "session"), ("browser_voice/routes.py", "practice_session")):
        text = (root / file).read_text(encoding="utf-8")
        assert f"phone_llm.speaks_now = {session}.reply_says" in text and f"phone_llm.starts_in({session}.language)" in text
    assert PhoneLlm(None, "Shop", lambda: "te").speaks_now("kn", False) is False  # type: ignore[arg-type]
