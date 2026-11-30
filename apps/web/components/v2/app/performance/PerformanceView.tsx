import Link from "next/link";

import type { Performance, PerformanceDays } from "@/lib/api/performance";
import { PERFORMANCE_DAYS } from "@/lib/api/performance";

import { Card, cardBox } from "../Card";
import { PageTop } from "../parts";
import { pageMain } from "../ui";
import { makeT, type Say, type Words } from "../words";
import { LinkTabs } from "../ds/LinkTabs";

const num = (n: number): string => n.toLocaleString("en-IN");
const DASH = "-";

/** `?days=` and `?test=1` kept in every link of the page, so changing one choice never loses the other. */
export const performanceHref = (base: string, days: PerformanceDays, test: boolean): string => `${base}/performance${days === 30 && !test ? "" : `?${[days === 30 ? "" : `days=${days}`, test ? "test=1" : ""].filter(Boolean).join("&")}`}`;

/** A time the API gave in whole seconds, said the short way: "12 s", "3 min", "2 h". Null (nothing was dialed) is "-". */
export function speedText(seconds: number | null, t: Say): string {
  if (seconds === null) return DASH;
  if (seconds < 60) return t("perf.unit.s", { n: Math.round(seconds) });
  if (seconds < 3600) return t("perf.unit.min", { n: Math.round(seconds / 60) });
  return t("perf.unit.h", { n: Math.round((seconds / 3600) * 10) / 10 });
}
const pct = (r: number | null): string => (r === null ? DASH : `${Math.round(r * 100)}%`);

function Stat({ part, label, value, sub }: { part: string; label: string; value: string; sub: string }) {
  return (
    <div data-part={part} className={`${cardBox} flex flex-col gap-1`}>
      <p className="m-0 text-sm text-muted">{label}</p>
      <p className="m-0 font-display text-[32px] font-bold leading-none tracking-tight text-ink">{value}</p>
      <p className="m-0 text-sm text-muted">{sub}</p>
    </div>
  );
}

/**
 * Performance (IA step 2, owner request): what came of the calls. Cards (leads, answered and the answer rate, qualified %, never reached, callbacks, speed to the first call, tries to reach), the funnel as plain bars with their numbers, calls and answered for each day, and the 7 / 30 / 90 days
 * choice as real links. Every number is the API's; one with nothing under it is "-" (never 0, never made up). Server markup and CSS only: no chart library, no script.
 */
