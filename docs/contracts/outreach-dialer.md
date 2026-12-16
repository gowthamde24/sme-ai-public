# Contract: the automatic call-back of a new lead (speed to lead, real calls; C1, 16 Dec 2026)

Off by default. Nothing here places a call unless THREE switches are on together: the API's `OUTREACH_DIAL_ROUTE=true`, the worker's `OUTREACH_DIALER=voicelink` (+ `OUTREACH_API_URL`) and, as for every real call, the gate (`TELEPHONY_MODE=live`, `TELEPHONY_LIVE_CONFIRMED`, `OUTBOUND_REAL=true`).

## Why the API places the call
A call is placed where it is answered: its goal, tone and the lead's source live in the API process (`PENDING` in app/telephony/plivo_outbound.py), and the answer URL and the VoiceLink routing are the API's. The worker therefore asks the API; it holds no telephony secret and places nothing itself.

## `POST /v1/internal/outreach/dial` (API; worker only)
Auth: the registered scheduler account's token (`public.scheduler_check()`; anybody else `403`; no token `401`; the database could not be asked `503`). Route off: `404` for EVERYBODY, signed in or not (a router dependency runs before the sign-in is read).
Body: `{tenant_id, item_id, phone, language, lead_id?, owner_kind?}` (the database's work item from `outreach_run`; extra keys ignored).
Answer `200`: `{result: accepted|refused|already_called|unknown, call_id|null, reason|null}`, AT ONCE (16 Dec review fix): the call is placed and the worker never waits for it. Body also carries `contact_id`. The call's row carries the contact and the item (`phone_calls.outreach_item_id`); when the row has ended the DATABASE writes the item's result (`scheduler_outreach_collect`, run at the start of every outreach pass; migration 998330). A refusal for a transient reason (pause, daily cap, outside the window, billing, OUTBOUND_REAL off, telephony off) burns no attempt; any other refusal counts as a failed attempt. `already_called`: the item has an uncollected call: never a second one. `unknown`: an error after the provider may have taken the call: no redial. SINGLE INSTANCE: a call's opening lives in the API process's memory, so run exactly ONE API instance (max_instances=1) while this route is on.
It runs the SAME `PlivoDialer` the Lead Desk uses, so `PlivoOutbound.place` and its gate decide: consent, STOP, suppression, proof of the person's own written enquiry within 7 days, the calling window 10:00 to 21:00 IST, the workspace's own hours and holidays, the weekly limit per customer, one call at a time per number, the workspace's own KYC-verified number, billing, `OUTBOUND_REAL`, `TELEPHONY_MODE`. A refusal is `result: failed`; the closed reason is on the refused call's row (`phone_calls.refuse_reason`); the database counts the attempt and its own limits stop a retry storm.
The speed-to-lead job (`owner_kind: "rule"`) carries the lead's source to the opening (docs/contracts: the per-source phrase).

## The worker
`OUTREACH_DIALER=voicelink` (or `plivo`, the same dialer) + `OUTREACH_API_URL=https://<the API's own address>`: the address must be https and the SAME HOST as the worker's `PUBLIC_BASE_URL` (the scheduler's bearer token goes only there; a different host, sign-in details in the address or no `PUBLIC_BASE_URL` to compare with: no dialer is built, the calls wait, the worker still starts). `OUTREACH_CALLS_PER_RUN` items are started per pass for this dialer (the answer is `accepted` at once, nothing blocks); the fake dialer keeps 50. An API failure after the request left counts as started, never as a failed call (no redial).

## Kill switches
`OUTBOUND_REAL=false` stops every outbound call at once (the route answers `failed`); `OUTREACH_DIALER=` (empty) in the worker stops the worker asking; `OUTREACH_DIAL_ROUTE=false` closes the route. A workspace's own staff pause and the complaints pause stay as before.
