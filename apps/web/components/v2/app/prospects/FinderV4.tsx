import { ShieldCheck } from "lucide-react";
import Link from "next/link";

import type { AppT } from "@/i18n/app";
import type { Search, Availability, CallLanguage, ProspectPage, ProspectStats, ProspectStatus } from "@/lib/lead-finder/types";
import { PROSPECT_LABELS, STATUS_FILTER, type ProspectLabel } from "@/lib/lead-finder/types";
import type { Radar } from "@/lib/lead-finder/radar";

import { PageTop } from "../parts";
import { alertBox, btnQuiet, mutedText, pageMain, pillLinkBase, pillLinkInfo, pillLinkQuiet } from "../ui";
import type { Words } from "../words";
import { FinderBox, type FinderActions } from "./FinderBox";
import { FinderRadar } from "./FinderRadar";
import { ProspectCards, type CardActions } from "./ProspectCards";

/**
 * The Lead Finder of app v4 (part 5, owner 7 Nov 2026, from app-Finder.png): the box that plans a search, then (wide screens) the radar and "how it decides" on the left and the shops it found on the right, one column on a phone: box,
 * radar, shops, then how it decides. Server markup (the page reads the data and hands it in); it lives here, not in the page, so that its classes are generated with the rest of components/v2.
 */
