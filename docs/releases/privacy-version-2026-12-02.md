# Privacy notice version 2026-12-02 (prepared 2 Dec 2026; NOT applied anywhere)

**What changes in the text** (the English text is in the web code, `apps/web/lib/legal/privacy-text.ts`, owned by C2; te/hi/kn carry the English text as held drafts and must not be shown as reviewed):
* Incoming calls are described for the first time: the words of the call as text, its time, length and outcome, and the last three digits of the caller's number.
* When a caller asks for a person, a call back or a visit, the full number is kept only so the business can call them; it is removed when the business marks the request done, and in any case after 14 days.
* Retention: the same 14-day line. Missed-call numbers follow the same limit (the purge that enforces it is fixed in the same release: migration 20261231995200 and the hourly worker job).
* A number on the do-not-call list is kept as a keyed one-way scramble plus its last four digits when no contact has that number; entries cannot be removed (re-check this sentence against migration 20261231995200 and `suppression.key_events` before release).

**What must change together at release** (nothing is changed by this commit except the code default):
1. The web text and its version constant (C2).
2. The API's `PRIVACY_VERSION`: this commit moves the code default to `2026-12-02`. A deployment that sets the variable (staging set `2026-10-27`) moves it to `2026-12-02` in the same release, or unsets it.
3. `PRIVACY_EFFECTIVE_FROM` is left empty (binds at once). `POLICY_ENFORCE` stays OFF unless the owner wants people stopped until they accept: with no real users yet nobody is affected (planner's check, reports/privacy-check-caller-number-1dec.md).
4. The conditions of that check: the purge jobs are proved on staging first (their first real run is read: caller numbers, mail events, call lists, setup flows), and the te/hi/kn texts stay marked as drafts.

**Effect on existing acceptances:** `public.policy_accept` keeps the evidence per version; a person who accepted `2026-10-01` or `2026-10-27` has not accepted `2026-12-02`. The API accepts only the current version; the routes stop a person without the binding version only when enforcement is switched on (it is off).

**Rollback:** set `PRIVACY_VERSION` back (or revert the web text). Acceptances already recorded stay as evidence. No data migration is involved.
