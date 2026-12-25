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


# ---- the review of this part: when in doubt the call stays Telugu -----------------------------------------------------------------------------------

DIALECT = ["ఎర్ర సీరె బేకు మాకి ఎష్టు ఐతాది", "దుకాన్ యాడ ఉండాది సామీ", "కీమత్ సెప్పు సామీ", "మాకి బేకు సూపియ్యి", "కబ్ రావాల సామీ, దుకాన్ యాడ"]
WEAK_ONLY = ["సారీ కిత్నా రేటు సామీ", "ఆ బ్లూ కలర్ ఎష్టు", "కీమత్ కిత్నా", "బెలె ఎష్టు బేకు"]
DETECTOR = [None, ("en", 0.5), ("en", 0.84), ("te", 0.4), ("te", 0.9), ("kn", 0.5), ("kn", 0.7), ("kn", 0.95), ("hi", 0.95)]


@pytest.mark.parametrize("named", DETECTOR)
@pytest.mark.parametrize("line", DIALECT)
@arun
async def test_a_dialect_sentence_never_moves_the_call_whatever_the_detector_says(line: str, named: tuple[str, float] | None) -> None:
    phone = Phone()
    for _ in range(3):
        assert await phone.turn(line, None if named is None else heard(named[0], WORDS[named[0]], named[1])) == "te"


@pytest.mark.parametrize("named", [d for d in DETECTOR if d is None or d[0] in ("en", "te") or d[1] < 0.6])
@pytest.mark.parametrize("line", WEAK_ONLY)
@arun
async def test_weak_words_alone_never_move_the_call(line: str, named: tuple[str, float] | None) -> None:
    phone = Phone()
    for _ in range(3):
        assert await phone.turn(line, None if named is None else heard(named[0], WORDS[named[0]], named[1])) == "te"


HI_TE = "హలో, ముజు సూతీ సారీ చాహియే"
TV_TE = "ఇవత్తిన సుద్దీ బెంగళూరునొలి మళే జాస్తియాగిది"


@pytest.mark.parametrize("first", ["నాకు పట్టు చీర కావాలి", "ధర ఎంత", "మాకి ఎర్ర సీరె కావాల"])
@pytest.mark.parametrize("other", [(HI_TE, "en", "I want a cotton saree", 0.84), (TV_TE, "kn", TV, 0.95)])
@arun
async def test_one_turn_never_moves_a_call_whose_earlier_turn_was_telugu(first: str, other: tuple[str, str, str, float]) -> None:
    phone = Phone()
    assert await phone.turn(first, heard("en", "okay", 0.5)) == "te"
    assert await phone.turn(other[0], heard(*other[1:])) == "te"


@pytest.mark.parametrize("between", [("en", 0.5), ("kn", 0.5), None])
@pytest.mark.parametrize("other", [(HI_TE, "en", "I want a cotton saree", 0.84), (TV_TE, "kn", TV, 0.7)])
@arun
async def test_the_callers_telugu_between_two_turns_of_a_television_ends_the_count(other: tuple[str, str, str, float], between: tuple[str, float] | None) -> None:
    phone = Phone()
    await phone.turn("నాకు పట్టు చీర కావాలి", heard("en", "okay", 0.5))
    for telugu in ("ధర ఎంత", "ఎర్ర చీర ఉందా", "రేపు వస్తాను అండీ", "సరే, ఎన్ని గంటల వరకు ఉంటారు", "చీర ధర చెప్పండి"):
        assert await phone.turn(other[0], heard(*other[1:])) == "te"
        assert await phone.turn(telugu, None if between is None else heard(between[0], WORDS[between[0]], between[1])) == "te"


@arun
async def test_two_clear_telugu_words_give_way_only_to_a_second_very_sure_turn_and_never_after_the_callers_telugu() -> None:
    """jkn-07: the locked recogniser wrote a Kannada caller's second sentence in clean Telugu."""
    for first, before, sure, want in (("నమస్కార, నా నేం రవికుమార్", None, 0.96, "kn"), ("నమస్కార, నా నేం రవికుమార్", None, 0.75, "te"), ("నమస్కార, నా నేం రవికుమార్", "నాకు చీర ధర చెప్పండి", 0.96, "te")):
        phone = Phone()
        if before:
            await phone.turn(before, heard("en", "okay", 0.5))
        assert await phone.turn(first, heard("kn", "ನನ್ನ ಹೆಸರು", 0.82)) == "te"
        assert await phone.turn("నాకు చీర కావాల్సింది, వైతైన", heard("kn", WORDS["kn"], sure)) == want, (before, sure)


BACK = {"hi": ["नाकु चीर कावालि", "धर एंत अंडी", "रेपु वस्तानु", "एंत अंडी", "नाकु पट्टु"], "kn": ["ಚೀರ ಧರ ಎಂತ", "ರೇಪು ವಸ್ತಾನು", "ಮಾಕು ಚೀರಲು", "ಧರ ಎಂತ ಅಂಡಿ", "ಲೇದು ಅಂಡಿ"]}


