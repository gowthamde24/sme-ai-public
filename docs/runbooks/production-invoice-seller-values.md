# Production release checklist: the seller's invoice values

**This repository is public: the real values are NOT in it.** They are kept only on the operator's machine, in `~/Desktop/stack19-jobs/private/production-invoice-seller-values.local.md` (with the exact statement to run). Never copy them into code, tests, docs, commit messages, pull requests or logs; tests use obviously fake values.

**Status: entered on STAGING only.** Production is written at the release, with the owner's explicit OK for that exact statement, never by a migration.

| Setting (`pricing.settings`) | Rule |
|---|---|
| `seller_name` | the legal name (it must appear); the page heading and logo carry the trade name "Stack19" |
| `seller_gstin`, `seller_state_code` | as on the GST registration; no tax invoice may be dated before the registration is valid |
| `seller_address` | the address on the GST certificate |
| `seller_email` | the support address |
| `seller_sac` | **to be confirmed with the owner's accountant before production** |
| `seller_pan`, `seller_udyam` | unset (owner decision 27 Nov 2026: neither is printed) |
| `no_gstin_document` | `draft` (unused while a GSTIN is set) |

Tax split: the same state as the seller pays CGST + SGST (half the rate each), another state IGST. A buyer whose state is not known yet is taken to be in the seller's state (IGST Act s.12(2)(b): an unregistered recipient with no address on record is at the supplier's location); the page then leaves "Place of supply" out.

## Before payments open
- [ ] The accountant confirms the SAC code
- [ ] **The accountant confirms the unknown-buyer-state rule** above
- [ ] **The accountant confirms the line "Tax payable on reverse charge: No"** (CGST Rule 46)
- [ ] The invoice migrations are in production, and the operator's statement is run **before** payments are opened: an invoice keeps what the settings said when it was issued
- [ ] `RECEIPT_EMAIL=true` for the production API and worker together with the payment go-live, with `PUBLIC_WEB_BASE_URL` (https)
- [ ] The payment provider is LIVE and `BILLING_PROVIDER` is set; the closed-billing guard stays on until then
