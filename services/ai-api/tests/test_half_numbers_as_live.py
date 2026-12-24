"""Half numbers on a call do what the LIVE code does, except for the differences named here (24 Dec 2026: every new exception had opened a new hole). The sentences are made from halves x endings x verbs x item x what was
asked (tests/half_numbers_grid.py); what the live code did with each is in tests/fixtures/half_numbers_live.json. A change that speaks what live blocks, or blocks what live speaks, needs a rule with its reason in this list."""
# ruff: noqa: E501
from __future__ import annotations

import json
from collections import Counter
from collections.abc import Callable
from pathlib import Path

import pytest

from app.conversation.chunker import ClauseBuffer
from app.talk_training.guard import GuardedTts
from app.telephony.clock_words import _DAY_LONG, nfc
from app.telephony.fact_pack import FactPack
from tests.half_numbers_grid import BOTH, PRICE, SMALL, TIME, Case, Voice, grid, hours_grid, spoken

LIVE: dict[str, str] = json.loads((Path(__file__).parent / "fixtures" / "half_numbers_live.json").read_text(encoding="utf-8"))
NO_HOUR = {"పద్నాలుగున్నర", "ಹದಿನಾಲ್ಕೂವರೆ"}   # fourteen and a half
WE_OR_YOU = {"come", "come here", "stay", "open"}
NOTHING_GIVEN = WE_OR_YOU | {"", "word come", "half, come", "half, open"}


def _an_hour(c: Case) -> bool:
    return c.language != "en" and c.half not in NO_HOUR


def _said_as_a_time(c: Case) -> bool:
    ending = c.ending in {"at", "until", "after", "from"} and not (c.language == "hi" and c.ending == "at")   # ("डेढ़ में" is "for that price")
    return _an_hour(c) and c.verb in WE_OR_YOU and (ending or (c.part and not c.item and c.ending == ""))


def _live_and_come(c: Case) -> bool:
    """A word we do not know stands between the time and "come" ("ಹತ್ತೂವರೆಗೆ ರೇಷ್ಮೆ ಬನ್ನಿ"): unclear, so live decides in every language."""
    return c.verb == "word come" and _said_as_a_time(c._replace(verb="come"))


def _bare_visit(c: Case) -> bool:
    return c.language in {"hi", "kn"} and _an_hour(c) and c.half not in {"डेढ़", "ढाई"} and c.verb in {"come", "come here"} and not c.part and not c.item and c.ending == ""


def _only_a_time_asked(c: Case) -> bool:
    """The caller asked only about a time: half a number is one, unless something is given, started or to be had, or it is said of an item, or "for" it ("डेढ़ में")."""
    return _an_hour(c) and (c.asked == "time" or c.asked == "time last" and c.part) and not c.item and c.verb in NOTHING_GIVEN and not (c.language == "hi" and c.ending == "at")


def _time_asked_last(c: Case) -> bool:
    """A price one turn earlier, then the time: the answer may hold both, so live decides (it speaks साढ़े and ೂವರೆ, blocks the others)."""
    return c.asked == "time last" and _only_a_time_asked(c._replace(asked="time"))


# (name, spoken?, which sentences, why it differs from live). The first that fits decides; where none fits, the live behaviour stays.
RULES: list[tuple[str, bool, Callable[[Case], bool], str]] = [
    ("half past", True, lambda c: c.half == "half past ten", "said of a clock only; live answered 'I will ask the owner' to a right time"),
    ("clock word", True, lambda c: _an_hour(c) and c.ending == "clock", "గంటలకి, बजे, ಗಂಟೆಗೆ behind it: a time, whatever was asked"),
    ("we are open, we stay, you come", True, _said_as_a_time, "with an ending of time, or a part of the day and no item: right hours and visits were swallowed after a price question"),
    ("part of the day", True, lambda c: c.half not in NO_HOUR and c.part and not c.item and (c.asked == "never" or c.asked == "time" and c.language == "en") and c.verb in NOTHING_GIVEN and not (c.language == "hi" and c.ending == "at"), "decision of 24 Dec: 'రాత్రి పదిన్నర అండీ' is a time when nothing points to money"),
    ("only a time asked", True, _only_a_time_asked, "also after a price one turn earlier when a part of the day is said: 'when do you open?' 'పదిన్నర అండీ.': live answered 'I will ask the owner' to a right time"),
    ("a bare visit time after a price question", False, lambda c: _bare_visit(c) and c.asked in {"now", "before", "both"}, "KNOWN AND ACCEPTED (24 Dec): 'कल साढ़े ग्यारह आइए' without बजे may be the price; blocking is the safe side there"),
    ("points to money", False, lambda c: (c.asked not in {"never", "time"} or c.item) and not _live_and_come(c) and not _time_asked_last(c), "a price was asked now or one turn earlier, or an item is named: live spoke wrong prices in Hindi (साढ़े) and Kannada"),
]


