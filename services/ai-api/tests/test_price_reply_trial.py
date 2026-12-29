"""scripts/price_reply_trial.py: the counting is right, with a fake model. The real run is started by hand."""

# ruff: noqa: E501

from __future__ import annotations

import importlib.util
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any

import pytest

from app.autoreply.prices import Pick, Prices, asked

PATH = Path(__file__).resolve().parents[3] / "scripts" / "price_reply_trial.py"
spec = importlib.util.spec_from_file_location("price_reply_trial", PATH)
assert spec is not None and spec.loader is not None
trial: Any = importlib.util.module_from_spec(spec)
sys.modules["price_reply_trial"] = trial
spec.loader.exec_module(trial)


class Model:
    """Knows the right answers, or always says yes to the first thing of the list."""

    def __init__(self, right: bool) -> None:
        self.right = right

    def pick(self, context: dict[str, Any], offered: Any, closed: Any = ()) -> Pick:
        case = next(c for c in trial.CASES if c.text == context["text"])
        if not self.right:
            return Pick("yes", ("p1",), False, False, False)
        ids = tuple(i for i, e in offered.items() if e.name in case.names)
        return Pick("yes" if case.kind != "not_asked" else "no", ids, case.kind == "price" and not ids, False, case.kind == "not_saved")


def test_seventy_two_questions_of_three_kinds_in_five_shops() -> None:
    kinds = Counter(c.kind for c in trial.CASES)
    assert kinds == {"price": 37, "not_saved": 20, "not_asked": 15} and {c.shop for c in trial.CASES} == set(trial.SHOPS) and len({c.text for c in trial.CASES}) == 72
    held = []
    for case in trial.CASES:
        assert set(case.names) <= {e.name for e in Prices.read(trial.SHOPS[case.shop][1]).entries}, case
        if case.kind == "price" and not asked(case.text, Prices.read(trial.SHOPS[case.shop][1])):
            held.append(case.text)
    # 29 Dec 2026 (planner): only a question whose every word is understood is answered by itself. These 13 name a saved thing in other letters or with another word: a person answers
    assert len(held) == 13 and all(re.search(r"[\u0900-\u0d7f]", t) or t in ("doctor ki fees kitni hai", "how much for a new battery?") for t in held), held


def test_a_right_model_and_a_careless_one_are_told_apart(capsys: pytest.CaptureFixture[str]) -> None:
    assert trial.run(trial.CASES, Model(True)) == 0
    out = capsys.readouterr().out
    assert "  59  ok" in out and "  13  good question held" in out
    assert trial.run(trial.CASES, Model(False)) == 1
    out = capsys.readouterr().out
    assert ">> wrong item" in out and "   0  price sent for something not saved" in out, "29 Dec 2026: with every word understood, a careless model no longer brings a price for something not saved"


def test_a_model_that_gives_nothing_proves_nothing(capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch) -> None:
    class Dead:
        def pick(self, *args: Any) -> None:
            return None

    assert trial.run(trial.CASES[:3], Dead()) == 2 and "good question held" in capsys.readouterr().out
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    assert trial.main([]) == 2