@pytest.mark.parametrize("named", [None, ("en", 0.5), ("en", 0.8)])
@pytest.mark.parametrize("language", ["hi", "kn"])
@arun
async def test_a_telugu_caller_comes_back_within_two_turns_from_any_two_of_these(language: str, named: tuple[str, float] | None) -> None:
    lines = BACK[language]
    for one, two in zip(lines, [*lines[1:], lines[0]], strict=True):
        phone = Phone()
        assert await phone.turn(TV_TE if language == "kn" else HI_TE, heard(language, WORDS[language], 0.95)) == language
        for line in (one, two):
            await phone.turn(line, None if named is None else heard(named[0], "okay", named[1]))
        assert phone.session.language == "te", (one, two)


@pytest.mark.parametrize(("line", "language"), [("मुझे सूती साड़ी चाहिए", "hi"), ("दाम कितना है", "hi"), ("ठीक है जी", "hi"), ("ಬೆಲೆ ಎಷ್ಟು", "kn"), ("ನಾಲ್ಕು ಸೀರೆ ಬೇಕು", "kn"), ("ಸರಿ ರೀ", "kn")])
@arun
async def test_a_hindi_or_kannada_caller_stays_after_the_switch(line: str, language: str) -> None:
    phone = Phone()
    await phone.turn(HI_TE if language == "hi" else TV_TE, heard(language, WORDS[language], 0.95))
    for _ in range(3):
        assert await phone.turn(line, heard("en", "okay", 0.5)) == language


@pytest.mark.parametrize(("said", "want"), [
    ("I don't understand, please speak Telugu", "te"), ("I can't follow, Telugu please", "te"), ("I don't understand please speak Telugu", "te"), ("నాకు హిందీ రాదు తెలుగులో చెప్పండి", "te"),
    ("ಕನ್ನಡ ಗೊತ್ತಿಲ್ಲ ತೆಲುಗಲ್ಲಿ ಮಾತಾಡಿ", "te"), ("मुझे हिंदी नहीं आती तेलुगु में बोलिए", "te"), ("not English, Telugu please", "te"), ("Hindi వద్దు, Kannada లో మాట్లాడండి", "kn"), ("can't you speak Telugu?", "te"),
    ("I don't know Telugu, English please", "en"), ("హిందీ మాట్లాడొద్దు తెలుగులో మాట్లాడండి", "te"), ("English vaddu Telugu", "te"), ("అర్థం కాలేదు, తెలుగులో మాట్లాడండి", "te"),
])
def test_only_the_language_refused_is_left_out(said: str, want: str) -> None:
    assert language_rule.requested(said) == want and asked_for(said) == want


@pytest.mark.parametrize("said", ["హిందీ రాదు కన్నడ చీరలు ఉన్నాయా", "ఇంగ్లీష్ రాదు అండీ, కన్నడ పుస్తకాలు ఉన్నాయా", "I don't know English, any Kannada books?", "ಇಂಗ್ಲಿಷ್ ಬರಲ್ಲ ಹಿಂದಿ ಪುಸ್ತಕ ಇದೆಯಾ", "मुझे अंग्रेजी नहीं आती हिंदी किताब है क्या"])
def test_a_refusal_and_an_item_named_after_another_language_is_no_request(said: str) -> None:
    assert language_rule.requested(said) is None and asked_for(said) is None


@pytest.mark.parametrize(("said", "want"), [
    ("హిందీ అర్థం కావట్లేదు తెలుగులో మాట్లాడండి", "te"), ("I don't want Hindi, speak Telugu", "te"), ("ఎందుకు హిందీలో మాట్లాడుతున్నారు తెలుగులో మాట్లాడండి", "te"), ("why are you speaking Hindi, speak Telugu", "te"),
    ("ಹಿಂದಿ ಅರ್ಥ ಆಗ್ತಿಲ್ಲ ಕನ್ನಡದಲ್ಲಿ ಮಾತಾಡಿ", "kn"), ("ಯಾಕೆ ತೆಲುಗಲ್ಲಿ ಮಾತಾಡ್ತಿದ್ದೀರಾ ಕನ್ನಡದಲ್ಲಿ ಮಾತಾಡಿ", "kn"), ("ಯಾಕೆ ಹಿಂದಿಯಲ್ಲಿ ಮಾತಾಡ್ತಿದ್ದೀರಾ ತೆಲುಗಲ್ಲಿ ಮಾತಾಡಿ", "te"),
    ("तेलुगु समझ नहीं आ रही हिंदी में बोलिए", "hi"), ("तेलुगु में क्यों बात कर रहे हैं, हिंदी में बात कीजिए", "hi"), ("हिंदी में क्यों बोल रहे हो तेलुगु में बोलो", "te"),
    ("హిందీ రాదు కన్నడ మాట్లాడండి", "kn"), ("speak in Telugu, why Hindi", "te"),
])
def test_the_language_directly_at_speak_wins(said: str, want: str) -> None:
    assert language_rule.requested(said) == want and asked_for(said) == want


