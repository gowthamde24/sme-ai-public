# ruff: noqa: E501
"""The hidden-prompt script for the Cashfree TEST keys (27 Nov 2026): it refuses without its flag and outside staging, accepts only a sandbox-shaped key, writes the declared settings only AFTER the secrets are stored, and prints no value."""

from __future__ import annotations

import importlib.util
from pathlib import Path
from types import ModuleType

import pytest

ROOT = Path(__file__).resolve().parents[3]
SPEC = importlib.util.spec_from_file_location("staging_cashfree_secrets", ROOT / "scripts" / "staging_cashfree_secrets.py")
assert SPEC is not None and SPEC.loader is not None
mod: ModuleType = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(mod)

FAKE_KEY = "cfsk_ma_test_" + "A1b2C3d4E5f6"   # (assembled: a fake, sandbox-shaped key)


def test_it_refuses_without_the_flag_and_outside_the_staging_project(capsys: pytest.CaptureFixture[str]) -> None:
    assert mod.main(["--project", mod.STAGING_PROJECT]) == 2
    assert mod.main(["--i-know-this-writes-staging-secrets", "--project", "some-other-project"]) == 2
    assert "Refusing" in capsys.readouterr().err


def test_only_a_sandbox_shaped_key_and_a_plain_app_id_are_accepted() -> None:
    assert mod.SECRET_KEY.fullmatch(FAKE_KEY)
    for bad in ("cfsk_ma_prod_" + "A1b2C3d4E5f6", "rzp_test_abc12345", "", "cfsk_ma_test_x"):
        assert not mod.SECRET_KEY.fullmatch(bad), bad
    assert mod.APP_ID.fullmatch("TEST10123456abc") and not mod.APP_ID.fullmatch("has space")


def test_the_declared_files_get_the_provider_the_app_id_and_the_secret_names_and_nothing_else_changes(tmp_path: Path) -> None:
    env, secrets = tmp_path / "api.env", tmp_path / "api.secrets"
    env.write_text("A=1\nBILLING_PROVIDER=fake\nZ=9\n")
    secrets.write_text("ANTHROPIC_API_KEY=sme-anthropic-api-key\n")
    mod.declare("TEST10123456abc", False, env, secrets)
    assert env.read_text() == "A=1\nBILLING_PROVIDER=cashfree\nZ=9\nCASHFREE_APP_ID=TEST10123456abc\n"
    assert secrets.read_text() == "ANTHROPIC_API_KEY=sme-anthropic-api-key\nCASHFREE_SECRET_KEY=sme-cashfree-secret-key\n"
    mod.declare("TEST10123456abc", True, env, secrets)
    assert secrets.read_text().count("CASHFREE_WEBHOOK_SECRET=sme-cashfree-webhook-secret") == 1 and env.read_text().count("CASHFREE_APP_ID=") == 1


def test_a_failed_write_declares_nothing_and_no_value_is_printed(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    env, secrets = tmp_path / "api.env", tmp_path / "api.secrets"
    env.write_text("BILLING_PROVIDER=fake\n")
    secrets.write_text("")
    monkeypatch.setattr(mod, "ENV_FILE", env)
    monkeypatch.setattr(mod, "SECRETS_FILE", secrets)
    answers = iter(["TEST10123456abc"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(answers))
    hidden = iter([FAKE_KEY, FAKE_KEY, ""])
    monkeypatch.setattr(mod.getpass, "getpass", lambda prompt="": next(hidden))
    monkeypatch.setattr(mod, "gcloud", lambda args, stdin=None: 1)
    assert mod.main(["--i-know-this-writes-staging-secrets", "--project", mod.STAGING_PROJECT]) == 2
    assert env.read_text() == "BILLING_PROVIDER=fake\n" and secrets.read_text() == "", "the settings are declared only after the secrets are stored"
    out = capsys.readouterr()
    assert FAKE_KEY not in out.out + out.err