export function PerformanceView({ words, lang, base, data, days, test }: { words: Words; lang: string; base: string; data: Performance | null; days: PerformanceDays; test: boolean }) {
  const t = makeT(words);
  const link = "inline-flex min-h-11 items-center font-semibold text-brand-text underline underline-offset-4";
  const top = <PageTop title={t("perf.title")} sub={t("perf.sub")} />;
  const periods = <LinkTabs label={t("perf.days.label")} part="perf-days" tabs={PERFORMANCE_DAYS.map((d) => ({ key: String(d), label: t(`perf.days.${d}`), href: performanceHref(base, d, test), current: d === days }))} />;
  const testLine = (
    <p data-part="perf-test" className="m-0 mt-3 text-[15px] text-muted">
      {test ? t("perf.test.on") : t("perf.test.off")}{" "}
      <Link href={performanceHref(base, days, !test)} prefetch={false} className={link}>
        {test ? t("perf.test.on.go") : t("perf.test.off.go")}
      </Link>
    </p>
  );
  if (data === null)
    return (
      <main className={pageMain} lang={lang} data-screen="performance">
        {top}
        {periods}
        <p role="status" data-part="perf-na" className={`${cardBox} m-0 mt-4 text-[15px] text-muted`}>
          {t("perf.na")}
        </p>
      </main>
    );
  const f = data.funnel;
  const peak = Math.max(f.received, f.dialed, f.answered, f.qualified, f.visitBooked, 1);
  const steps = [
    { key: "received", label: t("perf.funnel.received"), n: f.received },
    { key: "dialed", label: t("perf.funnel.dialed"), n: f.dialed },
    { key: "answered", label: t("perf.funnel.answered"), n: f.answered },
    { key: "qualified", label: t("perf.funnel.qualified"), n: f.qualified },
    { key: "visit_booked", label: t("perf.funnel.visit_booked"), n: f.visitBooked },
  ];
  const noCalls = data.calls.total === 0 && f.received === 0;
  const topCalls = Math.max(...data.byDay.map((d) => d.calls), 1);
  const dayName = (iso: string): string => new Intl.DateTimeFormat(`${lang}-IN`, { timeZone: "UTC", day: "numeric", month: "short" }).format(new Date(`${iso}T00:00:00Z`));
  const first = data.byDay[0];
  const mid = data.byDay[Math.floor(data.byDay.length / 2)];
  const last = data.byDay[data.byDay.length - 1];
  return (
    <main className={pageMain} lang={lang} data-screen="performance">
      {top}
      {periods}
      {testLine}
      {noCalls ? (
        <p role="status" data-part="perf-none" className={`${cardBox} m-0 mt-4 flex flex-col gap-1`}>
          <b className="font-display text-lg font-semibold text-ink">{t("perf.none")}</b>
          <span className="text-[15px] text-muted">{t("perf.none.text")}</span>
        </p>
      ) : null}
      <div data-part="perf-cards" className="mt-4 grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Stat part="perf-leads" label={t("perf.card.leads")} value={num(f.received)} sub={t("perf.card.leads.sub")} />
        <Stat part="perf-answered" label={t("perf.card.answered")} value={num(data.calls.answered)} sub={t("perf.card.answered.sub", { p: pct(data.calls.answerRate) })} />
        <Stat part="perf-qualified" label={t("perf.card.qualified")} value={pct(data.calls.qualifiedRate)} sub={t("perf.card.qualified.sub", { n: num(data.calls.qualified) })} />
        <Stat part="perf-never" label={t("perf.card.never")} value={num(data.neverReached)} sub={t("perf.card.never.sub", { n: data.attemptLimit })} />
        <Stat part="perf-callbacks" label={t("perf.card.callbacks")} value={num(data.calls.callbacks)} sub={t("perf.card.callbacks.sub")} />
        <Stat part="perf-speed" label={t("perf.card.speed")} value={speedText(data.speedToFirstCallS, t)} sub={t("perf.card.speed.sub")} />
        <Stat part="perf-attempts" label={t("perf.card.attempts")} value={data.avgAttemptsToReach === null ? DASH : String(Math.round(data.avgAttemptsToReach * 10) / 10)} sub={t("perf.card.attempts.sub")} />
      </div>

      <div className="mt-4 flex flex-col gap-4">
        <Card aria-labelledby="perf-fn" headingId="perf-fn" title={t("perf.funnel.title")} data-part="perf-funnel">
          <ol className="m-0 flex list-none flex-col gap-2.5 p-0">
            {steps.map((s) => (
              <li key={s.key} data-step={s.key} className="grid grid-cols-[minmax(0,8.5rem)_minmax(0,1fr)_auto] items-center gap-x-3 text-[15px]">
                <span className="text-ink">{s.label}</span>
                <span className="block h-3 rounded-[4px] bg-surface-2" aria-hidden="true">
                  {/* the size is a number from the data: it sits on a bare element, the look on its child (an element never carries both, scripts/lib source check) */}
                  <span style={{ display: "block", height: "100%", width: `${s.n === 0 ? 0 : Math.max(1, Math.round((s.n / peak) * 100))}%` }}>
                    <span className="block size-full rounded-[4px] bg-brand" />
                  </span>
                </span>
                <b className="min-w-8 text-right font-bold text-ink">{num(s.n)}</b>
              </li>
            ))}
          </ol>
        </Card>

        <Card aria-labelledby="perf-day" headingId="perf-day" title={t("perf.chart.title")} data-part="perf-days-chart">
          <p className="m-0 mb-2 flex flex-wrap gap-x-4 text-sm text-muted">
            <span className="inline-flex items-center gap-1.5">
              <span aria-hidden="true" className="block size-3 rounded-[2px] bg-edge" />
              {t("perf.chart.calls")}
            </span>
            <span className="inline-flex items-center gap-1.5">
              <span aria-hidden="true" className="block size-3 rounded-[2px] bg-brand" />
              {t("perf.chart.answered")}
            </span>
          </p>
          <ol className="m-0 flex h-40 list-none items-end gap-px border-b border-line p-0" data-part="perf-bars">
            {data.byDay.map((d) => {
              const label = t("perf.chart.day", { day: dayName(d.day), calls: d.calls, answered: d.answered });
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
          {first && mid && last ? (
            <p className="m-0 mt-1 flex justify-between text-sm text-muted" aria-hidden="true">
              <span>{dayName(first.day)}</span>
              <span>{dayName(mid.day)}</span>
              <span>{dayName(last.day)}</span>
            </p>
          ) : null}
        </Card>
      </div>
    </main>
  );
}
