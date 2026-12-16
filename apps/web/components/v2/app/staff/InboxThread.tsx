import Link from "next/link";

import type { ActionWords } from "@/components/v2/app/staff/InboxActions";
import { LazyInboxActions } from "@/components/v2/app/staff/LazyInboxActions";
import type { InboxDetail, InboxKind } from "@/lib/staff/inbox";
import type { Canned } from "@/lib/staff/inbox-source";
import { INBOX } from "@/lib/staff/inbox-words";

/**
 * One request of an inbox: who, when and how to reach them (the only place the phone number and e-mail address appear: an audited read), the full message, then the replies and notes in time order, then the actions (InboxActions,
 * the page's only script). Phone first: one column, every line wraps.
 */
const ACTION_WORDS: ActionWords = (({ replyTitle, replyFrom, noEmailHere, saved, insert, subject, body, send, sentOk, noteTitle, noteHint, saveNote, noteSaved, closeTitle, closeGo, reopen, ticketTitle, ticketHint, find, ticketMade, fail }) => ({ replyTitle, replyFrom, noEmailHere, saved, insert, subject, body, send, sentOk, noteTitle, noteHint, saveNote, noteSaved, closeTitle, closeGo, reopen, ticketTitle, ticketHint, find, ticketMade, fail }))(INBOX);
const LANGS: Record<string, string> = { te: "Telugu", hi: "Hindi", kn: "Kannada", ta: "Tamil", en: "English" };
const when = (iso: string) => new Intl.DateTimeFormat("en-IN", { timeZone: "Asia/Kolkata", day: "numeric", month: "short", year: "numeric", hour: "numeric", minute: "2-digit" }).format(new Date(iso));

export function InboxThread({ kind, d, base, keep, canned }: { kind: InboxKind; d: InboxDetail; base: string; keep: string; canned: Canned[] }) {
  const names = INBOX.statusNames[kind];
  return (
    <div className="sc-analysis" data-part="inbox-detail">
      <p className="sc-back-row">
        <Link href={`${base}${keep}`} className="sc-back" prefetch={false}>
          ← {INBOX.back}
        </Link>
      </p>
      <section className="sc-card sc-pad" aria-label={d.row.name}>
        <div className="sc-cardhead">
          <h2 className="sc-h2">{d.row.name}</h2>
          <span className={`sc-pill ${d.row.status === "new" ? "warn" : d.row.status === "closed" ? "" : "ok"}`} data-status={d.row.status}>{names[d.row.status] ?? d.row.status}</span>
        </div>
        <dl className="sc-facts">
          <div>
            <dt>{INBOX.received}</dt>
            <dd><time dateTime={d.row.at}>{when(d.row.at)}</time></dd>
          </div>
          {d.phone ? (
            <div>
              <dt>{INBOX.phone}</dt>
              <dd className="sc-select-all">{d.phone}</dd>
            </div>
          ) : null}
          {d.email ? (
            <div>
              <dt>{INBOX.email}</dt>
              <dd className="sc-select-all">{d.email}</dd>
            </div>
          ) : null}
          {d.row.language ? (
            <div>
              <dt>{INBOX.language}</dt>
              <dd>{LANGS[d.row.language] ?? d.row.language}</dd>
            </div>
          ) : null}
          {d.facts.map((f) => (
            <div key={f.label}>
              <dt>{f.label}</dt>
              <dd>{f.value}</dd>
            </div>
          ))}
          {d.handledBy ? (
            <div>
              <dt>{INBOX.handledBy("").trim()}</dt>
              <dd>{d.handledBy}</dd>
            </div>
          ) : null}
          {d.ticket ? (
            <div>
              <dt>{INBOX.ticketLinked}</dt>
              <dd>
                <Link href={`/staff/support/${d.ticket.id}${keep}`} prefetch={false}>{[d.ticket.subject, d.ticket.business].filter(Boolean).join(" · ") || INBOX.openTicket}</Link>
              </dd>
            </div>
          ) : null}
        </dl>
        {d.message ? (
          <>
            <h3 className="sc-h3">{INBOX.message}</h3>
            <p className="sc-message" data-part="inbox-message">{d.message}</p>
          </>
        ) : null}
      </section>
      <section className="sc-card sc-pad" aria-label={INBOX.history} data-part="inbox-history">
        <h2 className="sc-h2">{INBOX.history}</h2>
        {d.history.length === 0 ? (
          <p className="sc-mut sc-quiet">{INBOX.noHistory}</p>
        ) : (
          <ol className="sc-timeline">
            {d.history.map((e) => (
              <li key={`${e.kind}-${e.id}`} data-kind={e.kind}>
                <p className="sc-inbox-meta sc-mut">
                  <span className={`sc-pill ${e.kind === "reply" ? (e.delivered ? "ok" : "bad") : ""}`}>{e.kind === "reply" ? (e.delivered ? `${INBOX.reply} · ${INBOX.sent}` : INBOX.notSent) : INBOX.note}</span>
                  <span>{INBOX.by(e.staff)}</span>
                  <time dateTime={e.at}>{when(e.at)}</time>
                </p>
                {e.subject ? <p className="sc-timeline-subject">{e.subject}</p> : null}
                <p className="sc-message">{e.body}</p>
              </li>
            ))}
          </ol>
        )}
      </section>
      <LazyInboxActions kind={kind} id={d.row.id ?? ""} status={d.row.status} hasEmail={Boolean(d.email)} hasTicket={Boolean(d.ticket || d.row.ticketId)} subject={INBOX.subjectDefault[kind]} canned={canned} keep={keep} w={ACTION_WORDS} />
    </div>
  );
}
