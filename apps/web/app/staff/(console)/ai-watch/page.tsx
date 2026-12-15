import type { Metadata } from "next";
import Link from "next/link";
import { redirect } from "next/navigation";

import { scInlineForm, scReasonMini } from "@/components/v2/app/staff/console-forms";
import { InlineScreen } from "@/components/v2/app/staff/PlainScreens";
import { Topbar } from "@/components/v2/app/staff/Topbar";
import { AI_LIMIT_OUTCOMES, AI_WATCH_FILTERS, type AiLimitOutcome, type AiWatchFilter, canSeeAiWatch, filterAiWatch, readAiWatch, sortAiWatch } from "@/lib/staff/ai-watch";
import { loadStaff } from "@/lib/staff/load";
import { TEXT } from "@/lib/staff/words";

import { aiLimitAction } from "../../ai-watch-actions";

export const metadata: Metadata = { title: "AI watch · Staff console · Stack19", robots: { index: false, follow: false, nocache: true } };
export const dynamic = "force-dynamic";

const rupees = (paise: number) => `₹${(paise / 100).toLocaleString("en-IN", { maximumFractionDigits: 2 })}`;
const FILTER_LABEL: Record<AiWatchFilter, string> = { all: "All", paused: "Paused now", near: "80% or more", payer: "Paying" };
const DONE: Record<AiLimitOutcome, { ok: boolean; text: string }> = {
  raised: { ok: true, text: "The day limit is set. The business can use the assistant again now, up to the new limit." },
  reset: { ok: true, text: "The business is back on its plan's own day limit." },
  invalid: { ok: false, text: "Something in the form is not right: a whole number of rupees from 0 to 500 (or empty for the plan's own), and a reason of 3 to 300 characters. Nothing changed." },
  not_allowed: { ok: false, text: "Your role cannot do that. Nothing changed." },
  not_found: { ok: false, text: "That business was not found. Nothing changed." },
  failed: { ok: false, text: "That did not go through. Nothing changed; try again in a minute." },
  signed_out: { ok: false, text: "You were signed out." },
};

/**
 * Staff console, "AI watch" (C1, 14 Dec 2026, with the payer pause): today's AI spend of each business against its day cap, paused ones first. A PAYING business that hit its cap is told "we have been told and will raise your
 * limit": raise it here (a day limit in rupees, with a reason; one audit row), or put it back on the plan's own. Owner and support. Plain server-action forms: no script on the page.
 */
export default async function AiWatchPage({ searchParams }: PageProps<"/staff/ai-watch">) {
  const state = await loadStaff();
  if (!state.ok) return null;
  const { overview, keep } = state.data;
  if (!canSeeAiWatch(overview.role)) return <InlineScreen title={TEXT.noAccessTitle} body={TEXT.noAccessBody} keep={keep} />;
  const got = await readAiWatch(overview.role);
  if (!got.ok && got.failure === "signed_out") redirect("/staff/signed-out");
  const q = await searchParams;
  const filter: AiWatchFilter = typeof q.filter === "string" && (AI_WATCH_FILTERS as readonly string[]).includes(q.filter) ? (q.filter as AiWatchFilter) : "all";
  const done = typeof q.done === "string" && (AI_LIMIT_OUTCOMES as readonly string[]).includes(q.done) ? DONE[q.done as AiLimitOutcome] : null;
  const role = new URLSearchParams(keep.replace(/^\?/, "")).get("role");
  const href = (f: AiWatchFilter) => `/staff/ai-watch?${new URLSearchParams({ ...(f !== "all" ? { filter: f } : {}), ...(role ? { role } : {}) }).toString()}`;
  return (
    <>
      <Topbar title="AI watch" envLabel={overview.environment.label} generatedAt={overview.generatedAt} />
      <div className="sc-analysis" data-part="ai-watch">
        {done ? (
          <p role="status" className="sc-card sc-pad" data-part="ai-watch-done">
            <span className={`sc-pill ${done.ok ? "ok" : "bad"}`}>{done.ok ? "Done" : "Not done"}</span> {done.text}
          </p>
        ) : null}
        {!got.ok ? (
          <InlineScreen title={TEXT.unavailableTitle} body={got.ref ? `${TEXT.unavailableBody} (${got.ref})` : TEXT.unavailableBody} keep={keep} />
        ) : (
          <section className="sc-card sc-pad" aria-label="Today's AI spend" data-part="ai-watch-list">
            <h2 className="sc-h2">Today&apos;s AI spend</h2>
            <p className="sc-note">Each business has a day cap for the assistant. A paying business that reaches it is told its balance is safe and that we will raise its limit: set a day limit here, with a reason. Empty puts it back on its plan&apos;s own.</p>
            <nav className="sc-chips" aria-label="Show">
              {AI_WATCH_FILTERS.map((f) => (
                <Link key={f} className="sc-chip" href={href(f)} aria-current={f === filter ? "true" : undefined} prefetch={false}>{FILTER_LABEL[f]}</Link>
              ))}
            </nav>
            {(() => {
              const shown = sortAiWatch(filterAiWatch(got.data, filter));
              if (shown.length === 0) return <p className="sc-mut sc-quiet">No businesses here.</p>;
              return (
                <ul className="sc-rows">
                  {shown.map((r) => (
                    <li key={r.tenantId} data-tenant={r.tenantId}>
                      <div>
                        <b>{r.name}</b> {r.paused ? <span className="sc-pill bad">Paused</span> : r.dayPercent >= 80 ? <span className="sc-pill warn">{r.dayPercent}%</span> : null} {r.payer ? <span className="sc-pill ok">Paying</span> : null}
                        <small className="sc-mut">
                          {rupees(r.daySpendPaise)} of {rupees(r.dayPausePaise)} today ({r.dayPercent}%){r.hasOverride ? " · own day limit set by staff" : " · the plan's day limit"}
                        </small>
                      </div>
                      <div className="sc-rowtags">
                        <form action={aiLimitAction.bind(null, r.tenantId)} className={scInlineForm}>
                          <input type="hidden" name="keep" value={keep} />
                          <input className={`sc-input ${scReasonMini}`} name="rupees" inputMode="numeric" pattern="[0-9]{1,3}" placeholder="₹ a day" aria-label={`Day limit in rupees for ${r.name} (empty: the plan's own)`} />
                          <input className={`sc-input ${scReasonMini}`} name="reason" required minLength={3} maxLength={300} placeholder="Reason" aria-label={`Reason to change the day limit of ${r.name}`} />
                          <button className="sc-btn" type="submit">Set limit</button>
                        </form>
                      </div>
                    </li>
                  ))}
                </ul>
              );
            })()}
          </section>
        )}
      </div>
    </>
  );
}
