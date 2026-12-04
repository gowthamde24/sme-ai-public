# Authentication

Every request to `/api/v1` carries `Authorization: Bearer <key>`. The workspace comes from the key; there is no other login.

**Keys.** Made by an owner or admin in the app (Settings, Developers). A test key starts with `sk_test_`. The secret is shown **once**; Stack19 keeps only a hash, the first characters (the prefix) and the last four, so a lost key cannot be recovered: rotate or make a new one. At most 10 active keys per workspace.

**Scopes.** A key can do only what its scopes say. A request outside them is `403 missing_scope`.

| Scope | Allows |
|---|---|
| `leads:write` | Post a lead |
| `leads:read` | Read a lead or list leads |
| `calls:write` | Place a (simulated, in test mode) call; a dry run |
| `calls:read` | Read a call or list calls |
| `campaigns:write` | Make a campaign |
| `campaigns:read` | Read campaigns |
| `usage:read` | Read usage and the activity log |
| `webhooks` | Reserved; webhook endpoints are managed by a signed-in owner or admin, not by a key |

`GET /api/v1/me` needs no scope: any live key may call it.

**IP allow-list.** A key can be limited to addresses (`203.0.113.4` or `198.51.100.0/24`). From any other address: `403 ip_not_allowed`.

**Rotate.** A new secret; the old one stops working **at once**. **Revoke.** Final; make a new key.

**Never**: put a key in a URL, a log, a screenshot or a chat. A wrong, unknown, rotated or revoked key is always the same `401 invalid_key`.
