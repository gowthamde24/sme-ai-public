# Contract: number and extra-line renewal (31 Dec 2026)

Owner's decision (30 Dec 2026): renewal stays AUTOMATIC from the customer's credits; notices 7 and 2 days before with the date and the price;
buttons "Renew now" and "Stop renewing"; a clear last warning before a number is lost; VoiceLink is paid only after the customer's month is paid.
The same for extra lines. Planner decisions (31 Dec): no move to month ends, no pro rata; a held number is kept at least 7 days after the first
"will be released on {date}" notice; release is behind its own switch (OFF) and goes live only with the new Terms (version after 2026-12-30).

Status per part: **1, 3 (e-mail) and 4 built (local)**; 2 (GET additions), the Today card and bell of 3, and 5 to build. C2 builds the Billing / phone-number screens against this contract.

## 1. Customer first (built: migration 20261231998899, worker `voicelink_supply.Renewals`; money review round 1 applied)

The worker asks `scheduler_voicelink_renew_gate` before it prices anything at VoiceLink, at most once an hour (slot claim; a failed hour is tried again).
Answers per number: renew = `own_list`, `setting_up` (bought, not attached yet), `paid` (paid-until reaches the VoiceLink end day), `stopped_paid`,
`own_cost` (the rent fell due before the end and is unpaid: ONE renewal at our cost per unpaid month); not = `no_business`, `archived`, `demo`,
`exempt_not_listed` (billing-exempt only from `ops.renew_allowlist`), `released`, `rent_off`, `stopped`, `not_paid`, `not_yet` (due before the end, not due
yet). No early rent at all. Channels: as many as there are lines paid through their end (never for demo, archived or unlisted exempt businesses).

* Payments: one per customer (their numbers) and one for the channels; one refusal never blocks the others. Each within `VOICELINK_RENEW_MAX_INR` (per
  payment), `VOICELINK_RENEW_MONTH_MAX_INR` (all payments of the month, India; default 0 = nothing is paid) and the wallet floor; recorded in
  `ops.voicelink_renewal_payments`.
