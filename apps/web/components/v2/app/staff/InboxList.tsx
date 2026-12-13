import Link from "next/link";

import { type InboxKind, type InboxList as List, STATUSES } from "@/lib/staff/inbox";
import { INBOX } from "@/lib/staff/inbox-words";

/**
 * An inbox's list (contact messages or early-access entries): a filter row with counts, then one card per request: name, status chip, the preview, topic and language, when; the whole card opens the request. Phone first: every
 * line wraps, nothing is cut at the edge. Server markup, no script.
 */
const LANGS: Record<string, string> = { te: "Telugu", hi: "Hindi", kn: "Kannada", ta: "Tamil", en: "English" };
const TONE: Record<string, string> = { new: "warn", replied: "ok", reached: "ok", set_up: "ok", closed: "" };
const when = (iso: string) => new Intl.DateTimeFormat("en-IN", { timeZone: "Asia/Kolkata", day: "numeric", month: "short", hour: "numeric", minute: "2-digit" }).format(new Date(iso));

export function InboxList({ kind, list, status, base, keep, paged = false }: { kind: InboxKind; list: List; status: string; base: string; keep: string; /** not the first page */ paged?: boolean }) {
  const names = INBOX.statusNames[kind];
  const role = new URLSearchParams(keep.replace(/^\?/, "")).get("role");
  const href = (s: string) => `${base}?${new URLSearchParams({ status: s, ...(role ? { role } : {}) }).toString()}`;
  const total = list.counts ? Object.values(list.counts).reduce((a, b) => a + b, 0) : null;
  return (
    <section className="sc-analysis" aria-label={INBOX.titles[kind]} data-part="inbox" data-kind={kind}>
      {list.counts ? (
        <nav className="sc-chips" aria-label={INBOX.filterLabel} data-part="inbox-filter">
          {[...STATUSES[kind], "all"].map((s) => (
            <Link key={s} className="sc-chip" href={href(s)} aria-current={s === status ? "true" : undefined} prefetch={false}>
              {s === "all" ? INBOX.all : names[s]} <span className="sc-mut">{s === "all" ? total : (list.counts?.[s] ?? 0)}</span>
            </Link>
          ))}
        </nav>
      ) : (
        <p className="sc-note" data-part="inbox-old">{INBOX.oldList}</p>
      )}
      <p className="sc-note">{INBOX.logged}</p>
      {list.items.length === 0 ? (
        <p className="sc-empty" data-part="empty">{INBOX.empty}</p>
      ) : (
        <ul className="sc-inbox" data-part="inbox-rows">
          {list.items.map((r) => {
            const tone = TONE[r.status] ?? "";
            const inner = (
              <>
                <div className="sc-inbox-top">
                  <b>{r.name}</b>
                  <span className={`sc-pill ${tone}`} data-status={r.status}>{names[r.status] ?? r.status}</span>
                </div>
                <p className="sc-inbox-words">{r.preview || <span className="sc-mut">{INBOX.noWords}</span>}</p>
                <p className="sc-inbox-meta sc-mut">
                  {[r.topic, r.language ? (LANGS[r.language] ?? r.language) : null, r.hasEmail ? INBOX.hasEmail : null, r.hasPhone ? INBOX.hasPhone : null, r.ticketId ? INBOX.ticketLinked : null].filter(Boolean).join(" · ")}
                  <time dateTime={r.at}>{when(r.at)}</time>
                </p>
              </>
            );
            return (
              <li key={r.id ?? r.ref} data-id={r.id ?? undefined}>
                {r.id ? (
                  <Link href={`${base}/${r.id}${keep}`} prefetch={false} className="sc-inbox-card">
                    {inner}
                  </Link>
                ) : (
                  <div className="sc-inbox-card">{inner}</div>
                )}
              </li>
            );
          })}
        </ul>
      )}
      {paged || list.nextCursor ? (
        <p className="sc-money-pages" data-part="inbox-pages">
          {paged ? <Link href={href(status)} prefetch={false}>{INBOX.newest}</Link> : null}
          {list.nextCursor ? <Link href={`${href(status)}&${list.nextCursor}`} prefetch={false}>{INBOX.older}</Link> : null}
        </p>
      ) : null}
    </section>
  );
}
