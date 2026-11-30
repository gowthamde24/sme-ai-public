# The professional invoice and the e-mailed receipt (27 Nov 2026, C1)

Owner: "our bills should be in a professional format", "send the receipt to e-mail as well". Everything here is additive to `docs/contracts/credits-topup.md`.

## 1. The invoice read: `GET /v1/tenants/{t}/billing/gst-invoices/{number}` (Owner, Admin)
The old fields stay. New, all optional for the web (null or empty = leave that part out):

| Field | Meaning |
|---|---|
| `currency` | always `"INR"` |
| `document` | `tax_invoice`, `bill_of_supply`, `credit_note` or `draft`; `title` is the heading to print ("Tax invoice", "Bill of supply", "Credit note", "Draft: not a tax invoice") |
| `seller_details_missing` | true exactly when `document == "draft"`; `missing_seller_fields` lists which of `legal_name`, `address`, `sac`, `gstin` are missing |
| `status` | `paid`, `draft` or `credit_note` |
| `seller_name`, `seller_gstin`, `seller_address` (lines joined by `\n`), `seller_sac`, `seller_pan`, `seller_email`, `seller_state` | the seller block |
| `buyer_name`, `buyer_gstin`, `buyer_address` (address lines, then `City, PIN`, joined by `\n`), `buyer_state`, `buyer_state_code` | the buyer block |
| `place_of_supply` | `"Andhra Pradesh (37)"`; the buyer's state (GSTIN's first two digits, else the billing state); with none known the seller's state (see `place_of_supply_detail.note`) |
| `tax_split`, `cgst_paise`/`sgst_paise`/`igst_paise`, `cgst_text`/`sgst_text`/`igst_text` | the split that applies (the invoice's stored one, else the rule: same state or unknown buyer state = CGST + SGST of half the rate each, another state = IGST); a draft shows the split it will have; none on a bill of supply |
| `payment_method`, `payment_reference`, `paid_at` | "UPI", "Card"..., the provider's payment reference, the paid moment (null on a credit note or when not recorded) |
| `resends_left` | how many more times the Owner may e-mail it (3 after the automatic receipt) |
| `seller`, `buyer`, `place_of_supply_detail`, `lines[]`, `totals`, `amount_in_words`, `payment` | the same facts as structured objects: `lines[]` = `{description, sac, quantity, rate_paise, taxable_paise, tax_percent, tax_paise, amount_paise, *_text}`; `totals` = `{taxable_paise, tax_lines[{name: CGST|SGST|IGST, percent, amount_paise, amount_text}], tax_paise, total_paise, *_text}`; `amount_in_words` = "Rupees One Lakh Twenty-Three Thousand ... Only" (Indian grouping) |

* **Draft, tax invoice or bill of supply.** The seller's legal name, address and SAC are needed for any document; the seller's GSTIN makes it a tax invoice. With no GSTIN it stays a draft unless the owner of the product sets `pricing.settings.no_gstin_document = 'bill_of_supply'`: then the title is "Bill of supply" and there are no GST lines (the whole amount paid is the one figure). **Note for the owner: checkout still adds 18 % GST on top, which an unregistered seller may not charge; decide before go-live.**
* **Seller values** (never invented; NULL until entered) live in `pricing.settings`: `seller_name`, `seller_gstin`, `seller_address`, `seller_sac`, `seller_email`, `seller_state_code` (only when there is no GSTIN yet), `no_gstin_document`. `seller_pan` and `seller_udyam` exist but stay unset (owner, 27 Nov 2026: neither is printed). The values for production: `docs/runbooks/production-invoice-seller-values.md`.
* **Frozen at issue** (migration 20261231992797): the buyer (name, address, city, PIN, state, GSTIN), the tax split and rate and the whole seller block are stored with the invoice when it is issued. The page, the e-mail and the staff resend read that stored copy only: a later change of billing details or settings never changes an issued invoice, and an invoice issued with no buyer state never shows one. So the seller values must be entered **before** payments open (an invoice issued without them stays a draft). The invoices that existed when the migration ran had the seller block of that day stored once. A credit note mirrors the invoice it reduces.
* **`reverse_charge`**: `false` on a tax invoice and its credit note (print "Tax payable on reverse charge: No"), null on any other document.

## 2. The buyer's billing details (Settings, Business billing details)
* `GET /v1/tenants/{t}/business-profile` (every member) now also answers `legal_name`, `address`, `city`, `state_code` (two digits), `billing_state` (its name), `pin` (null until entered), next to `gstin` and `state`.
* `PUT /v1/tenants/{t}/business-profile/billing` (Owner, Admin, second factor): body `{legal_name, address, city, state_code, pin}`, **every key required, null clears it**; `address` 5-300 chars (new lines allowed), `city` 2-80, `state_code` a GST state code (`01`-`38`, `97`, `99`), `pin` six digits not starting with 0; 422 otherwise. Answers the same shape as the GET. (The GSTIN keeps its own `PUT /business-profile`.)

## 3. The way a payment was made
Noted when the order settles (card, upi, netbanking, wallet, emi, paylater, other: the kind only, never a number); the invoice read shows it as `payment_method`.

## 4. The receipt e-mail
* Sent by the **worker**, once per paid invoice (top-up, pay-as-you-go fee, plan), to the workspace Owners' **confirmed** sign-in addresses only (no address is typed in anywhere). Needs `RECEIPT_EMAIL=true` (worker and API; **off by default, declared ON in staging only**; the owner switches it on with the payment go-live), `BILLING_EMAIL_SENDER=resend`, `MAIL_FROM`, `RESEND_API_KEY` (all present) and `PUBLIC_WEB_BASE_URL` (https) for the link. Only invoices issued in the last 7 days are considered, so switching it on never mails an old backlog.
* Subject `Receipt from Stack19: ₹590 paid, invoice S19-2627-000019`. The HTML is the invoice sheet: 600 px table layout, inline CSS, logo with alt text from stack19.com, "Tax invoice"/"Bill of supply" + number + date + PAID mark, "Paid ₹590", seller block, Bill to / Place of supply, the items table, totals, amount in words, payment box, footer with site and support e-mail, a **View invoice** button (the page needs a login), a plain-text alternative. The "not yet a tax invoice" note appears only while the document is a draft. No card, UPI or bank number and no secret is in it.
* A failed send is not marked and is tried again on the next pass; a payment is never undone by a mail. With `RECEIPT_EMAIL` on the confirming request no longer mails the receipt itself (no duplicate).
* **Resend:** `POST .../gst-invoices/{number}/email` (Owner, Admin) mails the invoice to the signed-in person's own address: 3 times at most after the automatic one, then 429 `invoice_mail_limit`.
* **PDF attachment: not built.** No PDF library is shipped (Pillow only draws pictures); WeasyPrint needs system libraries in the image and reportlab a second layout. Phase 2, the owner's call. The web invoice page prints to PDF from the browser.

## The buyer's state comes before a payment (30 Nov 2026)
`POST /billing/orders`, `POST /billing/credits/topups` and `POST /billing/subscription-checkout` answer **409 `billing_state_required`** while the workspace has neither a GSTIN nor a chosen billing state. Nothing is asked of the payment provider. The message: "Before you pay, choose your state in Business billing details (or add your GSTIN). It decides the GST on your invoice."
Web: read `GET /business-profile` (`gstin`, `state_code`); when both are empty, ask for the state first (`PUT /business-profile/billing`, Owner or Admin with the second factor; every field of that body is required, `null` clears it). Confirming a payment already made is never blocked.

## The PDF, credit notes and the staff register (30 Nov 2026)
* **Customer download:** `GET /v1/tenants/{t}/billing/gst-invoices/{number}/pdf` (Owner, Admin) answers `application/pdf` as an attachment named `Stack19-<number>.pdf` (invoices `S19-…` and credit notes `C19-…`). **503 `pdf_unavailable`** when it cannot be made: keep the on-screen invoice and its print button. The request needs the signed-in token, so the web fetches it and saves the file (a plain link will not carry the token).
* **Receipt e-mail:** carries the same PDF. When the PDF cannot be made the receipt goes without it; a payment is never held up.
* **Staff, Owner and finance** (`/v1/admin/...`): `GET /money/invoices.csv?from&to` (now also `buyer_state_code, sac, cgst_inr, sgst_inr, igst_inr, against_invoice`; the first line says TEST MODE unless the API runs with live payment keys). `GET /money/invoices.zip?from&to` = that register plus `pdf/` with every document of the period; **422 `too_many_invoices`** above 200 (choose a shorter period), 503 `pdf_unavailable`.
* **Credit note:** `POST /v1/admin/businesses/{tenant_id}/invoices/{number}/credit-note` `{total_paise (includes GST), reason_code, reason_text, idempotency_key}` -> 201 `{number, total_paise, gst_paise, against_number, replayed}`. Moves no money and no credits. Errors: 422 `reason_required`, 403 `second_confirm_required`, 422 `credit_note_too_large`, 409 `refund_in_progress`. For a refund made at the payment provider use the key `cf<its refund id>`: that clears the staff alert `refund_without_credit_note`.
* An issued invoice or credit note cannot be changed or removed (the database refuses): corrections are credit notes.

## A first plan, and a payment the browser never reported (30 Nov 2026)
* No plan = `GET /billing/balance` has `subscription: null` or `subscription.status: "cancelled"` (`plan_id` then says `payg`: do not use it). Start one with `POST /billing/subscription-checkout`, pay, then `POST /billing/subscribe` (`checkout_ref` `cf:<order_id>`; the fake provider: `pm_fake_ok`). The checkout writes its order down first, so the provider's webhook starts the plan too; both together give one plan and one invoice.
* `POST /billing/orders/check` (Owner) -> `{checked, settled, failed}`: this workspace's open payments are looked up at the provider and the paid ones settled. Staff: `POST /v1/admin/money/payments-check` (the same, every workspace, at most 50, logged). Nothing runs this on a timer yet.
* Staff alert `paid_nothing_granted`: a payment that matches no order, an amount that differs from its order, or a paid order with no invoice.

## The staff register list
`GET /v1/admin/money/invoices?from&to&limit&cursor&kind&q` -> items with the tax split, `against_number`, `credit_notes`, `credited_paise`, `creditable_paise`, and `totals` `{invoices, credit_notes, net}` of the whole filtered period (not of the page).
