# Runbook: bringing production up (owner approved the plan 11 Nov 2026; target: production up on 30 Nov, synthetic data only, real-data gate CLOSED, Lead Desk dialer OFF)

**12 Nov 2026 (owner): the waitlist goes first.** The database, a minimal API and the waitlist form come ahead of everything below, as a slice with the same safety list: `production-waitlist-slice.md` (proposed go-live Thu 19 Nov). The order below stays for the phone, worker, app and `app.stack19.com`.

**Nothing here has been run.** Nothing touches production until the owner says go for each step. Legend: **[OWNER]** only the owner can (account, payment, password, secret, DNS, decision); **[C1 PREPARES]** the script or file exists, the owner presses; **[C1]** read-only checks the agent runs with the owner's addresses. Every secret is typed into a hidden prompt on the owner's own terminal; none ever appears in a chat, a file, an argument or a log. Staging is never touched: `deploy/production.sh` refuses staging ids.

Costs (approved baseline about USD 75 to 100 a month; no point-in-time recovery for now, daily backups only): Supabase Pro 25 (+ about 5 for the small instance), Cloud Run API min-instances 1 about 44, web min-instances 1 about 15 to 20 (owner's A4, 13 Nov 2026: the first page of the day must not wait for a cold start; measured from India the first byte is 0.7 to 1.0 s warm, a cold start adds several seconds), worker 0 to 5, build/secrets/logs 2 to 10. The Plivo inbound number rental is a quote still to be taken. Google for Startups credits may offset the Google part.

## Order and dates
| Step | Date | Who |
|---|---|---|
| 1. Two accounts: a NEW Google Cloud project **linked to the billing account "My Billing Account"** (the paid account that holds the Google for Startups credits: USD 2,000 until 12 Nov 2027 and the leftover trial credit of about INR 25,224 until 23 Jan 2027; budget alert INR 1,000 a month exists, alerts only, no spend caps), budget alerts, a NEW Supabase org/project "sme-prod", Pro plan, region South Asia (Mumbai) | by 16 Nov | OWNER |
| 2. Fill `deploy/.env.production` (public ids only; copy `deploy/production.env.example`) | 16 Nov | OWNER, C1 checks |
| 3. Database: link, `supabase db push --dry-run` (read the list), `db push`, run `supabase/hosted/verify.sql` (every row `ok = true`), apply `hosted-auth-settings.md` by hand; register the scheduler account | 17 to 19 Nov | OWNER types the DB password; C1 reads the output |
| 4. Backups on (Pro daily), first backup exists; restore drill into a scratch project (`backup-restore-drill.md`), timed, recorded | 20 Nov | both |
| 5. Google side: enable APIs, Artifact Registry, service accounts `sme-api-run` `sme-web-run` `sme-worker-run` `sme-tick` `sme-build`, least-privilege grants, budget alerts (`deploy/budget-alerts.sh`) | 21 Nov | OWNER presses, C1 prepares |
| 6. Secrets (below), each by hidden prompt | 21 to 22 Nov | OWNER |
| 7. `deploy/production.sh preflight`, then `deploy api`, `deploy web`, `deploy worker` as DRY RUNS, read them, then each with `--execute` and `PROD_CONFIRM=<commit>` | 23 to 24 Nov | OWNER confirms each; C1 runs on the go |
| 7b. Web scale (owner's A4): `sme-web` is deployed with `--min-instances 1` in production (staging stays 0). Today `deploy/cloudrun.sh` hard-codes `--min-instances 0` for the web, so the step is: `WEB_MIN_INSTANCES` (default 0) read by `cloudrun.sh`, set to 1 by `deploy/production.sh`; check with `gcloud run services describe sme-web --format='value(spec.template.metadata.annotations)'` after the dry run | with step 7 | C1 (script, a reviewed PR), OWNER confirms |
| 8. `scripts/verify_hosted.py` against the production addresses (must end `ALL CHECKS PASSED`); keep the output (it is the gate's `hosting_ref`) | 24 Nov | C1 |
| 9. Alerts: `ALERT_EMAIL=... deploy/production-alerts.sh` (dry run, then `--execute`); trigger each once on purpose and see the mail | 25 Nov | OWNER chooses the address |
| 10. Plivo inbound number in the production account (an 080/022 local number; KYC with GST, Certificate of Incorporation or Udyam), XML application whose Answer and Hangup URLs are the production API's run.app address, linked; line row inserted with inbound OFF | 25 Nov | OWNER (console), C1 (SQL, runbooks) |
| 11. Domain: `app.stack19.com` through a Cloudflare Worker (as staging; no Google load balancer): the web only. Calls and Plivo callbacks use the API's run.app address, which never changes | 25 Nov | OWNER (Cloudflare), C2 (web) |
| 11b. Calls first, pages second (Phase 1 of `docs-private/plans/call-capacity-and-instances.md`): page-read limiter, shorter page timeouts with a breaker, short read cache, concurrency 80; C2 cuts the page fan-out; replay proof written down | build 16 to 20 Nov, proof 21 Nov, goes live with step 7 | C1 (API), C2 (web) |
| 12. Rollback test (`rollback` then `latest`), failure drills (below), test calls from the owner's phone against a SYNTHETIC workspace | 26 to 29 Nov | both |
| 13. Production up; gate closed; dialer off | 30 Nov | |

## Secrets (names; created in the production project's Secret Manager, each read only by the service account that needs it, grant on THAT secret only)
`sme-suppression-hmac-key` (generated by `deploy/cloudrun.sh secrets`, never shown) · `sme-scheduler-password` (hidden prompt) · `sme-resend-api-key` · `sme-anthropic-api-key` · `sme-sarvam-api-key` · `sme-cartesia-api-key` · `sme-plivo-auth-id` · `sme-plivo-auth-token` · `sme-exotel-stream-secret` (it signs the per-call media token for Plivo too; generate 32+ random characters) · optional `sme-telephony-sandbox-numbers` (the callers allowed in while the mode is `sandbox`). Production uses NEW keys: staging keys are not copied. Service-role/database passwords never go to a service. `deploy/production.sh` refuses `--execute` while a required secret is missing.

## What production is (and is not) at first
* API: one instance, always warm (`MIN_INSTANCES=1`, `API_MAX_INSTANCES=1`: a live call lives on the server that answered it; more than one needs the routing in `docs-private/pre-pilot-checklist.md`). `TELEPHONY_MODE=sandbox` until the owner opens the gate AND says "live" in writing (then `TELEPHONY_MODE=live` in `deploy/settings/production/api.env` in a reviewed PR, deployed with `ALLOW_FLAG_CHANGE=TELEPHONY_MODE PROD_LIVE_OK=yes`). `TELEPHONY_OUTBOUND=false`, `TASKS_DIALER` empty (OFF).
* No WhatsApp Cloud API (owner, 11 Nov): the WhatsApp summary is a prepared text the owner sends from WhatsApp by hand. Outbox adapter: fake.
* Web flags: `deploy/production-web-flags.env` is empty on purpose; the web lane fills it in a reviewed PR. The staging file lists the owner's three TEST workspace ids and must not be copied.
* Hosting shape: `docs/runbooks/hosting-owner-runbook.md` and `hosting-env-and-secrets.md` stay the reference for every variable.

## Alerts (what `deploy/production-alerts.sh` creates; e-mail to the owner)
errors (any ERROR line in 5 min) · call failures (signature failures, a call that did not start or finish cleanly) · latency (p95 first sound above 3 s over 10 min, from the `phone_turn` log line) · no running API instance · worker errors, and no successful worker run for 15 minutes · data-layer timeouts (more than 5 a minute) · the page breaker opened · more than 30 requests at once for 2 minutes. The filters read the JSON log field `jsonPayload.msg` (the API logs JSON; a filter on `textPayload` would never match its own lines). Spend: Google budgets at 50/90/100 % (`deploy/budget-alerts.sh`), and the providers' own caps: Anthropic monthly hard cap, Cartesia grant balance, Sarvam top-up limit, Plivo balance alert. The script may be run again (it updates metrics and leaves existing alerts as they are). **Not proven on a real project**: the policy files follow Cloud Monitoring's documented shapes; the first `--execute` is the check, and each alert is triggered once on purpose.

## Failure drills before 30 Nov (each written down with the result)
1. Kill the API revision during a synthetic call: what the caller hears, whether the call row closes, whether the alert mails.
2. Wrong Plivo signature: the call is refused, `plivo_signature_failed` mails.
3. Roll back to the previous revision and forward again.
4. Supabase unreachable (wrong URL on a scratch revision, not live): the API answers a closed word, no stack trace.
5. Restore drill (step 4) re-run after the first week.
6. The 12 Nov swamp replayed (`call-capacity-and-instances.md`, 1g): slow data layer plus page fan-out during a synthetic call; the call has no audio gap, pages get `503 busy` in under 1 s.

## Stopping and rollback
`deploy/production.sh rollback sme-api [REVISION] --execute` (and `latest` to undo). Everything off: close the gate (`docs-private/runbooks/real-data-gate.md`), `AGENTS_ENABLED=false` redeploy, or set min-instances 0. Take the web down: delete the Cloudflare Worker's custom domain.

## After Customer Zero: more than one instance (dates in `docs-private/plans/call-capacity-and-instances.md`)
Phase 2, split into a calls service (max 1) and a scalable page service: staging 6 Jan 2027, production 8 Jan 2027 (before the first paying customer); capacity measurement of one calls instance 14 Dec 2026. Phase 3, calls sharded by workspace (one fixed service per shard): decision gate 15 Jan 2027, build by 12 Feb 2027 unless the trigger fires earlier. Until Phase 2 is live: one API instance: `deploy/production.sh` sets max 1 and takes no other value.

## Not covered here
The shop's phone forwarding and the fallback when the assistant is down: `docs-private/runbooks/customer-zero-go-live-checklist.md`. Promotional calling (140 series, DLT, DND scrub): its own track, not on the critical path.
