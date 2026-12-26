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
    # gcloud: neither the API service nor the worker job exists yet (the very first deploy); every other call succeeds quietly. supabase: the public key list.
    (bin_dir / "gcloud").write_text('#!/bin/sh\ncase "$1 $2 $3" in "run services describe") exit 1 ;; "run jobs describe") echo "ERROR: Cannot find job" >&2; exit 1 ;; esac\nexit 0\n')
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
    done = run(tmp_path, "deploy", "api", PROD_SCHEDULER_EMAIL="scheduler@example.test", PROD_LIVE_OK="yes", PROD_OUTBOUND_OK="yes")   # (live inbound needs the owner's written go-live word) no PRIVACY_VERSION in the shell: the declared file (and the script default) say 2026-11-30, never a stale value
    assert done.returncode == 0, done.stderr + done.stdout
    deploy = next(line for line in done.stdout.splitlines() if "gcloud run deploy sme-api" in line).replace("\\", "")
    for must in ("TELEPHONY_MODE=live", "TELEPHONY_LIVE_CONFIRMED=true", "TELEPHONY_OUTBOUND=true", "TELEPHONY_MAX_CONCURRENT=10", "TASKS_DIALER=voicelink", "AGENTS_ENABLED=true", "PRIVACY_VERSION=2026-12-25", "TERMS_VERSION=2026-12-25", "SCHEDULER_EMAIL=scheduler@example.test",
                 "PUBLIC_BASE_URL=https://sme-api-111222333.asia-south1.run.app", "WORKSPACE_SECRETS_PROJECT=prod-project-test", "MAIL_FROM=noreply@example.test", "LLM_MODEL=claude-haiku-5-5",
                 "CONTACT_FORM=true", "CAPTCHA_PROVIDER=turnstile", "CAPTCHA_SECRET=sme-turnstile-secret:latest",   # release 2: the Turnstile check and the Talk-to-us form go together
                 "--no-cpu-throttling", "--min-instances 1", "--max-instances 1", "ANTHROPIC_API_KEY=sme-anthropic-api-key:latest", "PLIVO_AUTH_TOKEN=sme-plivo-auth-token:latest",
                 "TELEPHONY_SANDBOX_NUMBERS=sme-telephony-sandbox-numbers:latest", "SUPPRESSION_HMAC_KEY=sme-suppression-hmac-key:latest",
                 # VoiceLink, the only provider (24 Nov 2026): the provider word, the per-minute cost it charges, and the three secrets (bot address token, login)
                 "TELEPHONY_PROVIDER=voicelink", "TELEPHONY_COST_PAISE_PER_MINUTE=50", "TELEPHONY_COST_PAISE_PER_MINUTE_INBOUND=25", "TELEPHONY_COST_PULSE_S=60", "VOICELINK_WS_TOKEN=sme-voicelink-ws-token:latest", "VOICELINK_USERNAME=sme-voicelink-username:latest", "VOICELINK_PASSWORD=sme-voicelink-password:latest"):
        assert must in deploy, must
    # WhatsApp (16 Dec 2026): the declared sender and ids and the four secrets by name (test_production_whatsapp_settings.py pins the rest); OUTBOX_WHATSAPP=true records the owner's own "I sent it" for a message sent by hand (owner, 28 Nov 2026)
    assert "OUTBOX_WHATSAPP=true" in deploy
    for want in ("OUTBOX_ADAPTER=whatsapp", "WHATSAPP_APP_ID=1407102551140162", "CHANNEL_AGENT_EMAIL=channel-agent@example.test", "WHATSAPP_ACCESS_TOKEN=sme-whatsapp-token:latest", "WHATSAPP_APP_SECRET=sme-whatsapp-app-secret:latest",
                 "WHATSAPP_VERIFY_TOKEN=sme-whatsapp-verify-token:latest", "CHANNEL_AGENT_PASSWORD=sme-channel-agent-password:latest"):
        assert want in deploy, want
    assert "OUTBOUND_REAL=true" in deploy and "OUTREACH_DIAL_ROUTE=true" in deploy   # RC-OUT1, 21 Dec 2026
    assert "WHATSAPP_COEXISTENCE=true" in deploy   # RC-WA-APP, 23 Dec 2026
    for never in ("TELEPHONY_MODE=sandbox", "OUTBOUND_REAL=false", "TELEPHONY_OUTBOUND=false", "WHATSAPP_ALLOWED_RECIPIENTS", "staging", "1x0000000000000000000000000000000AA"):   # (never the staging TEST secret)
        assert never not in deploy, never


