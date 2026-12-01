# ruff: noqa: E501
"""PROD_SLICE=waitlist (owner, 12 Nov 2026; docs/runbooks/production-waitlist-slice.md, step 0).

deploy/production.sh runs as a DRY RUN (its default) with a fake `gcloud` and `supabase` on the PATH: nothing real is contacted, nothing is built. What the slice prints is what it would run: the API from the declared files (agents off, telephony off, scale to zero, two secrets), refusing to run without an explicit PRIVACY_VERSION."""

from __future__ import annotations

import os
import stat
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
SLICE_DIR = ROOT / "deploy" / "settings" / "production-waitlist"

ENV_FILE = """PROD_PROJECT_ID=prod-project-test
PROD_PROJECT_NUMBER=111222333
PROD_SUPABASE_REF=prodrefabcdefghij
PROD_WEB_ORIGIN=https://app.example.test
PROD_MAIL_DOMAIN=example.test
PROD_SCHEDULER_EMAIL=scheduler@example.test
"""


def tools(tmp: Path) -> dict[str, str]:
    bin_dir = tmp / "bin"
    bin_dir.mkdir(exist_ok=True)
    # gcloud: the API service does not exist yet (the very first revision); every other call succeeds quietly. supabase: the public key list.
    (bin_dir / "gcloud").write_text('#!/bin/sh\nif [ "$1 $2 $3" = "run services describe" ]; then exit 1; fi\nexit 0\n')
    (bin_dir / "supabase").write_text('#!/bin/sh\necho \'[{"type":"publishable","api_key":"sb_publishable_testkey"}]\'\n')
    for f in bin_dir.iterdir():
        f.chmod(f.stat().st_mode | stat.S_IEXEC)
    (tmp / "env.production").write_text(ENV_FILE)
    env = {k: v for k, v in os.environ.items() if not k.startswith(("PROD_", "PRIVACY_VERSION", "API_SETTINGS_DIR"))}
    env.update(PATH=f"{bin_dir}:{env['PATH']}", PROD_ENV_FILE=str(tmp / "env.production"))
    return env


def run(tmp: Path, *args: str, env_file: str = ENV_FILE, **extra: str) -> subprocess.CompletedProcess[str]:
    env = tools(tmp)
    (tmp / "env.production").write_text(env_file)
    env.update(extra)
    return subprocess.run(["bash", str(ROOT / "deploy" / "production.sh"), *args], cwd=ROOT, env=env, capture_output=True, text=True, timeout=120, check=False)  # noqa: S603, S607


def test_the_slice_refuses_to_run_without_an_explicit_privacy_version(tmp_path: Path) -> None:
    done = run(tmp_path, "deploy", "api", PROD_SLICE="waitlist")
    assert done.returncode != 0 and "PRIVACY_VERSION" in done.stderr and "gcloud run deploy" not in done.stdout


def test_the_slice_dry_run_deploys_the_api_from_the_declared_files_only(tmp_path: Path) -> None:
    done = run(tmp_path, "deploy", "api", PROD_SLICE="waitlist", PRIVACY_VERSION="2026-11-v1")
    out = done.stdout
    assert done.returncode == 0, done.stderr + out
    assert "DRY RUN: nothing was changed" in out
    deploy = next(line for line in out.splitlines() if "gcloud run deploy sme-api" in line)
    for must in ("PRIVACY_VERSION=2026-11-v1", "AGENTS_ENABLED=false", "TELEPHONY_MODE=off", "TELEPHONY_OUTBOUND=false", "CAPTCHA_PROVIDER=turnstile", "API_ENV=production",
                 "SUPABASE_URL=https://prodrefabcdefghij.supabase.co", "SUPABASE_PUBLISHABLE_KEY=sb_publishable_testkey", "API_CORS_ORIGINS=https://app.example.test",
                 "SUPPRESSION_HMAC_KEY=sme-suppression-hmac-key:latest", "CAPTCHA_SECRET=sme-turnstile-secret:latest", "--min-instances 0", "--cpu-throttling", "--max-instances 1"):
        assert must in deploy, must
    for never in ("ANTHROPIC", "PLIVO", "EXOTEL", "SARVAM", "CARTESIA", "WHATSAPP", "--no-cpu-throttling", "staging", "TELEPHONY_MODE=sandbox", "TELEPHONY_MODE=live"):
        assert never not in deploy, never
    assert "--no-traffic" in deploy, "a dry run prints the form later deploys use; cloudrun.sh drops it only for the very first revision of a service that does not exist yet (Cloud Run refuses it)"


