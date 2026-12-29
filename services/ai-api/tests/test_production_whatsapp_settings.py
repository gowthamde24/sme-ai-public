# ruff: noqa: E501
"""The production settings that connect WhatsApp (16 Dec 2026): declared, nothing sending.

The sending itself is the database switch app.operator_set_outbox(true), never a setting: no file may name it. The fence is UNSET at launch (an empty one would let nothing out), coexistence and automatic
replies stay off, and every secret is declared by name only.
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

from tests.test_production_slice import ROOT, run, worker_line

PROD = ROOT / "deploy" / "settings" / "production"


def pairs(name: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for line in (PROD / name).read_text().splitlines():
        if line.strip() and not line.startswith("#") and "=" in line:
            key, _, value = line.partition("=")
            out[key] = value
    return out


def test_the_api_declares_the_production_app_the_real_sender_and_the_webhook_sign_in() -> None:
    api = pairs("api.env")
    assert api["WHATSAPP_APP_ID"] == "1407102551140162"
    assert api["WHATSAPP_EMBEDDED_CONFIG_ID"] == "1141606261911446"
    assert api["WHATSAPP_EMBEDDED_VERSION"] == "v5"
    assert api["WHATSAPP_GRAPH_VERSION"] == "v25.0"
    assert api["OUTBOX_ADAPTER"] == "whatsapp"
    assert api["CHANNEL_AGENT_EMAIL"] == "@env:CHANNEL_AGENT_EMAIL"   # no address in the file; production.sh builds channel-agent@<mail domain>


def test_coexistence_is_on_for_the_api_only() -> None:
    """The owner's line RC-WA-APP (23 Dec 2026): a business may keep its WhatsApp Business app on the phone. The API reads it (Connect and the webhook); the worker has no use for it."""
    assert pairs("api.env")["WHATSAPP_COEXISTENCE"] == "true"
    assert "WHATSAPP_COEXISTENCE" not in pairs("worker.env")


def test_the_fence_is_not_declared_and_automatic_replies_are_declared_exactly() -> None:
    for name in ("api.env", "worker.env"):
        declared = pairs(name)
        for off in ("WHATSAPP_ALLOWED_RECIPIENTS", "WHATSAPP_PHONE_NUMBER_ID", "WHATSAPP_WABA_ID", "WHATSAPP_MANUAL_ACCOUNT", "AUTO_REPLY_LISTS"):
            assert off not in declared, f"{name}: {off}"
    # AUTOMATIC WHATSAPP REPLIES (owner line AUTO-REPLY-ON): on in both; the worker's start time is set at the release (PROD_AUTO_REPLY_SINCE), so its value is not for git
    assert pairs("api.env")["AUTO_REPLY_ENABLED"] == "true" and "AUTO_REPLY_SINCE" not in pairs("api.env")
    # CUSTOMERS' PHOTOS (FINAL-DB-30DEC): the same value on the API and the worker; the worker gets it from its own switch in production.sh
    assert pairs("api.env")["CUSTOMER_PHOTOS"] == "true" and pairs("worker.env")["CUSTOMER_PHOTOS"] == "true"
    assert 'PROD_WORKER_CUSTOMER_PHOTOS:-0}" != 1 ] || W_ENV="$W_ENV,CUSTOMER_PHOTOS=true"' in (PROD.parents[1] / "production.sh").read_text()
    worker = pairs("worker.env")
    assert {k: worker[k] for k in ("AUTO_REPLY_ENABLED", "AUTO_REPLY_MODEL", "AUTO_REPLY_SINCE", "ANTHROPIC_API_KEY")} == {"AUTO_REPLY_ENABLED": "true", "AUTO_REPLY_MODEL": "claude-haiku-5-5", "AUTO_REPLY_SINCE": "@ignore", "ANTHROPIC_API_KEY": "secret:sme-anthropic-api-key:latest"}
    for name in ("api.env", "worker.env", "api.secrets"):   # the sending switch is a database statement, not a setting
        assert "operator_set_outbox" not in "\n".join(line for line in (PROD / name).read_text().splitlines() if not line.startswith("#")), name


def test_every_secret_is_declared_by_name_and_no_value_is_in_git() -> None:
    secrets = pairs("api.secrets")
    want = {"WHATSAPP_ACCESS_TOKEN": "sme-whatsapp-token", "WHATSAPP_APP_SECRET": "sme-whatsapp-app-secret", "WHATSAPP_VERIFY_TOKEN": "sme-whatsapp-verify-token", "CHANNEL_AGENT_PASSWORD": "sme-channel-agent-password"}
    assert {k: secrets[k] for k in want} == want
    worker = pairs("worker.env")
    assert worker["WHATSAPP_ACCESS_TOKEN"] == "secret:sme-whatsapp-token:latest"
    for name in ("api.env", "worker.env"):
        for key, value in pairs(name).items():
            if key.startswith("WHATSAPP_"):
                assert not re.search(r"EAA|sk_|[0-9]{10,}[;,]", value), f"{name}: {key}"


def test_the_worker_declares_the_same_sender_and_its_three_switches() -> None:
    worker = pairs("worker.env")
    assert worker["OUTBOX_ADAPTER"] == "whatsapp" and worker["WHATSAPP_GRAPH_VERSION"] == "v25.0"
    assert worker["TOKEN_EXPIRY_CHECK"] == "true" and worker["TEMPLATE_SYNC"] == "true"


def test_the_worker_release_sends_whatsapp_only_behind_its_switch_and_never_with_an_empty_fence(tmp_path: Path) -> None:
    off = worker_line(run(tmp_path, "deploy", "worker"))
    for word in ("WHATSAPP", "OUTBOX_ADAPTER=whatsapp", "TOKEN_EXPIRY_CHECK", "TEMPLATE_SYNC", "AUTO_REPLY"):
        assert word not in off, word
    on = worker_line(run(tmp_path, "deploy", "worker", PROD_WHATSAPP="1", PROD_WORKER_TOKEN_EXPIRY="1", PROD_WORKER_TEMPLATE_SYNC="1"))
    for want in ("OUTBOX_ADAPTER=whatsapp", "WHATSAPP_GRAPH_VERSION=v25.0", "WHATSAPP_ACCESS_TOKEN=sme-whatsapp-token:latest", "TOKEN_EXPIRY_CHECK=true", "TEMPLATE_SYNC=true"):
        assert want in on, want
    for never in ("WHATSAPP_ALLOWED_RECIPIENTS", "AUTO_REPLY"):   # nothing typed = the setting is not set at all (an empty one would block every message)
        assert never not in on, never
    fenced = worker_line(run(tmp_path, "deploy", "worker", PROD_WHATSAPP="1", WHATSAPP_ALLOWED_RECIPIENTS="910000000001"))
    assert "WHATSAPP_ALLOWED_RECIPIENTS=910000000001" in fenced   # a typed fence still travels


def test_the_release_script_has_no_sending_switch() -> None:
    script = (ROOT / "deploy" / "production.sh").read_text()
    assert "operator_set_outbox" not in "\n".join(line for line in script.splitlines() if not line.lstrip().startswith("#"))
    assert subprocess.run(["bash", "-n", str(ROOT / "deploy" / "production.sh")], check=False).returncode == 0  # noqa: S603, S607
