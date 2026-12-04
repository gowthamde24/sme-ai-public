import Link from "next/link";
import type { ReactNode } from "react";

import { type Arrival, type CallState, type Page, type Queued, type SourceKey, type SourceSummary, type Summary } from "@/lib/instant-leads/types";

import { alertBox, inlineLink, link, mutedText, noteBox, pill, pillAmber, pillBrand, pillNeutral, surfaceFlat, warnBox } from "../ui";
import { indiaClock, indiaDay } from "../today/time";
import { dayShort } from "../visits/dates";
import type { Say } from "../words";

/** Server markup only (no script): the source chips and the next page are links, the one filter is a form. */
type Where = { base: string; view: "activity" | "queue"; source: SourceKey; call: CallState | null };
const path = (w: Pick<Where, "base" | "view">) => `${w.base}/instant-leads${w.view === "queue" ? "/queue" : ""}`;
export function hrefOf(w: Where, cursor: string | null = null): string {
  const q = new URLSearchParams();
  if (w.source !== "all") q.set("source", w.source);
  if (w.call) q.set("call", w.call);
  if (cursor) q.set("cursor", cursor);
  return q.size ? `${path(w)}?${q}` : path(w);
}
const when = (iso: string, lang: string) => `${dayShort(indiaDay(iso), lang)}, ${indiaClock(iso)}`;

/** The sources as filter chips across the top, each with how many enquiries it has brought (the page's one row of tabs is the menu's: Activity, Queue, Sources). */
export function SourceChips({ summary, where, t }: { summary: Summary; where: Where; t: Say }) {
  return (
    <nav aria-label={t("il.sources")} data-part="il-sources" className="mt-3 flex flex-wrap gap-2">
      {summary.sources.map((s) => {
        const on = s.key === where.source;
        return (
          <Link key={s.key} href={hrefOf({ ...where, source: s.key })} prefetch={false} aria-current={on ? "true" : undefined} data-source={s.key} className={`inline-flex min-h-11 items-center gap-2 rounded-lg border px-3 text-sm font-semibold ${on ? "border-brand-edge bg-brand-bg text-brand-text" : "border-line bg-surface text-ink"}`}>
            {t(`il.src.${s.key}`)}
            {s.state === "not_available" ? null : <span className="font-normal text-muted">{s.countTotal.toLocaleString("en-IN")}</span>}
            {/* leads that are on their way (Facebook announced them, not read yet): shown only above 0, so a lead is never missing from the count without a word about it */}
            {s.pendingCount > 0 ? <span data-part="il-ontheway" className="font-normal text-brand-text">{t("il.ontheway", { n: s.pendingCount })}</span> : null}
            {s.state === "needs_attention" ? <span aria-label={t("il.state.needs_attention")} className="size-2 rounded-full bg-amber-text" /> : null}
          </Link>
        );
      })}
    </nav>
  );
}

/**
 * What this system does about calling, in ONE plain line shown only when calling is not on (3 Dec 2026, owner-approved picture): practice calls say nobody is phoned; "not switched on" or "no rule" is the same line, with "Choose when"
 * (Settings > Calls and messages) for an Owner or Admin. Calling on with a rule: nothing.
 */
export function CallingNote({ summary, t, chooseHref }: { summary: Summary; t: Say; chooseHref: string | null }) {
  if (summary.mode === "test") return <p data-part="il-calling" className={warnBox}>{t("il.calling.test")}</p>;
  if (summary.mode !== "off" && summary.ruleOn) return null;
  return (
    <p data-part="il-calling" className={warnBox}>
      {t("il.calling.one")}{" "}
      {chooseHref ? (
        <Link prefetch={false} href={chooseHref} className={inlineLink}>
          {t("il.calling.choose")}
        </Link>
      ) : null}
    </p>
  );
}

/** The guide that gets enquiries of this source in, only where the guides really do it: none for Instagram messages (nothing reads them). */
const GUIDE: Partial<Record<SourceKey, string>> = { meta_ads: "fb", website: "web", google_sheets: "sheet", portals: "mart" };

