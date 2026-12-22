import type { AiUsage } from "@/lib/api/ai-usage";
import type { UsageByEmployee } from "@/lib/api/usage-by-employee";

import { makeT, type Words } from "../words";

const LOCALE: Record<string, string> = { en: "en-IN", te: "te-IN", hi: "hi-IN", kn: "kn-IN" };
/** A date in plain words in India time, in the person's language: "10 Dec, 12 am" (never "2026-12-10 0:00"). The minutes only when they are not zero. */
export function plainWhen(iso: string, lang: string = "en"): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "";
  const zone = "Asia/Kolkata";
  const minute = Number(new Intl.DateTimeFormat("en-GB", { timeZone: zone, minute: "numeric" }).format(d));
  return new Intl.DateTimeFormat(LOCALE[lang] ?? "en-IN", { timeZone: zone, day: "numeric", month: "short", hour: "numeric", ...(minute === 0 ? {} : { minute: "2-digit" }), hour12: true }).format(d);
}

/** A day in plain words in India time: "24 Dec" (the end of the allowance period: its hour says nothing to a shop). */
export function plainDay(iso: string, lang: string = "en"): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "";
  return new Intl.DateTimeFormat(LOCALE[lang] ?? "en-IN", { timeZone: "Asia/Kolkata", day: "numeric", month: "short" }).format(d);
}

/**
 * "Usage" (owner, 5 Dec 2026): what the AI has used today and this month, in plain words, and the calls and minutes of each team member in the last 30 days. No money anywhere (it must work under free early access, where nothing is
 * charged). A read that failed is `null` and says so in its own place. Server markup, no script.
 */
export function UsageView({ words, ai, people, lang = "en" }: { words?: Words; ai: AiUsage | null; people: UsageByEmployee | null; lang?: string }) {
  const t = makeT(words);
  // the allowance window does not follow the calendar month: "This period, until 24 Dec", and each percentage says WHICH limit it is of (app audit 22 Dec, item 16)
  const meter = (label: string, percent: number, when: string, pctKey: "us.pct.today" | "us.pct.period") => (
    <li key={label} className="flex items-baseline justify-between gap-3 border-t border-line px-4 py-3.5 first:border-t-0" data-part="usage-meter">
      <span className="min-w-0">
        <span className="block text-base font-semibold text-ink">{label}</span>
        <span className="block text-sm text-muted">{when}</span>
      </span>
      <span className="shrink-0 text-base font-bold text-ink">{t(pctKey, { n: percent })}</span>
    </li>
  );
  const callsAll = people ? people.employees.reduce((a, e) => a + e.calls, 0) : 0;
  const minutesAll = people ? Math.round(people.employees.reduce((a, e) => a + e.minutes, 0)) : 0;
  return (
    <div className="mt-6 flex max-w-[760px] flex-col gap-7" data-part="usage">
      <section aria-labelledby="us-ai">
        <p id="us-ai" role="heading" aria-level={2} className="m-0 mb-2 text-xs font-bold uppercase tracking-[0.07em] text-muted">{t("us.ai")}</p>
        {ai ? (
          <>
            <ul className="m-0 list-none rounded-xl border border-line bg-surface p-0">
              {meter(t("us.today"), ai.today_percent, t("us.resets", { when: plainWhen(ai.resets_at_today, lang) }), "us.pct.today")}
              {meter(t("us.period"), ai.month_percent, t("us.until", { when: plainDay(ai.resets_at_month, lang) }), "us.pct.period")}
            </ul>
            <p className="m-0 mt-2 text-sm text-muted" data-part="usage-state" data-state={ai.state}>{t(`us.state.${ai.state}`)}</p>
          </>
        ) : (
          <p className="m-0 text-base text-muted">{t("us.unread")}</p>
        )}
      </section>
      <section aria-labelledby="us-people">
        <p id="us-people" role="heading" aria-level={2} className="m-0 mb-2 text-xs font-bold uppercase tracking-[0.07em] text-muted">{t("us.people")}</p>
        {people === null ? (
          <p className="m-0 text-base text-muted">{t("us.unread")}</p>
        ) : people.employees.length === 0 || callsAll === 0 ? (
          <p className="m-0 text-base text-muted" data-part="usage-none">{t("us.none")}</p>
        ) : (
          <>
            <ul className="m-0 list-none rounded-xl border border-line bg-surface p-0">
              {people.employees.map((e) => (
                <li key={e.employeeId} className="flex items-baseline justify-between gap-3 border-t border-line px-4 py-3.5 first:border-t-0" data-part="usage-person">
                  <span className="min-w-0 text-base font-semibold text-ink">
                    {e.name}
                    {e.isDefault ? <span data-part="usage-main" className="ml-2 rounded border border-line px-1.5 py-0.5 align-[1px] text-xs font-semibold text-muted">{t("us.default")}</span> : null}
                  </span>
                  <span className="shrink-0 text-sm text-muted">{t("us.row", { calls: e.calls, minutes: Math.round(e.minutes) })}</span>
                </li>
              ))}
            </ul>
            <p className="m-0 mt-2 text-sm font-semibold text-ink" data-part="usage-total">{t("us.total", { calls: callsAll, minutes: minutesAll })}</p>
          </>
        )}
      </section>
    </div>
  );
}
