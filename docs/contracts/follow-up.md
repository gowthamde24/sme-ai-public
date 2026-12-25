# Contract: who follows up, and the promise rule (C1 -> C2), 1 Dec 2026. BUILT in the API (not on staging yet).

## The rule
1. The assistant never promises, as itself, to call the person ("I will call you", "కాల్ చేస్తాను"): code swaps such a sentence for the line naming who will.
2. A follow-up by a person is spoken only AFTER it is written on the call (the voice waits for the database's yes). If it cannot be written, the line is not spoken; "I can't arrange that on this call." is said instead. When the call ends, a caller who asked to be called back is marked so too. A call placed for one goal speaks no promise at all (as before).
3. Who is named in those lines is the business's setting.

## Setting `follow_up_with`
In `GET/PUT /v1/tenants/{t}/how-assistant-speaks` (PUT: Owner):

    follow_up_with: {value: "owner" | "team" | "name", name: string | null, saved: boolean}
    PUT {"follow_up_with": {"value": "name", "name": "Lakshmi madam"}}     # name: 1 to 40 characters, required only with "name"
    PUT {"follow_up_with": null}                                          # back to the default

Default: `owner`; the business types clinic, coaching, dental, diagnostics_lab, education, ngo_trust, physio_rehab, preschool, skills_training, sports_academy: `team`. A typed name is spoken as typed (no honorific is ever added). Allowed in a name: letters of any script, spaces, `.` `'` `-`; no digits or other signs.
A refused name on this route: `422 validation_error` with `fields: ["follow_up_with"]` and `reason`: `name_needed` | `name_too_long` | `name_characters`.
`PUT /talk-training` keeps every part of the document its body does not name (this one and `follow_up_by_job` included).
Per employee: two rows in the job's `settings.more`, on every job that speaks (the ones that have `say_ai_when_greeting`):

    {key: "follow_up_with", type: "choice", value: "business" | "owner" | "team" | "name", options: ["business","owner","team","name"]}
    {key: "follow_up_name", type: "text", value: string | null, max_length: 40}     # a NEW row type; shown only while follow_up_with is "name"
    PATCH settings: {"follow_up_with": "name", "follow_up_name": "Lakshmi madam"}   # the name is sent only with "name"; otherwise it is cleared

`422 setting_invalid` (`fields: ["follow_up_name"]`) for "name" with no usable name, a name sent with another choice, or `follow_up_name` sent without `follow_up_with`. With another choice, `follow_up_name: null` (or "") is accepted.

DEPLOY ORDER: the web that reads the `text` row goes to an environment before or together with this API.

## Today
A new `needs_you` kind, in the SAME envelope as `person_requested` (no new fields):

    {kind: "follow_up_owed", id: <call id>, customer: <caller's name or "A caller">, city: null, agent: "followup_desk", summary: <one server sentence>, at: <call end>, amount_paise: null, target: {type: "phone_call", id: <call id>}}

The summary says why (asked to be called back, with the time when one was said; or a question the assistant had no answer to). Cleared by the existing "handled" action on the call.

## Practice
Once per rehearsal, after the first turn where a real call would write one: `{type: "practice_outcome", follow_up: "question", with: "owner" | "team" | "<name>"}` (the same message type as the `do_not_call` one; read each field on its own). The type allows `asked_to_be_called` too (Today uses both); a rehearsal sends `question` today. Nothing is saved by a rehearsal.

## Photos on a call (25 Dec 2026)

An incoming call's model cannot send anything. So a sentence that says photos (pictures, a catalogue, samples on WhatsApp) were sent, are being sent or will be sent is never spoken, whatever the business type and
whatever the switches are (`app/telephony/photo_claims.py`, used by the voice's guard). Said instead: "I cannot send photos myself on this call. The owner can get back to you about it." with the name that is set
above, and only after the to-do is written, like every promise. "The team will send you the photos" is such a promise too. When the caller asks "have you sent them?" or says that they did not come, the code gives the
same answer and the model is not asked. An offer ("shall I send you photos?") is not touched. English, Telugu, Hindi and Kannada; the last three are drafts until a native speaker has read them.
