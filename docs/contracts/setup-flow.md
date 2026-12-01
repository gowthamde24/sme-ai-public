# Contract: the one easy setup flow (C1 -> C2), 2 Dec 2026. Contract first: not built yet. Flag `SETUP_FLOW` (404 while off); calling also needs `EMPLOYEES` and the outbound switches (OFF in production).

The owner types ONE sentence to the main assistant ("Call the customers who asked about silk sarees last month and invite them to the festival sale", "Remind everyone with a visit tomorrow"). The assistant turns it into a **plan** the owner can read and change: **people** (who), **questions** (what is said and asked), **photos** (what is shown). Nothing is called or sent until the owner approves. Then the **results** come back on the same screen. The steps on the screen: Tell → Review → Approve → Results.

## Safety (what the server enforces, whatever the model wrote)
* The model only proposes; **people are chosen by the server** from a closed filter the model fills in (`{status?, interested_in?, last_contact_within_days?, source?, tag?}`) over the workspace's own contacts and leads. No number is typed into a sentence; no stranger is ever added.
* A person is `ready` only with the same agreement and checks as the chosen-people caller (docs/contracts/outgoing-employee.md): Indian mobile, an agreement recorded (`how`, `agreed_on`), not on the do-not-call list, calling hours 10:00 to 21:00 India time, the consent rules for WhatsApp templates. A person who is not ready is listed with a closed reason and is never called or messaged.
* The sentence and every edited question go through the same refusals as an employee's outgoing goal: no prices or offers to strangers, no threats or debt collection, no medical or money advice, no asking for OTP, ID or bank details (`422 plan_not_allowed`, `reason`: `too_short|too_long|not_allowed`). A discount or a changed price is never put in a question: money asks the owner.
* Photos only from the workspace's own catalogue (at most 4), sent only to people who are ready on WhatsApp inside the rules of send-on-request. At most **50 people** per flow in the first version (`409 too_many_people` otherwise; the owner narrows the filter).
* Approving needs the Owner and a second factor. While calling or sending is not switched on, the plan can be built and approved as a draft but **nothing runs**: `409 outbound_off` on run, and the screen says so.

## Routes (prefix `/v1/tenants/{t}/setup-flows`; Owner, Admin write; Owner, Admin read; run and approve are Owner with second factor)
* `POST ""` `{sentence: string 5..400, channel?: "call"|"whatsapp"|"either"}` -> 201 `SetupFlow` (state `drafted`). Planning is one model call counted in the workspace's AI usage (`429 ai_limit` when the allowance is used up, `503 planner_unavailable` when the model cannot be reached; nothing is saved then).
* `GET ""` (list, newest first, cursor) and `GET /{id}`.
* `PUT /{id}/plan` (state `drafted` or `reviewing`): `{questions?: string[] (1..8, each 3..200 chars), photo_ids?: uuid[] (0..4), person_ids?: uuid[] (the people kept; a person not listed is removed) OR remove_person_ids?: uuid[] (people to take off; an id not in the plan is ignored), filter?: {...}}`. Sending BOTH person_ids and remove_person_ids is `422 plan_conflict`. Changing the filter makes the server pick the people again. 200 `SetupFlow` (state `reviewing`).
* `GET /{id}/people?cursor&limit(<=100)&ready=true|false` -> `{people: [PersonPreview], next_cursor}` (the whole list, paged; `plan.people.preview` stays the first 20).
* `POST /{id}/approve` (Owner, second factor) -> 200 `SetupFlow` (state `approved`). `409 nobody_ready` when no one is ready.
* `POST /{id}/run` (Owner, second factor) -> 202 `{id, state: "running", started_at}`. `409 outbound_off`, `409 not_approved`. Calls run through the chosen-people caller; messages through the outbox, with the rules above. `POST /{id}/cancel` (Owner, second factor): stops what has not started (state `cancelled`).
* `GET /{id}/results` -> `{totals: {people, ready, called, answered, yes, no, maybe, no_answer, messaged, not_ready}, people: [PersonResult]}`; `PersonResult`: `{person_id, name, phone_hint: "••••3210", state: "waiting"|"called"|"no_answer"|"messaged"|"skipped", reply: "yes"|"no"|"maybe"|"unclear"|null, note: string|null, blocked: null|"no_agreement"|"do_not_call"|"no_phone"|"not_indian_number"|"no_whatsapp_consent"}`. No transcript here: open the call as usual.

`SetupFlow`: `{id, state: "drafted"|"reviewing"|"approved"|"running"|"done"|"cancelled"|"failed", sentence, channel, plan: {people: {count, ready, not_ready: {<reason>: count}, preview: [{person_id, name, phone_hint, ready, blocked}] (first 20), filter}, questions: string[], photos: [{photo_id, item_name, thumb_url}]}, created_at, approved_at: string|null, run: {started_at, finished_at}|null}`. A sentence the model cannot turn into a plan gives state `drafted` with `plan.questions: []` and `needs: "more_detail"` (the screen asks the owner to say it with more detail); it never invents people.

## What the screen should say
Tell: "Say what you want done, in one sentence." Review: three boxes (People, Questions, Photos), each editable, with the counts and the reasons people are left out. Approve: "I will call or message only these people, only between 10 am and 9 pm, and stop for anyone who says no." Results: totals first, then people.

## Not in the first version (listed so nobody waits for them)
New people typed or pasted into a sentence; prices or offers in the questions; more than 50 people; a schedule for later (runs when approved); editing a flow that is running.

## Decisions taken as the safest default (owner may change)
Plan only from existing contacts and leads; 50 people cap; Owner-only approve and run; calls through the chosen-people caller, messages through the outbox; one model call per plan; nothing runs while the outbound switches are off.