@pytest.mark.parametrize("said", ["speak Hindi or Telugu", "హిందీ తెలుగులో మాట్లాడండి", "తెలుగు లేదా కన్నడలో మాట్లాడండి", "తెలుగులో మాట్లాడతారా హిందీలో మాట్లాడతారా"])
def test_two_languages_side_by_side_are_no_clear_request(said: str) -> None:
    assert language_rule.requested(said) is None and asked_for(said) is None


@arun
async def test_three_clear_telugu_words_hold_also_after_a_sure_kannada_turn_two_do_not() -> None:
    for said, want in (("నాకు పట్టు చీర కావాలి", "te"), ("నాకు చీర కావాల్సింది", "kn")):
        phone = Phone()
        await phone.turn("నమస్కార, నా నేం రవికుమార్", heard("kn", "ನನ್ನ ಹೆಸರು", 0.82))
        assert await phone.turn(said, heard("kn", WORDS["kn"], 0.96)) == want, said


@pytest.mark.parametrize("word", ["సామీ", "ఏడ"])
@arun
async def test_words_that_kannada_callers_say_too_decide_nothing(word: str) -> None:
    phone = Phone()
    for _ in range(2):
        await phone.turn(f"రేష్మె {word}", heard("kn", WORDS["kn"], 0.75))
    assert phone.session.language == "kn"
    phone = Phone()
    for _ in range(3):
        assert await phone.turn(f"{word} {word}", heard("kn", WORDS["kn"], 0.5)) == "te"


@arun
async def test_two_turns_with_two_strong_telugu_words_come_home_against_a_sure_detector() -> None:
    for language, first, lines in (("kn", TV_TE, ["ನೇನು ರೇಪು ಬರ್ತಾ", "ಚೀರಲು ಚೂಪಿಂಚು"]), ("hi", HI_TE, ["नाकु चीर कावालि", "रेपु वस्तानु"])):
        phone = Phone()
        assert await phone.turn(first, heard(language, WORDS[language], 0.95)) == language
        assert await phone.turn(lines[0], heard(language, WORDS[language], 0.95)) == language
        assert await phone.turn(lines[1], heard(language, WORDS[language], 0.95)) == "te"
        phone = Phone()
        await phone.turn(first, heard(language, WORDS[language], 0.95))
        for line in (lines[0], WORDS[language], lines[1]):   # (never two in a row)
            assert await phone.turn(line, heard(language, WORDS[language], 0.95)) == language


@arun
async def test_two_clear_telugu_words_hold_against_a_sure_english_detector() -> None:
    phone = Phone()
    for _ in range(3):
        assert await phone.turn("నాకు పట్టు చీర కావాలి", heard("en", WORDS["en"], 0.95)) == "te"


@pytest.mark.parametrize("said", ["కన్నడ చీరలు", "Hindi books", "ಕನ್ನಡ ಪುಸ್ತಕ", "हिंदी किताब", "Tamil saree", "Hindi song please"])
def test_an_item_named_after_a_language_asks_for_no_language(said: str) -> None:
    assert language_rule.requested(said) is None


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
            "The owner will call you in the evening.", "మేము తెలుగు, కన్నడలో మాట్లాడతాం.", "హిందీలో పేరు చెప్తాను.", "We will speak Telugu and Kannada.", "I will reply to the Hindi teacher.", "ನಾವು ತೆಲುಗು ಮತ್ತು ಕನ್ನಡದಲ್ಲಿ ಮಾತಾಡ್ತೀವಿ.", "ధర owner గారిని అడిగి చెప్తాను."]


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


@pytest.mark.parametrize(("reply", "want"), [
    ("తెలుగులో మాట్లాడతాను, ధర 15,000 రూపాయలు అండీ.", "ధర 15,000 రూపాయలు అండీ."),
    ("సరే అండీ, ఇప్పుడు తెలుగులో మాట్లాడతాను, ధర 900 అండీ. ఏ రంగు కావాలి?", "సరే అండీ, ధర 900 అండీ. ఏ రంగు కావాలి?"),
    ("I'll speak Telugu now and the price is Rs 900.", "the price is Rs 900."),
    ("ఆదివారం సెలవు అండీ, ఇక్కడ తెలుగులోనే మాట్లాడతాను.", "ఆదివారం సెలవు అండీ."),
    ("తెలుగులో మాట్లాడతాను ధర 900 అండీ.", "ధర 900 అండీ."),
    ("పట్టు చీర 900 రూపాయలు తెలుగులో చెప్తాను.", "పట్టు చీర 900 రూపాయలు."),
    ("సరే అండీ, పట్టు చీర 900 రూపాయలు తెలుగులో చెప్తాను.", "సరే అండీ, పట్టు చీర 900 రూపాయలు."),
    ("పట్టు చీర తొమ్మిది వందలు ఇప్పుడు తెలుగులో చెప్తాను.", "పట్టు చీర తొమ్మిది వందలు."),
])
def test_only_the_clause_goes_and_the_price_behind_it_is_spoken(reply: str, want: str) -> None:
    talk, moved = _talk("hi")
    assert talk.says("दाम कितना है", reply) == want and moved == []


