# ruff: noqa: E501
"""The hidden-prompt script for the Cashfree LIVE keys (14 Dec 2026): it refuses without its flag and outside production, takes only a live-shaped key and refuses a test key, changes no setting, prints no value
(only names, versions and the last four characters) and checks, read-only, that each secret has a version."""

from __future__ import annotations

import importlib.util
from pathlib import Path
from types import ModuleType

import pytest

ROOT = Path(__file__).resolve().parents[3]
SPEC = importlib.util.spec_from_file_location("production_cashfree_secrets", ROOT / "scripts" / "production_cashfree_secrets.py")
assert SPEC is not None and SPEC.loader is not None
mod: ModuleType = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(mod)

LIVE_KEY = "cfsk_ma_prod_" + "Z9y8X7w6V5u4"   # (assembled: a fake, live-shaped key)
TEST_KEY = "cfsk_ma_test_" + "Z9y8X7w6V5u4"
APP = "1234567890ab"


def test_it_refuses_without_the_flag_and_outside_production(capsys: pytest.CaptureFixture[str]) -> None:
    assert mod.main(["--project", mod.PRODUCTION_PROJECT]) == 2
    assert mod.main(["--i-know-this-writes-production-secrets", "--project", "project-2757c07e-37d2-4167-88f"]) == 2
    assert "Refusing" in capsys.readouterr().err


def test_only_a_live_shaped_key_is_accepted_and_a_test_key_is_named_as_such() -> None:
    assert mod.SECRET_KEY.fullmatch(LIVE_KEY)
    assert mod.SECRET_KEY.fullmatch("cfsk_ma_prod_" + "ab_CD-12" + "x" * 60), "a live key may carry _ and - after the prefix and be long"
    for bad in (TEST_KEY, "rzp_live_abc12345", "", "cfsk_ma_prod_x"):
        assert not mod.SECRET_KEY.fullmatch(bad), bad
    assert mod.TEST_KEY.match(TEST_KEY)


def _run(monkeypatch: pytest.MonkeyPatch, hidden: list[str], gcloud_code: int = 0, listing: str = "projects/1/secrets/x/versions/3") -> list[list[str]]:
    calls: list[list[str]] = []
    answers = iter(hidden)
    monkeypatch.setattr(mod.getpass, "getpass", lambda prompt="": next(answers))

    def fake(args: list[str], *, stdin: str | None = None) -> tuple[int, str]:
        calls.append(args)
        if args[:3] == ["secrets", "versions", "list"]:
            return 0, listing
        if args[:2] == ["secrets", "describe"]:
            return 1, ""
        return gcloud_code, ""

    monkeypatch.setattr(mod, "gcloud", fake)
    return calls


def test_a_test_key_is_refused_three_times_and_nothing_is_written(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    calls = _run(monkeypatch, [APP, TEST_KEY, TEST_KEY, TEST_KEY])
    assert mod.main(["--i-know-this-writes-production-secrets", "--project", mod.PRODUCTION_PROJECT]) == 2
    assert not any(c[:2] == ["secrets", "create"] for c in calls)
    out = capsys.readouterr()
    assert "TEST key" in out.out and TEST_KEY not in out.out + out.err


def test_the_secrets_are_stored_checked_read_only_and_no_value_is_printed(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    calls = _run(monkeypatch, [APP, LIVE_KEY, LIVE_KEY, ""])
    assert mod.main(["--i-know-this-writes-production-secrets", "--project", mod.PRODUCTION_PROJECT]) == 0
    created = [c[2] for c in calls if c[:2] == ["secrets", "create"]]
    assert created == [mod.APP_ID_ENTRY, mod.KEY_ENTRY]
    assert not any("access" in c for c in calls), "no value is ever read back"
    assert sum(1 for c in calls if c[:3] == ["secrets", "versions", "list"]) == 2
    out = capsys.readouterr()
    text = out.out + out.err
    assert LIVE_KEY not in text and APP not in text and "enabled version 3" in text and "...V5u4" in text and "...90ab" in text
    assert "BILLING_PROVIDER unset" in text and "nothing is switched on" in text


def test_a_failed_write_prints_no_value_and_a_missing_version_is_reported(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    _run(monkeypatch, [APP, LIVE_KEY, LIVE_KEY, ""], gcloud_code=1)
    assert mod.main(["--i-know-this-writes-production-secrets", "--project", mod.PRODUCTION_PROJECT]) == 2
    _run(monkeypatch, [APP, LIVE_KEY, LIVE_KEY, ""], listing="")
    assert mod.main(["--i-know-this-writes-production-secrets", "--project", mod.PRODUCTION_PROJECT]) == 2
    out = capsys.readouterr()
    assert LIVE_KEY not in out.out + out.err and "no enabled version" in out.err


def test_a_pasted_key_with_a_space_or_line_break_is_cleaned_and_a_refusal_says_only_non_secret_facts(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    assert mod.clean("  cfsk_ma_prod_ab_CD-12xyz \r\n") == "cfsk_ma_prod_ab_CD-12xyz"
    calls = _run(monkeypatch, [APP, " " + LIVE_KEY + "\n", LIVE_KEY + " ", ""])
    assert mod.main(["--i-know-this-writes-production-secrets", "--project", mod.PRODUCTION_PROJECT]) == 0
    assert any(c[:2] == ["secrets", "create"] for c in calls)
    bad = "cfsk_ma_prod_" + "has a space@" + "!!"
    facts = mod.shape_facts(bad, APP)
    assert "length" in facts and "underscores 3" in facts and "has" not in facts.replace("had spaces", "") and "!!" not in facts and "@" not in facts
    _run(monkeypatch, [APP, bad, bad, bad])
    assert mod.main(["--i-know-this-writes-production-secrets", "--project", mod.PRODUCTION_PROJECT]) == 2
    out = capsys.readouterr()
    assert "starts with cfsk_ma_prod_: yes" in out.out and bad not in out.out + out.err and "other characters" in out.out