@pytest.mark.parametrize("language", ["te", "hi", "kn", "en"])
def test_half_numbers_do_what_live_does_except_for_the_named_differences(language: str) -> None:
    wrong: list[str] = []
    for case, live in zip((c for c in grid() if c.language == language), LIVE[language], strict=True):
        name, expected = next(((name, said) for name, said, fits, _ in RULES if fits(case)), ("as live", live == "1"))
        if spoken(case) is not expected:
            wrong.append(f"{'blocked' if expected else 'SPOKEN'} against '{name}': {case.asked}: {case.text}")
    assert not wrong, f"{len(wrong)}: " + "\n".join(wrong[:40])


@pytest.mark.parametrize("language", ["te", "hi", "kn"])
def test_the_hours_of_a_day_in_one_or_two_parts_are_spoken_whatever_was_asked(language: str) -> None:
    """Live speaks them in Hindi and Kannada and swallows the Telugu ones (the fault we cure)."""
    lost = [f"{c.asked}: {c.text}" for c in hours_grid() if c.language == language and not spoken(c)]
    assert not lost, f"{len(lost)}: " + "\n".join(lost[:40])
    assert "0" in LIVE[f"hours {language}"] or language != "te"


def test_every_named_difference_is_still_needed() -> None:
    at, used = Counter[str](), Counter[str]()
    for case in grid():
        live = LIVE[case.language][at[case.language]] == "1"
        at[case.language] += 1
        for name, said, fits, reason in RULES:
            if fits(case):
                used[name] += said is not live
                assert reason
                break
    assert all(used[name] for name, *_ in RULES), used


# ------------------------------------------------------------------------------------------------ the review of eb6779d6
def _said(callers: list[str], line: str, language: str) -> tuple[list[str], int]:
    """The reply as a call says it: cut into pieces as it is written, each piece through the guard."""
    voice = Voice()
    tts = GuardedTts(voice, [], allowed_paise=frozenset({1500000}))
    tts.knows(FactPack((), frozenset({1500000}), 0, names=frozenset({"కంచి చీర"}), own_numbers=frozenset()))
    for caller in callers:
        tts.note_caller(caller)
    buf = ClauseBuffer()
    pieces = [p for i in range(0, len(line), 3) for p in buf.feed(line[i:i + 3])] + buf.flush()
    assert " ".join(pieces) == line
    for piece in pieces:
        tts.stream(piece, language)
    return voice.said, tts.amounts_blocked


@pytest.mark.parametrize(("language", "line"), [
    ("te", "పదిన్నరకి ఇస్తాం, షాపుకి రండి."), ("te", "ఒకటిన్నరకి ఇస్తాం రండి."), ("hi", "ढाई से शुरू है आइए।"), ("hi", "ढाई तक दे देंगे आइए।"), ("kn", "ಎರಡೂವರೆಗೆ ಕೊಡ್ತೀವಿ ಬನ್ನಿ."), ("kn", "ಎರಡೂವರೆಯಿಂದ ಶುರು ಬನ್ನಿ."),
    ("te", "ఒకటిన్నర నుంచి మొదలు, రండి."), ("hi", "डेढ़ से मिल जाएगी, आइए।"), ("kn", "ಒಂದೂವರೆಯಿಂದ ಸಿಗುತ್ತೆ, ಬನ್ನಿ."), ("te", "పదిన్నర అండీ, షాపు తెరిచి ఉంది."), ("te", "తెరిచి చూస్తే పదిన్నరకి ఉంది."), ("te", "పదిన్నరకి ఫైనల్ రండి."), ("hi", "ढाई तक हो जाएगा, हम यहाँ हैं।"),
])
@pytest.mark.parametrize("whole", [True, False])
def test_a_price_beside_come_is_not_spoken(language: str, line: str, whole: bool) -> None:
    for callers in ([PRICE[language]], [PRICE[language], SMALL[language]]):
        if whole:   # as one piece, with its comma
            voice = Voice()
            tts = GuardedTts(voice, [], allowed_paise=frozenset({1500000}))
            for caller in callers:
                tts.note_caller(caller)
            tts.stream(line, language)
            assert voice.said != [line] and tts.amounts_blocked == 1, callers
        else:
            assert _said(callers, line, language)[1] == 1, callers