NOTES = [owner_note.with_language("", "Hindi").strip(), owner_note.MARK + " Ask how [the family] is. Write nothing about it.]", "[THE CALL’S LANGUAGE. The call is in Hindi", "[the call's language: Hindi]"]


@pytest.mark.parametrize("note", NOTES)
@pytest.mark.parametrize("switched", [False, True])
def test_a_note_for_the_model_is_never_spoken(note: str, switched: bool) -> None:
    talk = Talk("hi")
    talk.llm.starts_in("te" if switched else "hi")
    talk.llm._switched = switched
    answer = "यह साड़ी 900 रुपये की है।"
    assert talk.says("दाम कितना है", f"{answer} {note}") == answer
    if note.endswith("]"):
        assert talk.says("दाम कितना है", f"{note} {answer}") == answer
        assert talk.says("ठीक है", f"{note}\n{answer}").startswith(answer)
        assert "[" not in talk.says("आप कौन हैं, मशीन?", f"{note} {answer}")
    said = talk.says("दाम कितना है", note)
    assert said == apology.lines_of("hi")[0], "nothing else was said: never silence, never the note"


def test_other_brackets_and_the_end_mark_are_as_before() -> None:
    talk = Talk("te")
    assert talk.says("ధర ఎంత", "ధర 900 అండీ [ఆఫర్] ఉంది.") == "ధర 900 అండీ [ఆఫర్] ఉంది."
    talk.says("వద్దు, ఇంకేమీ లేదు, bye", "సరే అండీ, bye. [END]")
    assert "end" in talk.events


def test_the_end_of_call_counts_show_the_note_and_replies_in_other_letters() -> None:
    talk = Talk("te")
    talk.llm.starts_in("te")
    talk.says("ధర ఎంత", "ధర 900 అండీ.")
    talk.says("ధర ఎంత", "ಬೆಲೆ 900 ರೂಪಾಯಿ ಇದೆ.")
    assert talk.llm.counts() == "replies=2 language_note=0 other_script=1 other_script_after_switch=0 unsaid=0 notes_cut=0 thoughts_cut=0"
    talk.language = "hi"
    talk.says("दाम कितना है", "यह 900 रुपये की है।")
    talk.says("दाम कितना है", "ధర 900 అండీ, ఆదివారం సెలవు.")
    talk.says("दाम कितना है", "तेलుగు".replace("ుగు", "ुगु") + " " + NOTES[0])
    assert talk.llm.counts() == "replies=5 language_note=3 other_script=2 other_script_after_switch=1 unsaid=0 notes_cut=1 thoughts_cut=0"


def test_say_it_again_is_said_once_in_a_call() -> None:
    talk, _ = _talk("hi")
    said = [talk.says("दाम कितना है", "జీ, Telugu లోనే మాట్లాడతాను.") for _ in range(3)]
    assert said == [apology.lines_of("hi")[0], persona.ANYTHING_ELSE["hi"], ""], "then the quiet check speaks"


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


# ---- 25 Dec 2026, gate D on f0d6d94a: the locked recogniser TRANSLATES an English caller's sentences (jen-02) ------------------------------------------

JEN_02 = [("హాయ్, నేను అటు మొన్న రోజు షాప్ కి వెళ్ళవచ్చు.", "Hi, can I come to the shop tomorrow morning", 0.98), ("ఓకే.", "okay", 0.99), ("ప్రైస్ ఏంటి అంటే?", "What would the price be", 0.99)]


@pytest.mark.parametrize("late", [False, True])
@arun
async def test_an_english_caller_whose_sentences_were_translated_into_telugu_gets_english(late: bool) -> None:
    phone = Phone()
    phone.ear._wait_s = 0.0 if late else 0.3
    after = []
    for own, said, sure in [*JEN_02, ("Nothing else, thanks.", "Nothing else, thanks", 0.99)]:
        after.append(await phone.turn(own, heard("en", said, sure), delay=0.02 if late else 0.0))
        while phone.ear._tasks:
            await asyncio.wait(set(phone.ear._tasks))
    assert after == (["te", "te", "te", "en"] if late else ["te", "te", "en", "en"])
    assert [s["why"] for s in phone.session.language_switches] == ["heard_turns"]


@arun
async def test_one_translated_english_sentence_alone_never_switches() -> None:
    phone = Phone()
    for own, said, sure in (JEN_02[0], JEN_02[1], ("థాంక్స్ బాయ్", "Thanks, bye", 0.91)):
        assert await phone.turn(own, heard("en", said, sure)) == "te"


