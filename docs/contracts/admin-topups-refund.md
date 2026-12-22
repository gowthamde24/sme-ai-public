# Contract: the staff top-ups list and the refund (C1 -> C2, 16 Dec 2026; migration 998290)

Staff owner and finance only (support: 403). No second authenticator code per action (off since 14 Dec; the sign-in factor, the 30-minute idle end, a reason and the audit row still apply).

## GET /v1/admin/businesses/{t}/topups?limit=20   (limit 1 to 100; each look is in the staff log)
Newest first. A refund the payment provider has not finished is asked about first and settled (SUCCESS: credit note; FAILED or CANCELLED: the balance comes back), then the list is read, so it shows the truth.

    { "items": [ {
        "order_id": "cf_ab12...",            // use it in the refund route
        "state": "paid" | "pending" | "abandoned",
        "created_at": "…", "paid_at": "…" | null,
        "total_paise": 11800, "total_text": "₹118",   // what the customer paid, GST included
        "added_paise": 10000,                          // the credits added (before GST)
        "invoice_number": "S19-2627-000001" | null,
        "refunded": false,                             // a refund is DONE
        "refund_status": "pending" | "done" | "failed" | null,
        "unused_paise": 10000,                         // credits of this top-up still in the wallet
        "refundable_paise": 11800, "refundable_text": "₹118",   // what a refund would send back NOW; 0 when nothing is unused or a refund is pending or done
        "credit_note_number": "C19-2627-000001" | null
    } ] }

Show the Refund button only when `state = "paid"` and `refundable_paise > 0`. While `refund_status = "pending"`: say "Refund started, waiting for the bank" (no button); a `failed` refund can be tried again (a new idempotency key).

## POST /v1/admin/businesses/{t}/topups/{order_id}/refund   body `{reason_code, reason_text (3 to 300), idempotency_key (8 to 64, A-Za-z0-9_-)}`
`reason_code`: support_ticket | customer_asked | privacy_request | incident | billing_dispute | other. Use one new key per attempt; the same key again is the same refund.

| Answer | Meaning | What the screen says |
|---|---|---|
| 200 `{refund_id, status:"done", refund_paise, refund_text, unused_paise, gst_paise, credit_note_number, replayed}` | Cashfree says SUCCESS: the money is on its way back and the credit note exists | "Refunded ₹118. Credit note C19-…" |
| 200 `{…, status:"pending", credit_note_number:null}` | Cashfree accepted it but the bank has not finished (PENDING, ONHOLD or a word we do not know). The unused credits are already out of the wallet; NO credit note yet | "The refund of ₹118 is with the bank. The credit note is made when it is done." The list settles it on its own when staff open it again. |
| 502 `refund_declined` | Cashfree says FAILED or CANCELLED, or refused it | "The refund was not made. Nothing changed." Safe to try again (new key). |
| 502 `refund_unconfirmed` | No clear answer (timeout, a server error, an unreadable answer, a 409 that cannot be read back) | "We could not confirm it. Do NOT repeat. Check the payment in the Cashfree dashboard." The credits stay out until a person settles it. |
| 409 `refund_nothing_unused` / `refund_already_done` | nothing left to refund / this top-up already has a refund (pending or done) | plain sentence from `error.message` |
| 404 `refund_not_a_topup` | not a paid top-up of this business | |

## Cashfree behaviour behind it (API version 2023-08-01)
POST /orders/{order}/refunds with our refund id (the idempotency key cleaned to A-Za-z0-9_-, at most 40); the answer's `refund_status`: SUCCESS = done; FAILED, CANCELLED = declined; PENDING, ONHOLD, anything else = pending (never done). A 400, 402 or 409 is read back with GET /orders/{order}/refunds/{our refund id} before anything is decided; a refund Cashfree does not know after a 400 is declined, after a 409 it is unconfirmed. A retry of a pending refund never POSTs again: it reads the status. Not verified against live Cashfree: the exact status words for this version (only SUCCESS is shown in the docs) and whether refunds are enabled on the production merchant account.


## Release of a refund Cashfree never saw (16 Dec 2026 review fix)
`POST /v1/admin/businesses/{t}/topups/{order_id}/refund/release` `{reason_code, reason_text 3..300}` (owner and finance staff; the database checks the role). For a refund that is still `pending` after an hour and that Cashfree itself does not know (it answers 404 for our own refund id: the request never reached it), the unused balance goes back and the refund is closed as failed, so the top-up can be refunded again. -> 200 `{released: true, order_id}`. Since 19 Dec 2026 (migration 20261231998500) the reason is passed to the database (`admin_topup_refund_release`), which writes one staff-log row (`refund`, with the reason) in the same transaction as the release.
Refusals: 409 `refund_not_pending` (no pending refund on this top-up), 409 `refund_too_new` (less than an hour old: Cashfree may just not show it yet), 409 `refund_known_at_provider` (Cashfree has it: open the top-ups list, it settles by Cashfree's status; never released by hand), 502 `refund_unconfirmed` (Cashfree cannot be asked right now: nothing changed, try again). Money is never handed back while it may have gone.

Cashfree's refund_status words: SUCCESS = done (credit note); FAILED, CANCELLED, REJECTED = declined (the balance is back, a retry with a NEW key is safe); PENDING, ONHOLD, PENDING_APPROVAL (and QUEUED, INITIATED, PROCESSING) = pending (balance stays out, no credit note); any other word = `refund_unconfirmed` (not guessed). Our refund id at Cashfree is `r` + 38 characters of the SHA-256 of the whole idempotency key (two different keys never share one).
