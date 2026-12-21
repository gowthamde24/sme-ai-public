# People who visited or spoke to the shop (RC-VISIT1, C1 -> C2, 21 Dec 2026)

Behind `VISIT_CALLS` (API, off by default): every route is 404 while it is off (after sign-in and role, like the job routes). Migration 20261231998590.

**The rule (the owner's typed line):** a shop may upload people who visited or spoke to it and agreed to a call. For each upload its Owner, Admin or Sales confirms the statement, with the visit date and what was asked for every person. They may be called within 7 days of the visit (the visit day is day 0, India dates), 10:00 to 21:00 IST, only about what they asked, no offers; the opening says why; "don't call me" stops calls for good. The upload is NOT a written request: a campaign, another list or a rule can never call these people because of it. Every other check of the call gate stays.
**Known risk, accepted in the line:** the lawyer's draft (25 Nov) says a spoken request and the shop's own confirmation are not enough proof.
**One difference in the gate to know:** we have no do-not-disturb provider, so that answer is always "unknown". For a cold call "unknown" refuses; for a person who wrote to us it does not, and for a confirmed visit it does not either. A person known to be on do-not-disturb is refused in both cases.

| Route | Who | |
|---|---|---|
| `GET /v1/tenants/{t}/visit-lists/settings?language=` | Owner, Admin, Sales | `{statement, statement_version, statement_language, max_people: 200, days: 7}`. English for every language until the owner has approved translations. |
| `POST /v1/tenants/{t}/visit-lists` | the same | `{list_id, confirmed, statement_version, statement_language, people: [{name, phone, visited_on, asked_about}]}` -> `201 {list_id, added, left_out: [{row, reason}], call_until}`. The same `list_id` again gets the first answer. |
| `POST /v1/tenants/{t}/visit-lists/{list_id}/plan` | the same | `{language}` -> `201` a `Task` (`planned`, template `custom`, audience `list`). One plan per upload; asking again gives the same one. The Owner approves it like any task. |

`left_out` reasons: `bad_phone, visit_too_old, visit_in_future` (also a date that cannot be read), `asked_about_missing, asked_about_not_allowed` (an offer or a link), `do_not_call, duplicate`.
Errors: `422 consent_required`, `409 statement_changed`, `422 nobody_to_call`, `409 plan_exists`, `403`, `404`.
Way back: `VISIT_CALLS` off, or the staff console's outbound pause.