/** The one chosen source's own state: a plain sentence, and for an Owner or Admin the way to connect or fix it (the API gives Sales no Lead sources page). */
export function SourceState({ source, base, manages, t }: { source: SourceSummary; base: string; manages: boolean; t: Say }) {
  if (source.key === "all") return null;
  const guide = GUIDE[source.key];
  const how = manages && guide ? (
    <Link prefetch={false} href={`${base}/lead-sources/guides/${guide}`} className={inlineLink}>
      {t(source.key === "meta_ads" ? "il.how.meta" : "il.how")}
    </Link>
  ) : null;
  const go = (word: string) => (manages ? (
    <Link prefetch={false} href={`${base}/lead-sources`} className={inlineLink}>
      {t(word)}
    </Link>
  ) : null);
  const box = (tone: string, sentence: string, ...actions: ReactNode[]) => (
    <div data-part="il-source-state" data-state={source.state} className={tone}>
      <p>{sentence}</p>
      {actions.some(Boolean) ? <p className="mt-2 flex flex-wrap gap-4">{actions}</p> : !manages && source.state !== "not_available" ? <p className="mt-1">{t("il.ask_admin")}</p> : null}
    </div>
  );
  if (source.state === "not_available") return box(noteBox, t(source.key === "meta_ads" ? "il.na.meta_ads" : source.key === "instagram_dm" ? "il.na.instagram_dm" : "il.na.other"), how);
  if (source.state === "needs_attention") return box(warnBox, t("il.state.needs_attention"), <span key="fix">{go("il.fix")}</span>);
  if (source.state === "not_connected") return box(noteBox, t("il.state.not_connected"), manages ? <span key="c">{go("il.connect")}</span> : null, how ? <span key="h">{how}</span> : null);
  return null;
}

const callLine = (a: Arrival, lang: string, t: Say): string => {
  const c = a.call;
  if (c.state === "waiting") return c.at ? t("il.call.waiting", { when: when(c.at, lang) }) : t("il.state.waiting");
  if (c.state === "retry") {
    const next = c.at ? t("il.call.retry", { when: when(c.at, lang) }) : t("il.state.retry");
    return c.result ? `${next} · ${t("il.call.last", { result: t(`il.result.${c.result}`) })}` : next;
  }
  if (c.state === "called") {
    const done = c.at ? t("il.call.called", { when: when(c.at, lang) }) : t("il.state.called");
    return c.result ? `${done} · ${t(`il.result.${c.result}`)}` : done;
  }
  if (c.state === "stopped") return c.reason ? t("il.call.stopped_why", { reason: t(`il.stop.${c.reason}`) }) : t("il.state.stopped");
  return t("il.state.not_planned");
};

function Who({ leadId, name, base, t }: { leadId: string; name: string | null; base: string; t: Say }) {
  // a made-up row (mock mode, ids of zeros) has no lead page to open
  if (leadId.startsWith("00000000-0000-4000-8000-")) return <span className="inline-flex min-h-11 items-center text-base font-semibold [overflow-wrap:anywhere]">{name ?? t("il.noname")}</span>;
  return (
    <Link prefetch={false} href={`${base}/leads/${leadId}`} className={`${link} [overflow-wrap:anywhere]`}>
      {name ?? t("il.noname")}
    </Link>
  );
}

function Rows({ part, children }: { part: string; children: ReactNode }) {
  return (
    <ul data-part={part} className="mt-4 flex flex-col gap-3">
      {children}
    </ul>
  );
}

function More({ where, cursor, nextCursor, t }: { where: Where; cursor: string | null; nextCursor: string | null; t: Say }) {
  if (!cursor && !nextCursor) return null;
  return (
    <p className="mt-4 flex flex-wrap gap-4">
      {cursor ? <Link prefetch={false} href={hrefOf(where)} className={link}>{t("il.first_page")}</Link> : null}
      {nextCursor ? <Link prefetch={false} href={hrefOf(where, nextCursor)} className={link}>{t("il.more")}</Link> : null}
    </p>
  );
}

/** What happened to each lead, as links (no button, no reload): the call states the API filters by. "No call planned" stays reachable by its address (`?call=not_planned`) and shows as a row's own line. */
const ACTIVITY_CHOICES = ["waiting", "retry", "called", "stopped"] as const;

