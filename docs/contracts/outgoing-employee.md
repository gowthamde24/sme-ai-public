# Contract: an employee that calls people the owner chose (C1 -> C2), 1 Dec 2026. BUILT 2 Dec 2026 (local, not deployed): sections 1 and 3 (the goal and the call list). NOT built: section 2 (the practice socket's outgoing rehearsal) and the dialer behind `POST /start` (it always answers 409 outbound_off). Needs the EMPLOYEES flag (employees.md).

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

## Built shapes (2 Dec 2026), where they differ from or add to the text above
* `GET /v1/tenants/{t}/employees/{id}` and the answer of `PUT` carry `outgoing: {goal}` for Owner and Admin (the key is left out for other roles). `PUT {"outgoing": {"goal": null}}` clears; a goal alone changes nothing else; `422 outgoing_goal_invalid` has `reason` (`too_short`, `too_long`, `not_allowed`) in the body's `error`.
* Call list: `Person` is `{id, contact_id, name, phone_hint, agreement: {how, agreed_on, words} | null, ready, blocked: null | "no_agreement" | "do_not_call" | "no_phone", result}`. `ready` needs how AND agreed_on, a number, and not on the do-not-call list. `not_indian_number` and `no_phone` are 422 on add; `too_many_people` (422, the 51st) and `already_on_the_list` (409). `503 calling_check_unavailable` when the do-not-call key cannot be made (nobody is added then). A contact can be named by `contact_id` (its name and number are read here; the contact needs an Indian mobile). `DELETE /people/{id}` is a real delete of the owner's own working list.
* Personal data on the list (name, number, agreement words, result note): removed by the owner, erased with the workspace, removed by the worker 180 days after a person was added. The number is never returned whole (last four digits only).

## After the independent review (2 Dec 2026)
* The goal word list is a **best-effort filter, not a guarantee** (see setup-flow.md). The same list runs in the database (`app.goal_refused` in `employee_goal_set`).
* `agreed_on` must not be in the future (one day of time-zone slack) and not older than **365 days**: 422 from the API, 22023 from the database; an older agreement is asked for again.
* A person is added only with the do-not-call key (64 hex); a person whose key is missing reads as `blocked` (never ready). The key is computed by the API with the server's secret and the database cannot recompute it, so a signed-in Owner calling the database directly could still supply a made-up key: **the dialer, when it exists, must recompute the key from the number at dial time and check the do-not-call list then.** The check is the workspace's own list, not the national DND register.
* `extra_instructions` and `role_title` of an employee are checked for a credential/ID/bank ask or a threat (`422 instructions_not_allowed`) unless the sentence says "never ..."; prices may be talked about there.