def test_the_full_stack_without_a_scheduler_account_is_refused(tmp_path: Path) -> None:
    done = run(tmp_path, "deploy", "api", env_file=ENV_FILE.replace("PROD_SCHEDULER_EMAIL=scheduler@example.test\n", ""))
    assert done.returncode != 0 and "PROD_SCHEDULER_EMAIL" in done.stderr


def test_the_declared_full_files_carry_no_value_that_is_not_for_git() -> None:
    env = (FULL_DIR / "api.env").read_text()
    assert "TELEPHONY_MODE=live" in env and "TELEPHONY_LIVE_CONFIRMED=true" in env and "TELEPHONY_OUTBOUND=true" in env and "\nTASKS_DIALER=voicelink\n" in env and "\nOUTBOUND_REAL=true\n" in env   # inbound is live since 17 Dec, real outbound since the owner's RC-OUT1 of 21 Dec 2026 (the global switch; each call still passes the gate)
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
    # the sign-in apps' two names are put together from the tool's word (PROD_WORKER_CRM_OAUTH=zoho,hubspot)
    for part in ("CLIENT_ID", "CLIENT_SECRET"):
        assert "CRM_PUSH_${upper}_" + part + "=sme-$tool-oauth-client-" in scripts
    composed = [n for n in names if n.startswith("CRM_PUSH_") and n.endswith(("_CLIENT_ID", "_CLIENT_SECRET"))]
    assert "EMPLOYEES" in names and [n for n in names if n not in scripts and n not in composed] == []
    assert "TELEPHONY_MAX_CALL_S=${TELEPHONY_MAX_CALL_S:-300},EMPLOYEES=true" in scripts


@pytest.mark.parametrize("slice_env", [{}, {"PROD_SLICE": "waitlist", "PRIVACY_VERSION": "2026-11-v1"}], ids=["full", "waitlist"])
def test_the_production_worker_never_gets_the_test_dialer(tmp_path: Path, slice_env: dict[str, str]) -> None:
    """1 Dec 2026: the test dialer writes made-up call results; production has an empty dialer, so calls wait."""
    done = run(tmp_path, "deploy", "worker", PROD_SCHEDULER_EMAIL="scheduler@example.test", OUTREACH_TEST_DIALER="allowed", **slice_env)
    assert "OUTREACH_DIALER=fake" not in done.stdout and "OUTREACH_TEST_DIALER" not in done.stdout
    assert "OUTREACH_TEST_DIALER" not in (ROOT / "deploy" / "settings" / "production" / "worker.env").read_text() + (ROOT / "deploy" / "settings" / "production" / "api.env").read_text()
    assert "OUTREACH_DIALER=voicelink\n" in (ROOT / "deploy" / "settings" / "production" / "worker.env").read_text()
    assert "OUTREACH_DIALER=fake" not in (ROOT / "deploy" / "production.sh").read_text()



# ------------------------------------------------------------------------------------------------ the connector switches of the worker (S0, 7 Dec 2026)
NEW_WORKER_WORDS = ("CRM_PUSH", "CRM_PULL", "GOOGLE_CALENDAR", "GOOGLE_OAUTH", "GOOGLE_SHEETS", "WORKSPACE_SECRETS", "PUBLIC_BASE_URL", "oauth-client", "add-iam-policy-binding sme-", "INDIAMART", "META_LEADS", "META_CONNECT")


def worker_line(done: subprocess.CompletedProcess[str]) -> str:
    assert done.returncode == 0, done.stderr + done.stdout
    return next(line for line in done.stdout.splitlines() if "gcloud run jobs deploy sme-worker" in line).replace("\\", "")


def test_without_a_switch_the_production_worker_gets_no_connector_setting_at_all(tmp_path: Path) -> None:
    done = run(tmp_path, "deploy", "worker")
    line = worker_line(done)
    for word in NEW_WORKER_WORDS:
        assert word not in line, word
    assert "NEEDS (IAM" not in done.stdout or "sme-ws-" not in done.stdout


