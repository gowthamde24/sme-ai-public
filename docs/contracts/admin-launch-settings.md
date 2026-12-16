# Contract: sign-up settings in the staff console (C1 -> C2, 16 Dec 2026; migration 998260; ADMIN_ACTIONS)

These settings were SQL or operator functions; the console now reads and changes them. Opening and closing sign-up stays with the LAUNCH button (`POST /v1/admin/launch/open|close`, untouched).

## Read: `GET /v1/admin/launch` (owner, support) gains an object `signup`
```
"signup": { "phone_required": true, "free_start_paise": 10000, "email_only_paise": 3000,
            "free_start_daily_cap": 100, "email_only_daily_cap": 50, "free_starts_today": 7 }
```
* `free_start_paise` = the full free start for a person with a verified phone (`pricing.settings.free_start_paise`); `email_only_paise` = the smaller one while `phone_required` is false.
* `free_start_daily_cap` = `signup.settings.trial_daily_cap`; `email_only_daily_cap` = the cap of e-mail-only claims.
* `free_starts_today` = free starts granted since the database's UTC midnight (05:30 India time), the day the claim function counts. A value the database did not answer is `null`.

## Change: `PUT /v1/admin/launch/signup-settings` (OWNER staff only)
Body (send only what changes; at least one setting; no other key is accepted, so `open` and the policy versions are 422):
```
{ "confirm": "LAUNCH-SETTINGS", "reason": "Launch day: no phone step, 30 rupees",
  "phone_required": false, "free_start_paise": 10000, "email_only_paise": 3000,
  "free_start_daily_cap": 100, "email_only_daily_cap": 200 }
```
* `confirm` is the typed word **LAUNCH-SETTINGS** (the LAUNCH button's words are LAUNCH and CLOSE). `reason` 3 to 300 characters, shown in the audit.
* Bounds (business limits, 16 Dec 2026, so one typo cannot give away a fortune): `free_start_paise` 0 to 50,000 (Rs 500); `email_only_paise` 0 to 50,000; `free_start_daily_cap` and `email_only_daily_cap` 0 to 5,000 (whole numbers); `phone_required` true or false. The audit row names each setting old>new FIRST, then the reason.
* No per-action authenticator code in the body: the step-up is the database's `admin.second_confirm()` (a code only when the owner's staff setting asks for it; today it does not).
* One audit row (`launch_settings_set`) names each setting with its old and new value, e.g. `phone_required true>false; email_only_daily_cap 50>200`.
* 200: `{ "signup": { ...the six keys above, after the change... }, "changed": ["email_only_daily_cap", "phone_required"] }`.
* Errors: `422 validation_error` (unknown key, out of range, nothing to change), `422 confirm_mismatch` (the typed word), `422 reason_required`, `403 not_staff` (a shop owner, support or finance cannot change), `403 second_factor_required`, `404` while ADMIN_ACTIONS is off.

## What the screen should show
A "Sign-up settings" card on the Launch page: the six values, a Change button (the typed word LAUNCH-SETTINGS and a reason), and a plain line under "Phone required": when off, new customers get the e-mail-only free start (Rs `email_only_paise`/100) and no "One quick check" screen.
