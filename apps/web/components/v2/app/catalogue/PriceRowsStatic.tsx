import type { Words } from "../words";
import { makeT } from "../words";
import { quietButton } from "@/components/v2/quiet-button";

import type { PriceItem } from "./PriceRows";

const money = (text: string): string => {
  const n = Number(text);
  return Number.isFinite(n) ? `₹${n.toLocaleString("en-IN", { maximumFractionDigits: 2 })}` : text;
};

/**
 * The price rows as the SERVER draws them (planner, 28 Dec 2026): photo, name and the price as it is now, in the height the live rows will have, so on a slow phone the prices are readable at once; the price fields, the filters and
 * "Save all" load after the page is up and take their place without a jump (PriceRowsLazy). Nothing here can be typed into, so nothing typed can be lost while the script loads.
 */
export function PriceRowsStatic({ words, items, canSave, moreHref, children }: { words: Words; items: readonly PriceItem[]; canSave: boolean; moreHref: string | null; /** the retry line, when the script could not be loaded */ children?: React.ReactNode }) {
  const t = makeT(words);
  if (items.length === 0)
    return (
      <p className="m-0 text-base text-muted" data-part="price-rows-none">
        {t("pl.rows.none")}
      </p>
    );
  const noPrice = items.filter((i) => i.price === "").length;
  return (
    <section data-part="price-rows-static" aria-labelledby="pr-h" className="flex flex-col gap-3">
      <div>
        <h2 id="pr-h" className="m-0 font-display text-2xl font-bold leading-tight text-ink">
          {t("pl.rows.title")}
        </h2>
        <p className="mt-1 text-sm text-muted">{canSave ? t("pl.rows.intro") : t("pl.rows.owner")}</p>
      </div>
      {children}
      <div aria-hidden="true" className="flex flex-wrap gap-2">
        <span className={`${quietButton} border-ink`}>{t("pl.rows.all", { n: items.length })}</span>
        <span className={quietButton}>{t("pl.rows.noprice", { n: noPrice })}</span>
      </div>
      <ul className="m-0 flex list-none flex-col border-t border-line p-0" data-part="price-list-rows-static">
        {items.map((i) => (
          <li key={i.id} data-row={i.id} className="flex flex-wrap items-center gap-3 border-b border-line py-2.5">
            <span className="flex size-12 shrink-0 items-center justify-center overflow-hidden rounded-lg bg-surface-2 text-[10px] text-muted">
              {i.thumb ? (
                // eslint-disable-next-line @next/next/no-img-element
                <img src={i.thumb} alt="" className="size-12 object-cover" />
              ) : (
                t("pl.rows.nophoto")
              )}
            </span>
            <span className="min-w-0 flex-1 basis-40">
              <span className="block truncate text-base font-semibold">{i.name}</span>
              {i.price === "" && i.band ? <span className="block truncate text-sm text-muted">{t("pl.rows.band", { band: i.band })}</span> : null}
            </span>
            <span className="flex min-h-11 w-32 items-center justify-end px-3 text-right text-base text-ink">{i.price === "" ? "" : money(i.price)}</span>
          </li>
        ))}
      </ul>
      {moreHref ? (
        <p className="m-0">
          <a href={moreHref} className={quietButton}>
            {t("pl.rows.more")}
          </a>
        </p>
      ) : null}
    </section>
  );
}