def test_the_slice_adds_the_public_sites_origin_to_the_cors_fence_when_given(tmp_path: Path) -> None:
    done = run(tmp_path, "deploy", "api", PROD_SLICE="waitlist", PRIVACY_VERSION="2026-11-v1", PROD_SITE_ORIGIN="https://site.example.test")
    deploy = next(line for line in done.stdout.splitlines() if "gcloud run deploy sme-api" in line).replace("\\", "")   # (the printed command shell-quotes commas)
    assert "API_CORS_ORIGINS=https://site.example.test,https://app.example.test" in deploy


def test_the_slice_has_no_app_web_and_an_unknown_slice_is_refused(tmp_path: Path) -> None:
    web = run(tmp_path, "deploy", "web", PROD_SLICE="waitlist", PRIVACY_VERSION="2026-11-v1")
    assert web.returncode != 0 and "does not include the app web" in web.stderr
    every = run(tmp_path, "deploy", "all", PROD_SLICE="waitlist", PRIVACY_VERSION="2026-11-v1")
    assert every.returncode == 0, every.stderr
    assert "gcloud run deploy sme-web" not in every.stdout and "gcloud run deploy sme-api" in every.stdout
    assert run(tmp_path, "preflight", PROD_SLICE="nonsense").returncode != 0


def test_the_slice_worker_carries_the_mail_key_and_no_speech_key(tmp_path: Path) -> None:
    done = run(tmp_path, "deploy", "worker", PROD_SLICE="waitlist", PRIVACY_VERSION="2026-11-v1")
    assert done.returncode == 0, done.stderr
    assert "sme-resend-api-key" in done.stdout and "sarvam" not in done.stdout.lower()


def test_the_declared_slice_files_hold_no_telephony_llm_or_vendor_secret() -> None:
    env = (SLICE_DIR / "api.env").read_text()
    secrets = (SLICE_DIR / "api.secrets").read_text()
    assert "TELEPHONY_MODE=off" in env and "AGENTS_ENABLED=false" in env and "TASKS_DIALER=\n" in env
    names = {line.split("=")[0] for line in secrets.splitlines() if line and not line.startswith("#")}
    assert names == {"SUPPRESSION_HMAC_KEY", "CAPTCHA_SECRET"}
    scale = (SLICE_DIR / "api.scale").read_text()
    assert "min_instances=0" in scale and "max_instances=1" in scale


FULL_DIR = ROOT / "deploy" / "settings" / "production"


def test_the_full_stack_deploys_from_its_declared_files_sandbox_one_warm_instance(tmp_path: Path) -> None:
    done = run(tmp_path, "deploy", "api", PROD_SCHEDULER_EMAIL="scheduler@example.test")   # no PRIVACY_VERSION in the shell: the declared file (and the script default) say 2026-11-26, never a stale value
    assert done.returncode == 0, done.stderr + done.stdout
    deploy = next(line for line in done.stdout.splitlines() if "gcloud run deploy sme-api" in line).replace("\\", "")
    for must in ("TELEPHONY_MODE=sandbox", "TELEPHONY_OUTBOUND=true", "TELEPHONY_MAX_CONCURRENT=2", "TASKS_DIALER=|", "AGENTS_ENABLED=true", "PRIVACY_VERSION=2026-11-26", "TERMS_VERSION=2026-11-26", "SCHEDULER_EMAIL=scheduler@example.test",
                 "PUBLIC_BASE_URL=https://sme-api-111222333.asia-south1.run.app", "WORKSPACE_SECRETS_PROJECT=prod-project-test", "MAIL_FROM=noreply@example.test", "LLM_MODEL=claude-haiku-5-5",
                 "CONTACT_FORM=true", "CAPTCHA_PROVIDER=turnstile", "CAPTCHA_SECRET=sme-turnstile-secret:latest",   # release 2: the Turnstile check and the Talk-to-us form go together
                 "--no-cpu-throttling", "--min-instances 1", "--max-instances 1", "ANTHROPIC_API_KEY=sme-anthropic-api-key:latest", "PLIVO_AUTH_TOKEN=sme-plivo-auth-token:latest",
                 "TELEPHONY_SANDBOX_NUMBERS=sme-telephony-sandbox-numbers:latest", "SUPPRESSION_HMAC_KEY=sme-suppression-hmac-key:latest",
                 # VoiceLink, the only provider (24 Nov 2026): the provider word, the per-minute cost it charges, and the three secrets (bot address token, login)
                 "TELEPHONY_PROVIDER=voicelink", "TELEPHONY_COST_PAISE_PER_MINUTE=50", "TELEPHONY_COST_PAISE_PER_MINUTE_INBOUND=25", "TELEPHONY_COST_PULSE_S=60", "VOICELINK_WS_TOKEN=sme-voicelink-ws-token:latest", "VOICELINK_USERNAME=sme-voicelink-username:latest", "VOICELINK_PASSWORD=sme-voicelink-password:latest"):
        assert must in deploy, must
    # no WhatsApp Cloud API setting in production (WHATSAPP_*): only OUTBOX_WHATSAPP=true, which records the owner's own "I sent it" for a message sent by hand (owner, 28 Nov 2026)
    assert "OUTBOX_WHATSAPP=true" in deploy
    for never in ("TELEPHONY_MODE=live", "TELEPHONY_OUTBOUND=false", "WHATSAPP_", "staging", "1x0000000000000000000000000000000AA"):   # (never the staging TEST secret)
        assert never not in deploy, never


