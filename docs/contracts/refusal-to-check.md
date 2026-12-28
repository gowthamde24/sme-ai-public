# "Did they ask not to be called?" (`refusal_to_check`)

27 Dec 2026, migration `20261231998861`. Base `/v1/tenants/{tenant_id}`; errors have the one shape `{error:{code,message,retry_after,request_id}}`.

## What it is

On some calls it is not sure whether the person asked us not to call again: the two recognisers wrote different things, the line broke off after our question, or the summary says so and the words do not. Such a call ends as every other call (summary, visit, number) and carries one open question.

- **While it is open no automatic call goes to that number.** People of the business can call by hand. WhatsApp is not touched.
- **It ends only by an answer.** "Done" on the call, "Done" on its visit card booking the visit and a later call that asks for another time do not end it.
- **A saved person** (a contact has the number, or had it since the call) stays held back until somebody answers, also when the contact's number is changed.
- **Exception, an unsaved caller:** we keep their number 14 days. After that nobody could be called because of this call, so the hold and the item end by themselves.
- A clear "do not call me", and every call in which our assistant said "we will not call you again", is on the do-not-call list at once and has no question.
- Calls from before the release have no question, whatever their old notes say.

## For C2 (web): what to build

### 1. Today: a new kind in `needs_you`

`GET /today` and the `today` section of `GET /today/summary`:

```json
{"kind": "refusal_to_check", "id": "<call id>", "customer": "Ravi", "city": null, "agent": "followup_desk",
 "summary": "Perhaps they asked not to be called. Read that part of the call, then choose. Until then we do not call them automatically.",
 "ref": "call", "at": "2026-12-27T10:22:07Z", "amount_paise": null, "target": {"type": "phone_call", "id": "<call id>"}, "from_test_call": false, "call_back": null}
```

- `customer`: the name; **more than one saved person has the number: all of them, with commas ("Lakshmi, Ravi")**; "A caller" for an unsaved one. "They asked not to be called" lists everybody who is named here, so show it whole, never cut off.
- Owner and Admin only: only they can read what was said on a call. Sales never gets this item.
- It stays as long as calls are held back, also after 14 days for a saved person; one without any number of theirs for 14 days. It comes **beside** the call's other items (a visit, a person asked for, a follow-up): the same call id can be in the list twice, so **the React key is `kind` + `id`**.
- These items come on top of the usual 20 (at most 20 more).
- `call_back` is always null here: do not show a number or a "Call" button, and no "Done" button.
- Two answer buttons (real buttons, not underlined text), and "Read the call", which opens the call's page at the line (below):
  - **They asked not to be called** → `answer: "asked"`. Ask once more before sending ("We will never call or message them automatically again. This cannot be undone."), because it cannot be taken back.
  - **No, calls are fine** → `answer: "fine"`. No second question.
- Say what to do: read that part of the call. Never "follow up with this person" or "call them". There is no recording, so do not say "listen".
- After an answer remove only this item, never the call's other items.

### 2. The call's page

`GET /calls/{call_id}` has one more field (null for nearly every call; it is not in the calls list):

```json
"refusal_check": {"state": "open", "line": 12, "holds_calls": true, "calls_now": "held", "people": ["Lakshmi", "Ravi"], "can_answer": true, "answered_at": null}
```

| field | meaning |
|---|---|
| `state` | `open`, `asked` (they asked not to be called) or `fine` |
| `line` | which entry of `transcript` it is about, counted from 0; null: not known, then the whole call is to be read. The words there may look harmless: often only the second recogniser heard the "do not call me", and its words are not kept |
| `holds_calls` | true: no automatic call goes to this number now. False with `open`: we have no number of theirs any more |
| `calls_now` | **new, 28 Dec:** may automatic calls go to them now, also after the answer: `held`, `listed`, `free`, `no_consent` or `no_number` (the table below). The page says later what the answer said |
| `people` | **new:** the names of the saved people an answer is about: who had the number at the call and who has it now (a number can move to somebody else within the 14 days: then both are here); empty for an unsaved caller. With more than one, name them all beside the buttons and in the second question: "asked" lists every one of them, and nobody else |
| `can_answer` | false for Sales: show the state, no buttons |
| `answered_at` | when it was answered |

Show the question with the same two buttons near the top while `state` is `open`; mark the line and scroll to it. With `fine`, "They asked not to be called" stays possible (a small button). With `asked`, only the fact, in the words of `calls_now`.

**What to say is `calls_now`, never the answer alone** (the same word is in the answer and on the call's page):

| `calls_now` | after `asked` | after `fine` | while `open` |
|---|---|---|---|
| `listed` | They are on the do-not-call list. | They are on the do-not-call list all the same (another call, or somebody of the business, put them there): **we still do not call them.** | They are on the list already. |
| `no_number` | We no longer have their number, so nothing was added to the list. | Nothing to add: we have no number of theirs any more. | We have no number of theirs, so nobody can be called. |
| `held` | (does not happen) | Another call of theirs has the same question: we still do not call them until that one is answered. | We do not call them automatically until this is answered. |
| `free` | (does not happen) | We may call them again. | (does not happen) |
| `no_consent` | (does not happen) | Nothing holds them back any more, but we still do not call them automatically: there is no permission to call saved for them. | (does not happen) |

### 3. The answer

`POST /calls/{call_id}/refusal-answer` `{"answer": "asked" | "fine"}` (Owner, Admin)

```json
{"call_id": "...", "answer": "asked", "answered_at": "2026-12-27T10:30:00Z", "on_do_not_call": true, "calls_now": "listed", "replayed": false}
```

`on_do_not_call`: true: the number is on the do-not-call list now (the same entry as after a clear "do not call me": the Owner cannot take it off; also no WhatsApp). False with `asked`: we no longer have the number, say "We no longer have their number, so nothing was added to the list." **True with `fine`** (new): they are on the list for another reason, and stay there. Null: the same answer was given before (`replayed: true`); `calls_now` is there then too.

| status | code | say |
|---|---|---|
| 403 | `forbidden` | Only the Owner or an Admin can answer this. |
| 404 | `not_found` | |
| 409 | `nothing_to_check` | This call has no such question. |
| 409 | `already_on_list` | `fine` after `asked`: their own word stands. |
| 422 | `validation_error` | |

`POST /calls/{id}/handled` is unchanged and does not answer the question.

## How it works

`phone_calls.refusal_check` (`open` / `asked` / `fine`), `refusal_line`, `refusal_contacts` (the ids of the saved people who have or had the number: written with the question, when somebody saves the number while we have it, and every hour until it is deleted: all of these are held back), `refusal_about` (the ones an answer is about: who had the number at the call AND who has it now, or, if nobody has it, who had it last), `refusal_own` (who had it at the call), `refusal_calls` and `refusal_held_by` (what the answer said), `refusal_answered_by`, `refusal_answered_at`. The phone server writes the question when the call ends. `app.refusal_to_check(tenant, number)` is asked by `call_facts` (then `can_contact` is false) and by `app.return_call_why`. The number kept for the call (14 days; our one call back to somebody who hung up keeps a copy of its own, for as long as theirs would have been kept) is not cleared while the question is open; an answer clears it unless somebody still has to call back. Every answer is in the audit log (`calls.refusal_answered`: the answer, never a word or a number).
