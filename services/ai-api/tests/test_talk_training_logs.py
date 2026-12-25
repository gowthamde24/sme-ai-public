"""app.talk_training logs at INFO (24 Dec 2026), so what it writes is checked: counts, a language, and words of closed lists. Never a sentence, a name, a number or an amount."""

# ruff: noqa: E501
from __future__ import annotations

import ast
import logging
from pathlib import Path

import pytest

from app import talk_training
from app.agents import register
from app.hardening.observe import install_logging
from tests.test_thousand_amounts import said

# every value a log line of the package may carry. A new line with another value fails here: look at what it is, then add it
ALLOWED = {"language", "self._goal_tone", "word", "n_honorifics", "swapped", "len(found)", "','.join(found)", "len(kids)", "','.join(kids)", "self.refusals", "self.reactions.stripped - before", "exc.__class__.__name__"}


def _log_calls() -> list[tuple[str, int, ast.Call]]:
    calls = []
    for path in sorted(Path(talk_training.__file__).parent.rglob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Name) and node.func.value.id in ("logger", "logging", "log") and node.func.attr != "getLogger":
                calls.append((path.name, node.lineno, node))
    return calls


def test_every_log_line_of_the_package_carries_only_counts_and_closed_words() -> None:
    calls = _log_calls()
    assert len(calls) >= 16, "the lines are found"
    for name, line, call in calls:
        assert isinstance(call.args[0], ast.Constant) and isinstance(call.args[0].value, str), f"{name}:{line}: a fixed text, nothing put into it"
        assert {ast.unparse(a) for a in call.args[1:]} <= ALLOWED, f"{name}:{line}: {[ast.unparse(a) for a in call.args[1:]]}"
        assert not call.keywords, f"{name}:{line}: no exception text"


def test_the_words_of_the_closed_lists_are_the_lists_own_not_the_sentences() -> None:
    for language in ("te", "hi", "kn", "en"):
        listed = {entry[0] for entry in register.bookish_list(language)}
        for word in listed:
            assert set(register.bookish_in(language, f"QZX {word} 98480")) <= listed


def test_a_blocked_amount_is_logged_at_info_without_the_amount_or_the_sentence(caplog: pytest.LogCaptureFixture) -> None:
    install_logging("text")
    assert logging.getLogger("app.talk_training.guard").isEnabledFor(logging.INFO)
    with caplog.at_level(logging.INFO, logger="app.talk_training"):
        said("The QZX saree is 14 thousand rupees.", "en")
    lines = [r.getMessage() for r in caplog.records if r.name.startswith("app.talk_training")]
    assert lines == ["amount blocked: language=en"]
