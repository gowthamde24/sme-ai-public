"""3 Dec 2026: the speak guard's log says WHAT KIND of label it took out (a closed list and counts), never a word, so a call log can show what still reaches the speak step."""

# ruff: noqa: E501
from __future__ import annotations

import logging

import pytest

from app import speakable


def _log_for(text: str, caplog: pytest.LogCaptureFixture, **kw: object) -> str:
    caplog.clear()
    with caplog.at_level(logging.WARNING, logger="app.speakable"):
        speakable.without_labels(text, channel="voice", **kw)  # type: ignore[arg-type]
    return "\n".join(r.getMessage() for r in caplog.records)


@pytest.mark.parametrize(
    ("text", "kind"),
    [
        ("ఏ రోజు కుదురుతుంది అండీ? {q_parent_visit}", "brace:1"),
        ("సరే అండీ [ask_visit] ఎప్పుడు?", "square:1"),
        ("సరే అండీ <ask_visit> ఎప్పుడు?", "angle:1"),
        ("సరే అండీ (ask_visit) ఎప్పుడు?", "round:1"),
        ("సరే అండీ ask_visit ఎప్పుడు?", "markup:1"),
        ("సరే అండీ } ఎప్పుడు?", "stray:1"),
    ],
)
def test_the_log_names_the_class_of_the_removed_segment_and_no_word_of_it(text: str, kind: str, caplog: pytest.LogCaptureFixture) -> None:
    line = _log_for(text, caplog)
    assert "label segment(s) removed channel=voice" in line and f"kinds={kind}" in line, line
    for word in ("ask_visit", "q_parent", "parent_visit", "ఏ రోజు", "సరే", "ఎప్పుడు"):
        assert word not in line, "the log carries classes and counts only, never a word of the reply"


def test_a_hidden_character_is_counted_and_a_clean_text_logs_nothing(caplog: pytest.LogCaptureFixture) -> None:
    assert "zero_width:1" in _log_for("hello {q_a​_b} there", caplog)
    assert _log_for("Thank you అండీ", caplog) == ""
