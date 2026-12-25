import Link from "next/link";

import { makeT, type Words } from "../words";

/**
 * The page bar under the Leads list (owner, 25 Dec 2026: the list showed 25 of 71 with no visible way on). With the API's total: "1 to 25 of 71" and numbered pages "1 2 3 … 9  Next"; without it (an API from before): "1 to 25" with
 * "Next 25" and "First page". Plain links (the address keeps the filter, the source and the search), each at least 44 px, on one wrapping line that fits a 390 px phone. Shown only when there is more than one page.
 */
export type LeadsPager = {
  from: number;
  to: number;
  total: number | null;
  page: number | null;
  pages: number | null;
  /** the highest page a number may jump to (the API's offset limit); past it only Next by the cursor */
  maxJump?: number;
  pageHref: ((n: number) => string) | null;
  nextHref: string | null;
  prevHref: string | null;
  firstHref: string | null;
  /** the list has more than this page */
  partial: boolean;
};

/** The page numbers to draw: the first, the last, the current one and its neighbours; a gap is null ("…"). */
export function pageNumbers(page: number, pages: number): (number | null)[] {
  const keep = new Set([1, pages, page - 1, page, page + 1].filter((n) => n >= 1 && n <= pages));
  const out: (number | null)[] = [];
  let last = 0;
  for (const n of [...keep].sort((a, b) => a - b)) {
    if (n - last > 1) out.push(null);
    out.push(n);
    last = n;
  }
  return out;
}

const link = "inline-flex min-h-11 min-w-11 items-center justify-center rounded-md border border-edge px-3 text-[15px] font-semibold text-ink hover:bg-surface-2";

export function LeadsPagerBar({ pager, words }: { pager: LeadsPager; words: Words }) {
  const t = makeT(words);
  if (!pager.partial) return null;
  const range = pager.total !== null ? t("lv6.page.range.of", { from: pager.from, to: pager.to, total: pager.total }) : t("lv6.page.range", { from: pager.from, to: pager.to });
  return (
    <nav aria-label={t("lv6.page.label")} data-part="leads-pager" className="mt-4 flex flex-wrap items-center gap-2">
      <p className="m-0 mr-2 text-[15px] text-muted" data-part="leads-range">
        {range}
      </p>
      {pager.prevHref ? (
        <Link href={pager.prevHref} prefetch={false} className={link}>
          {t("lv6.page.prev")}
        </Link>
      ) : null}
      {pager.page !== null && pager.pages !== null && pager.pageHref
        ? pageNumbers(pager.page, Math.min(pager.pages, Math.max(pager.page, pager.maxJump ?? pager.pages))).map((n, i) =>
            n === null ? (
              <span key={`gap-${i}`} aria-hidden="true" className="px-1 text-muted">
                …
              </span>
            ) : n === pager.page ? (
              <span key={n} aria-current="page" className={`${link} border-ink bg-ink text-surface hover:bg-ink`}>
                {n}
              </span>
            ) : n > (pager.maxJump ?? Infinity) ? null : (
              <Link key={n} href={(pager.pageHref as (n: number) => string)(n)} prefetch={false} aria-label={t("lv6.page.n", { n })} className={link}>
                {n}
              </Link>
            ),
          )
        : null}
      {pager.firstHref ? (
        <Link href={pager.firstHref} prefetch={false} className={link}>
          {t("lv6.page.first")}
        </Link>
      ) : null}
      {pager.nextHref ? (
        <Link href={pager.nextHref} prefetch={false} className={link}>
          {pager.total !== null ? t("lv6.page.next") : t("lv6.page.next25")}
        </Link>
      ) : null}
    </nav>
  );
}
