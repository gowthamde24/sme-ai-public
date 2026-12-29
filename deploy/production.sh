#!/usr/bin/env bash
# The PRODUCTION stack on Google Cloud Run (asia-south1) + the production Supabase project (Mumbai). Written 11 Nov 2026 (owner: production by 30 Nov, plan docs/runbooks/production-bringup.md).
# NOTHING IS RUN BY DEFAULT: every deploy is a DRY RUN that prints the commands. To act: --execute AND PROD_CONFIRM=<the short commit id printed by `preflight`> AND a clean checkout of main that equals origin/main.
# It is a separate script from deploy/staging.sh on purpose: the two can never touch each other's project (both ids are checked against each other here), and production carries none of staging's test fences.
#
#   deploy/production.sh preflight                       the checks only (read-only): ids, secrets that must exist, git state; prints the commit id to confirm
#   deploy/production.sh status                          services, jobs, schedules, live revisions
#   deploy/production.sh deploy [api|web|worker|all] [--execute]
#   PROD_SLICE=waitlist deploy/production.sh deploy [api|worker|all] [--execute]    the waitlist slice (docs/runbooks/production-waitlist-slice.md): the API from the declared files in deploy/settings/production-waitlist/
#                                                        (agents off, telephony off, scale to zero, secrets: the suppression key and the captcha secret), plus the worker. `web` is refused (the app is not in the slice). Needs an explicit
#                                                        PRIVACY_VERSION (the owner-approved text's version string; the form accepts consent to exactly that text).
#   deploy/production.sh rollback <sme-api|sme-web> [REVISION] [--execute]   100 % of traffic to REVISION (default: the one before the live one)
#   deploy/production.sh latest <sme-api|sme-web> [--execute]                undo a rollback
#
# Public values come from deploy/.env.production (see deploy/production.env.example). No secret is read, printed or stored here: every server-side secret is a Secret Manager reference
# created by the owner with a hidden prompt (`deploy/cloudrun.sh secrets`, or `gcloud secrets create ... --data-file=-` on stdin).
set -euo pipefail
cd "$(dirname "$0")/.."

STAGING_PROJECT_ID="project-2757c07e-37d2-4167-88f"; STAGING_SUPABASE_REF="uiallwgywitryxatcqxf"
ENV_FILE="${PROD_ENV_FILE:-deploy/.env.production}"
[ -f "$ENV_FILE" ] || { echo "missing $ENV_FILE: copy deploy/production.env.example to it and fill in the public ids (docs/runbooks/production-bringup.md, step 1)" >&2; exit 2; }
set -a; . "$ENV_FILE"; set +a
for v in PROD_PROJECT_ID PROD_PROJECT_NUMBER PROD_SUPABASE_REF PROD_WEB_ORIGIN PROD_MAIL_DOMAIN; do
  [ -n "${!v:-}" ] || { echo "$v is empty in $ENV_FILE" >&2; exit 2; }
done
[ "$PROD_PROJECT_ID" != "$STAGING_PROJECT_ID" ] || { echo "REFUSED: PROD_PROJECT_ID is the STAGING project" >&2; exit 2; }
[ "$PROD_SUPABASE_REF" != "$STAGING_SUPABASE_REF" ] || { echo "REFUSED: PROD_SUPABASE_REF is the STAGING database" >&2; exit 2; }
case "$PROD_WEB_ORIGIN" in https://*) ;; *) echo "PROD_WEB_ORIGIN must be https" >&2; exit 2 ;; esac
case "$PROD_WEB_ORIGIN" in *staging*) echo "REFUSED: PROD_WEB_ORIGIN names staging" >&2; exit 2 ;; esac
PROJECT_ID="$PROD_PROJECT_ID"; PROJECT_NUMBER="$PROD_PROJECT_NUMBER"; REGION="asia-south1"; export PROJECT_ID REGION

cmd="${1:-}"; shift || true
execute=""; what="all"; args=()
for arg in "$@"; do case "$arg" in --execute) execute="--execute" ;; api | web | worker | all) what="$arg" ;; *) args+=("$arg") ;; esac; done

# PROD_SLICE: "" = the full stack (the phone, the app), "waitlist" = the waitlist slice only (owner, 12 Nov 2026).
slice="${PROD_SLICE:-}"
case "$slice" in "" | waitlist) ;; *) echo "PROD_SLICE must be empty or waitlist" >&2; exit 2 ;; esac
do_api=false; do_web=false; do_worker=false
case "$what" in api) do_api=true ;; web) do_web=true ;; worker) do_worker=true ;; all) do_api=true; do_web=true; do_worker=true ;; esac
if [ -n "$slice" ]; then
  [ "$what" != web ] || { echo "REFUSED: PROD_SLICE=$slice does not include the app web (the public site moves separately, website-go-live.md step 8)" >&2; exit 2; }
  do_web=false
fi

# the secrets production needs (names only). REQUIRED ones must exist before any --execute; OPTIONAL ones are mounted only when present.
if [ "$slice" = waitlist ]; then
  REQUIRED_SECRETS=(sme-suppression-hmac-key sme-turnstile-secret sme-scheduler-password sme-resend-api-key)
else
  REQUIRED_SECRETS=(sme-suppression-hmac-key sme-scheduler-password sme-resend-api-key sme-meta-capi-token sme-anthropic-api-key sme-sarvam-api-key sme-cartesia-api-key sme-plivo-auth-id sme-plivo-auth-token sme-exotel-stream-secret sme-telephony-sandbox-numbers)
