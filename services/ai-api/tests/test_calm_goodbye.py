"""A goodbye is spoken calmly (owner, 21 Dec 2026): no "!" reaches the voice in any language."""

from __future__ import annotations

import pytest

from app import speakable
from app.telephony import persona, tone


def _lines() -> list[str]:
    fixed = [*persona.CALL_BYE.values(), *persona.CALL_BYE_QUIET.values()]
    fixed += [*tone.BYE_TE.values(), *tone.BYE_EN.values(), *tone.REFUSED_CLOSE_TE.values()]
    return [*fixed, tone.REFUSED_CLOSE_EN]


@pytest.mark.parametrize("line", _lines())
def test_every_fixed_goodbye_is_spoken_with_a_full_stop(line: str) -> None:
    said = speakable.clean(line, channel="tts")
    assert "!" not in said and said.endswith(".")
    assert said.rstrip(".") == line.rstrip("!.")  # the words themselves do not change


def test_a_goodbye_the_model_wrote_is_calm_too_and_other_sentences_keep_their_mark() -> None:
    clean = speakable.clean
    assert clean("మీ order ready! సరే, thank you, bye!!", channel="tts") == (
        "మీ order ready! సరే, thank you, bye."
    )
    assert clean("Great!", channel="tts") == "Great!"
    assert clean("Thank you, have a good day!", channel="tts") == "Thank you, have a good day."


def test_what_is_written_down_keeps_its_own_marks() -> None:
    assert speakable.clean("సరే, thank you, bye!", channel="transcript") == "సరే, thank you, bye!"
