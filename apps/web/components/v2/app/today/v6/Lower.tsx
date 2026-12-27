import Link from "next/link";

import { quietButton } from "@/components/v2/quiet-button";

import { Card, SectionHeading } from "../../Card";
import type { Say } from "../../words";
import type { ResultsStage, SourceCost } from "./results-data";

/** One visit of "Next visits": the day and the time in India, the name, a line under it, and whether it is booked or only asked for. */
export type VisitRow = { id: string; day: string; time: string; who: string; line: string | null; state: "booked" | "asked" };

/** "Next visits" (owner, 27 Dec 2026: the coming 7 days, asked for and booked; it was today's visits only, so the column stood empty): the day and the time on the left, the name in bold, the state in words. Drawn only when the visits could be read. */
export function VisitsCard({ rows, more = 0, calendarHref = null, t }: { rows: readonly VisitRow[]; more?: number; calendarHref?: string | null; t: Say }) {
  return (
    <Card data-part="next-visits" aria-labelledby="next-visits-h" title={t("tv6.vis.next")} headingId="next-visits-h">
      {rows.length === 0 ? (
        <p data-part="empty-note" className="m-0 text-sm text-muted">{t("tv6.vis.none7")}</p>
      ) : (
        <ul className="m-0 list-none p-0">
          {rows.map((r) => (
            <li key={r.id} data-state={r.state} className="flex gap-3 border-t border-line py-2.5 first:border-t-0">
              <span className="w-[76px] shrink-0">
                <span className="block text-[12.5px] text-muted">{r.day}</span>
                <span className="block font-display text-[15px] font-extrabold">{r.time}</span>
              </span>
              <div className="min-w-0 flex-1">
                <p className="font-bold [overflow-wrap:anywhere]">{r.who}</p>
                {r.line ? <p className="truncate text-[12.5px] text-muted">{r.line}</p> : null}
              </div>
              <span className={`self-start rounded-md px-2 py-0.5 text-xs font-semibold ${r.state === "booked" ? "bg-green-bg text-green-text" : "bg-amber-bg text-amber-text"}`}>{t(`tv6.vis.${r.state}`)}</span>
            </li>
          ))}
        </ul>
      )}
      {more > 0 ? <p className="m-0 mt-1 text-[12.5px] text-muted">{t("tv6.vis.more", { n: more })}</p> : null}
      {calendarHref ? (
        <Link href={calendarHref} prefetch={false} className={`mt-3 ${quietButton}`}>
          {t("today.visits.cal")}
        </Link>
      ) : null}
    </Card>
  );
}

/**
 * "This week's results" (the final design): the funnel (enquiries, called, visits booked, quotes sent, sales) as bars with the numbers on the right, and under it what a visit cost by source. A step that could not be read is left out; with nothing to show the card says so.
 * Each number appears once on the page.
 */
export function ResultsCard({ stages, costs, t, unread = false }: { stages: readonly ResultsStage[]; costs: readonly SourceCost[]; t: Say; /** the results could not be read */ unread?: boolean }) {
  return (
    <Card data-part="results" aria-labelledby="results-h" title={t("tv6.res.title")} headingId="results-h">
      <div data-part={stages.length === 0 ? "empty-note" : undefined}>
        {stages.length === 0 ? (
          <p className="text-sm text-muted">{unread ? t("tv6.unread") : t("tv6.res.none")}</p>
        ) : (
          <ul data-part="funnel" className="flex flex-col gap-[7px]">
            {stages.map((s) => (
              <li key={s.id} className="grid grid-cols-[92px_minmax(0,1fr)_40px] items-center gap-2 text-[12.5px]">
                <span className="truncate text-muted">{t(`tv6.res.${s.id}`)}</span>
                <span className="block h-5 overflow-hidden rounded-md bg-surface-2">
                  <span style={{ display: "block", height: "100%", width: `${s.width}%` }}>
                    <i data-bar={s.id} className={`block h-full rounded-md ${s.id === "won" ? "bg-gradient-to-r from-green-text/60 to-green-text" : "bg-gradient-to-r from-brand/50 to-brand"}`} />
                  </span>
                </span>
                <b className="text-right tabular-nums">{s.value}</b>
              </li>
            ))}
          </ul>
        )}
        {costs.length > 0 ? (
          <ul data-part="cost-per-visit" className="mt-3.5 flex flex-col gap-2 border-t border-line pt-3">
            {costs.map((c) => (
              <li key={c.name} className="grid grid-cols-[92px_minmax(0,1fr)_auto] items-center gap-2 text-[12.5px]">
                <span className="truncate text-muted">{c.name}</span>
                <span className="block h-1.5 overflow-hidden rounded-full bg-surface-2">
                  <span style={{ display: "block", height: "100%", width: `${c.width}%` }}>
                    <i className="block h-full rounded-full bg-brand" />
                  </span>
                </span>
                <b className="whitespace-nowrap text-xs">{t("tv6.res.per_visit", { amount: c.amountText })}</b>
              </li>
            ))}
          </ul>
        ) : null}
      </div>
    </Card>
  );
}
