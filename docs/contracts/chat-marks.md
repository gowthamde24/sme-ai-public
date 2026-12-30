# Chat marks (30 Dec 2026, migration 20261231998892)

The open chat and the chat list refresh only when something they show has changed, instead of re-reading everything every 20 seconds.

| Route | Answer | Same rights as |
|---|---|---|
| `GET /v1/tenants/{t}/conversations/{lead_id}/mark` | `{"mark": "<20 hex digits>"}` | `GET /conversations/{lead_id}` (Owner, Admin, Sales; Viewer 403; another business 404; an unknown chat as the chat) |
| `GET /v1/tenants/{t}/conversations/mark` | `{"mark": "<20 hex digits>"}` | `GET /conversations` |

How to use: keep the last mark; ask the mark on the timer; when it differs, read the chat (or the list) once and keep the new mark. The mark is opaque: compare it, never parse it. It carries no text, name or number.

**One chat's mark moves when** a message comes in or goes out (WhatsApp, written from the phone, Instagram), one of our messages changes (waiting, edited, approved, declined, sent, failed), a delivery status changes, its photos change, a customer's photo changes state, the chat's assistant switch or "done" changes, "Is this a customer?" is asked or answered, the customer's own settings change, the contact changes (name, number, stopped, consent), or the 24 hour window opens or closes. Reading the chat does NOT move its own mark.

**The list mark moves when** any of the above happens in any chat of the workspace, a chat is read (unread changes), a company is renamed, a lead is archived, or a customer message leaves the last 24 hours (so a window closing is never missed; sometimes this is one refresh too many, never one too few).

Not in the marks: `auto_reply_available` (a setting of the running API, fixed for its life) and the moment a held message's "goes at" time passes (the send that follows changes the message, which moves the mark; if the worker is late, the chat keeps showing the time until it sends).

Cost: one database call each, existing indexes only; 4 ms (one chat) and 3 ms (the list) measured on production on 30 Dec 2026.
