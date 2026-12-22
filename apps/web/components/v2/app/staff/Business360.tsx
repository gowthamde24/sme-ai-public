import Link from "next/link";

import type { CallRow, Diagnosis, Profile360, TimelineItem } from "@/lib/staff/biz360";
import { B360 } from "@/lib/staff/biz360-words";

/**
 * A business seen whole, at the top of its page (planner's P0 3 and 4): the health strip, the setup checklist, "Why isn't it answering?" with each check and the last failed calls, and one timeline. Server markup, no script;
 * each part is drawn only when its read answered (the API switch ADMIN_ACTIONS off = nothing extra on the page).
 */
const when = (iso: string) => new Intl.DateTimeFormat("en-IN", { timeZone: "Asia/Kolkata", day: "numeric", month: "short", hour: "numeric", minute: "2-digit" }).format(new Date(iso));
export const duration = (s: number | null) => (s === null ? "–" : s < 60 ? `${s} s` : `${Math.floor(s / 60)} min ${s % 60} s`);

export function HealthStrip({ p }: { p: Profile360 }) {
  const h = p.health;
  return (
    <section className="sc-card sc-pad" aria-label={B360.health} data-part="health-strip">
      <h2 className="sc-h2">{B360.health}</h2>
      <ul className="sc-chips sc-strip">
        <li><span className={`sc-pill ${h.answering ? "ok" : "bad"}`}>{h.answering ? B360.answering : B360.notAnswering}</span></li>
        <li><span className={`sc-pill ${h.creditsLow ? "warn" : "ok"}`}>{h.creditsLow ? B360.creditsLow : B360.creditsOk}</span></li>
        {h.paused ? <li><span className="sc-pill warn">{B360.paused}</span></li> : null}
        {h.failedPayments30d > 0 ? <li><span className="sc-pill bad">{B360.failed(h.failedPayments30d)}</span></li> : null}
        <li><span className="sc-pill">{h.lastCallAt ? B360.lastCall(when(h.lastCallAt)) : B360.noCalls}</span></li>
        {h.openTickets > 0 ? <li><span className="sc-pill warn">{B360.openTickets(h.openTickets)}</span></li> : null}
        <li><span className="sc-pill">{B360.calls30(p.counts.calls30d)}</span></li>
      </ul>
      {p.checklist.length > 0 ? (
        <>
          <h3 className="sc-h3">{B360.checklist}</h3>
          <ul className="sc-checks" data-part="checklist">
            {p.checklist.map((c) => (
              <li key={c.key} data-done={c.done}>
                <span aria-hidden="true">{c.done ? "✓" : "○"}</span> {c.text}
              </li>
            ))}
          </ul>
        </>
      ) : null}
    </section>
  );
}

export function CallLine({ c, href }: { c: CallRow; href: string }) {
  return (
    <li data-id={c.id} className="sc-openrow">
      <div>
        <b>
          <Link href={href} prefetch={false}>{c.direction === "outbound" ? B360.outbound : B360.inbound} · {duration(c.durationS)}</Link>
        </b>
        <small className="sc-mut">{[c.customer, c.phone, c.outcome, c.refuseReason, c.endReason && c.state !== "completed" ? c.endReason : null].filter(Boolean).join(" · ")}</small>
      </div>
      <div className="sc-rowtags">
        {c.simulated ? <span className="sc-pill">{B360.simulated}</span> : null}
        <span className={`sc-pill ${c.state === "completed" ? "ok" : c.state === "failed" || c.state === "refused" ? "bad" : ""}`}>{c.state}</span>
        <time className="sc-mut" dateTime={c.at}>{when(c.at)}</time>
      </div>
    </li>
  );
}

export function WhyNotAnswering({ d, callHref }: { d: Diagnosis; callHref: (id: string) => string }) {
  return (
    <section className="sc-card sc-pad" aria-label={B360.why} data-part="diagnosis">
      <h2 className="sc-h2">
        {B360.why} <span className={`sc-pill ${d.answering ? "ok" : "bad"}`}>{d.answering ? B360.answering : B360.notAnswering}</span>
      </h2>
      <p className="sc-message">{d.verdict}</p>
      <ul className="sc-checks" data-part="checks">
        {d.checks.map((c) => (
          <li key={c.key} data-ok={c.ok}>
            <span aria-hidden="true">{c.ok ? "✓" : "✗"}</span> {c.text}
          </li>
        ))}
      </ul>
      {d.lastFailures.length > 0 ? (
        <>
          <h3 className="sc-h3">{B360.lastFailures}</h3>
          <ul className="sc-rows">{d.lastFailures.map((c) => <CallLine key={c.id} c={c} href={callHref(c.id)} />)}</ul>
        </>
      ) : null}
    </section>
  );
}

export function Timeline({ items, older, newest, callsHref }: { items: TimelineItem[]; older: string | null; newest: string | null; callsHref: string }) {
  return (
    <section className="sc-card sc-pad" aria-label={B360.timeline} data-part="timeline" id="timeline">
      <div className="sc-cardhead">
        <h2 className="sc-h2">{B360.timeline}</h2>
        <Link className="sc-btn" href={callsHref} prefetch={false} data-part="all-calls">{B360.allCalls}</Link>
      </div>
      <p className="sc-note">{B360.timelineNote}</p>
      {items.length === 0 ? (
        <p className="sc-mut sc-quiet">{B360.noTimeline}</p>
      ) : (
        <ol className="sc-timeline">
          {items.map((i, n) => (
            <li key={`${i.at}-${n}`} data-kind={i.kind}>
              <p className="sc-inbox-meta sc-mut">
                <span className="sc-pill">{i.kind.replace(/_/g, " ")}</span>
                <time dateTime={i.at}>{when(i.at)}</time>
                {i.amountText ? <span>{i.amountText}</span> : null}
              </p>
              <p className="sc-timeline-subject">{i.title}</p>
              {i.text ? <p className="sc-message">{i.text}</p> : null}
            </li>
          ))}
        </ol>
      )}
      {older || newest ? (
        <p className="sc-money-pages">
          {newest ? <Link href={newest} prefetch={false}>{B360.newest}</Link> : null}
          {older ? <Link href={older} prefetch={false}>{B360.older}</Link> : null}
        </p>
      ) : null}
    </section>
  );
}
