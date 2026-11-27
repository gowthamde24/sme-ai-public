# Search (the ⌘K palette): the API contract (C1 -> C2)

Status: **published 6 Nov 2026, with the route in the same PR.** Base `/v1/tenants/{tenant_id}`. Errors have the one shape `{error:{code,message,retry_after,request_id}}`.

## GET /search?q=
Any member. Each row is what that person may already see: the database's row-level security decides (a group the role cannot read comes back empty). Target < 150 ms.
- `q`: 2 to 80 characters after trimming, else `422 validation_error` with `fields: ["q"]`.
```json
{ "q": "ravi", "groups": [
  { "kind": "lead", "items": [ { "id": "uuid", "title": "Ravi Kumar", "sub": "Lakshmi Silks · Vijayawada · …3210", "at": "iso" } ] },
  { "kind": "customer", "items": [ { "id": "uuid", "title": "Lakshmi Silks", "sub": "Vijayawada" } ] },
  { "kind": "quote", "items": [ { "id": "uuid", "title": "Quote 42", "sub": "Lakshmi Silks · draft", "at": "iso" } ] },
  { "kind": "order", "items": [ { "id": "uuid", "title": "Order 17", "sub": "Lakshmi Silks · dispatched", "at": "iso" } ] },
  { "kind": "student", "items": [ { "id": "uuid", "title": "Anitha", "sub": "Adm. 2026/041", "at": "iso" } ] }
] }
```
- **Order:** groups come in this order; an empty group is left out. At most **5 items per kind**, newest first.
- **`student`:** only in a workspace that runs the school pack (`programmes`), and only for the roles that may read students.
- **What matches:**
  - **`lead`:** the contact's name or the company's name. Or, when `q` is digits (4 or more, spaces, `+` or `-` allowed), the **end** of the phone number.
  - **`customer`:** the company's name.
  - **`quote` / `order`:** the number (`42`, `Q42`, `#42`) or the company's name.
  - **`student`:** the student's name or the admission number.
- **How it matches:** case and spaces don't matter (`lakshmisilks` finds "Lakshmi Silks"). Unicode is normalised (NFC), so Telugu and other Indic text matches as typed. It is a contains-match, not fuzzy.
- `title` and `sub` are display text only; route by `kind` + `id`. Phone numbers are never returned whole, only `…` and the last four digits.

## Update 27 Nov 2026 (IA step 1): `limit`, four more groups, a path on every item
`GET /search?q=&limit=` (any member; `limit` 1 to 10 per kind, default 5; anything else is `422`). Still tenant-scoped and row-level-security-safe: a group the role may not read is left out. Rate limit: 60 searches a minute per person per workspace, then `429 rate_limited` with `retry_after` (a person typing sends a few a second at most).

New kinds, in this order after the old ones' places (an empty group is left out): `lead`, `customer`, **`call`**, **`chat`**, `quote`, `order`, **`item`**, **`campaign`**, `student`.

| kind | matches | `title` / `sub` | opens |
|---|---|---|---|
| `call` | the person's or the company's name; or the end of the number (4+ digits) | the name / `Incoming` or `Outgoing`, `Not answered` when nobody picked up, the date, `…3210` | `/app/tenants/{t}/calls/{id}` |
| `chat` | a customer who has a WhatsApp conversation (an incoming WhatsApp message or one of our messages): the name, the company's name or the end of the number | the name / company, `…3210` (`id` is the lead's id) | `/app/tenants/{t}/chats/{id}` |
| `item` | what you sell: the catalogue item's name (never for a digits-only query) | the name / the fabric | `/app/tenants/{t}/catalogue/{id}` |
| `campaign` | the campaign's name (never for a digits-only query) | the name / its state (`draft`, `running` ...) | `/app/tenants/{t}/campaigns/{id}` |

Every item now also carries `kind` (the group's kind), `subtitle` (the same words as `sub`) and `path` (where the web opens it, from the table above and the old kinds: `lead` -> `leads`, `customer` -> `companies`, `quote` -> `quotes`, `order` -> `orders`). Route by `kind` + `id` if you prefer; `path` is a convenience and is **null for `student`** (the school pack's pages are opened by kind + id only). Phone numbers are still never returned whole: `…` and the last four digits. Not searched (by design, for now): the text of messages and of call transcripts.