fi

short="$(git rev-parse --short HEAD)"
git_ok() {
  [ -z "$(git status --porcelain)" ] || { echo "REFUSED: the working tree is not clean" >&2; return 1; }
  [ "$(git rev-parse --abbrev-ref HEAD)" = "main" ] || { echo "REFUSED: not on main" >&2; return 1; }
  git fetch -q origin main
  [ "$(git rev-parse HEAD)" = "$(git rev-parse origin/main)" ] || { echo "REFUSED: HEAD is not origin/main" >&2; return 1; }
}
missing_secrets() {
  local m=()
  for s in "${REQUIRED_SECRETS[@]}"; do gcloud secrets describe "$s" --project "$PROJECT_ID" >/dev/null 2>&1 || m+=("$s"); done
  [ ${#m[@]} -eq 0 ] || { printf 'missing secret: %s\n' "${m[@]}" >&2; return 1; }
}

case "$cmd" in
  preflight)
    echo "project: $PROJECT_ID   supabase: $PROD_SUPABASE_REF   web: $PROD_WEB_ORIGIN"
    git_ok && echo "git: clean, main == origin/main"
    missing_secrets && echo "secrets: all required ones exist"
    echo "commit to confirm for --execute: PROD_CONFIRM=$short"
    exit 0 ;;
  status)
    gcloud run services list --project "$PROJECT_ID" --region "$REGION" --format='table(metadata.name,status.url,status.latestReadyRevisionName,spec.template.spec.serviceAccountName.basename())'
    gcloud run jobs list --project "$PROJECT_ID" --region "$REGION"
    gcloud scheduler jobs list --project "$PROJECT_ID" --location "$REGION"
    exit 0 ;;
  rollback | latest)
    svc="${args[0]:?usage: production.sh $cmd <sme-api|sme-web> [REVISION] [--execute]}"
    case "$svc" in sme-api | sme-web) ;; *) echo "service must be sme-api or sme-web" >&2; exit 2 ;; esac
    if [ "$cmd" = rollback ]; then
      live="$(gcloud run services describe "$svc" --project "$PROJECT_ID" --region "$REGION" --format='value(status.traffic[0].revisionName)')"   # the one that SERVES: a newer revision may exist that never got traffic (the guard refused it)
      rev="${args[1]:-$(gcloud run revisions list --project "$PROJECT_ID" --region "$REGION" --service "$svc" --sort-by='~metadata.creationTimestamp' --format='value(metadata.name)' | awk -v s="$live" 'f { print; exit } $0 == s { f = 1 }')}"
      [ -n "$rev" ] || { echo "no earlier revision to go back to" >&2; exit 1; }
      step=(gcloud run services update-traffic "$svc" --project "$PROJECT_ID" --region "$REGION" --to-revisions "$rev=100")
    else
      step=(gcloud run services update-traffic "$svc" --project "$PROJECT_ID" --region "$REGION" --to-latest)
    fi
    printf '+'; printf ' %q' "${step[@]}"; printf '\n'
    if [ -n "$execute" ]; then [ "${PROD_CONFIRM:-}" = "$short" ] || { echo "REFUSED: PROD_CONFIRM=$short is needed" >&2; exit 2; }; "${step[@]}"; fi
    exit 0 ;;
  deploy) ;;
  *) echo "usage: $0 preflight | status | deploy [api|web|worker|all] [--execute] | rollback <svc> [rev] [--execute] | latest <svc> [--execute]" >&2; exit 2 ;;
esac

if [ -n "$execute" ]; then
  git_ok
  [ "${PROD_CONFIRM:-}" = "$short" ] || { echo "REFUSED: set PROD_CONFIRM=$short to deploy this commit to PRODUCTION" >&2; exit 2; }
  missing_secrets
fi

# THE API IS DEPLOYED WITHOUT TRAFFIC, CHECKED, AND ONLY THEN GIVEN THE TRAFFIC (owner, 12 Nov 2026, after the staging deploy that dropped the telephony settings): deploy/api_guard.sh. Settings are only UPDATED (cloudrun.sh), never replaced.
# Every difference from the revision that serves, except what ALLOW_FLAG_CHANGE names (e.g. ALLOW_FLAG_CHANGE=TELEPHONY_MODE for the go-live), stops the script with exit 3 and the new revision gets no traffic.

