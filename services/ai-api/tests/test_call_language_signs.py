"""Hindi and Kannada words written in the call's letters (24 Dec 2026, app/telephony/language_signs.py): a caller the detector takes for English is still understood, and a Telugu caller is never moved."""
# ruff: noqa: E501
from __future__ import annotations

import ast
import asyncio
import importlib.util
import re
import sys
from pathlib import Path
from typing import Any

import pytest

from app.telephony.language_ear import sign_of
from app.telephony.language_signs import TABLE, fold
from tests.test_call_language_ear import TE, TE2, Phone, arun, heard

ROOT = Path(__file__).resolve().parents[3]
JHI = "హలో, ముజు సూతీ సారీ చాహియే."   # what the Telugu-locked recogniser wrote for "हैलो, मुझे सूती साड़ी चाहिए" (a synthetic voice, 24 Dec 2026)


def _scripts() -> Any:
    sys.path.insert(0, str(ROOT / "scripts"))
    try:
        spec = importlib.util.spec_from_file_location("call_language_phone", ROOT / "scripts" / "call_language_phone.py")
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        sys.modules["call_language_phone"] = module
        spec.loader.exec_module(module)
        return module
    finally:
        sys.path.pop(0)


def _telugu_calls() -> list[list[str]]:
    """Every scripted call of a Telugu caller, as one list of turns (a television line in the letters the recogniser writes; the turns in another script left out)."""
    m = _scripts()
    every = [[t.text for t in c.turns] for c in m.calls() if c.language == "te"] + m.FRESH["te"] + [v for k, v in (m.EXTRA | m.JOINT).items() if k.startswith(("rte", "jte"))]
    lines = [[in_telugu_letters(t.removeprefix("@TV:")) if t.startswith("@TV:") else t.replace(" | ", " ") for t in call] for call in every]
    return [[t for t in call if re.search(r"[\u0c00-\u0c7f]", t)] for call in lines]


# ---- the call of the finding ---------------------------------------------------------------------------------------------------------------------

@arun
async def test_a_hindi_caller_with_one_short_sentence_heard_as_english_is_understood() -> None:
    phone = Phone()
    assert await phone.turn(JHI, heard("en", "I want a cotton saree", 0.84)) == "hi"
    assert phone.session.language_switches == [{"from": "te", "to": "hi", "why": "words_one"}]


@arun
async def test_the_same_with_a_late_detector_switches_at_the_next_turn() -> None:
    phone = Phone()
    phone.ear._wait_s = 0.0
    assert await phone.turn(JHI, heard("en", "I want a cotton saree", 0.84), delay=0.05) == "te"
    while phone.ear._tasks:
        await asyncio.wait(set(phone.ear._tasks))
    assert await phone.turn("ఓకే", heard("en", "okay", 0.5)) == "hi"


# ---- how much a word counts -------------------------------------------------------------------------------------------------------------------------

@arun
async def test_one_strong_word_is_one_piece_of_evidence_two_turns_switch() -> None:
    phone = Phone()
    assert await phone.turn("లాల్ రంగ్ మే చాహియే", heard("en", "red", 0.5)) == "te", "one strong word alone: not yet"
    assert await phone.turn("దామ్ కితనా", heard("en", "price", 0.5)) == "hi"
    assert phone.session.language_switches[-1]["why"] == "words_turns"


@arun
async def test_one_strong_word_and_a_turn_the_detector_was_sure_of_switch() -> None:
    phone = Phone()
    assert await phone.turn("రాజు గారి దగ్గర", heard("hi", "मुझे साड़ी चाहिए", 0.7)) == "te"
    assert await phone.turn("కీమత్ కితనీ పడెగీ", heard("en", "price", 0.4)) == "hi"


@arun
async def test_a_weak_word_alone_counts_only_when_the_detector_heard_something_else() -> None:
    assert sign_of("బేకు", "te") == ("kn", 0, 1)
    for named, after in ((heard("te", "బేకు", 0.5), "te"), (heard("en", "baker", 0.4), "te"), (None, "te"), (heard("kn", "ಬೇಕು ಸೀರೆ", 0.5), "te")):   # (24 Dec review: weak words alone never move a call)
        phone = Phone()
        await phone.turn("హత్తి సీరె బేకు", named)
        assert await phone.turn("కెంపు సీరె బేకు", named) == after


