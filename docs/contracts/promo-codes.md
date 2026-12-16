# Promo codes (14 Dec 2026; migration 20261231998060)

A business that writes to us, a reel, a friend: a code gives **free credit** in the same wallet (`pricing.wallet_lots`, 1 credit = Rs 1) as a lot with source `promo`.

## What a promo credit is
- Spent **before** paid top-ups (free credit goes first, the wallet's existing rule: every lot that is not a top-up is spent first).
- Not refundable (refunds work on top-ups only) and it pays no old debt (only top-ups, refunds and adjustments do).
- Shown on the statement as **"Free credit"** (was "Refund to your balance" for any unknown source). **No invoice** (invoices are made for top-ups only).
- Never ends unless the code says `credit_days` (credits never expire since 10 Dec; a code may give a credit that ends after 1 to 3,650 days).
- For the CA to confirm: no GST invoice at the grant; calls paid from free credit are not billed on a tax invoice either (usage is not invoiced today). The grant is a gift, not a supply for consideration.
- Not the same as: the **free start** (Rs 100 per business with a verified phone, Rs 30 e-mail-only, `signup_trial_claim`) and the staff **goodwill credit** (`admin_goodwill_credit`, a lot with source `adjustment`, small limits, a reason).

## A code
`code` 4 to 20 characters `A-Z0-9` (upper case; any case and spaces are accepted when redeeming); random codes are ten characters from `ABCDEFGHJKLMNPQRSTUVWXYZ23456789`. `credit_paise` 100 to 5,000,000 (Rs 1 to Rs 50,000). `valid_from` / `valid_until` (optional), `max_redemptions` 1 to 1,000,000, optional lock to one business (`lock_tenant_id`) or one e-mail (kept as the sign-up's keyed hash, never the address), `note` (staff words, 3 to 300 characters), `status` active | paused.

## The Owner redeems: `POST /v1/tenants/{t}/billing/promo` `{code}` (Owner of the business; PRICING_V2 on)
Always 200 for a code the database judged:
- `{redeemed: true, replayed: false, credit_paise, credit_text, balance_paise, balance_text, text}`: the credit is in the balance.
- `{redeemed: true, replayed: true, ...}`: this business already used it (a retry after a lost answer): nothing more was given.
- `{redeemed: false, reason, text}` with `reason` one of: `unknown_code`, `paused`, `not_started`, `expired`, `used_up`, `already_used` (this person used it for another business), `not_for_this_business` (a code locked to another business or e-mail), `too_many_tries` (10 tries an hour per person, 30 per business; every try counts).
- 403 for anyone but the Owner; 422 for an empty or unknown-field body. Web: "Have a code?" at sign-up and on Add credits (C2).

## Staff (ADMIN_ACTIONS; roles owner and support; finance reads; viewer nothing) under `/v1/admin`
- `GET /promo-codes` -> `{items: [{code, credit_paise, credit_days, valid_from, valid_until, max_redemptions, redeemed_count, locked_to_business, locked_to_email, note, status, created_at, changed_at}]}`.
- `POST /promo-codes` `{code?, credit_rupees (1 to 50,000), credit_days?, valid_from?, valid_until?, max_redemptions, lock_email?, lock_tenant_id?, note, reason_code?}` -> 201 the code. `409 promo_exists` for a word that is taken. One audit row (`promo_create`).
- `POST /promo-codes/{code}/status` `{status: active|paused, reason_code, reason_text}` -> the code; `409 already`. Audit `promo_pause` / `promo_resume`.
- `GET /promo-codes/{code}/redemptions` -> `{code, items: [{tenant_id, business, credit_paise, redeemed_at}]}` (owner, support, finance).
- Take back credits and goodwill credits stay in the Money panel. The authenticator code is asked at sign-in only (migration 998055); creating a code asks nothing more.

## Database
`pricing.promo_codes`, `pricing.promo_redemptions` (unique per code and business, per code and person), no client privilege; `public.promo_redeem`, `public.admin_promo_list`, `_create`, `_set_status`, `_redemptions`. SQLSTATE `SM909` (the word exists). pgTAP 387.
