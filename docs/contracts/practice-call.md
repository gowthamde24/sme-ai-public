# Rehearse a customer call in the browser (27/30 Nov 2026, C1 -> C2)

`WS /v1/tenants/{t}/voice-chat`, start message `{type: "start", access_token, language, mode: "practice_call", employee_id?}` (Owner, Admin). Unchanged protocol; **new optional `employee_id`** (a UUID of one of this workspace's AI employees; missing, unknown, off or not yours = the default employee, as on a real call).

**It is built like a real incoming call** (the same two functions): the workspace's training ("Train how it talks"), saved voice, tone and speed, the AI employee (name, instructions, opening, never-say), the approved facts and prices, the free visit slots, the owner's corrections, and the recording and monitoring notices when a real call would say them. It behaves like one: a quiet caller is asked "are you there?" once and then the call ends with a short goodbye; the language rule of the phone; "stop", "give me a person" and the assistant's own goodbye close the call after that turn's line.

**Different from a real call:** the sound is the browser's (not a phone line), there is no keypad, take-over or whisper, no voicemail, the business name is the workspace's (a line's own spoken name is not applied), no caller number (so no store-order lookup), and no outbound goal (it rehearses an incoming call). **Nothing is saved:** no call, no summary, no booking, no lead, no conversation (a visit "booked" in a rehearsal is not booked). Limits as for Talk: the session and daily seconds.

Screen: say plainly "Practice: nothing is saved", and offer the employee picker when the workspace has more than one AI employee.

## The call's background (30 Nov 2026)
When the workspace chose a background ("Train how it talks" / the employee), `ready` carries `background: {id, url, gain_db, speaking_gain_db}` (absent = Off). **The web plays it**, so a rehearsal sounds like the call: fetch `url` from the API (public, the same loop as the Settings sample), loop it with no gap through WebAudio at `gain_db` while the assistant is quiet and at `speaking_gain_db` while its audio plays (ramp over about 150 ms), start at `ready`, stop when the session ends. It is page audio, so the browser's echo cancellation removes it from the microphone; it must NOT feed the speaking state, the barge-in detector or the loudness meter. Play it as call audio would sound: no other effects.

On a phone call the server mixes the same sound itself, in the assistant's words and now also in the pauses (26 dB under the voice, 30 dB under while it speaks).

## "A real call would put this person on your do-not-call list" (30 Nov 2026)
A rehearsal records nothing, so it says what a real call would do. After the turn in which the do-not-call rule fired the server sends `{type: "practice_outcome", do_not_call: "yes" | "unsure"}`. Show one plain line, for example "In a real call, this number would be added to your do-not-call list." (`unsure`: "…added to your do-not-call list for you to check.").