# public values only (the declared files read them through their @env: lines, BEFORE the guard compares the files with the serving revision)
SUPABASE_URL="https://$PROD_SUPABASE_REF.supabase.co"
SUPABASE_PUBLISHABLE_KEY="$(supabase projects api-keys --project-ref "$PROD_SUPABASE_REF" --agent no -o json 2>/dev/null | python3 -c 'import sys,json; d,_=json.JSONDecoder().raw_decode(sys.stdin.read()); print(next(k["api_key"] for k in d if k["type"]=="publishable"),end="")')"
[ -n "$SUPABASE_PUBLISHABLE_KEY" ] || { echo "could not read the publishable key: run \`supabase login\`" >&2; exit 1; }
export SUPABASE_URL SUPABASE_PUBLISHABLE_KEY WEB_ORIGIN="$PROD_WEB_ORIGIN"
export SUPABASE_JWT_ISSUER="$SUPABASE_URL/auth/v1" SUPABASE_JWKS_URL="$SUPABASE_URL/auth/v1/.well-known/jwks.json"
export API_CORS_ORIGINS="${PROD_SITE_ORIGIN:+$PROD_SITE_ORIGIN,}$PROD_WEB_ORIGIN"   # the public site's address (optional) and the app's
# Calls and Plivo callbacks are signed against the API's run.app address, which never changes for this service; the web at WEB_ORIGIN is only the browser's address.
export API_URL="https://sme-api-$PROJECT_NUMBER.$REGION.run.app"
export PRIVACY_EMAIL="privacy@${PROD_MAIL_DOMAIN}" HELLO_EMAIL="hello@${PROD_MAIL_DOMAIN}"
unset OUTREACH_TEST_DIALER   # production never has the test dialer, whatever the operator's shell holds
export MAIL_FROM="noreply@${PROD_MAIL_DOMAIN}" MAIL_REPLY_TO="support@${PROD_MAIL_DOMAIN}" SCHEDULER_EMAIL="${PROD_SCHEDULER_EMAIL:-}"
export CHANNEL_AGENT_EMAIL="channel-agent@${PROD_MAIL_DOMAIN}"   # the WhatsApp webhook's own sign-in (api.env reads it through @env:): an address on our mail domain, registered once by the operator; its password is the secret sme-channel-agent-password
export BILLING_WEBHOOK_EMAIL="${PROD_BILLING_WEBHOOK_EMAIL:-billing-webhook@system.example.test}"   # the billing server account (15 Dec 2026): a fixed system address, no mailbox, no workspace; scripts/billing_webhook_account_production.py makes it
export BUILD_SA="sme-build@$PROJECT_ID.iam.gserviceaccount.com"
export TAG="${TAG:-$short}"

# The connector switches of the WORKER (S0, 7 Dec 2026) are checked HERE, before anything is built or deployed, so a wrong one never leaves half a release. All are OFF unless set (see the worker part below).
for tool in $(echo "${PROD_WORKER_CRM_OAUTH:-}" | tr ',' ' '); do
  case "$tool" in zoho | hubspot | pipedrive) ;; *) echo "REFUSED: PROD_WORKER_CRM_OAUTH knows zoho, hubspot and pipedrive (not '$tool')" >&2; exit 2 ;; esac
done
if [ "${PROD_WORKER_CRM_PUSH:-0}" != 1 ] && { [ "${PROD_WORKER_CRM_PULL:-0}" = 1 ] || [ -n "${PROD_WORKER_CRM_OAUTH:-}" ]; }; then
  echo "REFUSED: PROD_WORKER_CRM_PULL and PROD_WORKER_CRM_OAUTH need PROD_WORKER_CRM_PUSH=1" >&2; exit 2
fi
if [ "${PROD_WORKER_META_LEADS:-0}" = 1 ]; then
  [[ "${PROD_META_LEADS_APP_ID:-}" =~ ^[0-9]+$ ]] || { echo "REFUSED: PROD_WORKER_META_LEADS needs PROD_META_LEADS_APP_ID (the app's id: digits)" >&2; exit 2; }
  [[ "${PROD_META_CONNECT_TENANTS:-none}" =~ ^(none|all|[0-9a-f-]{36}(\;[0-9a-f-]{36})*)$ ]] || { echo "REFUSED: PROD_META_CONNECT_TENANTS is none, all, or workspace ids separated by ;" >&2; exit 2; }
fi

# THE DECLARED SETTINGS of the API: deploy/settings/production-waitlist/ for the slice, deploy/settings/production/ for the full stack (api.env, api.secrets, api.scale). Nothing else is added to the service.
if [ "$slice" = waitlist ]; then API_SETTINGS_DIR="deploy/settings/production-waitlist"; else API_SETTINGS_DIR="deploy/settings/production"; fi
export API_SETTINGS_DIR
if $do_api; then
  if [ "$slice" = waitlist ]; then
    : "${PRIVACY_VERSION:?REFUSED: set PRIVACY_VERSION to the version string of the owner-approved privacy text (a stale or unapproved value would make the form accept consent to the wrong text)}"
  else
    : "${PROD_SCHEDULER_EMAIL:?set PROD_SCHEDULER_EMAIL (the scheduler account of the production project)}"
    PRIVACY_VERSION="${PRIVACY_VERSION:-2026-12-30}"   # the text of this release (26 Dec 2026: photos, booking confirmations, questions without an answer, connecting a caller; before it 25 Dec 2026: partners by kind, wording approved by the owner 24 Dec; before it 22 Dec 2026: the row about a connected Facebook Page; before it 2 Dec 2026: the notice describes incoming calls and the caller's number kept for a call-back; owner YES 5 Dec 2026; before it 30 Nov: refund and acceptable-use pages, the AI mention in the opening line); a new version string comes with the owner's approval and the same string is declared in deploy/settings/production/api.env
    # TELEPHONY: `live` is the owner's written go-live (docs-private/runbooks/customer-zero-go-live-checklist.md): the declared file may only say it when PROD_LIVE_OK=yes, and the deploy names the change (ALLOW_FLAG_CHANGE=TELEPHONY_MODE).
    # REAL OUTBOUND (19 Dec 2026, owner's RC-OUT1): the declared file may say OUTBOUND_REAL=true (and OUTREACH_DIAL_ROUTE=true) only when PROD_OUTBOUND_OK=yes, the owner's typed line for
    # real outbound calls; a routine code release can never turn real outbound on by accident.
    if grep -qE '^(OUTBOUND_REAL|OUTREACH_DIAL_ROUTE)=true' "$API_SETTINGS_DIR/api.env" && [ "${PROD_OUTBOUND_OK:-}" != yes ]; then echo "REFUSED: $API_SETTINGS_DIR/api.env turns on real outbound calls (OUTBOUND_REAL / OUTREACH_DIAL_ROUTE): that needs PROD_OUTBOUND_OK=yes (the owner's typed line RC-OUT1)"; exit 1; fi
    if grep -q '^TELEPHONY_MODE=live' "$API_SETTINGS_DIR/api.env" && [ "${PROD_LIVE_OK:-}" != yes ]; then echo "REFUSED: $API_SETTINGS_DIR/api.env says TELEPHONY_MODE=live: that needs PROD_LIVE_OK=yes (the owner's written go-live)" >&2; exit 2; fi
  fi
  export PRIVACY_VERSION