* Team alerts (counts only, never a number): red `customer_lapse` (a paying customer's number ends within 3 days and will not be renewed; mailed),
  `auto_renew_unpaid`, `gate_failed`, `list_empty`, `expiry_unread`, `auto_renew_unknown` (missing = "not by itself"), `renew_month_limit`,
  `renew_too_dear`, `renew_unexpected`, `renew_record_failed`; plain `renew_unpaid`. Auto-renew at VoiceLink must be OFF per item: a team step in the
  VoiceLink portal (no API call for it is known).
* `ops.voicelink_expiries`: the end as last read; Renew now / Keep renewing refuse a number past it.
* `VOICELINK_RENEWALS` stays `alert`. `renew` needs the owner's own yes with a monthly limit.
* Rent is ON on production (read 31 Dec 2026: `number_rent_enabled` true, worker NUMBER_RENT=true; 3 numbers, all active and renewing, paid until
  10-25 Jan 2027). (An earlier version of this line said OFF: wrong.)

## 2. States the screens show (to build: part 3/5)

`GET /v1/tenants/{t}/numbers` gains, per number with a rent row (built: 998902 + API): `lifecycle`, `renewal`, `renews_on`, `ends_on`, `rent_text`, `rent_state`, `release_on`, and `limit` for Owner/Admin. The words:

| key | meaning |
|---|---|
| `renewal` | `on` (renews automatically) / `stopped` (customer stopped; works until `paid_until`) |
| `rent_state` | `active` / `due_soon` (within 7 days) / `grace` / `held` / `released` (computed by the database; NOT `state`, which stays the number's calls: calls_on, getting_ready, kyc_pending ...) |
| `paid_until` | date the paid month ends (India date) |
| `rent_paise` | the monthly price |
| `release_on` | only when held or stopped: the date the number is released (held: the first VoiceLink end at least 7 days after the hold) |

Extra lines (`GET /v1/tenants/{t}/extra-lines`): the same keys; release = the line ends.

## 3. Notices (e-mail built: migration 20261231998901, worker `billing.mail.NumberNotices`; Today card and bell to build)

Owner and Admin get, for each number and extra line, with number (last digits on e-mail), date and price:

| when | Today card | bell | e-mail |
|---|---|---|---|
| 7 days before `paid_until` | yes | yes | yes |
| 2 days before | yes (red if credits short) | yes | yes |
| held (first "will be released on {date}") | yes | yes | yes |
| 3 days before `release_on` | yes | yes | yes |
| 1 day before `release_on` (last warning) | yes | yes | yes |
| stopped by the customer | one confirmation only | yes | yes |

One notice per number, kind and paid month (idempotent: `pricing.number_notices`). WhatsApp to the owner later (needs our own template).
Built: the e-mail to every Owner (en/te/hi; te/hi drafts), sent and then marked, a failed send waits and retries (claim-wait kind `mail_number`). Nothing is due
while rent is off. `release_on` for a held number = the last day of the month of (hold + 7 days), India date; part 5 checks the real VoiceLink end first.

## 4. Buttons (built: migration 20261231998900, routes in `app/numbers/routes.py`)

* `POST /v1/tenants/{t}/numbers/{id}/renewal` body `{"renew": false | true}` (stop / keep; what the web already sends). Owner only, second factor. Errors: `held` (pay first),
  `released`. (The web already calls this route; it does not exist in the API yet. Production web has NUMBER_RENEWAL unset, so no button shows.)
  Answer (both routes): `{id, number, type, lifecycle: active|ending|held, renewal: on|off, renews_on, ends_on, rent_paise, rent_text, paid_until, rent_state, release_on}`
  (what `lib/phone-picker/renewal.ts` parsePlanned reads). Errors: 409 `renewal_refused` with reason `held` or `no_rent`; 403 second factor.
* `POST /v1/tenants/{t}/numbers/{id}/renew-now`: Owner + second factor. Takes the month now from the credits (whole price or nothing); a held or grace
  number is active again at once (paid one month from now); an active one due within 7 days is paid one month further from its paid-until date; one
  paid more than 7 days ahead takes nothing (double press, two tabs, the automatic rent at the same moment: one month only). A stopped number pressed
  here keeps renewing again (renewal on). Error 402 `credits_needed`, reason `credits_short`, `add_paise` = what to add; nothing changes.
* Extra lines: `POST /v1/tenants/{t}/extra-lines/{id}/renew-now` beside the existing cancel / keep (to build).
* GET `/numbers` still lacks `limit` and `lifecycle`, so the web's renewal buttons stay hidden until part 2 (and NUMBER_RENEWAL=1 on the web).
* Where: the phone-number card (`RenewalAct`: "Renew now" for due_soon, grace, held), the Needs-you row `line_renewal`, Credits > Next payments.

## 5. Release (to build, switch `number_release_enabled` OFF)

On `release_on` (held) or after `paid_until` (stopped): in ONE transaction, check again that nothing was paid meanwhile, then inbound off, the rent
row ended, the number never renewed at VoiceLink again, an audit row, and a team alert. While the switch is off: only a team alert "would be released".

## Texts (C2; te/kn/hi in the everyday style)

* `ren.held`: "Your credits are too low to renew this number. It still answers calls until {date}; add credits before then to keep it."
* `ren.stop.warn` / `ren.ends` ("then it is released") are true once part 5 is on.

## Release notes (money reviews 1-3, 31 Dec 2026)

* Order: database first (998899, 998900, 998901, 998902, 998903, 998904), then the API and the worker. Rollback newest first (904 → 899): each
  rollback file says so; all six were run in that order on a fresh database.
* Switches at release: `VOICELINK_RENEWALS=alert` (no payment), `VOICELINK_RENEW_MONTH_MAX_INR` unset (0 = nothing would be paid), notices `off`,
  `number_release_enabled` false. Switching `renew` on needs the owner's own yes with a monthly limit.
* 998904 changes the LIVE rent pass: a number of an archived business, a released number or one past its VoiceLink end (seen in the last 2 days) is
  held without a charge (red alert rent_skipped_dead); only rows the pass can pay or must change are picked (pgTAP 535).
* 517 and 729 leave VoiceLink on 31 Dec 2026. Their rent rows still renew (paid until 18 and 25 Jan 2027): unless their end is stored by the worker's pass
  before then, the rent pass would take Rs 499 each on 18 and 25 Jan, and the extra line on 25 Jan. The owner ends them in the staff console before 10 Jan
  ("Stop renewing" on both numbers, "Cancel" on the extra line).
* Unclear renewals (state unknown, or pending older than 15 minutes) are never paid again by themselves: staff close them with
  `admin_voicelink_renewal_resolve` (paid / not paid; second confirm, logged). The staff console button for it is still to build.