export function FinderV4({ lang, t, w, words, base, finder, around, radar, checked, total, stats, page, status, label = null, onlyId, gone, practiceOpen, admin, langNames, finderActions, cardActions, sweeps = null, quota = null, title, jobs = false, waiting = null }: { /** The search that waits for the OK (`?search=`). */ waiting?: Search | null; /** JOBS (mock 05): the Researcher cards, and the line that says these are public listings nobody calls for you. */ jobs?: boolean; /** The weekly search (SWEEP_SCREENS), drawn under the search box; null = not there. */ sweeps?: React.ReactNode; /** The free-searches note under the title (FinderQuota). */ quota?: React.ReactNode; /** The page title where the tab says another word (the v6 tab "Find customers"). */ title?: string; lang: string; t: AppT; w: Readonly<Record<string, string>>; words: Words; base: string; finder: Availability | null; around: string | null; radar: Radar | null; checked: { checked: number; worth: number } | null; total: number; stats: ProspectStats | null; page: ProspectPage | null; status: ProspectStatus | null; label?: ProspectLabel | null; onlyId: string | null; gone: boolean; practiceOpen: string | null; admin: boolean; langNames: Record<CallLanguage, string>; finderActions: FinderActions; cardActions: CardActions }) {
  const href = (s: ProspectStatus | null) => (s ? `${base}/retailers?${new URLSearchParams({ status: s })}` : `${base}/retailers`);
  const count = (s: ProspectStatus) => stats?.byStatus[s];
  // with labels (stats say how many of each) the filters are the four labels; "Not a match" is left out until somebody asks for it
  const labels = stats?.byLabel ?? null;
  const hidden = labels && !label && !onlyId ? (labels.not_a_match ?? 0) : 0;
  const shown = page && labels && !label && !onlyId ? { ...page, items: page.items.filter((p) => p.verdict?.label !== "not_a_match") } : page;
  const labelHref = (l: ProspectLabel | null) => (l ? `${base}/retailers?${new URLSearchParams({ label: l })}` : `${base}/retailers`);
  return (
    <main className={pageMain} lang={lang}>
      <PageTop title={title ?? w["nav.item.v4d-finder"]} sub={w["lf.v4.sub"]} />
      <p className="m-0 mt-2 text-sm font-medium text-muted" data-part="lf-note">{w["lf.v6.note"]}</p>
      {quota}
      {finder?.source === "fixture" ? (
        <p role="note" className="mt-3 text-sm font-semibold text-info-text" data-demo="">
          {t("lf.demo")}
        </p>
      ) : null}
      {finder === null ? (
        <p role="alert" className={alertBox}>
          {t("lf.na")}
        </p>
      ) : (
        <div className="mt-4 flex flex-col gap-4">
          {jobs ? (
            <div id="finder-box" className="scroll-mt-24">
              <FinderBox words={words} canApprove={admin} base={base} actions={finderActions} waiting={waiting} />
            </div>
          ) : (
            <FinderBox words={words} canApprove={admin} base={base} actions={finderActions} waiting={waiting} />
          )}
          {onlyId ? null : sweeps}
          <div className="grid grid-cols-[minmax(0,1fr)] gap-4 lg:grid-cols-[minmax(0,1fr)_400px] lg:items-start" data-part="finder-grid">
            {radar ? (
              <div className="lg:col-start-1 lg:row-start-1">
                <FinderRadar radar={radar} w={w} around={around} checked={checked} />
              </div>
            ) : null}
            <section aria-labelledby="fc-title" tabIndex={0} className="flex min-w-0 flex-col gap-3 rounded-xl border border-line bg-surface p-3.5 sm:p-4 lg:sticky lg:top-20 lg:col-start-2 lg:row-span-2 lg:row-start-1 lg:max-h-[calc(100dvh-6rem)] lg:overflow-y-auto" data-part="finder-shops">
              <div className="flex flex-wrap items-baseline justify-between gap-x-3">
                <h2 id="fc-title" className="m-0 font-display text-xl font-bold">
                  {w["lf.v4.found"]}
                </h2>
                {shown && shown.items.length > 0 ? <span className="text-sm text-muted">{(w["lf.v4.of"] ?? "").replace("{n}", String(shown.items.length)).replace("{m}", String(Math.max(total - hidden, shown.items.length)))}</span> : null}
              </div>
              {onlyId ? (
                <p className="m-0 flex flex-wrap items-center gap-3">
                  <span className="text-sm text-muted">{t(gone ? "lf.one.gone" : "lf.one")}</span>
                  <Link href={href(null)} className={btnQuiet}>
                    {t("lf.all")}
                  </Link>
                </p>
              ) : labels ? (
                <nav aria-label={t("lf.f.label")} className="flex flex-wrap gap-2" data-filter="labels">
                  {[null, ...PROSPECT_LABELS.filter((l) => l !== "not_a_match" || label === l)].map((l) => {
                    const n = l ? labels[l] : stats ? Math.max(0, stats.total - (labels.not_a_match ?? 0)) : undefined;
                    const word = l ? t(`lf.label.${l}`) : t("lf.f.all");
                    return (
                      <Link key={l ?? "all"} href={labelHref(l)} aria-current={l === label ? "page" : undefined} className={`${pillLinkBase} ${l === label ? pillLinkInfo : pillLinkQuiet}`}>
                        {n !== undefined ? `${word} (${n})` : word}
                      </Link>
                    );
                  })}
                </nav>
              ) : (
                <nav aria-label={t("lf.f.label")} className="flex flex-wrap gap-2" data-filter="">
                  {[null, ...STATUS_FILTER].map((s) => {
                    const n = s ? count(s) : stats?.total;
                    const word = s ? t(`lf.status.${s}`) : t("lf.f.all");
                    return (
                      <Link key={s ?? "all"} href={href(s)} aria-current={s === status ? "page" : undefined} className={`${pillLinkBase} ${s === status ? pillLinkInfo : pillLinkQuiet}`}>
                        {n !== undefined ? `${word} (${n})` : word}
                      </Link>
                    );
                  })}
                </nav>
              )}
              {page === null ? (
                <p role="alert" className={alertBox}>
                  {t("lf.na")}
                </p>
              ) : shown === null || shown.items.length === 0 ? (
                gone ? null : <p className={mutedText}>{t(status || label ? "lf.none.filter" : "lf.none")}</p>
              ) : (
                <ProspectCards items={shown.items} words={w} base={base} canPractice={admin} canSearch={admin} practiceOpen={practiceOpen} labelFixture={finder.source !== "fixture"} langNames={langNames} actions={cardActions} jobs={jobs} />
              )}
              {hidden > 0 ? (
                <p className="m-0 flex flex-wrap items-center gap-x-3 text-sm text-muted" data-part="lf-hidden">
                  <span>{t("lf.hidden", { n: hidden })}</span>
                  <Link href={labelHref("not_a_match")} className="inline-flex min-h-11 items-center font-semibold text-brand-text underline">
                    {t("lf.hidden.show")}
                  </Link>
                </p>
              ) : null}
              {page?.nextCursor ? (
                <p className="m-0">
                  <Link href={`${base}/retailers?${new URLSearchParams({ ...(status ? { status } : {}), ...(label ? { label } : {}), cursor: page.nextCursor })}`} className={btnQuiet}>
                    {t("lf.more")}
                  </Link>
                </p>
              ) : null}
            </section>
          </div>
          {jobs ? (
            <p role="note" data-part="public-listings" className="m-0 flex items-start gap-3 rounded-xl border border-line bg-surface p-3.5 text-[15px]">
              <ShieldCheck aria-hidden="true" className="mt-0.5 size-5 shrink-0" />
              {t("jobs.trust.public")}
            </p>
          ) : null}
        </div>
      )}
    </main>
  );
}