def test_the_full_stack_without_a_scheduler_account_is_refused(tmp_path: Path) -> None:
    done = run(tmp_path, "deploy", "api", env_file=ENV_FILE.replace("PROD_SCHEDULER_EMAIL=scheduler@example.test\n", ""))
    assert done.returncode != 0 and "PROD_SCHEDULER_EMAIL" in done.stderr


def test_the_declared_full_files_carry_no_value_that_is_not_for_git() -> None:
    env = (FULL_DIR / "api.env").read_text()
    assert "TELEPHONY_MODE=sandbox" in env and "TELEPHONY_OUTBOUND=true" in env and "TASKS_DIALER=\n" in env   # outbound is on only because the mode is still sandbox: the sandbox list is the fence
    for line in env.splitlines():
        if line.startswith("#") or not line.strip():
            continue
        name, _, value = line.partition("=")
        assert "sb_" not in value and "eyJ" not in value and "@" not in value.replace("@env:", ""), name   # no key, no token, no address in the file (only @env: placeholders)
    assert "min_instances=1" in (FULL_DIR / "api.scale").read_text() and "max_instances=1" in (FULL_DIR / "api.scale").read_text()


def test_every_setting_the_workers_declared_file_turns_on_is_passed_by_a_deploy_script() -> None:
    """1 Dec 2026: the declared file said EMPLOYEES=true and no deploy passed it, so the live job ran without it (since release 4)."""
    scripts = (ROOT / "deploy" / "production.sh").read_text() + (ROOT / "deploy" / "cloudrun.sh").read_text()
    names = [line.split("=", 1)[0] for line in (ROOT / "deploy" / "settings" / "production" / "worker.env").read_text().splitlines() if "=" in line and not line.startswith("#")]
    assert "EMPLOYEES" in names and [n for n in names if n not in scripts] == []
    assert "TELEPHONY_MAX_CALL_S=${TELEPHONY_MAX_CALL_S:-300},EMPLOYEES=true" in scripts


@pytest.mark.parametrize("slice_env", [{}, {"PROD_SLICE": "waitlist", "PRIVACY_VERSION": "2026-11-v1"}], ids=["full", "waitlist"])
def test_the_production_worker_never_gets_the_test_dialer(tmp_path: Path, slice_env: dict[str, str]) -> None:
    """1 Dec 2026: the test dialer writes made-up call results; production has an empty dialer, so calls wait."""
    done = run(tmp_path, "deploy", "worker", PROD_SCHEDULER_EMAIL="scheduler@example.test", OUTREACH_TEST_DIALER="allowed", **slice_env)
    assert "OUTREACH_DIALER=fake" not in done.stdout and "OUTREACH_TEST_DIALER" not in done.stdout
    assert "OUTREACH_TEST_DIALER" not in (ROOT / "deploy" / "settings" / "production" / "worker.env").read_text() + (ROOT / "deploy" / "settings" / "production" / "api.env").read_text()
    assert "OUTREACH_DIALER=\n" in (ROOT / "deploy" / "settings" / "production" / "worker.env").read_text()
    assert "OUTREACH_DIALER=fake" not in (ROOT / "deploy" / "production.sh").read_text()

