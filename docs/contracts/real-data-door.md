# The real-data door, option A (14 Dec 2026; migration 20261231998110)

Until 14 Dec the operator opened each workspace's real-data door with four written references (ADR 0015). For public sign-up the four references are **Stack19's own platform facts**, recorded once (`app.operator_set_platform_door(erasure, hosting, dpdp, restore, version)`), and the **Owner of each workspace ticks four statements in the app**; the door then opens at once for that workspace and the acceptance (who, when, which version) is kept in `public.real_data_acceptances`. Staff close any workspace's door with the existing console action (`admin_business_real_data` with `on = false`); closing deletes nothing. Words of the statements: `reports/door-statements-14dec.md` (owner approved); the web holds the te/hi/kn/en text, the database holds only the VERSION they must carry.

| Method and path | Who | Answer |
|---|---|---|
| `GET /v1/tenants/{t}/real-data-door` | any member | `{open, available, statements_version, accepted_version, accepted_at, needs_special_review, can_accept}` |
| `POST /v1/tenants/{t}/real-data-door/accept` `{version, ticks:[b,b,b,b]}` | Owner | the same answer, `open: true` |

Refusals (closed words): `409 door_unavailable` (the operator has not recorded the platform references: SM402, or the erasure workflow is missing), `409 door_review_required` (a workspace with student records opens only after the children's data review: SM816), `409 door_words_changed` (`version` is not the version in force: read the statements again), `422 validation_error` (not all four ticks), 403 for anyone but the Owner. `available: false` means the operator has not recorded the references yet: the web shows nothing to tick.
The sign-up's optional ad-measurement tick is separate: `docs/contracts/ad-measurement.md`.
Way back: `select app.operator_clear_platform_door();` (no new tick is possible; doors already open stay open until staff close them).
