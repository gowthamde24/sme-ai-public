import { PageTop } from "../parts";
import { pageMain } from "../ui";
import { makeT, type Words } from "../words";

/**
 * The Billing page of a billing-exempt shop (app audit 22 Dec, item 9; C1's #1709 `exempt: true` on GET /billing/balance): "Calls are free for you", no balance, no low-balance line, no Add credits.
 * Never the early-access words: an exempt shop is not "in early access" (planner, review of #1709). Drawn only when the API itself said `exempt === true` (lib/balance/source.ts `exemptSaid`).
 */
export function ExemptBilling({ words, lang, children = null }: { words: Words; lang: string; children?: React.ReactNode }) {
  const t = makeT(words);
  return (
    <main className={pageMain} lang={lang} data-screen="billing-exempt">
      <PageTop title={t("cr.exempt.title")} sub={t("cr.exempt.body")} />
      {children}
    </main>
  );
}