fi
FLAGS_BEFORE=""
. deploy/api_guard.sh
if $do_api; then guard_before "$PROJECT_ID" "$REGION"; fi   # (read-only: a dry run too)
# the WEB and the WORKER are declared too (deploy/settings/production/web.env, worker.env; deploy/drift.py, 20 Nov 2026). Before they exist there is nothing to compare (the check says so and passes); after the first deploy
# there, `python3 deploy/drift.py snapshot production web|worker ...` writes the files and every later deploy is checked first.
# EXTRA-LINES-ON: the worker refuses to start with EXTRA_LINES but without the channel buyer and the VoiceLink login. Checked here, before ANY service is deployed
# (deploy all would otherwise move the API first and stop at the worker).
if $do_worker && [ "${PROD_WORKER_EXTRA_LINES:-0}" = 1 ]; then
  { [ "${PROD_WORKER_VL_CHANNELS:-0}" = 1 ] && [ "${PROD_VOICELINK:-0}" = 1 ]; } || { echo "STOP: PROD_WORKER_EXTRA_LINES=1 needs PROD_WORKER_VL_CHANNELS=1 and PROD_VOICELINK=1 (the worker would refuse to start)"; exit 1; }
fi
if $do_web && [ "$slice" != waitlist ]; then python3 deploy/drift.py check production web "$PROJECT_ID" "$REGION" --allow "${ALLOW_FLAG_CHANGE:-}" || { echo "STOP: the declared settings of the production web and the live web differ (see above)." >&2; exit 3; }; fi
if $do_worker && [ "$slice" != waitlist ]; then python3 deploy/drift.py check production worker "$PROJECT_ID" "$REGION" --allow "${ALLOW_FLAG_CHANGE:-}" || { echo "STOP: the declared settings of the production worker and the live worker differ (see above)." >&2; exit 3; }; fi

if $do_api; then
  # slice: agents off, scale to zero, request-based CPU. Full: ONE instance with always-on CPU (the answer to a call must never wait for a cold start, ADR 0072; MAX 1 because a live call lives on the server that answered it:
  # Take over, Whisper, Hang up only work there, so a second instance is not allowed until the routing in docs-private/pre-pilot-checklist.md exists; TELEPHONY_MAX_CONCURRENT caps the calls on it). The scale comes from api.scale.
  # No WhatsApp Cloud API in production v1 (owner, 11 Nov 2026): the WhatsApp summary is a prepared text the owner sends by hand; the outbox adapter stays the fake one.
  if [ "$slice" = waitlist ]; then agents=false; cpu_always=false; else agents=true; cpu_always=true; fi
  NO_TRAFFIC=1 API_MEMORY=1Gi API_SETTINGS_DIR="$API_SETTINGS_DIR" RUN_SA="sme-api-run@$PROJECT_ID.iam.gserviceaccount.com" AGENTS_ENABLED="$agents" CPU_ALWAYS="$cpu_always" ./deploy/cloudrun.sh api $execute
  if [ -n "$FLAGS_BEFORE" ] && [ -n "$execute" ]; then guard_after "$PROJECT_ID" "$REGION"; fi
fi
if $do_web; then
  WEB_FLAGS="^|^$(grep -v -e '^#' -e '^$' deploy/production-web-flags.env | paste -sd'|' - || true)"
  # one warm instance (owner, 9 Dec 2026): the first visitor after a quiet spell no longer waits for a cold start (about 13 s). CPU stays throttled while idle, so the idle cost is small; set WEB_MIN_INSTANCES=0 to go back.
  # SIGNUP_MAIL_KEY (16 Dec 2026, the twin of staging's): the key that seals the check-your-e-mail cookie (web only, one per environment, never shared with the API); Secret Manager sme-signup-mail-key in THIS project
  WEB_MIN_INSTANCES="${WEB_MIN_INSTANCES:-1}" WEB_FLAGS="$WEB_FLAGS" WEB_SECRETS="SIGNUP_MAIL_KEY=sme-signup-mail-key:latest" WEB_RUN_SA="sme-web-run@$PROJECT_ID.iam.gserviceaccount.com" ./deploy/cloudrun.sh web $execute