DAY = [("te", "ఉదయం పదిన్నర నుంచి రాత్రి ఎనిమిదిన్నర వరకు తెరిచి ఉంటాం అండీ."), ("te", "షాపు ఉదయం పదిన్నర నుంచి రాత్రి ఎనిమిదిన్నర వరకు తెరిచి ఉంటుంది."), ("te", "ఉదయం పది గంటల నుంచి రాత్రి ఎనిమిదిన్నర గంటల వరకు తెరిచి ఉంటాం అండీ."),
       ("kn", "ಬೆಳಿಗ್ಗೆ ಹತ್ತೂವರೆಯಿಂದ ರಾತ್ರಿ ಎಂಟೂವರೆವರೆಗೆ ತೆರೆದಿರುತ್ತೆ ರೀ."), ("kn", "ಅಂಗಡಿ ಬೆಳಿಗ್ಗೆ ಹತ್ತೂವರೆಯಿಂದ ರಾತ್ರಿ ಎಂಟೂವರೆವರೆಗೆ ತೆರೆದಿರುತ್ತೆ ರೀ."), ("kn", "ನಮ್ಮ ಅಂಗಡಿ ಬೆಳಿಗ್ಗೆ ಹತ್ತೂವರೆ ಗಂಟೆಯಿಂದ ರಾತ್ರಿ ಎಂಟೂವರೆ ಗಂಟೆವರೆಗೆ ತೆರೆದಿರುತ್ತೆ."),
       ("hi", "सुबह साढ़े दस से रात साढ़े आठ तक खुला है जी।"), ("hi", "दुकान सुबह साढ़े दस बजे से रात साढ़े आठ बजे तक खुली रहती है जी।"), ("en", "We are open from half past ten in the morning to half past eight in the evening."),
       ("hi", "सुबह साढ़े दस से एक बजे तक, शाम चार से साढ़े आठ तक खुला है।"), ("kn", "ಬೆಳಿಗ್ಗೆ ಹತ್ತೂವರೆಯಿಂದ ಒಂದು ಗಂಟೆವರೆಗೆ, ಸಂಜೆ ನಾಲ್ಕರಿಂದ ಎಂಟೂವರೆವರೆಗೆ ತೆರೆದಿರುತ್ತೆ."), ("te", "ఉదయం పదిన్నర నుంచి ఒంటి గంట వరకు, సాయంత్రం నాలుగు నుంచి ఎనిమిదిన్నర వరకు తెరిచి ఉంటాం అండీ."),
       ("hi", "हमारी दुकान सुबह साढ़े दस से डेढ़ तक और शाम साढ़े चार से साढ़े आठ तक खुली रहती है।"), ("kn", "ನಮ್ಮ ಅಂಗಡಿ ಬೆಳಿಗ್ಗೆ ಹತ್ತೂವರೆಯಿಂದ ಒಂದೂವರೆವರೆಗೆ ಮತ್ತು ಸಂಜೆ ನಾಲ್ಕೂವರೆಯಿಂದ ಎಂಟೂವರೆವರೆಗೆ ತೆರೆದಿರುತ್ತೆ."), ("te", "మా షాపు ఉదయం పదిన్నర నుంచి ఒకటిన్నర వరకు మళ్ళీ సాయంత్రం నాలుగున్నర నుంచి ఎనిమిదిన్నర వరకు తెరిచి ఉంటుంది.")]


@pytest.mark.parametrize(("language", "line"), DAY)
def test_the_hours_of_a_day_pass_right_after_a_price_question_and_are_not_cut(language: str, line: str) -> None:
    for callers in ([PRICE[language]], [PRICE[language], SMALL[language]], ["hello"]):
        said, blocked = _said(callers, line, language)
        assert blocked == 0 and " ".join(said) == line
        if language != "en":
            assert any(_DAY_LONG.search(nfc(p)) for p in said), said


@pytest.mark.parametrize(("language", "line"), [("te", "ధర ఉదయం పదిన్నర నుంచి రాత్రి ఎనిమిదిన్నర వరకు."), ("te", "ఉదయం పదిన్నర వేల నుంచి రాత్రి ఎనిమిదిన్నర వేల వరకు."), ("hi", "दाम सुबह साढ़े दस से रात साढ़े आठ तक।"), ("kn", "ಬೆಲೆ ಬೆಳಿಗ್ಗೆ ಹತ್ತೂವರೆಯಿಂದ ರಾತ್ರಿ ಎಂಟೂವರೆವರೆಗೆ."), ("te", "పదిన్నర నుంచి పన్నెండున్నర వరకు అండీ.")])
def test_a_range_with_a_word_of_money_or_no_part_of_the_day_is_still_an_amount(language: str, line: str) -> None:
    assert _said([PRICE[language]], line, language)[1] >= 1


@pytest.mark.parametrize(("language", "line"), [("te", "పదిన్నరకి ఇస్తాం."), ("te", "కంచి చీర పదిన్నరకి ఇస్తాం."), ("te", "పదిన్నర నుంచి మొదలు."), ("hi", "ढाई से शुरू है।"), ("hi", "ढाई में दे देंगे।"), ("hi", "डेढ़ का है जी।"), ("en", "It is ten and a half.")])
def test_a_price_is_not_spoken_when_the_time_was_asked_with_it_after_it_or_alone(language: str, line: str) -> None:
    for callers in ([BOTH[language]], [PRICE[language], TIME[language]], [TIME[language], PRICE[language]], [TIME[language]]):
        assert _said(callers, line, language)[1] == 1, callers