export function Activity({ page, where, cursor, source, lang, t }: { page: Page<Arrival> | null; where: Where; cursor: string | null; source: SourceSummary | undefined; lang: string; t: Say }) {
  return (
    <section aria-label={t("il.activity")}>
      <nav aria-label={t("il.filter.label")} data-part="il-filter" className="mt-2 flex flex-wrap gap-2">
        {([null, ...ACTIVITY_CHOICES] as const).map((s) => {
          const on = (where.call ?? null) === s;
          return (
            <Link key={s ?? "all"} href={hrefOf({ ...where, call: s })} prefetch={false} aria-current={on ? "true" : undefined} data-call-choice={s ?? "all"} className={`inline-flex min-h-11 items-center rounded-lg border px-3 text-sm font-semibold ${on ? "border-brand-edge text-brand-text" : "border-line bg-surface text-ink"}`}>
              {s === null ? t("il.filter.everything") : t(`il.state.${s}.short`)}
            </Link>
          );
        })}
      </nav>
      {page === null ? <p role="alert" className={alertBox}>{t("il.unavailable")}</p> : null}
      {page && page.items.length === 0 && source?.state !== "not_available" ? <p data-part="il-empty" className={mutedText}>{t(where.call ? "il.empty.filter" : "il.empty.activity")}</p> : null}
      {page && page.items.length ? (
        <Rows part="il-activity">
          {page.items.map((a) => (
            <li key={a.id} className={surfaceFlat}>
              <div className="flex flex-wrap items-baseline justify-between gap-x-3">
                <Who leadId={a.leadId} name={a.name} base={where.base} t={t} />
                <time dateTime={a.receivedAt} className="text-sm text-muted">{when(a.receivedAt, lang)}</time>
              </div>
              <p className="flex flex-wrap items-center gap-2">
                <span className={pillNeutral}>{t(`il.src.${a.source}`)}</span>
                {a.repeat ? <span className={pillBrand}>{t("il.repeat")}</span> : null}
              </p>
              {a.message ? <p className="mt-2 line-clamp-3 text-base [overflow-wrap:anywhere]">{a.message}</p> : null}
              <p data-call={a.call.state} className="mt-2 text-sm font-medium">{callLine(a, lang, t)}</p>
            </li>
          ))}
        </Rows>
      ) : null}
      {page ? <More where={where} cursor={cursor} nextCursor={page.nextCursor} t={t} /> : null}
    </section>
  );
}

export function Queue({ page, summary, where, cursor, source, lang, t }: { page: Page<Queued> | null; summary: Summary; where: Where; cursor: string | null; source: SourceSummary | undefined; lang: string; t: Say }) {
  return (
    <section aria-label={t("il.queue")}>
      <p data-part="il-queue-totals" className={mutedText}>{t("il.queue.totals", { waiting: summary.waitingFirstCall, retry: summary.needsRetry })}</p>
      {page === null ? <p role="alert" className={alertBox}>{t("il.unavailable")}</p> : null}
      {page && page.items.length === 0 && source?.state !== "not_available" ? <p data-part="il-empty" className={mutedText}>{t("il.empty.queue")}</p> : null}
      {page && page.items.length ? (
        <Rows part="il-queue">
          {page.items.map((q) => (
            <li key={q.leadId} className={surfaceFlat}>
              <div className="flex flex-wrap items-center justify-between gap-x-3">
                <Who leadId={q.leadId} name={q.name} base={where.base} t={t} />
                <span className={q.group === "needs_retry" ? pillAmber : pill}>{t(`il.group.${q.group}`)}</span>
              </div>
              <p className="flex flex-wrap items-center gap-2 text-sm text-muted">
                <span className={pillNeutral}>{t(`il.src.${q.source}`)}</span>
                <time dateTime={q.receivedAt}>{t("il.arrived", { when: when(q.receivedAt, lang) })}</time>
              </p>
              {q.attempts > 0 ? <p className="mt-2 text-sm text-muted">{t("il.attempts", { n: q.attempts })}{q.lastResult ? ` · ${t("il.call.last", { result: t(`il.result.${q.lastResult}`) })}` : ""}</p> : null}
              {/* a call that is being held says why, never a time it will not happen at */}
              <p data-held={q.held ?? ""} className="mt-2 text-sm font-medium">{q.held ? t(`il.held.${q.held}`) : t("il.due", { when: when(q.dueAt, lang) })}</p>
            </li>
          ))}
        </Rows>
      ) : null}
      {page ? <More where={where} cursor={cursor} nextCursor={page.nextCursor} t={t} /> : null}
    </section>
  );
}