@arun
async def test_the_detector_sure_of_telugu_wins_over_the_words() -> None:
    phone = Phone()
    for _ in range(3):
        assert await phone.turn(JHI, heard("te", TE, 0.9)) == "te"


@arun
async def test_after_a_telugu_turn_one_sentence_alone_never_switches() -> None:
    """A television or another person in the middle of a Telugu call: the words of the first turn are the caller's own."""
    phone = Phone()
    assert await phone.turn("నాకు పట్టు చీర కావాలి", heard("en", "saree", 0.4)) == "te"
    assert await phone.turn(JHI, heard("en", "cotton", 0.8)) == "te"
    assert await phone.turn("చీర ధర ఎంత అండీ", heard("te", TE)) == "te"
    assert await phone.turn(JHI, heard("en", "cotton", 0.8)) == "te"


@arun
async def test_a_language_the_assistant_may_not_speak_is_not_reached_and_nothing_happens_without_the_ear() -> None:
    phone = Phone(allowed=("te", "kn"))
    assert [await phone.turn(JHI, heard("en", "cotton", 0.8)) for _ in range(3)] == ["te"] * 3
    phone = Phone(ear=False)
    assert [await phone.turn(JHI) for _ in range(3)] == ["te"] * 3


@arun
async def test_the_other_way_round_a_telugu_caller_on_a_kannada_line() -> None:
    phone = Phone(start="kn")
    assert await phone.turn("ಆಕುಪಚ್ಚ ರಂಗು ಕಾವಾಲಿ ಉಂದಾ", heard("en", "green", 0.7)) == "te"
    assert sign_of("ನನಗೆ ಹಸಿರು ಸೀರೆ ಬೇಕು", "kn") is None and sign_of("मुझे साड़ी चाहिए", "hi") is None


# ---- a Telugu caller is never moved --------------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("line", [
    "ఆ చీర బేకు అండీ, ఎరుపు రంగులో", "అదే అదే, బహుత్ అచ్ఛా ఉంది", "ఠీక్ హై అండీ", "క్యా బాత్ హై", "ముఝే హిందీ రాదు అండీ", "నాకు కిత్నా అంటే తెలియదు", "మీరు చాహియే అన్నారు", "హాయ్", "సారీ", "ఎంత", "చీర ధర",
    "రవి కుమార్", "సక్తి గారు", "బన్నీ", "యాప్‌కి", "మేరీ", "హుబ్లి ధార్వాడ్", "ఇల్కల్ మైసూర్ సిల్క్", "ఇదేయా", "కెంపు రంగు", "నిమ్మ పండు రంగు", "అంగడి ఎక్కడ", "కొడ్తీరా",
])
def test_what_a_telugu_speaker_says_gives_no_sign(line: str) -> None:
    sign = sign_of(line, "te")
    assert sign is None or sign[1] == 0 and sign[2] <= 1, sign


@pytest.mark.parametrize("named", [None, ("en", 0.84), ("en", 0.95), ("te", 0.3), ("te", 0.5)])
@arun
async def test_no_telugu_call_of_our_scripts_is_moved_whatever_the_detector_says(named: tuple[str, float] | None) -> None:
    calls = _telugu_calls()
    assert len(calls) >= 35
    for call in calls:
        phone = Phone()
        for line in call:
            if re.search("మాట్లాడ", line):
                continue   # (a request for a language is another rule)
            assert await phone.turn(line, None if named is None else heard(named[0], "saree", named[1])) == "te", (line, call)


