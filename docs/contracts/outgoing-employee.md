# Contract: an employee that calls people the owner chose (C1 -> C2), 1 Dec 2026. Contract first: the API is not written yet. Needs the EMPLOYEES flag (employees.md).

The owner says in plain words what the employee should do ("ask how they are and invite them to my birthday party") and picks the people. Practice works now; real calls stay behind the outbound switches (OFF in production).

## 1. The employee's outgoing goal
`Employee` gets `outgoing: {goal: string | null}`. `PUT /v1/tenants/{t}/employees/{id}` takes `{"outgoing": {"goal": "…"}}` (3 to 300 characters; `null` clears). The goal is the owner's own words.
`422 outgoing_goal_invalid` with `reason`: `too_short` | `too_long` | `not_allowed` (prices, offers to strangers, threats, debt collection, medical or money advice, asking for OTP, ID or bank details).

## 2. Practice an outgoing call
The practice socket's first message may add `{"rehearse": "outgoing", "person_name": "Ravi" | null}` with `employee_id`. The employee speaks first: who it is, for whom it calls and why (the AI mention follows the workspace's setting; "are you a person?" is always answered truthfully). Casual, no sales script, nothing invented.
After the talk: `{"type": "practice_outcome", "reply": "yes" | "no" | "maybe" | "unclear", "note": "one line" | null}` (the message type already used; read each field on its own). `do_not_call` keeps its meaning. A rehearsal saves nothing and rings nobody.
No goal on the employee: the socket answers `{"type": "error", "code": "outgoing_goal_missing"}`.

## 3. The people (the call list)
Base `/v1/tenants/{t}/employees/{id}/call-list`. Owner or Admin write, Owner and Admin read.
* `GET` -> `{people: [Person], calling: {on: boolean, reason: null | "not_switched_on"}, hours: {from: "10:00", to: "21:00", zone: "India time"}}`
* `POST /people` `{contact_id}` or `{name, phone}`, always with `agreement: {how: "in_person" | "phone" | "message" | "form" | null, agreed_on: "YYYY-MM-DD" | null, words: string | null}` -> 201 Person. `422 not_indian_number` (only +91 mobiles).
* `PUT /people/{pid}` `{agreement}`; `DELETE /people/{pid}`.
* `POST /start` (Owner, second factor) -> 202; `409 outbound_off` while calling is not switched on; `409 nobody_ready`.

`Person`: `{id, contact_id, name, phone_hint: "••••3210", agreement: {…} | null, ready: boolean, blocked: null | "no_agreement" | "do_not_call" | "no_phone" | "not_indian_number", result: null | {state: "waiting" | "called" | "no_answer", reply: "yes"|"no"|"maybe"|"unclear"|null, note: string|null, at: "…"|null}}`

## 4. What the screen must say
* Tick text next to the agreement fields: "This person agreed that I may phone them about this." Without `how` and `agreed_on` the person is listed but not called.
* A person on the do-not-call list can never be made ready.
* While `calling.on` is false: "Calling is not switched on yet. You can practise, and save your list."
