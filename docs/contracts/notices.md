# Contract: the notice board (C1 -> C2), 15 Dec 2026

Owner: "everything should be ready before launch". Staff (owner and support) write short banners for the top of the customer app and the sign-in pages: information, planned maintenance or an incident. Plain text only, no title, no delete ("End now" ends one). Built on `ops.notices` (migration 20261231998150). No setting: the routes are always there; an empty table shows nothing. The web's own switch is `NOTICES_SCREENS`.

## Customer side
* `GET /v1/public/notices` (no sign-in, rate rule `public_notices`, `Cache-Control: public, max-age=15`): the live notices for everyone.
* `GET /v1/tenants/{t}/notices` (any member): the same plus the ones addressed to that workspace.
* Answer: `{ "items": [ { "id", "kind": "info"|"maintenance"|"incident", "ends_at", "text": { "en", "te"?, "hi"?, "kn"? } } ] }`. Live only (started, not ended). Ordered incident, maintenance, info; newest first inside a kind. Nothing about the audience, the author or the staff reason is ever returned.

## Staff side (owner, support; second factor proven; every write is in the staff log as `notice_create` / `notice_end`)
* `GET /v1/admin/notices`: the latest 100, newest first: `{ items: [ { id, kind, audience: "all"|"selected", tenant_ids?, starts_at, ends_at, state: "scheduled"|"live"|"ended", text, created_at } ] }` (an ended one shows when it was ended as `ends_at`).
* `POST /v1/admin/notices` (201) `{ kind, audience, tenant_ids? (1 to 200 existing workspaces, only for "selected"), starts_at, ends_at (with a time zone), text: { en (3 to 300 characters), te?, hi?, kn? }, reason_text? }`.
* `POST /v1/admin/notices/{id}/end`: ends it now; it cannot be undone and cannot be ended twice (404).
* Refusals: 403 `not_staff` / `second_factor_required` / forbidden, 401 `session_ended`, 422 for a notice that is longer than 30 days, ends in the past, ends before it starts, has no time zone, names no workspace for "selected" or names one for "all", or has text outside 3 to 300 characters.

## Safety
Staff text only, no customer data; the text is plain (the database's `app.text_is_clean` check); the web shows it as text, never as markup. A notice is at most 30 days long.