@pytest.mark.parametrize(("own", "said", "sure"), [
    (JEN_02[2][0], JEN_02[2][1], 0.96),                                        # not sure enough
    (JEN_02[2][0], "What is the price", 0.99),                                 # four words
    (JEN_02[2][0], "what is the price entha cheppandi please", 0.99),          # Telugu words in what the detector wrote
    (JEN_02[2][0], "what is the price అంటే ఎంత please", 0.99),
    ("మాకి ప్రైస్ సెప్పు", JEN_02[2][1], 0.99),                                    # dialect
    ("నాకు పట్టు చీర కావాలి", JEN_02[0][1], 0.99),                                # three clear words and more
    ("షాప్ టైమింగ్ ఏంటి అండీ", "shop timing enti andi", 0.99), ("ప్రైస్ ఎంత అండీ", "price entha andi", 0.99),
    ("ధర ఎంత", JEN_02[2][1], 0.99), ("దాని ధర ఏంటి", JEN_02[2][1], 0.99), ("నేను రేపు వస్తాను", JEN_02[0][1], 0.99), ("మైసూర్ సిల్క్ ఉందా అండీ", JEN_02[0][1], 0.99),   # an everyday shop word: or politeness: the caller's own Telugu
])
@arun
async def test_telugu_with_english_words_still_holds_the_call(own: str, said: str, sure: float) -> None:
    phone = Phone()
    for _ in range(4):
        assert await phone.turn(own, heard("en", said, sure)) == "te"


@arun
async def test_after_surely_heard_telugu_the_callers_telugu_words_hold_against_sure_english() -> None:
    phone = Phone()
    assert await phone.turn("నాకు పట్టు చీర కావాలి", heard("te", WORDS["te"], 0.9)) == "te"
    for own, said, sure in (JEN_02[0], JEN_02[2], JEN_02[0]):
        assert await phone.turn(own, heard("en", said, sure)) == "te"


@pytest.mark.parametrize("language", ["kn", "hi"])
@arun
async def test_kannada_and_hindi_have_no_such_exception_border_telugu_is_heard_as_those(language: str) -> None:
    phone = Phone()
    for _ in range(3):
        assert await phone.turn("ఆ చీర బేకు, ఎరుపు రంగులో", heard(language, WORDS[language], 0.98)) == "te"


@pytest.mark.parametrize("first", ["మాకి సీరె కావాల", "నాకు పట్టు చీర కావాలి", "ధర ఎంత అండీ"])
@pytest.mark.parametrize("named", [None, ("en", 0.5), ("te", 0.4)])
@arun
async def test_the_callers_earlier_clear_telugu_is_remembered_also_when_the_detector_missed_it(first: str, named: tuple[str, float] | None) -> None:
    phone = Phone()
    await phone.turn(first, None if named is None else heard(named[0], WORDS[named[0]], named[1]))
    for _ in range(3):
        assert await phone.turn("షాప్ ఎప్పుడు ఓపెన్ అది", heard("en", JEN_02[0][1], 0.97)) == "te"


@pytest.mark.parametrize(("language", "own"), [("kn", "ಬೆಲೆ ಎಷ್ಟು"), ("kn", "ರೇಷ್ಮೆ ಸೀರೆ"), ("kn", "ಶಾಪ್ ಎಲ್ಲಿ ಇದೆ"), ("hi", "साड़ी चाहिए"), ("hi", "लाल रंग"), ("hi", "दुकान कब खुलेगी जी")])
@arun
async def test_a_kannada_or_hindi_line_has_no_such_exception(language: str, own: str) -> None:
    phone = Phone(language)
    for _ in range(4):
        assert await phone.turn(own, heard("en", JEN_02[0][1], 0.97)) == language


# ---- 25 Dec 2026, gate D on c1d7d12d: short callers (jkn-11, jhi-10) -----------------------------------------------------------------------------------

@pytest.mark.parametrize("late", [False, True])
@pytest.mark.parametrize(("own", "said", "sure"), [
    ("సార్ ఆరు గంటెకి బరబహుదా?", "ಸಾರ್, ಆರು ಗಂಟೆಗೆ ಬರಬಹುದಾ", 0.83), ("రేష్మె తోరిస్తీరా", "ಸೀರೆ ತೋರಿಸ್ತೀರಾ", 0.9), ("సండే ఇరుత్తా", "ಭಾನುವಾರ ಇರುತ್ತಾ", 0.85), ("బ్లౌస్ మాడ్తీరా", "ಹೊಲಿಗೆ ಮಾಡ್ತೀರಾ", 0.88),
    ("సండే ఇరుత్తా", "ಭಾನುವಾರ ಅಂಗಡಿ", 0.0)])
@arun
async def test_a_short_kannada_question_with_a_kannada_only_form_is_understood_at_once(own: str, said: str, sure: float, late: bool) -> None:
    phone = Phone()
    phone.ear._wait_s = 0.0 if late else 0.3
    for line, detected in ((own, heard("kn", said, sure)), ("ఓకే", heard("en", "okay", 0.5)), ("సరి బాయ్", heard("en", "bye", 0.4))):
        await phone.turn(line, detected, delay=0.02 if late else 0.0)
        while phone.ear._tasks:
            await asyncio.wait(set(phone.ear._tasks))
    assert phone.session.language == ("kn" if sure >= 0.8 else "te")


