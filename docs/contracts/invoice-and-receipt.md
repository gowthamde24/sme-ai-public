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
* **Seller values** (never invented; NULL until entered) live in `pricing.settings`: `seller_name`, `seller_gstin`, `seller_address`, `seller_sac`, `seller_pan`, `seller_email`, `seller_state_code` (only when there is no GSTIN yet), `no_gstin_document`. Entering them turns every invoice (also the ones issued while they were empty) from a draft into the document: nothing else changes. Example, as the database owner:
  `update pricing.settings set seller_name = '...', seller_gstin = '29AAGCB7383J1Z4', seller_address = E'line 1\nline 2', seller_sac = '998439', seller_pan = '...', seller_email = 'billing@stack19.com';`
* **Buyer values** are copied onto the invoice when it is issued (name = the legal name if entered, else the workspace name; GSTIN; billing address, city, PIN, state). An invoice written before they were entered shows today's values.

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