def test_each_connector_switch_adds_exactly_its_own_settings_and_prints_the_grants_without_running_them(tmp_path: Path) -> None:
    done = run(tmp_path, "deploy", "worker", PROD_WORKER_CRM_PUSH="1", PROD_WORKER_CRM_PULL="1", PROD_WORKER_CRM_OAUTH="zoho,hubspot", PROD_WORKER_GOOGLE_CALENDAR="1", PROD_WORKER_GOOGLE_SHEETS="1")
    line = worker_line(done)
    for must in ("CRM_PUSH=on", "CRM_PULL=on", "GOOGLE_CALENDAR=on", "WORKSPACE_SECRETS=gcp", "WORKSPACE_SECRETS_PROJECT=prod-project-test", "PUBLIC_BASE_URL=https://sme-api-111222333.asia-south1.run.app",
                 "CRM_PUSH_ZOHO_CLIENT_ID=sme-zoho-oauth-client-id:latest", "CRM_PUSH_HUBSPOT_CLIENT_SECRET=sme-hubspot-oauth-client-secret:latest",
                 "GOOGLE_OAUTH_CLIENT_ID=sme-google-oauth-client-id:latest", "GOOGLE_SHEETS_SERVICE_ACCOUNT_KEY=sme-google-sheets-sa-key:latest"):
        assert must in line, must
    assert "PIPEDRIVE" not in line and "SALESFORCE" not in line and line.count("WORKSPACE_SECRETS=gcp") == 1
    assert "add-iam-policy-binding sme-zoho-oauth-client-id" in done.stdout and "sme-ws-*" in done.stdout
    assert "gcloud secrets add-iam-policy-binding" not in "".join(x for x in done.stdout.splitlines() if not x.startswith("NEEDS")), "a grant is only ever printed"


def test_the_finisher_switch_prints_the_one_secret_grant_the_worker_needs_and_runs_none(tmp_path: Path) -> None:
    on = run(tmp_path, "deploy", "worker", PROD_WORKER_NUMBERS="1")
    assert "VOICELINK_WS_TOKEN=sme-voicelink-ws-token:latest" in worker_line(on)
    grants = [x for x in on.stdout.splitlines() if x.startswith("NEEDS (IAM") and "add-iam-policy-binding" in x]
    assert len(grants) == 1 and "add-iam-policy-binding sme-voicelink-ws-token" in grants[0] and "serviceAccount:sme-worker-run@" in grants[0]
    assert "gcloud secrets add-iam-policy-binding" not in "".join(x for x in on.stdout.splitlines() if not x.startswith("NEEDS")), "a grant is only ever printed"
    off = run(tmp_path, "deploy", "worker")
    assert "sme-voicelink-ws-token" not in off.stdout


def test_one_switch_alone_and_webhooks_with_crm_keep_one_store_line(tmp_path: Path) -> None:
    only = worker_line(run(tmp_path, "deploy", "worker", PROD_WORKER_GOOGLE_SHEETS="1"))
    assert "GOOGLE_SHEETS_SERVICE_ACCOUNT_KEY" in only and "CRM_PUSH=on" not in only and "WORKSPACE_SECRETS" not in only
    both = worker_line(run(tmp_path, "deploy", "worker", PROD_WORKER_CRM_PUSH="1", PROD_WORKER_WEBHOOKS_OUT="1"))
    assert "WEBHOOKS_OUT=on" in both and "CRM_PUSH=on" in both and both.count("WORKSPACE_SECRETS=gcp") == 1


def test_the_lead_switches_add_their_own_settings_and_the_one_secret(tmp_path: Path) -> None:
    pull = worker_line(run(tmp_path, "deploy", "worker", PROD_WORKER_INDIAMART_PULL="1"))
    assert "INDIAMART_PULL=on" in pull and "WORKSPACE_SECRETS=gcp" in pull and "META_" not in pull
    done = run(tmp_path, "deploy", "worker", PROD_WORKER_META_LEADS="1", PROD_META_LEADS_APP_ID="123456789012345")
    meta = worker_line(done)
    for must in ("META_LEADS_CONNECT=on", "META_LEAD_PROVIDER=graph", "META_LEADS_APP_ID=123456789012345", "META_CONNECT_TENANTS=none", "META_LEADS_APP_SECRET=sme-meta-leads-app-secret:latest"):
        assert must in meta, must
    assert "INDIAMART" not in meta and "add-iam-policy-binding sme-meta-leads-app-secret" in done.stdout


