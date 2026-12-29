# Terms and refund page: extra lines, automatic WhatsApp replies (draft of 29 Dec 2026; WAITS for the owner's approval; version number not set)

**What changes** (`apps/web/lib/legal/terms-text*.ts` sections 1 and 2; `legal.sum.terms.3` in `legal.json`; `pub.refund.used` in `public.json`): what is taken from credits is named exactly (calls, the number, extra lines, automatic replies after the free ones); no WhatsApp message is charged "at Meta's rates" any more: Meta's fees are paid by the business directly to Meta; what happens without credits. te/hi/kn are drafts. The Privacy notice does not change.

**Do not merge this commit alone.** Version 2026-12-29 is live, and a new text is never published under an old number. When the owner has approved it and the release day is known, move the number in the same commit: `LEGAL_VERSION` and `LEGAL_UPDATED` (`apps/web/lib/legal/version.ts`, with a line there), `PRIVACY_VERSION` and `TERMS_VERSION` (`deploy/settings/production/api.env`), the default in `deploy/production.sh`, `version` / `updated_on` in `services/ai-api/app/dpdp/data/subprocessors.json`, and the tests that name the number (`legal-pages.test.tsx`, `signup-logic.test.ts`, `actions.test.ts`, `test_dq_dpdp.py`). By hand at the release: the two sign-up settings of the database. No migration.

**When:** in the same release as the reply price on the website (`SITE_REPLY_PRICE`), because the Terms point to the pricing page, and before `app.operator_set_reply_price(true)`.

**Order, way back, effect on existing acceptances:** as in `privacy-version-2026-12-29.md`. A person who accepted the old version counts as "not yet accepted"; nobody is stopped or shown the accept page unless `POLICY_ENFORCE` is on (default off, not declared for production).