@pytest.mark.parametrize(("own", "said", "sure"), [
    ("సార్ ఆరు గంటెకి బరబహుదా?", "ಆರು ಗಂಟೆಗೆ ಬರಬಹುದಾ", 0.79),                                                   # not sure enough
    ("సీరె బేకు", "ಸೀರೆ ಬೇಕು", 0.95), ("సీరె ఎష్టు", "ಸೀರೆ ಎಷ್ಟು", 0.95), ("ధర హేళి", "ಬೆಲೆ ಹೇಳಿ", 0.95), ("రేటు ఇదేయా", "ರೇಟು ಇದೆಯಾ", 0.95),   # border Telugu says these too
    ("సార్ ఆరు గంటలకి రావచ్చా", "ಆರು ಗಂಟೆಗೆ ಬರಬಹುದಾ", 0.95), ("చీర ఉందా", "ಸೀರೆ ಇರುತ್ತಾ", 0.95), ("మాకి సూపిస్తారా", "ಸೀರೆ ತೋರಿಸ್ತೀರಾ", 0.95), ("అవును", "ಗಂಟೆಗೆ ಬರಬಹುದಾ", 0.95), ("సరే బై", "ಗಂಟೆಗೆ ಬರಬಹುದಾ", 0.95), ("ఓకే", "ಗಂಟೆಗೆ ಬರಬಹುದಾ", 0.95), ("ఆ బ్లూ కలర్ ఎష్టు", "ಗಂಟೆಗೆ ಬರಬಹುದಾ", 0.95),   # the call's own words are Telugu
])
@arun
async def test_two_words_without_a_kannada_only_form_or_beside_telugu_never_move_a_call_alone(own: str, said: str, sure: float) -> None:
    assert await Phone().turn(own, heard("kn", said, sure)) == "te"


@arun
async def test_a_short_kannada_line_never_moves_a_call_after_the_callers_telugu() -> None:
    for before, named in (("నాకు పట్టు చీర కావాలి", ("en", 0.5)), ("మైసూర్ సిల్క్", ("te", 0.9))):
        phone = Phone()
        await phone.turn(before, heard(named[0], WORDS[named[0]], named[1]))
        assert await phone.turn("సార్ గంటెకి బరబహుదా?", heard("kn", "ಗಂಟೆಗೆ ಬರಬಹುದಾ", 0.95)) == "te", before


@pytest.mark.parametrize("sure", [0.67, 0.9, 0.96, 0.99])
@pytest.mark.parametrize("own", ["మేడం ఛే బజే ఆ సక్తి హూ.", "నమస్తే, క్యా మ్యా కల్ శాం ఆ సక్తి హూం?", "సిల్క్ సారీ చాహియే హై", "ముఝే సూతీ సారీ చాహియే"])
@arun
async def test_clear_hindi_in_the_calls_letters_is_hindi_however_sure_the_detector_is_of_english(own: str, sure: float) -> None:
    assert await Phone().turn(own, heard("en", WORDS["en"], sure)) == "hi"


@arun
async def test_hindi_named_english_never_opens_an_english_run() -> None:
    phone = Phone()
    await phone.turn("నాకు పట్టు చీర కావాలి", heard("en", "okay", 0.5))   # (the caller has spoken Telugu: one Hindi turn alone moves nothing)
    assert await phone.turn("ఛే బజే ఆ సక్తి హూ", heard("en", WORDS["en"], 0.96)) == "te"
    assert phone.ear._run_in == "hi"
    assert await phone.turn("ప్రైస్ ఏంటి", heard("en", "What would the price be", 0.99)) == "te", "one English turn, not two"


@pytest.mark.parametrize("own", ["బజే రావచ్చా", "క్యా ప్రైస్", "హూ ఈజ్ దిస్", "దుర్గా సక్తి శారీస్", "హిందీ సక్తి హై అండీ", "సక్తి హై స్కూల్ దగ్గర", "దుర్గా సక్తి హై", "కర్తా హై స్కూల్ పక్కన", "మిల్తా హై టెక్ సిటీ", "కర్తా హై వే పక్కన", "నాకు క్యా సక్తి హూ కావాలి"])
@arun
async def test_one_hindi_looking_word_or_one_beside_telugu_is_no_hindi(own: str) -> None:
    phone = Phone()
    await phone.turn(own, heard("en", WORDS["en"], 0.96))
    assert phone.session.language == "te" and phone.ear._run_in != "hi"


JKN_13 = ("హలో, రెండు మీటర్ బ్లౌజ్ బట్ట ఎంత అవుతుంది?", "ಹಲೋ, ಎರಡು ಮೀಟರ್ ಬ್ಲೌಸ್ ಬಟ್ಟೆ ಎಷ್ಟಾಗುತ್ತೆ")


