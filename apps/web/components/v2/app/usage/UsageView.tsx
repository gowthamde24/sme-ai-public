import Link from "next/link";

import type { AiUsage } from "@/lib/api/ai-usage";
import type { UsageByEmployee } from "@/lib/api/usage-by-employee";

import { makeT, type Words } from "../words";
import { AiLimit } from "./AiLimit";

/**
 * The calls and minutes of each team member in the last 30 days, and the limit for help inside the app once it is near (from 80%). No money anywhere: a paying shop sees the same calls and minutes with the rupees on
 * Credits and billing. A free shop has no `people` while the API counts charged calls only (it would read "none"): the page leads to its calls (`callsHref`) instead. A read that failed is `null`: the calls say so in their place, the limit is left out. Server markup, no script.
 */
export function UsageView({ words, ai, people, lang = "en", callsHref }: { words?: Words; ai: AiUsage | null; people?: UsageByEmployee | null; lang?: string; callsHref?: string }) {
  const t = makeT(words);
  const callsAll = people ? people.employees.reduce((a, e) => a + e.calls, 0) : 0;
  const minutesAll = people ? Math.round(people.employees.reduce((a, e) => a + e.minutes, 0)) : 0;
  return (
    <div className="mt-6 flex max-w-[760px] flex-col gap-7" data-part="usage">
      <AiLimit ai={ai} words={words} lang={lang} />
      {people === undefined ? (callsHref ? <p className="m-0 text-base"><Link data-part="usage-calls" href={callsHref} prefetch={false} className="inline-flex min-h-11 items-center font-semibold text-brand-text underline underline-offset-4">{t("us.see_calls")}</Link></p> : null) : <section aria-labelledby="us-people">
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
        {people !== null ? <p className="m-0 mt-2 text-sm text-muted" data-part="usage-not-counted">{t("us.not_counted")}</p> : null}
      </section>}
    </div>
  );
}
