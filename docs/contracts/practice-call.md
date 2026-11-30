# Rehearse a customer call in the browser (27/30 Nov 2026, C1 -> C2)

`WS /v1/tenants/{t}/voice-chat`, start message `{type: "start", access_token, language, mode: "practice_call", employee_id?}` (Owner, Admin). Unchanged protocol; **new optional `employee_id`** (a UUID of one of this workspace's AI employees; missing, unknown, off or not yours = the default employee, as on a real call).

**It is built like a real incoming call** (the same two functions): the workspace's training ("Train how it talks"), saved voice, tone and speed, the AI employee (name, instructions, opening, never-say), the approved facts and prices, the free visit slots, the owner's corrections, and the recording and monitoring notices when a real call would say them. It behaves like one: a quiet caller is asked "are you there?" once and then the call ends with a short goodbye; the language rule of the phone; "stop", "give me a person" and the assistant's own goodbye close the call after that turn's line.

**Different from a real call:** the sound is the browser's (not a phone line), there is no keypad, take-over or whisper, no voicemail, the business name is the workspace's (a line's own spoken name is not applied), no caller number (so no store-order lookup), and no outbound goal (it rehearses an incoming call). **Nothing is saved:** no call, no summary, no booking, no lead, no conversation (a visit "booked" in a rehearsal is not booked). Limits as for Talk: the session and daily seconds.

Screen: say plainly "Practice: nothing is saved", and offer the employee picker when the workspace has more than one AI employee.