async def _late_or_not(phone: Phone, own: str, detected: Any, late: bool) -> str:
    phone.ear._wait_s = 0.0 if late else 0.3
    language = await phone.turn(own, detected, delay=0.02 if late else 0.0)
    while phone.ear._tasks:
        await asyncio.wait(set(phone.ear._tasks))
    return language


@pytest.mark.parametrize("late", [False, True])
@arun
async def test_a_kannada_sentence_translated_into_clean_telugu_holds_the_call_known_limit(late: bool) -> None:
    """jkn-13: nothing in the call's own words tells it from a Telugu caller beside a Kannada television. Counting it as one Kannada turn moved scripted Telugu calls whose first two turns had such a television."""
    phone = Phone()
    assert await _late_or_not(phone, JKN_13[0], heard("kn", JKN_13[1], 0.92), late) == "te"
    assert phone.ear._run == []
    assert await _late_or_not(phone, "రవి కుమార్ అండ్ లక్ష్మి పేరు మీద బుక్ చేయండి", heard("kn", TV_WEATHER, 0.95), late) == "te"
    assert await _late_or_not(phone, "ఓకే", None, late) == "te"


# the review of 321ed6d9: a television or a second person beside the caller's clear Telugu
TV_WEATHER = "ನಾಳೆ ಬೆಂಗಳೂರಿನಲ್ಲಿ ಮಳೆ ಬರುತ್ತೆ"
FIRST_LINES = ["నాకు పట్టు చీర కావాలి అండీ", "నమస్కారం అండీ, రేపు షాప్ ఉంటుందా", "మీరు ఎప్పుడు తెరుస్తారు అండీ", "ధర ఎంత అండీ", "షాప్ ఎక్కడ ఉంది", "నేను రేపు వస్తాను అండీ, ఎన్ని గంటలకి రావాలి", "సండే షాప్ ఉంటుందా అండీ"]


@pytest.mark.parametrize("late", [False, True])
@pytest.mark.parametrize("said", [TV_WEATHER, JKN_13[1]])
@pytest.mark.parametrize("own", FIRST_LINES)
@arun
async def test_a_television_in_the_first_turn_never_moves_a_caller_who_speaks_telugu(own: str, said: str, late: bool) -> None:
    phone = Phone()
    for line in (own, "మాకి ఎర్ర సీరె కావాల", own):   # (the television speaks in every turn)
        assert await _late_or_not(phone, line, heard("kn", said, 0.95), late) == "te"


@pytest.mark.parametrize("now", [None, ("en", 0.5)])
@pytest.mark.parametrize("second", ["మాకి ఎర్ర సీరె కావాల", "నాకు పట్టు చీర కావాలి అండీ"])
@pytest.mark.parametrize(("first", "said"), [("రెండు మీటర్ బట్ట ఎంత అవుతుంది", TV_WEATHER), ("సండే షాప్", "ಭಾನುವಾರ ಅಂಗಡಿ ತೆರೆದಿರುತ್ತಾ ಹೇಳಿ"), ("ముజు సూతీ సారీ చాహియే", "")])
@arun
async def test_a_late_switch_is_dropped_when_the_caller_now_speaks_clear_telugu(first: str, said: str, second: str, now: tuple[str, float] | None) -> None:
    phone = Phone()
    assert await _late_or_not(phone, first, heard("kn", said, 0.93) if said else heard("en", WORDS["en"], 0.95), True) == "te"
    assert await phone.turn(second, None if now is None else heard(now[0], "okay", now[1])) == "te"
    assert phone.ear._heard_switches == 0
    assert await phone.turn("ఓకే", None) == "te"


@arun
async def test_a_late_request_for_a_language_still_works_beside_clear_telugu() -> None:
    phone = Phone()
    assert await _late_or_not(phone, "కనడదల్లి మాతాడి", heard("kn", "ಕನ್ನಡದಲ್ಲಿ ಮಾತಾಡಿ", 0.93), True) == "te"
    assert await phone.turn("నాకు పట్టు చీర కావాలి అండీ", None) == "kn"


@pytest.mark.parametrize(("own", "said"), [
    ("గద్వాల్ చీరలుంటాయా", "ಗದ್ವಾಲ್ ಸೀರೆ ಇರುತ್ತಾ"), ("ఉప్పాడ దొరుకుతాయా", "ಉಪ್ಪಾಡ ಸಿಗುತ್ತಾ ಇಲ್ಲಿ"), ("ఎన్నింటికి తీస్తారు", "ಯಾವಾಗ ತೆರೆಯುತ್ತೆ"), ("షాప్ తెరిచుంటారా", "ಅಂಗಡಿ ಇರುತ್ತಾ"), ("వచ్చేదా", "ನಾವು ಬರಬಹುದಾ"), ("బాగున్నారా", "ಹೇಗಿದ್ದೀರಾ ಬರ್ತೀನಿ"),
    ("బ్లౌజ్ రేట్", "ಗಂಟೆಗೆ ಬರಬಹುದಾ"), ("రవి కుమార్", "ಗಂಟೆಗೆ ಬರಬಹುದಾ"),
    ("బహుదా కాలనీ", "ಬಹುದಾ ಕಾಲೋನಿ"), ("హలో బహుదా నది", "ಹಲೋ ಬಹುದಾ ನದಿ"), ("కాలనీ బహుదా", "ಕಾಲೋನಿ ಬಹುದಾ")])