@pytest.mark.parametrize("extra", [{"PROD_WORKER_META_LEADS": "1"}, {"PROD_WORKER_META_LEADS": "1", "PROD_META_LEADS_APP_ID": "1,X=1"}, {"PROD_WORKER_META_LEADS": "1", "PROD_META_LEADS_APP_ID": "123456", "PROD_META_CONNECT_TENANTS": "a,b"}, {"PROD_WORKER_CRM_PULL": "1"}, {"PROD_WORKER_CRM_OAUTH": "zoho"}, {"PROD_WORKER_CRM_PUSH": "1", "PROD_WORKER_CRM_OAUTH": "salesforce"}, {"PROD_WORKER_CRM_PUSH": "1", "PROD_WORKER_CRM_OAUTH": "zoho,typo"}])
def test_a_wrong_switch_is_refused_before_anything_is_built(tmp_path: Path, extra: dict[str, str]) -> None:
    done = run(tmp_path, "deploy", "all", **extra)
    assert done.returncode == 2 and "REFUSED" in done.stderr and "gcloud run deploy" not in done.stdout and "gcloud run jobs deploy" not in done.stdout


def test_the_declared_worker_is_what_a_deploy_with_the_switches_on_passes(tmp_path: Path) -> None:
    """8 Dec 2026, switch-on of sending results, bringing leads in and the Zoho and HubSpot sign-ins: the command of
    a worker deploy with those three switches carries every connector line the declared file names."""
    line = worker_line(run(tmp_path, "deploy", "worker", PROD_SCHEDULER_EMAIL="scheduler@example.test", PROD_VOICELINK="1", PROD_WORKER_CRM_PUSH="1", PROD_WORKER_CRM_PULL="1",  # noqa: E501
                           PROD_WORKER_CRM_OAUTH="zoho,hubspot"))
    declared = dict(row.split("=", 1) for row in (ROOT / "deploy" / "settings" / "production" / "worker.env").read_text().splitlines() if "=" in row and not row.startswith("#"))  # noqa: E501
    connectors = [n for n in declared if n.startswith(("CRM_", "WORKSPACE_SECRETS")) or n == "PUBLIC_BASE_URL"]
    assert len(connectors) == 9
    for name in connectors:
        value = declared[name].removeprefix("secret:")
        if name in ("PUBLIC_BASE_URL", "WORKSPACE_SECRETS_PROJECT"):   # the harness has its own project
            assert f"{name}=" in line, name
        else:
            assert f"{name}={value}" in line, name
    assert "GOOGLE_" not in line and "WEBHOOKS_OUT" not in line and "pipedrive" not in line.lower() and "salesforce" not in line.lower()


def test_the_declared_finisher_lines_are_what_the_numbers_switch_passes(tmp_path: Path) -> None:
    """18 Dec 2026 (RC-SET1): the four lines the live worker got are declared, with the values the switch passes, so the next worker deploy shows no drift."""
    line = worker_line(run(tmp_path, "deploy", "worker", PROD_WORKER_NUMBERS="1"))
    declared = dict(row.split("=", 1) for row in (ROOT / "deploy" / "settings" / "production" / "worker.env").read_text().splitlines() if "=" in row and not row.startswith("#"))  # noqa: E501
    api = dict(row.split("=", 1) for row in (ROOT / "deploy" / "settings" / "production" / "api.env").read_text().splitlines() if "=" in row and not row.startswith("#"))  # noqa: E501
    assert declared["NUMBER_FINISHER"] == "true" and "NUMBER_FINISHER=true" in line
    for name in ("PICKER_CLIENT_ID", "PICKER_BOT_ID"):
        assert declared[name] == api[name] and f"{name}={declared[name]}" in line, name
    assert declared["VOICELINK_WS_TOKEN"] == "secret:sme-voicelink-ws-token:latest" and "VOICELINK_WS_TOKEN=sme-voicelink-ws-token:latest" in line
    assert declared.get("VOICELINK_RENEWALS") == "alert"
    channels = worker_line(run(tmp_path, "deploy", "worker", PROD_WORKER_VL_CHANNELS="1"))
    for name in ("VOICELINK_CHANNEL_SUPPLY", "VOICELINK_CHANNEL_BUY"):   # RC-SET3, live since 19 Dec 2026
        assert declared[name] == "true" and f"{name}=true" in channels, name


