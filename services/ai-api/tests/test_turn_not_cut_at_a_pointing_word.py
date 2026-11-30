"""A turn is not over at a word that only points at what comes next (owner's Telugu practice, 30 Nov
2026: after a question the answer was cut and "మీ" was answered as a whole turn)."""

from __future__ import annotations

import pytest

from app.conversation.turntaking import HOLD_INCOMPLETE_MS, completeness, hold_ms


@pytest.mark.parametrize(("said", "language"), [
    ("మీ", "te"), ("మీ.", "te"), ("అవును, మా", "te"), ("నాకు ఒక", "te"), ("mee", "te"),
    ("आपका", "hi"), ("ನಿಮ್ಮ", "kn"), ("உங்கள்", "ta"), ("നിങ്ങളുടെ", "ml"),
])
def test_it_waits_for_the_rest(said: str, language: str) -> None:
    state = completeness(said, language)
    assert state == "incomplete" and hold_ms(state) == HOLD_INCOMPLETE_MS


@pytest.mark.parametrize(("said", "language"), [
    ("అది మీ?", "te"), ("అవును", "te"), ("ఒకటి", "te"), ("एक", "hi"), ("ಒಂದು", "kn"),
    ("మీ దగ్గర ఉందా", "te"), ("मेरे पास है", "hi"), ("హలో", "te"),
])
def test_a_finished_answer_is_still_answered_at_once(said: str, language: str) -> None:
    assert completeness(said, language) == "complete"