@arun
async def test_a_kannada_only_form_that_only_the_detector_wrote_is_not_enough(own: str, said: str) -> None:
    assert await Phone().turn(own, heard("kn", said, 0.92)) == "te"


@pytest.mark.parametrize(("own", "said", "want"), [("సారీ చాహియే", "साड़ी चाहिए", "hi"), ("బ్లౌజ్ రేట్", "साड़ी चाहिए", "te")])
@arun
async def test_the_same_for_two_hindi_words(own: str, said: str, want: str) -> None:
    assert await Phone().turn(own, heard("hi", said, 0.9)) == want


# ---- a turn in another language before any switch (final5, jhi-10) ---------------------------------------------------------------------------------

@pytest.mark.parametrize("said", ["मैडम, छह बजे आ सकती हूँ", "ಮೇಡಂ, ಆರು ಗಂಟೆಗೆ ಬರಬಹುದಾ"])
def test_a_turn_in_another_language_before_a_switch_is_answered_not_talked_about(said: str) -> None:
    """The call still stood on Telugu, the model wrote "I have understood your message. I am answering in Hindi." No switch, so it had no note at all."""
    talk = _Asked("te")
    talk.llm.starts_in("te")
    talk.says(said, NEWS)
    system, content = talk.shown[-1]
    assert system == "S" and content == owner_note.answer_only(said) and owner_note.caller_text(content) == said
    assert not any(name in content for name in persona.LANGUAGE_NAMES.values()), "the note names no language: it moves no call"
    assert talk.llm.language_notes == 0 and owner_note.LANGUAGE_MARK not in str(talk.history)
    assert talk.says(said, owner_note.answer_only("").strip() + " " + NEWS) == NEWS, "repeated by the model, it is not spoken"


@pytest.mark.parametrize("said", ["आपको हिंदी आती है क्या", "क्या आप हिंदी समझती हैं", "आप कौन सी भाषा बोलती हैं", "ನಿಮಗೆ ಕನ್ನಡ ಬರುತ್ತಾ", "உங்களுக்கு தமிழ் தெரியுமா", "आपको समझ में आया क्या", "ನಾನು ಹೇಳಿದ್ದು ಅರ್ಥ ಆಯ್ತಾ",
                                  "ನೀವು ಯಾವ ಭಾಷೆ ಮಾತಾಡ್ತೀರಾ", "நீங்க என்ன மொழி பேசுவீங்க", "நான் சொன்னது புரியுதா", "ഞാൻ പറഞ്ഞത് മനസ്സിലായോ", "तुम्हाला माझं बोलणं समजलं का", "kya aap meri baat samajh rahe ho"])
def test_who_asks_about_the_language_or_being_understood_gets_no_such_note(said: str) -> None:
    """(review) The note would forbid the very answer they asked for."""
    talk = _Asked("te")
    talk.llm.starts_in("te")
    talk.says(said, NEWS)
    assert talk.shown == [("S", said)]


def test_the_other_recogniser_heard_them_ask_about_the_language() -> None:
    talk = _Asked("te")
    talk.llm.starts_in("te")
    talk.llm.also_heard = lambda: ("Do you speak Hindi",)
    talk.says("आपको ये आती है क्या", NEWS)
    assert talk.shown == [("S", "आपको ये आती है क्या")]


@pytest.mark.parametrize("said", ["मेरी माँ बेहोश हो गई है", "ठीक है फिर मिलते हैं"])
def test_the_note_asks_for_an_answer_only_when_something_was_asked(said: str) -> None:
    talk = _Asked("te")
    talk.llm.starts_in("te")
    talk.says(said, NEWS)
    assert "If they asked something, begin with the answer." in talk.shown[-1][1]


def test_a_telugu_caller_and_a_short_or_english_turn_get_no_such_note() -> None:
    from tests.test_call_language_signs import _telugu_calls

    lines = [line for call in _telugu_calls() for line in call] + ["ओके", "ಸರಿ ರೀ", "What is the price of this saree", "price enta andi"]
    assert len(lines) > 100
    for line in lines:
        talk = _Asked("te")
        talk.llm.starts_in("te")
        talk.says(line, NEWS)
        assert all(content == line for _, content in talk.shown), line


def test_the_other_spelling_of_madam_in_hindi_is_a_word_of_address_too() -> None:
    from app.agents.register import address

    assert address.clean("मेडम, आप शाम 6 बजे आ सकती हैं?", address.CALL_TITLES_TE) == "आप शाम 6 बजे आ सकती हैं?"
