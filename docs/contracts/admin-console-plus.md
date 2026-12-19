# Admin console: the buttons and the analysis pages (C1, 13 Dec 2026)

Base `/v1/admin`. Two switches, both OFF by default (an off switch answers `404`) and both inside `ADMIN_CONSOLE`:
`ADMIN_ACTIONS` (the buttons) and `ADMIN_ANALYSIS` (the analysis pages). Migrations `20261231998000` (buttons, `viewer` role, early-access status) and `20261231998010` (analysis) must be applied before the API switch is turned on.

Every call proves in the DATABASE, first: a signed-in active staff row, the role, a second factor (`aal2`), a live session (30 minutes idle ends it). Dangerous actions also need a **fresh authenticator code** (entered in the last 5 minutes): `403 second_confirm_required`, then ask for the code, refresh the session and send again (exactly like the goodwill credit). Every success writes one `admin.audit` row (never a customer's words).

## Roles
`owner` (one), `support`, `finance`, and the new **`viewer`**: read-only, analysis pages only (sign-up and funnel COUNTS, no names). A viewer's `GET /me` works; `GET /overview` answers only the frame (`role`, `environment`, `generated_at`, `badges` all 0, and `kpis`, `health`, `support_queue`, `costs_this_month` null, `businesses` empty). A viewer is refused (`403 forbidden`) everywhere else. `owner` can only be set in the terminal.

## The one body
Actions take `{reason_code, reason_text (3 to 300 characters, always), confirm?}`; `reason_code` is one of `support_ticket, customer_asked, privacy_request, incident, billing_dispute, other`. `confirm` is the typed confirmation: the business's exact name, or the word shown on the screen.

Errors: `403 forbidden` (role), `403 second_confirm_required`, `422 reason_required`, `422 confirm_mismatch`, `409 already` (nothing to change), `409 last_owner`, `409 no_login_yet`, `409 real_data_open`, `409 demo_workspace`, `409 not_allowed_target`, `409 children_review_needed`, `409 erasure_not_installed`, `404 not_found`.

## The buttons (`ADMIN_ACTIONS`)
| Route | Who | Confirm | Answer |
|---|---|---|---|
| `GET /businesses/{t}/controls` | owner, support | | `{controls, people}` |
| `POST /businesses/{t}/billing-exempt` `{exempt, ...}` | owner | the business's name | `controls` |
| `PUT /businesses/{t}/limits` `{call_minutes?, lines?, lead_finder_per_month?, ...}` (only the keys sent change; `null` = back to the plan's number) | owner | none | `controls` |
| `POST /settings/number-rent` `{on, ...}` (the WHOLE platform: there is no per-business flag) | owner | `RENT` | `{number_rent_platform_on}` |
| `POST /businesses/{t}/archive` (reason of 20 characters or more) | owner | the business's name | `controls` |
| `POST /businesses/{t}/restore` | owner | none | `controls` |
| `POST /businesses/{t}/real-data` `{on, erasure_ref, hosting_ref, dpdp_review_ref, restore_drill_ref, ...}` (the four references are needed only for `on: true`, each like `adr:0014`) | owner | the business's name (on) | `controls` |
| `POST /businesses/{t}/people/{user_id}/reset-two-step` (a member of that business; never a staff login) | owner | `RESET` | `{user_id, two_step_on: false}` |
| `POST /early-access-requests/{id}/delete` | owner | `DELETE` | `204` |
| `POST /early-access-requests/{id}/status` `{status: new|reached|set_up|closed}` (no reason needed) | owner, support | | `{id, status}` |
| `GET /staff` | owner | | `{items:[{staff_id, name, role, email_masked, active, two_step_on, last_seen_at}]}` |
| `POST /staff/invite` `{email, name, role: support|finance|viewer, ...}` registers a login that ALREADY exists (the API cannot make one) | owner | none (fresh code) | `{staff_id, name, role, active}` |
| `POST /staff/{id}/remove` | owner | the person's name | `204` (never yourself, never the owner) |

`controls`:
```
{ tenant_id, name, demo, billing_exempt,
  limits:    { call_minutes (a month) | null, lines | null, lead_finder_per_month | null },   // null = the plan's own number
  effective: { call_minutes, lines, lead_finder_per_month | null },                          // what applies now (null = no limit)
  number_rent_platform_on, archived, archived_at, real_data_on }
people: [ { user_id, name, role, email_masked, two_step_on } ]    // at most 50
```

Stays terminal-only: setting the `owner` staff row, creating a login (no key for it in the API), the platform billing switches, and anything that edits payments or invoices (those have their own audited buttons).

What new sign-ups get (19 Dec 2026, staff console P2-C, migration `20261231998550`): the plan a new workspace starts on is the settings row `signup.settings.new_tenant_plan` (the default of `public.tenants.plan` reads it). `GET /v1/admin/platform/signup-plan` (owner, support, finance) answers `{plan, offered}`; `POST` with `{plan, reason_code, reason_text, confirm: "PLAN"}` is the staff OWNER only, a fresh code, an existing offered plan only, one staff-log row. It never changes a price; `app.operator_set_new_tenant_plan` still works in the terminal and writes the same row.

## The analysis pages (`ADMIN_ANALYSIS`), numbers only
Periods are India days, `from` and `to` inclusive, default the last 30 days, at most 366 days.

| Route | Who | Answer |
|---|---|---|
| `GET /analysis/signups?from=&to=` | owner, viewer (viewer: counts, `items: []`) | `{period_from, period_to, total, days:[{day,count}], by_language:[{key,count}], by_business_type:[{key,count}], by_source: [] (nothing is stored), ad_tick:{yes,no}, reached:{yes,no,unknown}, set_up:{yes,no}, items:[{id, created_at, name, business_type, city, language, source: null, ad_tick, status, reached, set_up}] (newest first, 500)}`. Never a phone or e-mail. `ad_tick` counts exist once the ad-measurement change is released; before that every entry is "no". |
| `GET /analysis/signups.csv?from=&to=` | owner | the rows as CSV, no contact fields, formula characters defused, audited |
| `GET /analysis/funnel?from=&to=` | owner, viewer | `{days:[{day, signups, signups_with_tick}], totals:{signups, signups_with_tick}}`: counts only, nobody is followed |
| `GET /usage/daily?from=&to=` | owner, finance | `{by_day:[{day, calls, minutes, cost_paise, cost_text, providers:[{provider, cost_paise, cost_text}]}], per_minute:{rate_paise: 500, rate_text, minutes, cost_paise, cost_text, margin_paise, margin_text} (cost and margin null with no minutes), calls_by_business:[{tenant_id, name, calls, minutes}] (top 100), costs_recorded_since}` |
| `GET /analysis/health` | owner, support | `{quiet_7d:[Row], low_credit:[Row], paused:[Row], failed_payments:[Row]}`, `Row = {tenant_id, name, kind, value, since, detail_text}` ("No calls since 2 Dec", "₹40 left", "Paused by support since 5 Dec", "2 failed charges in 30 days") |
| `GET /analysis/support?from=&to=` | owner, support | `{open, waiting, closed, first_reply_minutes:{median, p90}\|null, days:[{day, opened, closed}], by_business:[{tenant_id, name, tickets, open}] (top 20)}` |

No call audio, no message text and no customer phone number is ever in these answers.


## The authenticator code is asked at sign-in only (14 Dec 2026, migration 20261231998055)
The owner's decision: the second factor is asked when staff sign in (aal2) and nothing more per action. `admin.second_confirm()`, which every staff function called to ask for a code entered in the last five minutes, reads one setting, `admin.step_up_settings.required`, **false** by default: it then does nothing. KEPT on every action: the staff row and role, the aal2 session, the 30-minute idle end, the typed confirmation word on irreversible or public-facing actions (archive, take back credits, LAUNCH, Close sign-ups), the reason, and the audit row. The API's `SM948` ("enter your second factor again") therefore does not occur while the setting is false; the mapping and the screens may stay. To bring the old behaviour back with no deploy: `select app.operator_set_staff_step_up(true);`. Nothing is dropped; the table, the function and the error code stay.

## Stop and revoke (staff console P1 PR-7, 19 Dec 2026, migration 20261231998460; `ADMIN_ACTIONS`)
Each takes the one body, writes one staff-log row **the shop sees** in its activity (`call_hangup`, `key_revoke`, `calendar_revoke`, `sessions_end`) and refuses another business's record (`404 not_found`).

| Route | Who | Confirm | Answer |
|---|---|---|---|
| `POST /businesses/{t}/calls/{call_id}/hang-up` | owner, support | none | `202 {status: "ending"}`; `409 call_not_here` when the call is not live, is still ringing, or the instance that holds it did not end it within about 2.5 s; `503 calls_unavailable` |
| `POST /businesses/{t}/developer/keys/{key_id}/revoke` | owner | `REVOKE` (fresh code) | the key as the shop's key list shows it (`revoked_at` set); `409 already` when it was revoked |
| `POST /businesses/{t}/calendar-feed/{user_id}/revoke` | owner | `REVOKE` | `{user_id, active: false, revoked}`; `409 already` when that person has no active link |
| `POST /businesses/{t}/people/{user_id}/sign-out` | owner, support | none | `{user_id, sessions_ended}`; a member of that business only, never a staff login (`409 not_allowed_target`); the two-step sign-in stays |
| `GET /businesses/{t}/access-items?access_id=` (the picker; needs the business access with a reason, `403 access_required`; one read row the shop does not see) | owner, support | | `{developer_keys: [{id, name, mode, prefix, last4, created_at, last_used_at, revoked_at}], calendar_links: [{user_id, email (masked), active, created_at, last_used_at}]}`: keys newest first (revoked last); every member (at most 200) with their newest link. Never a key, its hash, its scopes or a token. |

Hang-up never whispers and never takes over. A call whose line this API process holds is ended here (after the log row); otherwise the instance that holds it is asked through the database (a hang-up command made by the staff member). Our own outgoing call that is still ringing is **not** cancelled by staff (the shop's route cancels it at the provider with the shop's own access): `409 call_not_here`. Signing out deletes the person's sign-in sessions, so they cannot refresh; an access token already issued stays valid until it expires (at most one hour).

## Staff console P1 follow-up (19 Dec 2026, migration 20261231998520; `ADMIN_ACTIONS`)
**Billing prefill for "Correct business details".** `POST /businesses/{t}/profile` replaces all five billing fields at once; this read gives the current values so the form starts filled.

| Route | Who | Answer |
|---|---|---|
| `GET /businesses/{t}/billing-details?access_id=` (needs the business access with a reason, `403 access_required`; one read row the shop does not see) | owner, support (the roles of the profile fix) | `{gstin, billing: {legal_name, address, city, state_code, pin}}`: the values in clear, exactly the keys the profile fix takes; each is `null` when not set (a business with no details yet answers all nulls). Read from the same row as the shop's own billing details. |

**The shop's activity log** (`GET /tenants/{t}/activity-log`, `kind: "support"` rows): the twelve P1 words now each have their own English `summary` (before: "Stack19 support made a change to your account"): `staff_pause` "Stack19 support paused something that was sending too much; you can switch it back on", `call_hangup` "...ended a live call", `key_revoke` "...stopped one of your API keys", `calendar_revoke` "...stopped a calendar link", `sessions_end` "...signed a person out on every device", `plan_cancel` "...cancelled your plan at your request; it stops at the end of the paid period", `deletion_cancel` "...cancelled a deletion request at your request", `member_remove` "...removed a member from your business at your request", `owner_change` "...changed the owner of your business after a verified request", `profile_fix` "...corrected your business details", `stock_told` "...told you that phone numbers are available again", `number_release` "...gave back one of your phone numbers; calls to it stop". The `action` word and the `reason` key are unchanged; the staff member's reason is never in the sentence.

**Outbound calls never use a released number.** The line a business's outbound calls come from (`phone_line_for_tenant`) skips a number staff released at VoiceLink (its purchase is `released`). A business whose only line was released has no line: the call is refused as for any business without a line. A held rent alone (unpaid, or renewal stopped) does not stop a number.
## More views of a business (staff console P2-A, 19 Dec 2026, migration 20261231998530; `ADMIN_ACTIONS`)
`GET /businesses/{t}/more?access_id=`: read-only, owner or support, under the business access with a reason (none or expired: `403 access_required`); one read row the shop does **not** see per read. Closed words, ids, counts and dates only: never an e-mail address, a phone number, a person's name, a token, an endpoint or a message. Lists are newest first.

| Group | Shape |
|---|---|
| `voices` | `{gender: "female"\|"male" (one switch for every language), languages: [code] (the business's languages), per_language: [{language, voice_id (null = that gender's default voice), gender}]}` (every language spoken or with a chosen voice) |
| `pronunciations` | `{count, items: [{id, created_at, language (null = every language), source: "owner"\|"suggested", word}]}`: at most 50; `word` as the shop's own list shows it, **null** when it looks like a phone number or an address |
| `jobs` | the database facts the AI Team jobs are computed from: `{outreach_rules: {active, paused, paused_reasons: {reason: n}}, campaigns: {status: n}, offers: {status: n}, tasks: {status: n}}` |
| `employees` | `[{user_id, role, joined_at, active}]`: at most 200; `active` = the login exists and is neither deleted nor banned. No e-mail, no name |
| `knowledge` | `{price_rows, catalogue_items, faq_answers, notes_lines, sell_list_rows}`: the shop's own readiness counts (`phone_assistant_knows`) plus the live sell list rows |
| `imports` | `[{id, kind, status, rows, created_at}]`: the last 20; `kind` is `customers`, `stock`, `students` (file imports; `status` `previewed`, `completed` or `failed`), `leads_file`, `leads_paste`, `leads_vcard` (lead imports, one run per import) or `leads_csv` (the first lead import); the automatic Google Sheet and IndiaMART pulls are not imports |
| `exports` | `[{id, status, created_at}]`: the last 20 exports of the business's data (`queued`, `running`, `ready`, `failed`, `expired`); a person's own export is not listed |
| `marketing_consent` | `{granted, withdrawn, unknown}`: counts of the business's customers (erased customers not counted) |
| `push` | `{subscriptions, last_at}`: the web-push devices of the business's members and the last push delivered (null: never) |
| `live_takeover` | `{enabled, updated_at}`: the live take-over switch as the shop's settings read it (no row: off) |
