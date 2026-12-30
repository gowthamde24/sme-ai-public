# Chat mark (30 Dec 2026, migration 20261231998892)

The open chat refreshes when something it shows has changed, instead of re-reading the whole chat every 20 seconds.

| Route | Answer | Same rights as |
|---|---|---|
| `GET /v1/tenants/{t}/conversations/{lead_id}/mark` | `{"mark": "<20 hex digits>"}` | `GET /conversations/{lead_id}` (Owner, Admin, Sales; Viewer 403; another business 404; an unknown chat as the chat) |

How to use: keep the last mark; ask for the mark on the timer; when it differs, read the chat once and keep the new mark. The mark is opaque: compare it, never parse it. It carries no text, name or number. **Keep a full refresh of the chat every 5 minutes as well** (see "Not covered").

There is no list mark. Hashing a whole workspace cost 0.3-0.7 s per ask at 5,000 chats / 100,000 messages, so the chat list keeps its own reads.

**The mark moves when what the chat SHOWS changes**, also when only time changes it:
- a message comes in or goes out (WhatsApp, written from the phone, Instagram);
- one of our messages changes (waiting, edited, approved, declined, sent, failed), a delivery status changes, its photos change;
- a customer's photo changes state, including "waiting" being shown as "gone" after 5 minutes or while "Is this a customer?" is open;
- an Instagram reply changes, including "sending" being shown as "unknown" after 2 minutes;
- a message written from the phone to this customer's number, even with no chat, matched by the number key (it can make the chat "needs you");
- the chat's assistant switch or "done", "Is this a customer?" asked or answered, the customer's own settings, the contact (name, number, stopped, consent);
- the 24 hour window: its end (also when a recorded touch moves it) and whether it is open.

Reading the chat does NOT move its own mark.

**Not covered** (the 5-minute full refresh picks these up): a held message's hold reason or "goes at" time when only time, a template approval or billing changes it, and `auto_reply_available` (a setting of the running API).

Cost: one database call, existing indexes only; it grows with the size of the one chat (3-5 ms measured for a chat of about 200 messages).
