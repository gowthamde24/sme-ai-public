# Qualification: a job's own questions and a rule decided by code (9 Dec 2026, C1 -> C2)

**Status: built behind the API flag `QUALIFICATION` (default off).** While it is off nothing changes: the job page has `qualification: null`, a write is `404 not_found`, a call asks nothing extra and keeps no answers or result, and every number is today's.

Why: "ask 2/3/4 BHK, budget and area, and tell me if it is a good lead" for any business, without a new engine. It extends the closed "finds out" keys of a job with the owner's OWN questions, and the answers a call already records ("captured") with checked, typed values. **A model never says qualified or rejected: code does, from the owner's rule.**

## 1. The questions (the owner writes them; Owner or Admin save them)
Saved on the job (`jobs_meta.qualification`), only for `speed_to_lead` (calls we place from a standing rule) and `answer_calls` (incoming calls). Any other job: `422 qualification_invalid`.

```json
{ "questions": [
    { "key": "bhk",    "text": "Which size of home are you looking for?", "type": "choice", "options": ["1 BHK", "2 BHK", "3 BHK", "4 BHK"] },
    { "key": "budget", "text": "What is your budget in lakh rupees?",     "type": "number", "unit": "lakh", "min": 0, "max": 5000 },
    { "key": "area",   "text": "Which area do you prefer?",               "type": "text" },
    { "key": "soon",   "text": "Can you visit this week?",                "type": "yesno" } ],
  "rule": { "match": "all", "conditions": [
    { "question": "bhk",    "op": "in",       "value": ["2 BHK", "3 BHK"] },
    { "question": "budget", "op": "at_least", "value": 50 } ] } }
```
* At most **8 questions**. `key`: `^[a-z][a-z0-9_]{0,23}$`, unique. `text`: 2 to 160 characters (what the assistant asks, in the owner's words; it asks in the customer's language).
* `type` is closed: `choice` (2 to 8 different `options`, 1 to 40 characters each: the stored answer is exactly one of them), `number` (optional `unit` up to 12 characters, a label only; optional `min` / `max`, default 0 to 1,000,000,000: an answer outside them is never stored), `yesno`, `text` (a short phrase, at most 80 characters kept).
* `rule` is optional (null or absent = questions only). `match`: `all` or `any`. 1 to 8 `conditions`, each `{question, op, value}` on a question of the list:

| `op` | on | `value` |
|---|---|---|
| `equals` | any type | one value of the question's type (a choice: one of its options) |
| `in` | choice, number, text | a list of 1 to 8 such values (not for yes/no) |
| `at_least`, `at_most` | number | a number |

Words are compared without case or extra spaces; a number equals a number by value; yes/no is `true` or `false` and only equals itself.

## 2. The job page and the routes (no new route)
* `GET /v1/tenants/{t}/jobs/{id}` (every member) carries `qualification`: `{questions, rule, limits}` for `speed_to_lead` and `answer_calls`, else `null` (also `null` while the flag is off). `limits` = `{max_questions: 8, max_options: 8, max_conditions: 8, types, operators, results}` for the form.
* `PATCH /v1/tenants/{t}/jobs/{id}` (Owner, Admin; others `403 forbidden`) takes `qualification`: the whole document (it REPLACES the old one); `null` or `{}` clears it. Checked before anything is written. `422 qualification_invalid` with `error.fields` (for example `qualification.questions.0.options`). `404 not_found` while the flag is off. The database checks the same closed form again (`app.qualification_ok`), so a document accepted here is accepted there.
* Saving takes no second factor (no price, no consent, no sending rule changes); it is audited like the other job writes.

