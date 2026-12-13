"""The production settings of the WhatsApp first test (13 Dec 2026).

The real sender on the API too, the test fence never in git, every secret declared by name,
the fence required by the release script.
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
PROD = ROOT / "deploy" / "settings" / "production"
FENCE = "@env:WHATSAPP_ALLOWED_RECIPIENTS"


def pairs(name: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for line in (PROD / name).read_text().splitlines():
        if line.strip() and not line.startswith("#") and "=" in line:
            key, _, value = line.partition("=")
            out[key] = value
    return out


def test_the_api_sends_for_real_and_the_fence_is_not_in_git() -> None:
    api = pairs("api.env")
    assert api["OUTBOX_ADAPTER"] == "whatsapp"
    assert api["WHATSAPP_ALLOWED_RECIPIENTS"] == FENCE   # never a number in this public repository
    assert not re.search(r"[0-9]{8,}", api["WHATSAPP_ALLOWED_RECIPIENTS"])
    assert api["CHANNEL_AGENT_EMAIL"] == "@env:CHANNEL_AGENT_EMAIL"   # no address in the file
    assert api["WHATSAPP_MANUAL_ACCOUNT"] == "true"   # the first test only: removed after it
    assert "WHATSAPP_EMBEDDED_CONFIG_ID" not in api   # no Connect with Facebook yet
    assert "AUTO_REPLY_ENABLED" not in api   # no automatic replies
    assert "WHATSAPP_COEXISTENCE" not in api   # coexistence stays off


def test_the_worker_declares_the_same_sender_and_a_fence_that_is_not_for_git() -> None:
    worker = pairs("worker.env")
    assert worker["OUTBOX_ADAPTER"] == "whatsapp"
    assert worker["WHATSAPP_ALLOWED_RECIPIENTS"] == "@ignore"
    assert worker["WHATSAPP_ACCESS_TOKEN"] == "secret:sme-whatsapp-token:latest"
    assert "AUTO_REPLY_ENABLED" not in worker   # automatic replies are a later, separate switch


def test_every_secret_is_declared_by_name() -> None:
    secrets = pairs("api.secrets")
    want = {
        "WHATSAPP_ACCESS_TOKEN": "sme-whatsapp-token",
        "WHATSAPP_ACCESS_TOKENS": "sme-whatsapp-tokens",
        "WHATSAPP_APP_SECRET": "sme-whatsapp-app-secret",
        "WHATSAPP_VERIFY_TOKEN": "sme-whatsapp-verify-token",
        "CHANNEL_AGENT_PASSWORD": "sme-channel-agent-password",
    }
    assert {k: secrets[k] for k in want} == want


def test_the_release_script_refuses_a_worker_with_no_fence() -> None:
    text = (ROOT / "deploy" / "production.sh").read_text()
    guard = text.index("PROD_WHATSAPP=1 needs WHATSAPP_ALLOWED_RECIPIENTS")
    assert guard < text.index("OUTBOX_FOR_WORKER=whatsapp")   # the refusal comes first
    assert 'export WHATSAPP_ALLOWED_RECIPIENTS="${WHATSAPP_ALLOWED_RECIPIENTS-}"' in text
