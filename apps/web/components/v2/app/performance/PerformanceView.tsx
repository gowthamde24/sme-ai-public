import { ChevronDown, Lightbulb } from "lucide-react";
import Link from "next/link";
import type { ReactNode } from "react";

import type { MoreRead } from "@/app/app/tenants/[tenantId]/performance/more-data";
import type { Performance, PerformanceDays } from "@/lib/api/performance";
import { PERFORMANCE_DAYS } from "@/lib/api/performance";
import { formatRupeesShort } from "@/lib/money";
import { heatLevel, runningTotal } from "@/lib/reports-v6/chart-math";
import type { Period } from "@/lib/reports-v6/period";
import { costResults, missingCosts } from "@/lib/reports-v6/results";
import { change, HEAT_FIRST_HOUR, HEAT_HOURS } from "@/lib/reports-v6/series";

import { Card, cardBox } from "../Card";
import { weekdayWord } from "../date-words";
import { LinkTabs } from "../ds/LinkTabs";
import { PageHeader } from "../ds/PageHeader";
import { EnquiryChart, PrintButton, SalesChart } from "../report-v6/Lazy";
import { quietButton } from "@/components/v2/quiet-button";
import { pageMain } from "../ui";
import { dayShort } from "../visits/dates";
import { makeT, type Say, type Words } from "../words";

const num = (n: number): string => n.toLocaleString("en-IN");
const pct = (r: number): string => `${Math.round(r * 100)}%`;
const hourWord = (h: number): string => `${h % 12 === 0 ? 12 : h % 12} ${h >= 12 ? "pm" : "am"}`;

/** `?days=` and `?test=1` kept in every link of the page, so changing one choice never loses the other. */
export const performanceHref = (base: string, days: PerformanceDays, test: boolean): string => `${base}/performance${days === 30 && !test ? "" : `?${[days === 30 ? "" : `days=${days}`, test ? "test=1" : ""].filter(Boolean).join("&")}`}`;

/** A time the API gave in whole seconds, said the short way: "12 s", "3 min", "2 h"; one of a unit has its own word ("1 గంట", not "1 గంటలు"). */
export function speedText(seconds: number, t: Say): string {
  const [unit, n] = seconds < 60 ? (["s", Math.round(seconds)] as const) : seconds < 3600 ? (["min", Math.round(seconds / 60)] as const) : (["h", Math.round((seconds / 3600) * 10) / 10] as const);
  return n === 1 ? t(`perf.unit.${unit}.one`) : t(`perf.unit.${unit}`, { n });
}

type Tile = { id: string; label: string; value: string | null; sub?: string };
/** One number with its name and what it counts. A value that could not be read says so, it is never a made-up 0. A long sum (₹12,40,000) is smaller on a phone, so it stays in its box. */
function Stat({ tile, na, big = false }: { tile: Tile; na: string; big?: boolean }) {
  return (
    <li data-stat={tile.id} className={`${cardBox} flex flex-col gap-1`}>
      <p className={`m-0 break-words ${big ? "text-[15px] font-semibold text-ink" : "text-sm text-muted"}`}>{tile.label}</p>
      <p className={`m-0 font-display font-bold leading-tight tracking-tight tabular-nums text-ink ${big && (tile.value ?? "").length > 8 ? "text-lg sm:text-2xl" : "text-2xl"}`}>{tile.value ?? "–"}</p>
      {tile.value === null || tile.sub ? <p className="m-0 text-sm text-muted">{tile.value === null ? na : tile.sub}</p> : null}
    </li>
  );
}

