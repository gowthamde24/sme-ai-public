# The plan card and Start: "New team member" (21 Dec 2026)

All under `/v1/tenants/{t}/jobs`, behind `JOBS=on` (else 404). Migration `20261231998570`. A plan is a preview worked out from the database each time; it starts nothing and is never a permission. It lasts 30 minutes. The owner's sentence is not stored.

| Route | Who | Answer |
|---|---|---|
| `POST /plan` `{text, language}` \| `{kind, language}` \| `{template_id, language}` | Owner, Admin | the `Plan`. `text` uses the same single model call and daily limit as `POST /describe` (429 `ai_limit`, 503 `describe_unavailable`); a sentence that was not understood is a 200 with the blocker `unclear_who` |
| `PATCH /plan/{id}` `{search: {area?, results?, fit_bar?}}` | Owner, Admin | the `Plan` (a Lead Finder card only) |
| `POST /plan/{id}/start` | Owner, Admin | `{job_id}` or 409 `approval_needed` with `approval {id, kind}` |
| `POST /plan/{id}/test-call` | Owner | `{placed, minutes_used}`; 409 `quiet_hours` (outside 9 am to 9 pm India time), 409 `test_not_available` |
| `POST /plan/{id}/test-message` | Owner | always 409 `test_not_available`: nothing sends a test message to a person's own phone yet |
| `POST /jobs` `{kind}` | Owner, Admin | a card made and started at once: the same answers as `/start` |
| `GET /suggestions` | Owner, Admin | `{items: [{kind, title: null, why, preview, ready}], heading: null}`: jobs that are not on, with true counts |

`Plan` has the shape of jobs contract 1.0 section 4 and 1.1 part 1. `blockers`: `no_number`, `no_whatsapp`, `search_limit`, `area_needed`, `unclear_who`, `no_lead_source` (speed_to_lead only: no form, ad or portal is connected). `alternatives` is always empty: "send those a WhatsApp instead" is not built, and `{as: "whatsapp"}` is 409 `job_not_set_up`.

## What Start does

| Kind | Start |
|---|---|
| `answer_calls` | the assistant's own Go live: 200 |
| `speed_to_lead`, `followups`, `store_visits` | set up before: the same Resume as the job's page: 200. Never set up: 409 `approval_needed`, kind `rule`, id = the job's id. The Owner saves the calling rule, the follow-up policy or the visit hours on its own screen; saving one IS the approval, so Start never saves one |
| `offers` | makes ONE draft campaign (our offer template's words, a short label, the customers who said yes, tomorrow 10 am): 409 `approval_needed`, kind `offer`, id = the campaign. Nothing is planned or sent before the Owner approves it |
| `researcher` | plans ONE search: 409 `approval_needed`, kind `search`, id = the search. Nothing is searched or spent before the OK |
| ideas of kind `custom` (an order is ready, a payment is due) | no job exists behind them: 422 `job_unknown_template` |

Start also keeps the questions the card showed (`finds_out`) on the job. A job held by a limit or by the balance is 409 `job_not_set_up` with `blockers`, never "started".

## Who is counted

`enquired_calls`: people with a written request of their own in the last **7 days** (the calling gate's own proof; imports and typed-in people are not counted). `consented_messages`: said yes to WhatsApp. `said_yes_offer`: said yes to offers. Each person is counted once, under the first reason that keeps them out: `stopped`, `no_phone`, `prospect`, `no_consent`, `already_contacted_recently`. The gate checks everything again at the moment of each call or message.

A test call goes only to the phone in the caller's own profile and through the same gate as "Place a test call". On a live line the gate refuses it (no written request), so production answers `test_not_available`.

**21 Dec 2026:** the `Plan` carries `kind` (which team member the card is for; null for an unclear sentence). Every offer idea has a message of its own (`plans.OFFER_MESSAGE`): a listing, a batch, admissions, an event, a festival greeting; "our festive collection" is said only where the idea is a collection. `followups` never sends: it prepares drafts, a person approves, sends and marks them. `test_available` is true only when a test of this plan could really be placed for the person asking (the Owner, a call, a phone in their profile, a line, the sandbox): never on production, where the gate refuses even a call to oneself, and never for a message. Without it the web draws no Test button. The visit ideas shown are the reminders only (`templates.offered`). `cost.rupees_per_minute`: what a call minute costs on this plan (a whole number, null when it cannot be read or the helper makes no calls), also with nobody to call yet.

**21 Dec 2026, the rule filled in.** `GET /jobs/plan/{plan_id}`: the same card while it lasts (30 minutes; then 409 `plan_expired`). `Plan.rule` (kind `speed_to_lead` while no rule exists, else null): `{sources: [{source, label}], source, action, within_minutes, goal, channel, language, questions, hours, asked_hours}`. The fields from `source` to `questions` are the body of `POST /outreach/rules` without `rule_id`; `source` is null when the Owner must choose. A rule has no hours of its own: `hours` are the business's calling hours, `asked_hours` those of the sentence (null when none were said). Saving the rule, with the second factor, is the Owner's one approval; the card saves nothing. The sentence is never stored, only its times (`job_plans.said`). `POST /jobs/plan {text}`: the model names one of the six helpers; when it finds none or cannot be asked, the plain words of `app/jobs/plain_words.py` decide.
