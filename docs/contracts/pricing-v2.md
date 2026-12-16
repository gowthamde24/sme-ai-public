# Billing v2: the API shapes for C2 (the owner's final pricing, 13 Nov 2026) — C1 -> C2

Everything is in **rupees**; the ledger counts paise (1 credit = ₹1 inside), but **no answer and no string says "credits"**. Flag `PRICING_V2` (on in staging, off in production); off = these routes answer 404. Plans and rules: `docs-private/plans/billing-v2-final-pricing.md`. Built behind v1 (the old `/billing` trial routes are untouched).

| Method and path | Who | Answer |
|---|---|---|
| `GET /v1/pricing` | any signed-in user | `CatalogueOut`: `{gst_percent, gst_text:"+18% GST on invoices", free_start_paise, free_start_text:"₹100 free to start, no card" (the amount is read from the database: ₹100 with a verified phone, ₹30 when sign-up runs e-mail-only), plans:[PlanOut]}`; a plan: `{id, name, monthly_paise, yearly_paise, monthly_text:"₹1,999 a month", yearly_text:"₹19,990 a year", yearly_saving_text:"2 months free", included_minutes, rate_paise_per_minute, rate_text:"₹4.50 a minute", numbers_included, lead_finder, free_searches_month, extra_search_paise, lines:[...]}`. Plans: `payg`, `sales_assistant`, `sales_lead_finder` (ids are data: loop over `plans`). `lines` are plain English for a card (drafts; reword freely). |
| `GET /v1/tenants/{t}/billing/balance` | any member | `BalanceOut`: `{balance_paise, balance_text:"₹1,550", minutes_estimate, summary_text:"₹1,550 · about 310 call minutes", plan_id, plan_name, low, topup_available, free_start_granted, free_start_left_paise, free_start_left_text:"₹40"|null, included_minutes, included_minutes_left, subscription:{interval, status, period_end, cancel_at_period_end, price_locked_until}|null}`. `low` = under about 20 minutes of calling. A workspace with no subscription runs on pay-as-you-go terms. |
| `POST /v1/tenants/{t}/billing/free-start` | Owner | `{granted, reason: null|"already_granted"|"phone_used", balance_paise, balance_text}`. ₹100 of usage on sign-up with a verified phone (₹30 when sign-up runs e-mail-only, `signup.settings.phone_required = false`; migrations 992700 and 991600), no card, once per business (and once per verified phone when the sign-up passes its keyed hash: the web's phone step). Idempotent. |
| `POST /v1/tenants/{t}/billing/estimate` body `{calls, avg_minutes}` | Owner, Admin | `{calls, avg_minutes, total_minutes, included_minutes_used, paid_minutes, rate_text, cost_paise, cost_text, time_text:"about 2 h 30 min of calling", balance_paise, enough, shortfall_text:"₹35 more needed"|null}`. Each call is rounded UP to the next half minute (billed per 30 seconds); the plan's included minutes are used first; the rate is that business's plan. For plan cards and suggestions. |

Payments (Razorpay TEST on staging, the fake provider elsewhere; all amounts shown in ₹ with +18% GST on top, never "credits"):

| Method and path | Who | Answer |
|---|---|---|
| `POST …/billing/subscription-checkout` body `{plan_id, interval}` | Owner | `{provider, key_id|null, subscription_id, plan_id, interval, amount_text, gst_text, total_text}`: open Razorpay Checkout with `subscription_id` (fake provider: no checkout, use `checkout_ref` `pm_fake_ok`). |
| `POST …/billing/subscribe` body `{plan_id, interval, checkout_ref}` | Owner | `BalanceOut`. `checkout_ref` = `<subscription_id>.<payment_id>.<signature>` from Checkout; a wrong signature is `402 payment_method_declined`. |
| `POST …/billing/change-quote` body `{plan_id, interval}` | Owner | `{amount_text, gst_text, total_text, credit_text|null, needs_payment}`: the prorated difference for the days left (a downgrade goes to the balance as a credit note, `credit_text`). |
| `POST …/billing/change` body `{plan_id, interval}` | Owner | applies a change that needs no payment; `402 payment_required` otherwise (pay by an order with `purpose: "plan_change"`). |
| `POST …/billing/plan/cancel` | Owner | cancels at the end of the period (the provider is told); the reference is never returned. |
| `POST …/billing/orders` body `{purpose: "topup"|"payg_fee"|"plan_change", amount_paise?, plan_id?, interval?}` | Owner | `{provider, order_id, key_id|null, purpose, amount_text, gst_text, total_paise, total_text}`. The amount is priced by the database; a top-up is ₹100 to ₹50,000. |
| `POST …/billing/orders/{order_id}/confirm` body `{payment_id, signature}` | Owner | `BalanceOut` once the signature checks (`402 payment_not_verified` otherwise); the stored order is settled once, whether the browser or the webhook comes first. |
| `GET …/billing/gst-invoices` | Owner, Admin | `{items:[{number:"S19-2026-000001", kind, subtotal_text, gst_text, total_text, total_paise, issued_at}]}` (the older `/billing/invoices` stays for the v1 trial screens). |

The webhook `POST /v1/webhooks/razorpay-billing` (signed with the webhook secret, idempotent per event id) applies `order.paid`, `subscription.charged/pending/halted/cancelled` to the same functions.

## FINAL PRICING, 21 Nov 2026 (migration 20261231987800; owner's table of 19-20 Nov): field changes for C2
* **Monthly plans only.** `PlanOut` no longer has `yearly_paise`, `yearly_text` or `yearly_saving_text`. `interval` (on `SubscriptionOut`, the subscribe / checkout / change / change-quote / order bodies) is the single word `"monthly"`; `"yearly"` is a 422. Remove every "2 months free" and yearly toggle from the web.
* **`CatalogueOut` gains** `extra_number_paise: 49900` and `extra_number_text: "₹499 a month for each phone number"` (26 Nov 2026: a number with its first call line; was ₹299).
* **The three plans (ids unchanged; names are the owner-facing ones):** `payg` **"Pay per use"** (9 Dec 2026, migration 997903; was "Pay as you go" ₹499 a month): **no monthly fee**, ₹5 a minute, no included minutes; `monthly_paise` is 0 and `monthly_text` reads "No monthly fee"; a workspace with no subscription row is on this plan; `POST /orders` with `purpose: "payg_fee"` is refused (422) while the fee is 0; the phone number is ₹499 a month from credits (`extra_number_text`); `sales_assistant` "Pro" ₹1,999, 500 minutes included, then ₹5; `sales_lead_finder` "Business" ₹5,999, 1,500 minutes included, then ₹5. `numbers_included` is 1 on every plan. `lead_finder` is `false` on every plan now (nothing is unlimited): every plan has Lead Finder with `free_searches_month` 2 / 10 / 100 and then `extra_search_paise` 4900 / 3900 / 2900. `rate_paise_per_minute` is 500 on every plan; billing per 30 seconds; unanswered calls free.
* `lines` (the plan card's plain English lines, drafts) now read: "N call minutes included, then ₹5 a minute", "1 business number included, ₹499 a month for each extra one", "Lead Finder: 10 free searches a month, then ₹39 each".
* Source of truth: the `pricing.plans` and `pricing.settings` tables (one migration, tested by pgTAP 193 A1-A5d and tests/test_pricing_v2_api.py against the owner's table). The yearly column stays in the database, unused and not shown.

## Phone number rent, monthly (9 Dec 2026, migration 997904; worker `NUMBER_RENT` and platform switch `app.operator_set_number_rent`, both off at deploy)
* A phone number is ₹499 a month (`extra_number_paise`, before GST). The first month is the "Held for your phone number" reserve taken when the calling account is made (unchanged). From then on the worker's pass (`public.number_rent_renew`, scheduler account only, at most every ten minutes) takes the rent from the credits once a month per number: a usage row of kind `number_rent`, statement word "Phone number rent". A number older than the switch is paid for one month from the day the switch goes on (no back charge).
* Not enough credits: 3 days of grace (`ops.line_settings.grace_days`), the number keeps working; then the number is **held** (`pricing.number_rent.status`): it stays the business's and keeps answering, nothing is released or deleted automatically; the next top-up renews it on the next pass. Stack19 staff see the state in the table; the Owner and Admin have the Needs-you item `line_renewal` (target billing): "A monthly charge for your phone number or an extra line cannot be paid: there are not enough credits. Add credits so it keeps working." It also shows from 3 days before the rent is due when the credits do not cover it.
* Billing-exempt workspaces (Customer Zero, demos, free early access) are never charged; their month advances. Nothing in the API changes shape: no new route.

## Pay per use only (`PAY_PER_USE_ONLY`, off by default; 11 Dec 2026)

On: `GET /v1/pricing` lists the one plan `payg` (same shape, `plans` of length 1). "High volume: talk to us" is not a plan and is the page's own line.

Refused with `422 plan_not_offered`, for any plan but `payg` that the workspace is not on: `subscription-checkout`, `change-quote`, `change`, and an order with `purpose: plan_change`. `subscribe` is refused the same way where the provider has no checkout step; with Razorpay or Cashfree it honours a proven payment, which can only come from a checkout started before the switch.

Unchanged: a business on another plan keeps it, can pay for it again, cancel it or move to pay per use; renewals, payment reports and open orders settle as before. Nothing is deleted.

