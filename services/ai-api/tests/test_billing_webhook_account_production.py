"""The PRODUCTION copy of the billing server account script: it refuses anything but the production project from a production-linked folder, needs its own flag, and writes nothing in a dry run."""

# ruff: noqa: E501

from __future__ import annotations

import argparse
import importlib.util
import re
import sys
from pathlib import Path
from typing import Any

import pytest

SCRIPTS = Path(__file__).resolve().parents[3] / "scripts"
PROD = "ijmsusgyilwskpjxfauu"
STAGING = "uiallwgywitryxatcqxf"


def load() -> Any:
    spec = importlib.util.spec_from_file_location("billing_webhook_account_production_under_test", SCRIPTS / "billing_webhook_account_production.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def ns(ref: str, flag: bool, dry: bool = False) -> argparse.Namespace:
    return argparse.Namespace(project_ref=ref, i_know_this_changes_production=flag, dry_run=dry)


def test_it_refuses_the_staging_project_a_staging_linked_folder_and_a_missing_flag() -> None:
    m = load()
    for args, linked in ((ns(STAGING, True), PROD), (ns(PROD, True), STAGING), (ns(PROD, True), None), (ns(PROD, False), PROD)):
        with pytest.raises(m.h.AccountError):
            m.guard(args, linked)
    m.guard(ns(PROD, True), PROD)
    m.guard(ns(PROD, False, dry=True), PROD)   # a dry run needs no flag, but still the right project and folder


def test_the_secret_is_looked_for_in_the_production_google_project_only() -> None:
    m = load()
    assert m.h.GCP_PROJECT == "stack19-production"
    assert m.h.register_sql(m.ACCOUNT_EMAIL) == "select app.operator_register_billing_webhook('billing-webhook@system.example.test')"


def test_there_is_no_rotate_and_no_password_reaches_a_screen_or_a_file() -> None:
    text = (SCRIPTS / "billing_webhook_account_production.py").read_text()
    assert 'choices=("create",)' in text and "rotate" not in text.split('"""', 2)[2]
    assert not [ln for ln in text.splitlines() if "print(" in ln and "password" in ln.lower() and "never shown" not in ln.lower() and "unchanged" not in ln.lower() and "random password" not in ln.lower()]
    assert not re.search(r"(?<![A-Za-z_.])open\(|write_text|os\.environ|getenv|tempfile", text)