def test_the_extra_lines_reach_the_worker_with_the_same_limits_as_the_api(tmp_path: Path) -> None:
    """EXTRA-LINES-ON (draft, 24 Dec 2026): without EXTRA_LINES on the worker every line bought through the API is refunded after 15 minutes; the pool's limits are the API's own values."""
    declared = dict(row.split("=", 1) for row in (ROOT / "deploy" / "settings" / "production" / "worker.env").read_text().splitlines() if "=" in row and not row.startswith("#"))  # noqa: E501
    api = dict(row.split("=", 1) for row in (ROOT / "deploy" / "settings" / "production" / "api.env").read_text().splitlines() if "=" in row and not row.startswith("#"))  # noqa: E501
    for name, value in (("EXTRA_LINES", "true"), ("VOICELINK_CHANNEL_SUPPLY", "true"), ("VOICELINK_CHANNEL_BUY", "true"), ("VOICELINK_CHANNEL_BUYS_PER_DAY", "5"), ("VOICELINK_CHANNEL_MONTHLY_MAX", "20")):
        assert declared[name] == api[name] == value, name
    assert api["CAPACITY_WARN_AT"] == "7"
    channels = worker_line(run(tmp_path, "deploy", "worker", PROD_WORKER_VL_CHANNELS="1"))
    assert "VOICELINK_CHANNEL_BUYS_PER_DAY=5" in channels and "VOICELINK_CHANNEL_MONTHLY_MAX=20" in channels and "EXTRA_LINES" not in channels
    alone = run(tmp_path, "deploy", "worker", PROD_WORKER_EXTRA_LINES="1")
    assert alone.returncode != 0 and "PROD_WORKER_VL_CHANNELS=1 and PROD_VOICELINK=1" in alone.stdout + alone.stderr and "gcloud run jobs deploy" not in alone.stdout
    everything = run(tmp_path, "deploy", "all", PROD_WORKER_EXTRA_LINES="1", PROD_SCHEDULER_EMAIL="scheduler@example.test", PROD_LIVE_OK="yes", PROD_OUTBOUND_OK="yes")   # the half-set state stops BEFORE the API is moved (review of #1775)
    assert everything.returncode != 0 and "PROD_WORKER_VL_CHANNELS=1 and PROD_VOICELINK=1" in everything.stdout + everything.stderr
    assert "gcloud run deploy sme-api" not in everything.stdout and "gcloud run jobs deploy" not in everything.stdout
    on = worker_line(run(tmp_path, "deploy", "worker", PROD_WORKER_EXTRA_LINES="1", PROD_WORKER_VL_CHANNELS="1", PROD_VOICELINK="1"))
    assert "EXTRA_LINES=true" in on and "VOICELINK_CHANNEL_BUY=true" in on and "VOICELINK_USERNAME=sme-voicelink-username:latest" in on
    assert "EXTRA_LINES" not in worker_line(run(tmp_path, "deploy", "worker"))


def test_the_declared_live_mode_is_refused_without_the_owners_go_live_word(tmp_path: Path) -> None:
    done = run(tmp_path, "deploy", "api", PROD_SCHEDULER_EMAIL="scheduler@example.test", PROD_OUTBOUND_OK="yes")
    assert done.returncode != 0 and "PROD_LIVE_OK" in done.stderr