/** Plain bars with their numbers, the longest one full. */
function Bars({ rows }: { rows: readonly { key: string; label: string; n: number }[] }) {
  const peak = Math.max(...rows.map((r) => r.n), 1);
  return (
    <ol className="m-0 flex list-none flex-col gap-2.5 p-0">
      {rows.map((r) => (
        <li key={r.key} data-row={r.key} className="grid grid-cols-[minmax(0,8.5rem)_minmax(0,1fr)_auto] items-center gap-x-3 text-[15px]">
          <span className="break-words text-ink">{r.label}</span>
          <span className="block h-3 rounded-[4px] bg-surface-2" aria-hidden="true">
            {/* the size is a number from the data: it sits on a bare element, the look on its child (an element never carries both, scripts/lib source check) */}
            <span style={{ display: "block", height: "100%", width: `${r.n === 0 ? 0 : Math.max(1, Math.round((r.n / peak) * 100))}%` }}>
              <span className="block size-full rounded-[4px] bg-brand" />
            </span>
          </span>
          <b className="min-w-8 text-right font-bold text-ink">{num(r.n)}</b>
        </li>
      ))}
    </ol>
  );
}

const Swatch = ({ look, children }: { look: string; children: ReactNode }) => (
  <span className="inline-flex items-center gap-1.5">
    <span aria-hidden="true" className={`block size-3 rounded-[2px] ${look}`} />
    {children}
  </span>
);

export type PerformanceViewProps = {
  words: Words;
  lang: string;
  base: string;
  businessName: string;
  help?: ReactNode;
  /** The calls (null = could not be read). */
  data: Performance | null;
  /** The visits, sales, sources and quotes: the Owner's and the Admins' (null = this person is not shown them, or they could not be read). */
  more: MoreRead | null;
  /** This person is shown `more` (Owner, Admin): when it is null, it could not be read. */
  full: boolean;
  /** The same days for `more`. */
  period: Period;
  sourceNames: Readonly<Record<string, string>>;
  days: PerformanceDays;
  test: boolean;
  /** The business type's own reports, the last part of "See more". */
  packReports?: ReactNode;
};

/**
 * Performance (owner, 23 Dec 2026): one page. First four plain numbers for the chosen days: people who asked, calls answered, visits booked, sales from visits. Everything else is under "See more", each number with what it counts in words.
 * TWO KINDS OF CALL NUMBERS come from the API and are never given one name: `calls` counts every call of the days; `funnel` counts only the people who first came in these days and what happened with them. "People who asked" is one number everywhere: those who contacted the shop, without junk and added lists (`series.enquiries`). The API's own count of every new lead (`funnel.received`) is called "All new leads".
 * A number with nothing under it is not drawn; a shop with nothing at all gets one sentence. Server markup; only the two line charts and the PDF button are a lazy script.
 */
