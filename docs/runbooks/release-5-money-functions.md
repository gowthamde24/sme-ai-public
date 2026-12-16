# Release 5: money functions answer server identities only (migrations 20261231992798 and 20261231992799)

**Release blocker. Public sign-up stays closed and payments stay off until the checks below pass in production.** (This repository is public: keep wording here, in commits and in pull requests to what changed and how it is checked.)

## What changed
* The database records money (orders, payments, plan starts and changes, the free balance, payment labels), the end of a paid line's channel purchase and of a number purchase, and a new sign-up phone check only for a **server identity** (the billing server account; the worker for the purchase results). The API proves who the caller is and checks the payment first, then calls as that account. Reads keep the caller's own token.
* The older billing system's purchase functions answer only while `platform_flags.legacy_billing_selfserve` is on. **It stays off** everywhere; only the database operator can write that table.
* A guard test (`supabase/tests/database/284_money_function_guard.test.sql`) fails CI when a new money or entitlement function can be executed by a signed-in user without a reviewed line.

## Order (staging first, then production)
1. **Migrations and the API go together.** The new API calls these functions as the server account, which the old database refuses; the new database refuses the old API's calls. Push the migrations, then deploy the API (and worker) at once. In production nothing is affected in between: pricing, sign-up, the number picker and extra lines are off there.
2. **Provision the billing server account** (staging has it; production has none: `pricing.webhook_principals` is empty):
   - [ ] create a dedicated sign-in account for it (its own address, used by nothing else, no workspace membership);
   - [ ] as the database owner: `select app.operator_register_billing_webhook('<that address>');`
   - [ ] store its password in Secret Manager (`sme-billing-webhook-password`) with a hidden prompt; give the API's runtime service account read access to that one secret (an IAM change: the owner's explicit OK);
   - (15 Dec 2026: `scripts/billing_webhook_account_production.py create` does the account, the Secret Manager entry and the database row in one guarded run; the IAM read grant and the API settings stay separate steps.)
   - [ ] declare `BILLING_WEBHOOK_EMAIL` in `deploy/settings/production/api.env` and `BILLING_WEBHOOK_PASSWORD=sme-billing-webhook-password` in `api.secrets`.
   Without the account the money routes, the sign-up phone code and number buying answer "not available" (503) and send nothing.
3. **Checks (read-only) in production**
   - [ ] `pricing.webhook_principals` has exactly one row;
   - [ ] `select enabled from public.platform_flags where key = 'legacy_billing_selfserve'` is false;
   - [ ] for `pricing_order_settle`, `pricing_subscribe`, `pricing_change_apply`: the definition contains `webhook_only` or `is_billing_webhook` and no longer an Owner check;
   - [ ] `has_function_privilege('authenticated', 'public.signup_phone_start(text,text,text)', 'execute')` is false.
4. Only then may payments or sign-up be considered (their own checklists: `production-invoice-seller-values.md`, the sign-up opening runbook).

## Follow-ups (not blockers for this release)
* `create_tenant` is open to any signed-in user (a new workspace on the default plan, no money): gate it with the sign-up rules before sign-up opens.
* `phone_number_attach` (the older provider): ownership of the number is checked only by the API.
