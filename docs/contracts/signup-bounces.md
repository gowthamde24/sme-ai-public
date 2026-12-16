# Contract: sign-up e-mail bounces (C1 -> C2), 2 Dec 2026. BUILT since Release 6 (#1198), proven on staging 16 Dec 2026 with locally signed events. Flag `SIGNUP_BOUNCES` (the receiver answers 404 while off; the status field below is then always `"unknown"`).

**16 Dec 2026, two changes found by the staging proof.** (1) The receiver and the status route sign in as the API's scheduler account themselves (they had borrowed the connectors' account, which exists only when a connector provider is on, so every real event answered 404); no scheduler login = the feature stays off; an account that cannot sign in answers 503 `webhooks_unavailable` (the provider sends the event again). (2) ONE Resend webhook for the whole account (the plan allows one endpoint): `POST /v1/webhooks/resend` hands `email.received` (the lead e-mail door, leads.stack19.com) to the lead-intake handler and keeps every other event for the bounces. Both read the SAME signing secret (`RESEND_WEBHOOK_SECRET` and `LEAD_RESEND_WEBHOOK_SECRET` name the same Secret Manager entry). One request is one event: a lead mail that cannot be fetched is a 502 (Resend sends that event again) and never touches the bounce events. With the lead door off, a received mail is answered 200 `ignored: lead_mail_off` (no retry storm). `POST /v1/lead-intake/resend` stays for a setup with its own webhook.

**Problem.** A person who mistyped their e-mail never gets the confirmation mail, sees "check your e-mail" and waits. Today nothing tells them. The mail provider (Resend) reports what happened to each message by webhook; we use that to say so on the sign-up screen.

## What the mail provider sends (read on resend.com/docs, 1 Dec 2026)
* Events we use: `email.bounced` (fields: `type`, `created_at`, `data.email_id`, `data.to[]`, `data.tags`, `data.bounce.type` = `Permanent` | `Temporary` | `Undetermined`, `data.bounce.subType` e.g. `Suppressed`, `MessageRejected`, `data.bounce.message`), `email.complained`, `email.delivered`, `email.delivery_delayed`. (Only `email.bounced` was read in full; the others are used by name and checked against a recorded sample before the receiver is switched on.)
* Signature: Svix scheme. Headers `svix-id`, `svix-timestamp`, `svix-signature`; the signing secret is shown on the webhook's page and is kept like any secret. The documentation page read does not say what response code is expected or how retries run: the receiver answers 200 within a second after it has stored the event, and a repeat of the same `svix-id` changes nothing.

## Receiver (public, no sign-in): `POST /v1/webhooks/resend`
* Verifies the signature and refuses a timestamp more than 5 minutes off. `401 signature_invalid` (no detail), `400 payload_invalid`. A valid event of a type we do not use: 200, nothing stored.
* Stores per event ONLY: provider event id, kind (`bounced_permanent`, `bounced_temporary`, `complained`, `delivered`, `delayed`), time, and a keyed one-way hash of the recipient (the same keyed scramble the do-not-call list uses), plus, for sign-up mails, the tag `purpose=signup_confirm`. **No address, no subject, no bounce message text is stored.**
* A permanent bounce or a complaint adds the address's hash to a **sending block list**: no further mail of ours goes to it (sign-up, receipts, reminders). A temporary bounce changes nothing but is counted.

## Sign-up screen: `GET /v1/signup/status` gains `email_delivery`
`"unknown"` (nothing heard, or the flag is off) | `"delivered"` | `"delayed"` | `"bounced"` | `"blocked"` (the address is on the sending block list).
* `"bounced"` or `"blocked"`: say, in plain words: "We could not deliver the e-mail to that address. Check that it is spelt right, or use a different address." with the button **Use a different e-mail** (below). Never show the provider's text.
* `"delayed"`: "The e-mail is taking longer than usual. You can ask for it again." (the resend button as before).

## DROPPED (2 Dec 2026, C2: the check-e-mail page has no session): the change route below is NOT built. Use the sign-in provider's own resend, and "use a different e-mail" = sign up again with the new address. Instead ONE public route: `POST /v1/signup/email-delivery {email}` -> `{email_delivery}` (same five words), rate-limited (5 an hour per address, 20 an hour per IP; 429 `rate_limited`), only about the sign-up confirmation mail of the last 7 days, never echoing the address.

## (dropped) Change the address: `POST /v1/signup/email/change`  `{ email }` (signed in)
Only while the e-mail is not confirmed. Sends a new confirmation to the new address and moves the account to it (the sign-in provider does the change; this route checks first and refuses an address that is throwaway, blocked or already used). 200 `{ ok: true }`. Refusals (closed word in `reason`): 409 `email_already_confirmed`, 422 `email_not_allowed`, 422 `email_blocked`, 409 `email_in_use`, 429 `rate_limited` (3 an hour per person; `Retry-After`). The old address is not told anything.

## Safety and privacy
* The sending block list holds hashes only and is checked by every sender (`billing/resend_sender.py` and the sign-up mail path) before a send; a blocked address is skipped and counted (never an error shown to a customer).
* Retention: bounce/complaint events 90 days, the block list entry 12 months (a person may ask for removal through the grievance route: `POST /v1/privacy/grievances` kind `correction`).
* New codes: `signature_invalid`, `payload_invalid` (receiver), `email_already_confirmed`, `email_blocked`, `email_in_use` (change route), existing: `email_not_allowed`, `rate_limited`.

## Decisions taken as the safest default (owner may change)
Permanent bounce and complaint block further mail; temporary bounces do not. The sign-up screen never shows the address back in full (first letter and domain only, as today).

## After the independent review (2 Dec 2026)
* The sign-up confirmation mail is sent by the sign-in provider, so our code cannot tag it `purpose=signup_confirm`: **an event with no purpose counts as the sign-up mail** (one tagged for another purpose does not). Without this `delivered`, `delayed` and `bounced` could never come back.
* `POST /v1/signup/email-delivery`: 5 an hour per address AND 20 an hour per caller address. **Both windows live in the API process** (no shared store exists for public routes): with several instances the real allowance is up to that many times larger. The answer has four words: `blocked` is shown as `bounced`. It remains a small oracle on whether an address got our sign-up mail recently or hard-bounced; the caps limit it, they do not remove it.
* A malformed signature header, a non-ASCII value, an oversize timestamp: always `401 signature_invalid`. The secret may end in a newline and may be unpadded base64.