export function PerformanceView({ words, lang, base, businessName, help = null, data, more, full, period, sourceNames, days, test, packReports = null }: PerformanceViewProps) {
  const t = makeT(words);
  const na = t("rv6.na");
  // a real button, never underlined text (owner, 28 Dec 2026: "real buttons everywhere")
  const link = quietButton;
  const series = more?.series ?? null;
  const visits = series?.visits ?? null;
  const sales = series?.sales ?? null;
  const arrivals = series?.enquiries ?? null;
  const received = data?.funnel.received ?? null;

  const top = (
    <>
      <PageHeader title={t("perf.title")} sub={t("rv6.sub2", { business: businessName })} right={help} />
      <LinkTabs label={t("perf.days.label")} part="perf-days" tabs={PERFORMANCE_DAYS.map((d) => ({ key: String(d), label: t(`perf.days.${d}`), href: performanceHref(base, d, test), current: d === days }))} />
    </>
  );
  if (data === null && more === null)
    return (
      <main className={pageMain} lang={lang} data-screen="performance">
        {top}
        <p role="status" data-part="perf-na" className={`${cardBox} m-0 mt-4 text-[15px] text-muted`}>
          {t("perf.na")}
        </p>
      </main>
    );

  const first4: Tile[] = [
    // (someone who is not shown the leads' sources, or a read that failed: the API's count of all new leads, by its own name)
    arrivals || received === null
      ? { id: "asked", label: t("perf.q.asked"), value: arrivals ? `${num(arrivals.total)}${series?.capped ? "+" : ""}` : null, sub: t(series?.capped ? "rv6.capped" : "perf.q.asked.sub") }
      : { id: "all", label: t("perf.n.all"), value: num(received), sub: t("perf.n.all.sub") },
    { id: "answered", label: t("perf.q.calls"), value: data ? num(data.calls.answered) : null, sub: t("perf.q.calls.sub") },
    ...(more
      ? [
          { id: "visits", label: t("rv6.kpi.visits"), value: visits ? num(visits.total) : null, sub: t("perf.q.visits.sub") },
          { id: "sales", label: t("rv6.kpi.sales"), value: sales ? formatRupeesShort(sales.total) : null, sub: sales && sales.missing > 0 ? t("perf.q.sales.missing", { n: sales.missing }) : t("perf.q.sales.sub") },
        ]
      : []),
  ];
  // nothing at all, and we know it: a part that could not be read is not "nothing"
  const quiet = data !== null && data.calls.total === 0 && received === 0 && (!full || (arrivals?.total === 0 && visits?.total === 0 && sales?.total === 0 && sales.missing === 0 && more?.quotes === 0));

  // ---- See more
  const c = data?.calls;
  const bought = visits?.bought.length ?? 0;
  const tiles: Tile[] = [
    ...(c && c.answerRate !== null ? [{ id: "picked", label: t("perf.m.picked"), value: pct(c.answerRate), sub: t("perf.m.picked.sub") }] : []),
    ...(c && c.answered > 0 ? [{ id: "interested", label: t("perf.m.interested"), value: num(c.qualified), sub: t("perf.m.interested.sub") }] : []),
    ...(c && c.callbacks > 0 ? [{ id: "later", label: t("perf.m.later"), value: num(c.callbacks), sub: t("perf.m.later.sub") }] : []),
    ...(data && data.neverReached > 0 ? [{ id: "unreached", label: t("perf.m.unreached"), value: num(data.neverReached), sub: t("perf.m.unreached.sub", { n: data.attemptLimit }) }] : []),
    ...(data && data.speedToFirstCallS !== null ? [{ id: "fast", label: t("perf.m.fast"), value: speedText(data.speedToFirstCallS, t), sub: t("perf.m.fast.sub") }] : []),
    ...(data && data.avgAttemptsToReach !== null && data.avgAttemptsToReach > 0 ? [{ id: "tries", label: t("perf.m.tries"), value: String(Math.round(data.avgAttemptsToReach * 10) / 10), sub: t("perf.m.tries.sub") }] : []),
    ...(more && more.quotes ? [{ id: "quotes", label: t("rv6.tile.quotes"), value: num(more.quotes) }] : []),
    ...(bought > 0 ? [{ id: "bought", label: t("perf.m.bought"), value: num(bought), sub: t("perf.m.bought.sub") }] : []),
  ];
  const f = data?.funnel;
  const newLeads = f && f.received > 0 ? [
    { key: "received", label: t("perf.n.all"), n: f.received },
    { key: "dialed", label: t("perf.n.called"), n: f.dialed },
    { key: "answered", label: t("perf.n.spoke"), n: f.answered },
    { key: "qualified", label: t("perf.n.interested"), n: f.qualified },
    { key: "visit_booked", label: t("perf.n.visit"), n: f.visitBooked },
  ] : null;
  const labels = period.days.map((d) => ({ axis: String(Number(d.slice(8))), full: dayShort(d, lang) }));
  const sofar = t("rv6.today.sofar"); // the last day of every period here is today
  const name = (s: string): string => sourceNames[s] ?? (s === "other" ? t("rv6.src.other") : s.replace(/_/g, " "));
  const from = arrivals?.sources ?? [];
  const costs = more ? costResults(more.sources) : [];
  const noCost = more ? missingCosts(more.sources) : false;
  const heat = series?.heat && series.heat.total >= 5 ? series.heat : null;
  const before = [
    ...(arrivals && !series?.beforeCut && arrivals.previous > 0 ? [{ id: "asked", label: t("perf.q.asked"), diff: change(arrivals.total, arrivals.previous), money: false }] : []),
    ...(visits && visits.previous > 0 ? [{ id: "visits", label: t("rv6.kpi.visits"), diff: change(visits.total, visits.previous), money: false }] : []),
    ...(sales && sales.previous > 0 && sales.missing === 0 && sales.missingBefore === 0 ? [{ id: "sales", label: t("rv6.kpi.sales"), diff: change(sales.total, sales.previous), money: true }] : []),
  ];
  const shortDay = (iso: string): string => new Intl.DateTimeFormat(`${lang}-IN`, { timeZone: "UTC", day: "numeric", month: "short" }).format(new Date(`${iso}T00:00:00Z`));
  const byDay = data && data.calls.total > 0 ? data.byDay : [];
  const topCalls = Math.max(...byDay.map((d) => d.calls), 1);
  const edges = byDay.length > 0 ? [byDay[0], byDay[Math.floor(byDay.length / 2)], byDay[byDay.length - 1]] : [];
  const note = "m-0 mb-3 text-sm text-muted";
  const perDay = arrivals && visits && arrivals.total + visits.total > 0 ? { asked: arrivals.perDay, visits: visits.perDay } : null;

  const all = (
    <>
      {tiles.length > 0 ? (
        <ul data-part="perf-tiles" className="m-0 grid list-none grid-cols-2 gap-3 p-0 lg:grid-cols-4">
          {tiles.map((x) => (
            <Stat key={x.id} tile={x} na={na} />
          ))}
        </ul>
      ) : null}
      {newLeads ? (
        <Card aria-labelledby="perf-fn" headingId="perf-fn" title={t("perf.n.title")} data-part="perf-funnel">
          <p className={note}>{t("perf.n.sub")}</p>
          <Bars rows={newLeads} />
        </Card>
      ) : null}
      {byDay.length > 0 ? (
        <Card aria-labelledby="perf-day" headingId="perf-day" title={t("perf.chart.title")} data-part="perf-days-chart">
          <p className="m-0 mb-2 flex flex-wrap gap-x-4 text-sm text-muted">
            <Swatch look="bg-edge">{t("perf.chart.calls")}</Swatch>
            <Swatch look="bg-brand">{t("perf.chart.answered")}</Swatch>
          </p>
          <ol className="m-0 flex h-40 list-none items-end gap-px border-b border-line p-0" data-part="perf-bars">
            {byDay.map((d) => {
              const label = t("perf.d.calls", { day: shortDay(d.day), calls: d.calls, answered: d.answered });
              return (
                <li key={d.day} data-day={d.day} title={label} aria-label={label} className="flex h-full min-w-0 flex-1 items-end justify-center gap-px">
                  <span style={{ display: "block", width: "50%", height: `${d.calls === 0 ? 0 : Math.max(2, Math.round((d.calls / topCalls) * 100))}%` }}>
                    <span className="block size-full rounded-t-[2px] bg-edge" />
                  </span>
                  <span style={{ display: "block", width: "50%", height: `${d.answered === 0 ? 0 : Math.max(2, Math.round((d.answered / topCalls) * 100))}%` }}>
                    <span className="block size-full rounded-t-[2px] bg-brand" />
                  </span>
                </li>
              );
            })}
          </ol>
          <p className="m-0 mt-1 flex justify-between text-sm text-muted" aria-hidden="true">
            {edges.map((d, i) => (
              <span key={i}>{shortDay(d.day)}</span>
            ))}
          </p>
        </Card>
      ) : null}
      {perDay ? (
        <Card aria-labelledby="perf-pd" headingId="perf-pd" title={t("perf.d.title")} data-part="chart">
          <p className={note}>{t("perf.d.sub")}</p>
          {series?.capped ? <p className={note}>{t("rv6.capped")}</p> : null}
          <p className="m-0 mb-1.5 flex flex-wrap gap-x-4 text-sm text-muted">
            <Swatch look="bg-ink">{t("perf.q.asked")}</Swatch>
            <Swatch look="bg-[var(--k-visit)]">{t("rv6.kpi.visits")}</Swatch>
          </p>
          <EnquiryChart
            labels={labels}
            enquiries={perDay.asked}
            visits={perDay.visits}
            partial={sofar}
            summary={t("perf.d.title")}
            tips={labels.map((l, i) => ({ title: i === labels.length - 1 ? `${l.full} · ${sofar}` : l.full, enquiries: t("perf.d.tip", { n: perDay.asked[i] }), visits: t("rv6.tip.vis", { n: perDay.visits[i] }) }))}
          />
          {/* sr-only on a <table> itself is ignored by the browser (a table keeps its height): it made the page 829 px longer (owner, 24 Dec 2026); the wrapper is what hides it */}
          <div className="sr-only">
            <table>
              <caption>{t("perf.d.title")}</caption>
              <thead>
                <tr>
                  <th scope="col">{t("rv6.chart.day")}</th>
                  <th scope="col">{t("perf.q.asked")}</th>
                  <th scope="col">{t("rv6.kpi.visits")}</th>
                </tr>
              </thead>
              <tbody>
                {period.days.map((d, i) => (
                  <tr key={d}>
                    <th scope="row">{labels[i].full}</th>
                    <td>{perDay.asked[i]}</td>
                    <td>{perDay.visits[i]}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      ) : null}
      {from.length > 0 || costs.length > 0 || noCost ? (
        <Card aria-labelledby="perf-src" headingId="perf-src" title={t("perf.s.title")} data-part="sources">
          {from.length > 0 && series?.capped ? <p className={note}>{t("rv6.capped")}</p> : null}
          {from.length > 0 ? <Bars rows={from.map((x) => ({ key: x.source, label: name(x.source), n: x.count }))} /> : null}
          {costs.length > 0 ? (
            <>
              <h3 className="m-0 mt-4 border-t border-line pt-3 text-[15px] font-bold text-ink">{t("perf.s.cost")}</h3>
              <ul className="m-0 mt-2 flex list-none flex-col gap-1.5 p-0 text-[15px]" data-part="cost-per-visit">
                {costs.map((x) => (
                  <li key={x.source} className="flex justify-between gap-3">
                    <span className="min-w-0 break-words text-muted">{name(x.source)}</span>
                    <b>{x.paise === 0 ? t("rv6.src.free") : t("rv6.src.perVisit", { amount: formatRupeesShort(x.paise) })}</b>
                  </li>
                ))}
              </ul>
            </>
          ) : null}
          {noCost ? (
            <p className="m-0 mt-3 text-sm text-muted" data-part="cost-missing">
              {t("rv6.src.addCost")}{" "}
              <Link href={`${base}/lead-sources`} prefetch={false} className={link}>
                {t("rv6.src.addCostLink")}
              </Link>
            </p>
          ) : null}
        </Card>
      ) : null}
      {before.length > 0 ? (
        <Card aria-labelledby="perf-cmp" headingId="perf-cmp" title={t("perf.c.title", { n: days })} data-part="compare">
          <ul className="m-0 flex list-none flex-col gap-2 p-0 text-[15px]">
            {before.map((x) => (
              <li key={x.id} data-row={x.id} className="flex flex-wrap justify-between gap-x-3">
                <span className="text-ink">{x.label}</span>
                <b className="text-ink">{x.diff.dir === "same" ? t("perf.c.same") : t(x.diff.dir === "up" ? "perf.c.more" : x.money ? "perf.c.less" : "perf.c.fewer", { n: x.money ? formatRupeesShort(x.diff.diff) : num(x.diff.diff) })}</b>
              </li>
            ))}
          </ul>
        </Card>
      ) : null}
      {heat ? (
        <Card aria-labelledby="perf-heat" headingId="perf-heat" title={t("rv6.heat.title")} data-part="heatmap">
          <p className={note}>{t("rv6.heat.sub")}</p>
          <div role="img" aria-label={t("rv6.heat.title")} className="flex max-w-xl flex-col gap-1">
            {heat.grid.map((row, wd) => (
              <div key={wd} className="grid grid-cols-[34px_repeat(12,minmax(0,1fr))] items-center gap-1">
                <span className="text-[11.5px] text-muted">{weekdayWord(lang, wd, "short")}</span>
                {row.map((n, h) => (
                  <i key={h} data-l={heatLevel(n, heat.max)} title={`${weekdayWord(lang, wd)} ${hourWord(HEAT_FIRST_HOUR + h)}: ${n}`} className="ds-heat block h-5 rounded-[5px]" />
                ))}
              </div>
            ))}
            <div className="grid grid-cols-[34px_repeat(12,minmax(0,1fr))] gap-1" aria-hidden="true">
              <span />
              {Array.from({ length: HEAT_HOURS }, (_, h) => (
                <em key={h} className="text-center text-[10.5px] not-italic text-muted">
                  {(HEAT_FIRST_HOUR + h) % 12 || 12}
                </em>
              ))}
            </div>
          </div>
          <p className="m-0 mt-2 text-sm text-muted">{t(series?.heatCut ? "rv6.heat.from" : "perf.heat.from", { n: heat.total })}</p>
          {heat.busiest ? (
            <p className="m-0 mt-2.5 flex items-start gap-2.5 rounded-xl bg-brand-bg px-3 py-2.5 text-[15px] leading-[1.45]" data-part="heat-tip">
              <Lightbulb aria-hidden="true" className="mt-0.5 size-4 shrink-0 text-brand-text" />
              <span>{t("rv6.heat.tip", { day: weekdayWord(lang, heat.busiest.weekday), from: hourWord(heat.busiest.fromHour), to: hourWord(heat.busiest.toHour) })}</span>
            </p>
          ) : null}
        </Card>
      ) : null}
      {sales && sales.total > 0 ? (
        <Card aria-labelledby="perf-sales" headingId="perf-sales" title={t("rv6.sales.title")} data-part="sales">
          <p className={note}>{t("perf.sales.sub")}</p>
          <SalesChart labels={labels} totals={runningTotal(sales.perDay)} partial={sofar} summary={t("rv6.sales.summary", { amount: formatRupeesShort(sales.total) })} />
        </Card>
      ) : null}
      {packReports}
      {more ? (
        <p className="m-0">
          <Link href={`${base}/outreach`} prefetch={false} className={link}>
            {t("rv6.link.campaigns")}
          </Link>
        </p>
      ) : null}
    </>
  );
  const anyMore = !quiet || packReports !== null;

  return (
    <main className={pageMain} lang={lang} data-screen="performance">
      {top}
      <div className="mt-3 flex flex-wrap items-center justify-between gap-x-6 gap-y-2 print:hidden">
        <p data-part="perf-test" className="m-0 text-[15px] text-muted">
          {test ? t("perf.test.on") : t("perf.test.off")}{" "}
          <Link href={performanceHref(base, days, !test)} prefetch={false} className={link}>
            {test ? t("perf.test.on.go") : t("perf.test.off.go")}
          </Link>
        </p>
        {quiet ? null : <PrintButton label={t("rv6.pdf")} className="inline-flex min-h-11 items-center rounded-md border border-edge px-[18px] text-[15px] font-semibold text-ink hover:bg-surface-2" />}
      </div>
      {more?.mock ? (
        <p role="note" className="m-0 mt-3 text-sm text-muted">
          {t("rv6.mock")}
        </p>
      ) : null}
      {quiet ? (
        <p role="status" data-part="perf-none" className={`${cardBox} m-0 mt-4 text-[17px] text-ink`}>
          {t("perf.q.none", { n: days })}
        </p>
      ) : (
        <ul data-part="perf-first" className={`m-0 mt-4 grid list-none grid-cols-2 gap-3 p-0 ${more ? "lg:grid-cols-4" : ""}`}>
          {first4.map((x) => (
            <Stat key={x.id} tile={x} na={na} big />
          ))}
        </ul>
      )}
      {anyMore ? (
        <details data-part="perf-more" data-print-open="" className="group mt-5 border-t border-line pt-1">
          <summary className="flex min-h-11 cursor-pointer list-none items-center gap-2 text-base font-semibold text-ink [&::-webkit-details-marker]:hidden">
            {t("perf.more")}
            <ChevronDown aria-hidden="true" className="size-5 shrink-0 transition-transform group-open:rotate-180 motion-reduce:transition-none" />
          </summary>
          <div className="mt-3 flex flex-col gap-4">{quiet ? packReports : all}</div>
        </details>
      ) : null}
    </main>
  );
}
