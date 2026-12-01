"""The owner's hidden-prompt script for the development app's two values: nothing is printed, the
values travel on standard input only, and it refuses outside staging."""

from __future__ import annotations

import importlib.util
from pathlib import Path
from typing import Any

import pytest

SCRIPT = Path(__file__).resolve().parents[3] / "scripts" / "staging_meta_leads_secrets.py"
SPEC = importlib.util.spec_from_file_location("meta_leads_secrets", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
script: Any = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(script)
APP_VALUE = "0123456789abcdef" * 2      # synthetic
WORD = "synthetic-verify-word-0001"
RUN = ["--i-know-this-writes-staging-secrets", "--project", script.STAGING_PROJECT]


def test_it_refuses_without_the_flag_or_outside_staging(capsys: pytest.CaptureFixture[str]) -> None:
    assert script.main(RUN[1:]) == 1
    assert script.main([RUN[0], "--project", "another"]) == 1
    assert "Refusing" in capsys.readouterr().err


def test_the_two_values_go_on_standard_input_and_are_never_printed(
        monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    typed = iter([APP_VALUE, APP_VALUE, WORD, WORD])
    calls: list[tuple[list[str], str | None]] = []

    def fake(args: list[str], *, stdin: str | None = None) -> int:
        calls.append((args, stdin))
        return 1 if args[1] == "describe" else 0

    monkeypatch.setattr(script.getpass, "getpass", lambda prompt: next(typed))
    monkeypatch.setattr(script, "gcloud", fake)
    assert script.main(RUN) == 0
    out = capsys.readouterr()
    assert APP_VALUE not in out.out + out.err and WORD not in out.out + out.err
    assert not any(APP_VALUE in a or WORD in a for args, _ in calls for a in args)
    assert [stdin for _, stdin in calls if stdin] == [APP_VALUE, WORD]
    assert "add-iam-policy-binding" in out.out
    assert not any(args[1] == "add-iam-policy-binding" for args, _ in calls)


@pytest.mark.parametrize("bad", ["", "short", "G" * 32, "has space in the value here 1234"])
def test_a_value_that_does_not_look_right_writes_nothing(
        bad: str, monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[list[str]] = []
    monkeypatch.setattr(script.getpass, "getpass", lambda prompt: bad)

    def record(args: list[str], **kw: Any) -> int:
        calls.append(args)
        return 0

    monkeypatch.setattr(script, "gcloud", record)
    assert script.main(RUN) == 1
    assert calls == []
