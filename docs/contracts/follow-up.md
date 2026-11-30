# Contract: who follows up, and the promise rule (C1 -> C2), 1 Dec 2026. NOT BUILT YET: this is what will be built.

## The rule
1. The assistant never promises, as itself, to call the person ("I will call you", "కాల్ చేస్తాను").
2. A follow-up by a person is spoken only on a call that really creates a to-do for the business. Today an incoming call creates one only for "asked for a person" and a captured visit time; it will also create one when the caller asked to be called back, or when the assistant said somebody will find out and tell them.
3. Who is named in those lines is the business's setting.

## Setting `follow_up_with`
In `GET/PUT /v1/tenants/{t}/how-assistant-speaks` (PUT: Owner):

    follow_up_with: {value: "owner" | "team" | "name", name: string | null, saved: boolean}
    PUT {"follow_up_with": {"value": "name", "name": "Lakshmi madam"}}     # name: 1 to 40 characters, required only with "name"
    PUT {"follow_up_with": null}                                          # back to the default

Default: `owner`; schools, clinics and other institutions: `team`. A typed name is spoken as typed (no honorific is added to one that has it).
Per employee: two rows in the job's `settings.more`, on every job that speaks (the ones that have `say_ai_when_greeting`):

    {key: "follow_up_with", type: "choice", value: "business" | "owner" | "team" | "name", options: ["business","owner","team","name"]}
    {key: "follow_up_name", type: "text", value: string | null, max_length: 40}     # a NEW row type; shown only while follow_up_with is "name"
    PATCH settings: {"follow_up_with": "name", "follow_up_name": "Lakshmi madam"}   # the name is sent only with "name"; otherwise it is cleared

`422 setting_invalid` (`fields: ["follow_up_name"]`) for "name" with no name or one over 40 characters.

## Today
A new `needs_you` kind, in the SAME envelope as `person_requested` (no new fields):

    {kind: "follow_up_owed", id: <call id>, customer: <caller's name or "A caller">, city: null, agent: "followup_desk", summary: <one server sentence>, at: <call end>, amount_paise: null, target: {type: "phone_call", id: <call id>}}

The summary says why (asked to be called back, with the time when one was said; or a question the assistant had no answer to). Cleared by the existing "handled" action on the call.

## Practice
After a turn where a real call would add one: `{type: "practice_outcome", follow_up: "asked_to_be_called" | "question", with: "owner" | "team" | "<name>"}` (beside the existing `do_not_call` field of the same message type).