def test_no_telugu_sentence_anywhere_in_our_tests_and_scripts_gives_a_sign() -> None:
    """Every Telugu text of two words or more in the tests, the scripts and the app's own lines. The few that do are Hindi or Kannada, and named here."""
    other = {"test_call_language_signs.py", "language_signs.py", "test_call_language_ear.py", "test_call_caller_language.py", "test_zz_join_lang.py"}
    checked, signs = 0, []
    for folder in (ROOT / "services/ai-api/tests", ROOT / "services/ai-api/app", ROOT / "scripts"):
        for path in sorted(folder.rglob("*.py")):
            if path.name in other:
                continue
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                if isinstance(node, ast.Constant) and isinstance(node.value, str) and len(node.value) < 400 and len(re.findall(r"[\u0c00-\u0c7f]+", node.value)) >= 2:
                    if path.name in ("test_hours_asked_time.py", "test_hours_whole_sentences.py", "hours_guard.py") and re.search("బజే (?:దుకాన్|తక్|ఖులా|ఖులీ|ఆనా)|దుకాన్ ఖులీ|గంటెగ[ెే]|ఇరుత్తా", node.value):
                        continue   # (Hindi and Kannada questions about the hours: their signs are right; the Telugu lines of those files are checked)
                    if path.name == "test_call_gate_d.py" and (node.value in ("హలో, ముజు సూతీ సారీ చాహియే", "కీమత్ కిత్నా", "బెలె ఎష్టు బేకు", "మిల్తా హై టెక్ సిటీ") or re.search("సక్తి హూ|చాహియే|బరబహుదా|ఇరుత్తా|మాడ్తీరా|ధర హేళి|దల్లి మాతాడి|తోరిస్తీరా", node.value)):
                        continue   # (Hindi and Kannada as the locked recogniser wrote it)
                    checked += 1
                    sign = sign_of(node.value, "te")
                    if sign is not None and (sign[1] or sign[2] >= 2):
                        signs.append((path.name, node.value))
    assert checked > 3000 and not signs, (checked, signs[:10])


def test_the_table_holds_no_word_twice_and_no_word_of_the_calls_own_language() -> None:
    seen: dict[tuple[str, str], str] = {}
    for script, language, sure, words, meaning in TABLE:
        assert script != language and sure in ("strong", "weak") and meaning
        for word in words.split():
            assert seen.setdefault((script, fold(word)), language) == language, word
            assert sign_of(word, script) is not None, f"{word}: a word of the call's own language hides it"


# ---- how many callers it helps --------------------------------------------------------------------------------------------------------------------------

def in_telugu_letters(text: str) -> str:
    """Devanagari or Kannada letters written as Telugu ones, the silent last "a" of a Hindi word left out: roughly what the locked recogniser writes (it is no recogniser: real ones make more mistakes)."""
    out = []
    for word in text.replace("\u093c", "").split():
        hindi = any("\u0900" <= c <= "\u097f" for c in word)
        new = "".join(chr(ord(c) + 0x300) if "\u0900" <= c <= "\u097f" and c not in "।॥" else chr(ord(c) - 0x80) if "\u0c80" <= c <= "\u0cff" else c for c in word)
        out.append(re.sub(r"([\u0c15-\u0c39])(?=[,.?]?$)", "\\1్", new) if hindi and len(new) > 1 else new)
    return " ".join(out)


@arun
async def test_most_hindi_and_kannada_calls_are_caught_even_when_the_detector_says_english() -> None:
    m = _scripts()
    for language, least in (("hi", 0.9), ("kn", 0.9)):
        script = {"hi": "[\u0900-\u097f]", "kn": "[\u0c80-\u0cff]"}[language]
        calls = [[t.text for t in c.turns] for c in m.calls() if c.language == language] + m.FRESH[language] + [v for k, v in (m.EXTRA | m.JOINT).items() if k.startswith((f"r{language}", f"j{language}"))]
        caught = 0
        for call in calls:
            phone = Phone()
            for line in call:
                if re.search(script, line) and not line.startswith("@"):
                    await phone.turn(in_telugu_letters(line.replace(" | ", " ")), heard("en", "saree", 0.7))
                    if phone.session.language == language:
                        break   # (from here on the recogniser writes the caller's own letters)
            caught += phone.session.language == language
        assert caught >= least * len(calls), (language, caught, len(calls))


def test_the_lines_of_the_first_test_file_are_telugu() -> None:
    assert sign_of(TE, "te") is None and sign_of(TE2, "te") is None
