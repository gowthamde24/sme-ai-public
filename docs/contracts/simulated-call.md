# Simulated calls to parents (contract for the web, 30 Dec 2026; DRAFT until C1's B commits land)

Schools may call parents with **general information only**: holiday, event, exam dates, parent meeting, and a short "info" note spoken as written. **Never marks or absence. Never a fee or sales call by the AI** (owner, 25 Oct 2026; the call gate's `school_rule`); the staff click-to-call list after a fee reminder stays as it is today.

## Decision: a separate small table, not `phone_calls`
`phone_calls` is read by billing (call charges), usage and minutes, Performance ("calls answered"), speed-to-lead, the Calls page and the staff totals. A simulated row there would have to be proven absent from every one of them. A separate table, read by nothing that counts money or minutes, carries no such risk:

`public.call_simulations`: id, tenant, campaign (optional), recipient / guardian contact, language, the purpose (`event_reminder`), the spoken text **as rendered** (general information only, never a child's data), a made-up result (`answered` / `no_answer` / `call_back_later`), created_at. Demo businesses only (the database refuses any other: `demo_only`). No minutes, no charge, no provider call, no recording.

## What the web shows
- On a campaign of kind event / exam / holiday / ptm / info in a **demo** business: **"Try the call (simulated)"**. It shows, per language (en / te / hi / kn), the spoken text: the fixed opening with the AI disclosure ("Namaste, this is {assistant}, an AI assistant calling for {school}..."), then the message, then the closing.
- After "Simulate the calls": the list of simulated calls with their made-up results, each labelled **"Simulated: no call was made"**.
- The Calls page shows them in their own **"Simulated"** section (from the new list below), never among real calls and never in any count of minutes, cost, answered calls or speed.
- A **real** business: the button says **"Calls to parents: not available yet"** (real dialling stays off).

## API (C1 fills in the exact shapes in the B commits)
- `GET /campaigns/{id}/call-script?language=te`: the spoken text that a call would say (any business; a preview, nothing stored).
- `POST /campaigns/{id}/simulate-calls`: demo only (real businesses: 409 `demo_only`); makes one `call_simulations` row per parent with a made-up result; a second press replays (no duplicates).
- `GET /call-simulations?campaign_id=`: the simulated calls (demo only), for the campaign page and the Calls page's "Simulated" section.