def test_the_outreach_dialer_switch_needs_the_owners_outbound_word(tmp_path: Path) -> None:
    """19 Dec 2026 (RC-OUT1): the worker places real speed-to-lead calls only with PROD_WORKER_OUTREACH=1 AND PROD_OUTBOUND_OK=yes; without them OUTREACH_DIALER stays empty."""
    off = worker_line(run(tmp_path, "deploy", "worker"))
    assert "OUTREACH_DIALER=," in off and "OUTREACH_DIALER=voicelink" not in off and "OUTREACH_API_URL" not in off
    refused = run(tmp_path, "deploy", "worker", PROD_WORKER_OUTREACH="1")
    assert refused.returncode != 0 and "PROD_OUTBOUND_OK=yes" in refused.stdout + refused.stderr and "gcloud run jobs deploy" not in refused.stdout
    on = worker_line(run(tmp_path, "deploy", "worker", PROD_WORKER_OUTREACH="1", PROD_OUTBOUND_OK="yes"))
    assert "OUTREACH_DIALER=voicelink" in on and "OUTREACH_DIALER=," not in on
    assert "OUTREACH_API_URL=https://sme-api-" in on and "OUTREACH_CALLS_PER_RUN=5" in on
    assert "OUTREACH_CALLS_PER_RUN=1" in worker_line(run(tmp_path, "deploy", "worker", PROD_WORKER_OUTREACH="1", PROD_OUTBOUND_OK="yes", PROD_OUTREACH_CALLS_PER_RUN="1"))
    bad = run(tmp_path, "deploy", "worker", PROD_WORKER_OUTREACH="1", PROD_OUTBOUND_OK="yes", PROD_OUTREACH_CALLS_PER_RUN="lots")
    assert bad.returncode != 0


def test_the_api_side_of_real_outbound_is_guarded_by_the_same_word(tmp_path: Path) -> None:
    """The declared API file may turn on OUTBOUND_REAL / OUTREACH_DIAL_ROUTE only with PROD_OUTBOUND_OK=yes (a routine code release can never switch real outbound on)."""
    script = (ROOT / "deploy" / "production.sh").read_text()
    assert "grep -qE '^(OUTBOUND_REAL|OUTREACH_DIAL_ROUTE)=true'" in script and '"${PROD_OUTBOUND_OK:-}" != yes' in script
    declared = (ROOT / "deploy" / "settings" / "production" / "api.env").read_text()
    assert "\nOUTBOUND_REAL=true\n" in declared and "\nOUTREACH_DIAL_ROUTE=true\n" in declared, "declared by RC-OUT1, 21 Dec 2026"
    refused = run(tmp_path, "deploy", "api", PROD_SCHEDULER_EMAIL="scheduler@example.test", PROD_LIVE_OK="yes")
    assert refused.returncode != 0 and "PROD_OUTBOUND_OK=yes" in refused.stdout + refused.stderr and "gcloud run deploy" not in refused.stdout, "a deploy without the word stops"
    worker = dict(row.split("=", 1) for row in (ROOT / "deploy" / "settings" / "production" / "worker.env").read_text().splitlines() if "=" in row and not row.startswith("#"))
    assert worker["OUTREACH_API_URL"] == worker["PUBLIC_BASE_URL"] and worker["OUTREACH_CALLS_PER_RUN"] == "5"


def test_employee_copy_is_declared_for_the_api_and_the_web_only() -> None:
    """SWITCH-EMPLOYEES (owner, 26 Dec 2026): copies of the main assistant on in the API (true) and the web (1, flag.ts compares "1"); the worker never reads it."""
    def pairs(name: str) -> dict[str, str]:
        lines = (ROOT / name).read_text(encoding="utf-8").splitlines()
        found: dict[str, str] = {}
        for line in lines:
            if line and not line.startswith("#") and "=" in line:
                key, value = line.split("=", 1)
                found[key] = value
        return found
    assert pairs("deploy/settings/production/api.env").get("EMPLOYEE_COPY") == "true"
    assert pairs("deploy/settings/production/web.env").get("EMPLOYEE_COPY") == "1"
    assert pairs("deploy/production-web-flags.env").get("EMPLOYEE_COPY") == "1"
    assert "EMPLOYEE_COPY" not in pairs("deploy/settings/production/worker.env")


def test_the_whatsapp_switches_reach_the_worker_only_behind_their_own_switch(tmp_path: Path) -> None:
    """SWITCH-WHATSAPP (owner, 26 Dec 2026): the worker gets VISIT_CONFIRM_WHATSAPP and COULD_NOT_ANSWER only with PROD_WORKER_WHATSAPP_SWITCHES=1, never SEND_ON_REQUEST."""
    on = worker_line(run(tmp_path, "deploy", "worker", PROD_WORKER_WHATSAPP_SWITCHES="1"))
    assert "VISIT_CONFIRM_WHATSAPP=true" in on and "COULD_NOT_ANSWER=true" in on and "SEND_ON_REQUEST" not in on
    off = worker_line(run(tmp_path, "deploy", "worker"))
    assert "VISIT_CONFIRM_WHATSAPP" not in off and "COULD_NOT_ANSWER" not in off
