# Privacy notice and Terms, version 2026-12-29 (prepared 28 Dec 2026; WAITS for the owner's typed release line; release B, do-not-call)

**What changes** (`apps/web/lib/legal/privacy-text*.ts`): one added sentence in the "Calls" row and one added retention entry, in all four languages: a caller's full number is also kept when we are not sure whether they asked not to be called, until the business has answered that question, at most 14 days; until then we do not call that number automatically. The English wording was approved by the owner on 28 Dec 2026 (through the planner), with "unsaved" dropped; Telugu, Hindi and Kannada follow it and are drafts. The Terms do not change; the two share one number. Old and new text side by side: `~/Desktop/stack19-jobs/reports/privacy-refusal-for-owner.md`.

**What must change together at release** (one number for both documents; the date is the planned release day, move it everywhere below if the day changes):
* the website and the app: `LEGAL_VERSION` and `LEGAL_UPDATED` in `apps/web/lib/legal/version.ts` (one commit builds both);
* the API: `PRIVACY_VERSION` and `TERMS_VERSION` in `deploy/settings/production/api.env`, the default in `deploy/production.sh`, and `version` / `updated_on` in `services/ai-api/app/dpdp/data/subprocessors.json`;
* the database: the terms and privacy version in the sign-up settings (two settings, set in the release step, not in code).
The acceptable-use version stays 2026-12-14.

**Order and way back: as for 2026-12-25** (`privacy-version-2026-12-25.md`): the website and the app first, then the database's two settings and the API built from the SAME commit within one minute, then purge the page cache in front of the website after the API is at 100%. Way back: the previous API revision and web revisions together, and the database's two settings back to 2026-12-26.

**Effect on existing acceptances:** a person who accepted 2026-12-26 has not accepted 2026-12-29 and counts as "not yet accepted"; nobody is stopped unless `POLICY_ENFORCE` is on. Nothing here is live until the owner types the release line.