## 3. On the call
* `QUALIFICATION` on and the job has questions: the questions are added to the assistant's instructions as questions to ask, one at a time and in a natural way, never as a script to read out, never to promise or refuse anything because of an answer, dropped if the customer does not want to answer. A goal call and a Lead Desk task call keep their own questions; a call of any other job is unchanged. **No new way to call, no new consent or outbound path.**
* After the call the same summary step that reads every call also reads the answers. Every answer is **checked by code** and dropped when it does not hold: the type fits (a choice is one of the owner's own words, a number is inside its limits), and the customer's quoted words really are in a customer line of the transcript (the line is found by code). Nothing is repaired or guessed.
* The call row keeps `answers` (`{key: value}`, plain values), `answers_labelled` and `qualification`. `answers_labelled` is a **snapshot made when the call ran**: `[{key, text, type, value, unit?}]` in the owner's question order, the question's words, type and unit joined with each checked answer. The owner may edit the job's questions later; a call page must read the question words from this snapshot, never from the job's current questions. Only answered questions appear; null when the job asked none. They are written, by the phone server's own account only (a member cannot set them through the database door), while the call is still on, so the finished row and its webhook already have them; a finished call never changes.

## 4. The result (qualified, rejected or unclear)
Decided by `app/qualification/evaluate.py`, three-valued: each condition is true, false or UNKNOWN (the answer is missing).
* `all`: one false condition => `rejected` (whatever else is missing); else one unknown => `unclear`; else `qualified`.
* `any`: one true condition => `qualified`; else one unknown => `unclear`; else `rejected`.
Words on the wire are lowercase: `qualified`, `rejected`, `unclear`. The result is stored only when the job has a rule and the call was a conversation (the customer spoke, did not ask to be removed, did not ask for a person); otherwise it is `null`. It is a **snapshot**: changing the rule later does not change calls already made. It sits **beside** `outcome` and `category`, never instead of them.

## 5. Where it shows (all additive; every field may be null)
| Where | Field |
|---|---|
| `GET /calls`, `GET /calls/{id}` | `qualification` on each call; `answers` and `answers_labelled` on the call page (Owner, Admin, Sales) |
| customer timeline (`customer_timeline`) | the call line's `detail.qualification`; the outcome line's `detail.qualification` |
| `GET /outcomes`, `GET /customers/{lead}/outcomes` | `qualification` (set on an outcome that came from a call the assistant placed) |
| webhook `call.completed` | `call.answers`, `call.qualification` (with `captured`; the transcript stays opt-in) |
| webhook `job.outcome` | `outcome.qualification` |
| `GET /performance` | `calls.qualification: {qualified, rejected, unclear}` (answered calls with a stored result) |

**Only when there is a value.** The database leaves `qualification` and `answers` out of the outcome, the performance numbers and the webhooks until there is something to say (the API then answers `qualification: null`). So applying the migrations changes nothing the running API reads, and a rollback of the API still works. **Once a result is stored, an API older than this release cannot read the outcome or the performance numbers it is in:** turn `QUALIFICATION` on only after the release has settled.

**Insights stay consistent.** A call counts as *qualified* in `GET /performance` (`calls.qualified`, `calls.qualified_rate`, `funnel.qualified`, `by_day.qualified`) as before: answered, category `interested`, `visit_booked` or `order_likely`. **Only a call that has a stored result uses the rule instead** (qualified = the rule said `qualified`). A workspace with no rule has no stored result, so its numbers do not move. `unclear` and `rejected` calls are not counted as qualified. The funnel's rule "each step is a count of leads, at most the one before" holds (a lead is qualified only when answered).

## 6. Limits worth knowing
* An answer is only as good as the words the customer said: the code checks the type and that the quote is in the customer's own lines, but it cannot check that the model read the quote correctly. The owner can read the transcript (Owner, Admin) and correct an outcome as before.
* `answers` and `answers_labelled` are personal data like `captured`: erased with the workspace and with the person; kept out of the audit log; the call-text retention (transcript only) leaves them.
* No model, no price, no consent is involved in the result. The owner's own words in a question are not instructions for anything but the question.

## 7. Speed to lead: the choices
With `QUALIFICATION` **on**, `PATCH /jobs/{speed_to_lead}` `settings.when` offers `right_away` (0), `after_1_min`, `after_5_min` and `after_10_min`. The standing rule has always accepted 0 to 120 minutes, so a rule saved with another number (for example 2) keeps working: the page reads it as `null` ("draws nothing selected") and any other setting can still be saved without touching it. With the flag **off** only `right_away` and `after_10_min` are offered, read and accepted (as before), because the web has no words for the other two yet; the web needs `jobs.opt.when.after_1_min` and `after_5_min` before the flag is turned on.
