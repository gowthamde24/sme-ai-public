# ruff: noqa: E501
"""The number picker's declared settings (17 Dec 2026).

Staging declares the picker (the real run happens there first). Production declares it only as COMMENTED lines: merging this file must not switch anything on in production. The ids are public values; 0 means "not set" and the picker stays off."""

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


def test_production_declares_no_picker_setting_yet() -> None:
    declared = active("production")
    for name in NAMES:
        assert name not in declared, name


def test_production_keeps_the_picker_lines_ready_but_commented() -> None:
    text = (ROOT / "deploy" / "settings" / "production" / "api.env").read_text()
    for line in (
        "# PHONE_PICKER=true",
        "# KYC_PER_CLIENT=true",
        "# KYC_RETURN_URL=https://app.stack19.com/app",
        "# PICKER_CLIENT_ID=5879",
        "# PICKER_BOT_ID=1362",
    ):
        assert line in text, line


def test_staging_declares_the_picker_with_real_looking_values() -> None:
    declared = active("staging")
    assert declared["PHONE_PICKER"] == "true"
    assert declared["KYC_PER_CLIENT"] == "true"
    assert declared["KYC_RETURN_URL"].startswith(
        "https://staging.stack19.com/"
    )  # the API refuses a return address that is not https
    assert declared["PICKER_CLIENT_ID"] == "5879"
    assert declared["PICKER_BOT_ID"] == "1625"  # the staging bot "Stack19 Staging" (VoiceLink portal, 17 Dec); production's own bot is 1362, never used on staging
