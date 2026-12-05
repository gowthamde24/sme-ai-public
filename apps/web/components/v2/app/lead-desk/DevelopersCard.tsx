import Link from "next/link";

import { makeT, type Words } from "../words";

/**
 * "For developers" on the Connectors page (the Lead sources page, where the Connectors row opens): Developers is no row of the side menu any more (owner, 5 Dec 2026), so this one card is the way to its keys and webhooks.
 * Drawn only where the Developers screens are on (the page decides: DEVELOPER_KEYS_SCREENS, Owner and Admin); plain server markup, no script.
 */
export function DevelopersCard({ words, base }: { words: Words; base: string }) {
  const t = makeT(words);
  return (
    <section data-part="developers-card" aria-labelledby="lsrc-dev-h" className="mt-8 flex flex-col gap-1.5 rounded-xl border border-line bg-surface p-[18px]">
      <h2 id="lsrc-dev-h" className="m-0 font-display text-xl font-semibold">
        {t("lsrc.dev.h")}
      </h2>
      <p className="m-0 text-[15px] text-muted">{t("lsrc.dev.d")}</p>
      <div className="mt-2">
        <Link href={`${base}/developers`} className="inline-flex min-h-11 items-center rounded-lg border border-edge bg-surface px-4 text-base font-semibold text-ink hover:bg-surface-2">
          {t("lsrc.dev.open")}
        </Link>
      </div>
    </section>
  );
}
