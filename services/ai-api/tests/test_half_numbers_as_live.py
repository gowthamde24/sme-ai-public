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
from tests.half_numbers_grid import PRICE, SMALL, Case, Voice, grid, spoken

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


# (name, spoken?, which sentences, why it differs from live). The first that fits decides; where none fits, the live behaviour stays.
RULES: list[tuple[str, bool, Callable[[Case], bool], str]] = [
    ("half past", True, lambda c: c.half == "half past ten", "said of a clock only; live answered 'I will ask the owner' to a right time"),
    ("clock word", True, lambda c: _an_hour(c) and c.ending == "clock", "గంటలకి, बजे, ಗಂಟೆಗೆ behind it: a time, whatever was asked"),
    ("we are open, we stay, you come", True, _said_as_a_time, "with an ending of time, or a part of the day and no item: right hours and visits were swallowed after a price question"),
    ("part of the day", True, lambda c: c.half not in NO_HOUR and c.part and not c.item and c.asked == "never" and c.verb in NOTHING_GIVEN and not (c.language == "hi" and c.ending == "at"), "decision of 24 Dec: 'రాత్రి పదిన్నర అండీ' is a time when nothing points to money"),
    ("points to money", False, lambda c: (c.asked != "never" or c.item) and not _live_and_come(c), "a price was asked now or one turn earlier, or an item is named: live spoke wrong prices in Hindi (साढ़े) and Kannada"),
]


@pytest.mark.parametrize("language", ["te", "hi", "kn", "en"])
def test_half_numbers_do_what_live_does_except_for_the_named_differences(language: str) -> None:
    wrong: list[str] = []
    cases = [c for c in grid() if c.language == language]
    assert len(cases) == len(LIVE[language])
    for case, live in zip(cases, LIVE[language], strict=True):
        name, expected = next(((name, said) for name, said, fits, _ in RULES if fits(case)), ("as live", live == "1"))
        if spoken(case) is not expected:
            wrong.append(f"{'blocked' if expected else 'SPOKEN'} against '{name}': {case.asked}: {case.text}")
    assert not wrong, f"{len(wrong)}: " + "\n".join(wrong[:40])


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
       ("hi", "सुबह साढ़े दस से रात साढ़े आठ तक खुला है जी।"), ("hi", "दुकान सुबह साढ़े दस बजे से रात साढ़े आठ बजे तक खुली रहती है जी।"), ("en", "We are open from half past ten in the morning to half past eight in the evening.")]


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
