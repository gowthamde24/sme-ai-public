# Idempotency

Creating things (`POST /api/v1/leads`, `/calls`, `/campaigns`) needs an `Idempotency-Key` header, 1 to 100 characters. Without it: `400 idempotency_key_required`. A dry run of a call (`"dry_run": true`) needs none and stores nothing.

- The **same key with the same body** within 24 hours returns the first answer, with status `200` and the header `Idempotent-Replayed: true`. Nothing is created twice.
- The **same key with a different body** is `409 idempotency_conflict`.
- Use a new key for each new thing, and the same key when you retry the same request (a timeout, a dropped connection).
- A good key is a unique id you already have for the thing (an order id, a form submission id).
