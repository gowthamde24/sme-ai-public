# Connecting a caller to the owner's phone (`CALL_HAND_OVER`)

**The switch stays off until one real transfer call of more than 60 seconds has passed.**

Why: VoiceLink does not document whether our connection closes when somebody picks up. If it stays open during the talk, then

- after 30 seconds (`hand_over.BACK_AFTER_S`) the assistant says "Sorry, I could not connect you" into it and ends the call,
- at the call's longest time (`TELEPHONY_MAX_CALL_S`, at most 300 seconds) the call is ended.

Either could cut two people off. More than 60 seconds shows the first; a talk that goes on past the longest call time would also show the second.

## The test call

1. Only where no customer calls (staging, a test number). `CALL_HAND_OVER=true` there, migration 20261231998829 applied.
2. On the phone that is to ring: turn off the forwarding of unanswered calls to the assistant's number.
3. Settings > Calls and messages > When a caller asks for a person: that phone, today, the hours of now.
4. Call from a third phone and ask for a person. Pick up and talk for more than 60 seconds.
5. Passed: both hear each other for the whole time, and nobody hears the assistant. In the log: `phone_transfer requested`, then the `phone_transfer_event name=... after_ms=...` lines: note when `stop` or `socket_closed` came.
6. Call again after two minutes and do not pick up: the caller hears after about 30 seconds that it did not work, and the to-do is there.

If the assistant was heard, the switch stays off: how long to wait must be decided from the noted times.

## What holds in any case

- The to-do to call back is kept every time.
- A phone gets one caller in two minutes; the next is called back. So a phone that forwards to the assistant cannot send a caller round.
- The number is an Indian mobile, never a line an assistant of any workspace answers (`SM524`, `SM525`), checked when it is saved and again on every call.
- Way back: `CALL_HAND_OVER=false`. Everybody is called back, as before.
