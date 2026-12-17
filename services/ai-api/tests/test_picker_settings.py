# ruff: noqa: E501
"""The number picker's declared settings (17 Dec 2026).

Staging and production both declare the picker (production: owner decision 17 Dec 23:10 CET, no real purchase on staging, the one real purchase happens on production). The database switch app.operator_set_number_picker stays off until the owner's sentence. The ids are public values; 0 means "not set" and the picker stays off."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
NAMES = ("PHONE_PICKER", "KYC_PER_CLIENT", "KYC_RETURN_URL", "PICKER_CLIENT_ID", "PICKER_BOT_ID")


def active(env: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for line in (ROOT / "deploy" / "settings" / env / "api.env").read_text().splitlines():
        if line.strip() and not line.startswith("#") and "=" in line:
            key, _, value = line.partition("=")
            out[key] = value
    return out


def test_production_declares_the_picker_with_the_real_ids() -> None:
    declared = active("production")
    assert declared["PHONE_PICKER"] == "true"
    assert declared["KYC_PER_CLIENT"] == "true"
    assert declared["KYC_RETURN_URL"] == "https://app.stack19.com/app"
    assert declared["PICKER_CLIENT_ID"] == "5879"  # our reseller client (stack19.client)
    assert declared["PICKER_BOT_ID"] == "1362"  # the bot "Stack19" that carries PRODUCTION's address: never the staging bot


def test_production_and_staging_use_different_bots() -> None:
    assert active("production")["PICKER_BOT_ID"] != active("staging")["PICKER_BOT_ID"]


def test_staging_declares_the_picker_with_real_looking_values() -> None:
    declared = active("staging")
    assert declared["PHONE_PICKER"] == "true"
    assert declared["KYC_PER_CLIENT"] == "true"
    assert declared["KYC_RETURN_URL"].startswith(
        "https://staging.stack19.com/"
    )  # the API refuses a return address that is not https
    assert declared["PICKER_CLIENT_ID"] == "5879"
    assert declared["PICKER_BOT_ID"] == "1625"  # the staging bot "Stack19 Staging" (VoiceLink portal, 17 Dec); production's own bot is 1362, never used on staging
