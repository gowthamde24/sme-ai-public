# Sandbox (test) and live

**Test keys (`sk_test_`) are the only keys today.** A test key reaches a **sandbox** of the workspace, never its real data:
- a lead posted with a test key goes to the sandbox list, not the workspace's leads, follow-ups or Lead Desk;
- a call is **simulated**: the outcome comes from the last digit of the phone number (1 interested, 2 not interested, 3 call back, 4 no answer, 5 visit booked, other interested), it finishes about 30 seconds after it starts, and costs nothing;
- numbers ending `0000` behave as on the do-not-disturb list, and numbers ending `9999` as an empty wallet, so you can test those branches;
- nothing is sent to anyone, ever. Every answer has `Stack19-Mode: test` and every object `"mode": "test"`.
Sandbox data is kept for 30 days and then removed.

**Live keys (`sk_live_`) do not exist yet.** Asking for one is `422 live_not_available`. They are planned for a verified business only, with the owner's explicit agreement; they would reach real leads and could cause real calls only through the same rules the app already applies (consent, do-not-disturb, calling hours, the plan and the telephony gates). Until then, build and test against the sandbox; moving to live later means a new key and no change to your code.