fi
if $do_worker; then
  # OUTREACH_DIALER is EMPTY in production (1 Dec 2026): the only dialer in the code is the staging test double, which writes made-up call results. With no dialer the calls wait in the queue (and a standing rule's own WhatsApp step waits with them).
  # the slice's worker sends the "new entry" e-mail and does the 12-month purge: the resend key only (no speech key, no dialer)
  if [ "$slice" = waitlist ]; then W_ENV="BILLING_EMAIL_SENDER=resend,MAIL_FROM=noreply@${PROD_MAIL_DOMAIN},MAIL_REPLY_TO=support@${PROD_MAIL_DOMAIN},OUTREACH_DIALER="; W_SECRETS="RESEND_API_KEY=sme-resend-api-key:latest"
  else W_ENV="BILLING_EMAIL_SENDER=resend,MAIL_FROM=noreply@${PROD_MAIL_DOMAIN},MAIL_REPLY_TO=support@${PROD_MAIL_DOMAIN},SPEECH_PROVIDER=sarvam,OUTREACH_DIALER=,TELEPHONY_MAX_CALL_S=${TELEPHONY_MAX_CALL_S:-300},EMPLOYEES=true,RECEIPT_EMAIL=true,PUBLIC_WEB_BASE_URL=${PROD_WEB_ORIGIN},SIGNUP_BOUNCES=true"; W_SECRETS="RESEND_API_KEY=sme-resend-api-key:latest,SARVAM_API_KEY=sme-sarvam-api-key:latest"; fi
  # REAL OUTBOUND (19 Dec 2026, owner's RC-OUT1): PROD_WORKER_OUTREACH=1 makes the worker ask the API to place each speed-to-lead call (OUTREACH_DIALER=voicelink; the API runs the same
  # gate as every call and answers only with OUTREACH_DIAL_ROUTE=true). At most PROD_OUTREACH_CALLS_PER_RUN (default 5) calls are STARTED per worker pass. Off: OUTREACH_DIALER stays empty.
  # It needs PROD_OUTBOUND_OK=yes too, the same word the API side needs.
  if [ "$slice" != waitlist ] && [ "${PROD_WORKER_OUTREACH:-0}" = 1 ]; then
    [ "${PROD_OUTBOUND_OK:-}" = yes ] || { echo "REFUSED: PROD_WORKER_OUTREACH=1 starts real outbound calls: that needs PROD_OUTBOUND_OK=yes (the owner's typed line RC-OUT1)"; exit 1; }
    case "${PROD_OUTREACH_CALLS_PER_RUN:-5}" in ''|*[!0-9]*) echo "STOP: PROD_OUTREACH_CALLS_PER_RUN is a whole number"; exit 1 ;; esac
    W_ENV="${W_ENV/OUTREACH_DIALER=,/OUTREACH_DIALER=voicelink,},OUTREACH_API_URL=$API_URL,OUTREACH_CALLS_PER_RUN=${PROD_OUTREACH_CALLS_PER_RUN:-5}"
  fi
  # WhatsApp in production (prod-bringup-runbook.md, section 5): OFF unless PROD_WHATSAPP=1 (the owner's production Meta app and the three WhatsApp secrets exist). Then the worker sends through the WhatsApp adapter, FENCED by WHATSAPP_ALLOWED_RECIPIENTS when one is typed (unset = NO fence, empty = nothing is sent: app/whatsapp/adapter.py allow_list); the sending itself is the database switch app.operator_set_outbox(true), not a setting.
  # The three worker features below are separate explicit switches, as on staging: PROD_WORKER_AUTO_REPLY, PROD_WORKER_TOKEN_EXPIRY, PROD_WORKER_TEMPLATE_SYNC (each =1).
  OUTBOX_FOR_WORKER=fake
  if [ "$slice" != waitlist ] && [ "${PROD_WHATSAPP:-0}" = 1 ]; then
    OUTBOX_FOR_WORKER=whatsapp
    W_ENV="$W_ENV,WHATSAPP_GRAPH_VERSION=v25.0"
    # The fence is passed ONLY when a value is typed in the shell of the release. Nothing typed = the setting is NOT set on the worker (as in api.env): an UNSET fence means no fence (an EMPTY one would let nothing out), the way the WhatsApp launch is declared
    # (the owner's launch sentences). A later fence is a typed value here PLUS the line WHATSAPP_ALLOWED_RECIPIENTS=@ignore in worker.env and in api.env (@worker-job: as staging), so that both services hold it.
    [ -z "${WHATSAPP_ALLOWED_RECIPIENTS-}" ] || W_ENV="$W_ENV,WHATSAPP_ALLOWED_RECIPIENTS=${WHATSAPP_ALLOWED_RECIPIENTS}"
    W_SECRETS="$W_SECRETS,WHATSAPP_ACCESS_TOKEN=sme-whatsapp-token:latest"
    [ "${PROD_WORKER_AUTO_REPLY:-0}" != 1 ] || { W_ENV="$W_ENV,AUTO_REPLY_ENABLED=true,AUTO_REPLY_MODEL=claude-haiku-5-5,AUTO_REPLY_SINCE=${PROD_AUTO_REPLY_SINCE:?PROD_AUTO_REPLY_SINCE (a time with its zone, the same as worker.env) is required with PROD_WORKER_AUTO_REPLY=1}"; W_SECRETS="$W_SECRETS,ANTHROPIC_API_KEY=sme-anthropic-api-key:latest"; }
    [ "${PROD_WORKER_CUSTOMER_PHOTOS:-0}" != 1 ] || W_ENV="$W_ENV,CUSTOMER_PHOTOS=true"   # FINAL-DB-30DEC: customers' photos (needs 20261231998890; same value as the API)
    [ "${PROD_WORKER_TOKEN_EXPIRY:-0}" != 1 ] || W_ENV="$W_ENV,TOKEN_EXPIRY_CHECK=true"
    [ "${PROD_WORKER_TEMPLATE_SYNC:-0}" != 1 ] || W_ENV="$W_ENV,TEMPLATE_SYNC=true"
  fi
  # VoiceLink (owner, 24 Nov 2026: the only telephony provider): the worker reads its wallet once a day (a "Needs you" item below the limit). Off unless PROD_VOICELINK=1 (the login secrets exist); PROD_VOICELINK_MIN_INR sets the limit (default 1500 since EXTRA-LINES-ON: a shop's extra line is refused below Rs 1,000 in the wallet and the check runs once a day, so the team hears a day early).
  if [ "$slice" != waitlist ] && [ "${PROD_VOICELINK:-0}" = 1 ]; then
    W_ENV="$W_ENV,TELEPHONY_PROVIDER=voicelink,PLIVO_BALANCE_CHECK=true,PLIVO_BALANCE_CURRENCY=INR,PLIVO_BALANCE_MIN_INR=${PROD_VOICELINK_MIN_INR:-1500}"
    W_SECRETS="$W_SECRETS,VOICELINK_USERNAME=sme-voicelink-username:latest,VOICELINK_PASSWORD=sme-voicelink-password:latest"
  fi
  # Numbers finish by themselves (18 Dec 2026; reports/number-routing-auto-spec-18dec.md): OFF unless set, one reviewed release per switch, each deployed with ALLOW_FLAG_CHANGE naming exactly the new names (and the same lines then go into deploy/settings/production/worker.env).
  #   PROD_WORKER_NUMBERS=1       the finisher (NUMBER_FINISHER): carries a bought number that did not finish to the end; never buys. Needs our client and bot ids (read from the API's declared settings, so the two cannot differ) and the bot's secret token.
  #   PROD_WORKER_VL_RENEWALS=alert|renew   once a day reads VoiceLink's renewal list and tells the team; `renew` also pays what expires within 3 days and is not set to renew (never turned on without the owner's yes)
  #   PROD_WORKER_VL_CHANNELS=1   buys free channels when the pool runs low or a business waits (one purchase a day, 3 channels a month; the buyer's own price cap and wallet floor)
  if [ "$slice" != waitlist ] && [ "${PROD_WORKER_NUMBERS:-0}" = 1 ]; then
    picker_value() { grep -E "^$1=" "deploy/settings/production/api.env" | head -1 | cut -d= -f2-; }
    pc="$(picker_value PICKER_CLIENT_ID)"; pb="$(picker_value PICKER_BOT_ID)"
    { [ -n "$pc" ] && [ -n "$pb" ]; } || { echo "STOP: PICKER_CLIENT_ID and PICKER_BOT_ID are not declared in deploy/settings/production/api.env"; exit 1; }
    W_ENV="$W_ENV,NUMBER_FINISHER=true,PICKER_CLIENT_ID=$pc,PICKER_BOT_ID=$pb"
    W_SECRETS="$W_SECRETS,VOICELINK_WS_TOKEN=sme-voicelink-ws-token:latest"
    W_READ_NUMBERS="sme-voicelink-ws-token"   # the worker's service account must read this ONE secret: the dry run prints the exact grant below as a NEEDS line (first SET1 deploy, 18 Dec 2026, failed with "Permission denied on secret" because the API's service account alone had it)
  fi
  case "${PROD_WORKER_VL_RENEWALS:-off}" in
    off) ;;
    alert|renew) [ "$slice" = waitlist ] || W_ENV="$W_ENV,VOICELINK_RENEWALS=${PROD_WORKER_VL_RENEWALS}" ;;
    *) echo "STOP: PROD_WORKER_VL_RENEWALS is off, alert or renew"; exit 1 ;;
  esac
  if [ "$slice" != waitlist ] && [ "${PROD_WORKER_VL_CHANNELS:-0}" = 1 ]; then
    W_ENV="$W_ENV,VOICELINK_CHANNEL_SUPPLY=true,VOICELINK_CHANNEL_BUY=true"
    # The pool's order limits (EXTRA-LINES-ON): read from the API's declared settings, so the API's promised time and the worker's orders cannot differ. Absent there: the code's defaults (1 a day, 3 a month).
    for name in VOICELINK_CHANNEL_BUYS_PER_DAY VOICELINK_CHANNEL_MONTHLY_MAX; do
      v="$(grep -E "^$name=" deploy/settings/production/api.env | head -1 | cut -d= -f2-)"
      [ -z "$v" ] || W_ENV="$W_ENV,$name=$v"
    done
    # The free channels kept in stock (owner's line CHANNELS-HOLD, 26 Dec 2026: 0 until launch). Read from the worker's declared settings; absent there: the code's default.
    v="$(grep -E "^VOICELINK_CHANNEL_MIN_FREE=" deploy/settings/production/worker.env | head -1 | cut -d= -f2-)"
    [ -z "$v" ] || W_ENV="$W_ENV,VOICELINK_CHANNEL_MIN_FREE=$v"
  fi
  # Extra lines (owner's typed line EXTRA-LINES-ON; the half-set state is refused at the top, before anything is deployed): the worker's monthly pass renews, pauses and ends
  # the lines and is the ONE writer of a shop's channels at VoiceLink. Without EXTRA_LINES on the worker, a line bought through the API is refunded after 15 minutes.
  # WAY BACK: a deploy WITHOUT this switch does NOT turn it off (cloudrun.sh uses --update-env-vars, the old values stay on the job). Remove the names and read the job back:
  #   gcloud run jobs update sme-worker --remove-env-vars EXTRA_LINES,VOICELINK_CHANNEL_BUYS_PER_DAY,VOICELINK_CHANNEL_MONTHLY_MAX --update-env-vars PLIVO_BALANCE_MIN_INR=500
  # (reports/releaseC.sh worker-lines-back), and revert the settings PR on main so the files say what runs.
  if [ "$slice" != waitlist ] && [ "${PROD_WORKER_EXTRA_LINES:-0}" = 1 ]; then
    W_ENV="$W_ENV,EXTRA_LINES=true"
  fi
  # WhatsApp switches of the worker (owner's typed line SWITCH-WHATSAPP, 26 Dec 2026; only after the privacy text 2026-12-26 is live): booking confirmations on WhatsApp and
  # questions the assistant could not answer, the same names as the API. SEND_ON_REQUEST is NOT given to the worker (the line leaves it out: it would turn on photo replies in chats).
  # With automatic sending off for a business, a confirmation waits in its approval list (outbox reason auto_off); nothing is sent by itself.
  # WAY BACK: a deploy without this switch does NOT turn it off (--update-env-vars keeps old values). Remove the names and read the job back:
  #   gcloud run jobs update sme-worker --remove-env-vars VISIT_CONFIRM_WHATSAPP,COULD_NOT_ANSWER   (and revert the settings lines on main)
  if [ "$slice" != waitlist ] && [ "${PROD_WORKER_WHATSAPP_SWITCHES:-0}" = 1 ]; then
    W_ENV="$W_ENV,VISIT_CONFIRM_WHATSAPP=true,COULD_NOT_ANSWER=true"
  fi
  # Outbound webhooks (connectors v2, 5 Dec 2026; docs/contracts/webhooks-out.md): OFF unless PROD_WORKER_WEBHOOKS_OUT=1. They send real lead and call data to an address the customer chose, so this is NOT switched on for any release without the owner's explicit yes.
  # The switch gives the worker WEBHOOKS_OUT plus its workspace secret store (the signing secrets live there): WORKSPACE_SECRETS=gcp and the project. Enabling later is ONE reviewed change: the API's WEBHOOKS_OUT=on in deploy/settings/production/api.env, and this switch on the worker deploy
  # with ALLOW_FLAG_CHANGE=WEBHOOKS_OUT,WORKSPACE_SECRETS,WORKSPACE_SECRETS_PROJECT (the drift guard stops on any other difference). The worker's service account must also read the sme-ws-* secrets: an IAM step, PRINTED below for the owner's exact OK, never run here.
  if [ "$slice" != waitlist ] && [ "${PROD_WORKER_WEBHOOKS_OUT:-0}" = 1 ]; then
    W_ENV="$W_ENV,WEBHOOKS_OUT=on,WORKSPACE_SECRETS=gcp,WORKSPACE_SECRETS_PROJECT=$PROJECT_ID"
    echo "NEEDS (IAM; the owner's OK for this exact grant): the worker's service account sme-worker-run@$PROJECT_ID.iam.gserviceaccount.com reads and uses only the secrets named sme-ws-* (the same conditional binding as the API's, docs/runbooks/hosting-env-and-secrets.md, WORKSPACE_SECRETS_PROJECT)"
  fi
  # Connectors (S0, 7 Dec 2026): sending results (PROD_WORKER_CRM_PUSH=1), bringing leads in (PROD_WORKER_CRM_PULL=1), OUR sign-in apps (PROD_WORKER_CRM_OAUTH=zoho,hubspot,pipedrive), Google Calendar
  # (PROD_WORKER_GOOGLE_CALENDAR=1) and Google Sheets with our service account (PROD_WORKER_GOOGLE_SHEETS=1). Every one is OFF unless set, one reviewed change per feature (the API's lines go into deploy/settings/production/
  # in the same change), deployed with PROD_CONFIRM and ALLOW_FLAG_CHANGE naming exactly the new names. A later worker deploy must repeat every switch already on (declare them in worker.env so the drift guard says so).
  # Only secret NAMES appear here; each secret is made by the owner, and every IAM grant is PRINTED for the owner's exact OK, never run.
  if [ "$slice" != waitlist ]; then
    w_store=""; w_read="${W_READ_NUMBERS:-}"
    if [ "${PROD_WORKER_CRM_PUSH:-0}" = 1 ]; then W_ENV="$W_ENV,CRM_PUSH=on"; w_store=1; fi
    if [ "${PROD_WORKER_CRM_PULL:-0}" = 1 ]; then W_ENV="$W_ENV,CRM_PULL=on"; fi
    # Leads in (11 Dec 2026): IndiaMART's scheduled pull with each shop's own key, and reading the leads Facebook announces. Off unless set; the API's lines go into deploy/settings/production/ in the same change.
    if [ "${PROD_WORKER_INDIAMART_PULL:-0}" = 1 ]; then W_ENV="$W_ENV,INDIAMART_PULL=on"; w_store=1; fi
    if [ "${PROD_WORKER_META_LEADS:-0}" = 1 ]; then
      W_ENV="$W_ENV,META_LEADS_CONNECT=on,META_LEAD_PROVIDER=graph,META_LEADS_APP_ID=$PROD_META_LEADS_APP_ID,META_CONNECT_TENANTS=${PROD_META_CONNECT_TENANTS:-none}"; w_store=1
      W_SECRETS="$W_SECRETS,META_LEADS_APP_SECRET=sme-meta-leads-app-secret:latest"
      w_read="$w_read sme-meta-leads-app-secret"
    fi
    if [ "${PROD_WORKER_STAFF_INBOX:-0}" = 1 ]; then W_ENV="$W_ENV,STAFF_INBOX_EMAIL=support@${PROD_MAIL_DOMAIN}"; fi   # the worker's "a message arrived" e-mails go to support@ (the public hello@ stays on the site)
    for tool in $(echo "${PROD_WORKER_CRM_OAUTH:-}" | tr ',' ' '); do
      upper="$(echo "$tool" | tr '[:lower:]' '[:upper:]')"
      W_SECRETS="$W_SECRETS,CRM_PUSH_${upper}_CLIENT_ID=sme-$tool-oauth-client-id:latest,CRM_PUSH_${upper}_CLIENT_SECRET=sme-$tool-oauth-client-secret:latest"
      w_read="$w_read sme-$tool-oauth-client-id sme-$tool-oauth-client-secret"
    done
    if [ "${PROD_WORKER_STAFF_NOTICES:-0}" = 1 ]; then W_ENV="$W_ENV,STAFF_NOTICES=true"; fi   # the staff e-mail "a request arrived / is close to its answer-by time" (needs migration 998023)
    if [ "${PROD_WORKER_NUMBER_RENT:-0}" = 1 ]; then W_ENV="$W_ENV,NUMBER_RENT=true"; fi   # the monthly phone-number rent (14 Dec 2026): needs migration 997904 and the operator switch select app.operator_set_number_rent(true); billing-exempt workspaces are never charged
    if [ "${PROD_WORKER_CHARGE_CALLS:-0}" = 1 ]; then W_ENV="$W_ENV,BILLING_CHARGE_CALLS=true"; fi   # release B (15 Dec 2026): answered calls are charged to the wallet by the worker's reconcile pass (the API has the same setting in api.env)
    if [ "${PROD_WORKER_WELCOME_MAIL:-0}" = 1 ]; then W_ENV="$W_ENV,WELCOME_MAIL=true"; fi   # the founder welcome mail (15 Dec 2026): needs migration 998130; the owner turns it on at launch
    if [ "${PROD_WORKER_GOOGLE_CALENDAR:-0}" = 1 ]; then
      W_ENV="$W_ENV,GOOGLE_CALENDAR=on"; w_store=1
      W_SECRETS="$W_SECRETS,GOOGLE_OAUTH_CLIENT_ID=sme-google-oauth-client-id:latest,GOOGLE_OAUTH_CLIENT_SECRET=sme-google-oauth-client-secret:latest"
      w_read="$w_read sme-google-oauth-client-id sme-google-oauth-client-secret"
    fi
    if [ "${PROD_WORKER_GOOGLE_SHEETS:-0}" = 1 ]; then
      W_SECRETS="$W_SECRETS,GOOGLE_SHEETS_SERVICE_ACCOUNT_KEY=sme-google-sheets-sa-key:latest"
      w_read="$w_read sme-google-sheets-sa-key"
    fi
    if [ -n "$w_store" ]; then
      case ",$W_ENV," in *,WORKSPACE_SECRETS=*) ;; *) W_ENV="$W_ENV,WORKSPACE_SECRETS=gcp,WORKSPACE_SECRETS_PROJECT=$PROJECT_ID" ;; esac
      W_ENV="$W_ENV,PUBLIC_BASE_URL=$API_URL"
      echo "NEEDS (IAM; the owner's OK for this exact grant): the worker's service account sme-worker-run@$PROJECT_ID.iam.gserviceaccount.com reads and uses only the secrets named sme-ws-* (the same conditional binding as the API's)"
    fi
    for s in $w_read; do
      echo "NEEDS (IAM; the owner's OK for this exact command): gcloud secrets add-iam-policy-binding $s --project $PROJECT_ID --member serviceAccount:sme-worker-run@$PROJECT_ID.iam.gserviceaccount.com --role roles/secretmanager.secretAccessor"
    done
  fi
  RUN_SA="sme-worker-run@$PROJECT_ID.iam.gserviceaccount.com" SCHEDULER_SA="sme-tick@$PROJECT_ID.iam.gserviceaccount.com" SCHEDULER_EMAIL="${PROD_SCHEDULER_EMAIL:?set PROD_SCHEDULER_EMAIL}" \
    WORKER_EVERY_MINUTES=1 WORKER_OUTBOX_ADAPTER="$OUTBOX_FOR_WORKER" \
    WORKER_EXTRA_ENV="$W_ENV" \
    WORKER_EXTRA_SECRETS="$W_SECRETS" \
    ./deploy/cloudrun.sh worker $execute
  # the scheduler may start the job only after this grant: it is an IAM change, so it is PRINTED for the owner's exact OK, never run here (found 24 Nov 2026: without it every tick fails PERMISSION_DENIED)
  echo "NEXT (IAM; the owner's OK for this exact command): gcloud run jobs add-iam-policy-binding sme-worker --project $PROJECT_ID --region $REGION --member serviceAccount:sme-tick@$PROJECT_ID.iam.gserviceaccount.com --role roles/run.invoker"
fi
echo "production: $WEB_ORIGIN  (api: $API_URL)  tag $TAG  $([ -n "$execute" ] && echo EXECUTED || echo 'DRY RUN: nothing was changed')"
