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
Per employee (job settings, like the AI mention): `{key: "follow_up_with", value: "business" | "owner" | "team" | "name", name?}`.

## Today
A new item `follow_up_owed`: `{who, why: "asked_to_be_called" | "question", callback_at: string | null, ref: {kind: "phone_call", id}}`; cleared by the existing "handled" action on the call.

## Practice
After a turn where a real call would add one: `{type: "practice_outcome", follow_up: "asked_to_be_called" | "question", with: "owner" | "team" | "<name>"}` (beside the existing `do_not_call` field of the same message type).
