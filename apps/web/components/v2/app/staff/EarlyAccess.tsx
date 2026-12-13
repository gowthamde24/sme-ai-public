import Link from "next/link";

import { EarlyRowActions } from "@/components/v2/app/staff/EarlyRowActions";
import { CTL } from "@/lib/staff/control-words";

const ROW_WORDS = { statusLabel: CTL.statusLabel, setStatus: CTL.setStatus, statusNames: CTL.statusNames, saved: CTL.saved, deleteEntry: CTL.deleteEntry, deleteIntro: CTL.deleteIntro, fail: CTL.fail };

import { v2FontClassName } from "@/design/fonts";
import { type EarlyAccessPage, type EarlyLang, PAGE_LANGUAGES } from "@/lib/staff/early-access";
import { EARLY_WORDS, LANGUAGE_NAME, showing } from "@/lib/staff/early-access-words";

const when = (iso: string) => new Intl.DateTimeFormat("en-GB", { timeZone: "Asia/Kolkata", day: "numeric", month: "short", year: "numeric" }).format(new Date(iso));

/** The address of this page with some of its query: the page language, the mock's role and a page marker. */
export function earlyHref(keepRole: string, lang: EarlyLang, cursor?: string): string {
  const p = new URLSearchParams();
  if (keepRole) p.set("role", keepRole);
  if (lang !== "en") p.set("lang", lang);
  if (cursor) p.set("cursor", cursor);
  const q = p.toString();
  return `/staff/early-access${q ? `?${q}` : ""}`;
}

/**
 * Who asked for early access, read only: counters by business type and by language, then the people (name, business type, town, language, date, whether the hello e-mail went), 50 a page, newest first. There is NO phone number or e-mail on this page
 * (the API never sends one): a line says the contact details are in the hello inbox. No search, no copy, no export, no button that changes anything. The page's words come in four languages (`?lang=`); the numbers and dates are the same in all.
 */
export function EarlyAccessList({ page, lang, keepRole, first, actions = null }: { page: EarlyAccessPage; lang: EarlyLang; keepRole: string; first: boolean; /** the item-2 buttons (13 Dec 2026): null while ADMIN_ACTIONS is off */ actions?: { owner: boolean } | null }) {
  const w = EARLY_WORDS[lang];
  return (
    <section aria-label={w.title} lang={lang} className={`${v2FontClassName(lang)} sc-early`} data-part="early-access">
      <nav className="sc-chips" aria-label={w.langLabel}>
        {PAGE_LANGUAGES.map((l) => (
          <Link key={l} className="sc-chip" href={earlyHref(keepRole, l)} lang={l} aria-current={l === lang ? "true" : undefined} prefetch={false}>
            {LANGUAGE_NAME[l]}
          </Link>
        ))}
      </nav>
      <p className="sc-note">{w.logged}</p>
      <p className="sc-note" data-part="contact-note">{w.contactNote}</p>
      {page.total === 0 ? (
        <p className="sc-empty" data-part="empty">{w.empty}</p>
      ) : (
        <>
          <div className="sc-kps sc-tiles" data-part="counters">
            <div className="sc-kp">
              <span>{w.total}</span>
              <b>{page.total}</b>
              <small className="sc-dim">{w.helloPending}: {page.helloPending}</small>
            </div>
            <div className="sc-kp" data-part="by-business-type">
              <span>{w.byType}</span>
              <ul style={{ listStyle: "none", margin: "6px 0 0", padding: 0 }}>
                {page.byBusinessType.map((c) => (
                  <li key={c.key} data-key={c.key}>{w.types[c.key] ?? c.key}: <b style={{ display: "inline", fontSize: "inherit" }}>{c.count}</b></li>
                ))}
              </ul>
            </div>
            <div className="sc-kp" data-part="by-language">
              <span>{w.byLanguage}</span>
              <ul style={{ listStyle: "none", margin: "6px 0 0", padding: 0 }}>
                {page.byLanguage.map((c) => (
                  <li key={c.key} data-key={c.key}>{LANGUAGE_NAME[c.key] ?? c.key}: <b style={{ display: "inline", fontSize: "inherit" }}>{c.count}</b></li>
                ))}
              </ul>
            </div>
          </div>
          <section className="sc-card" aria-label={w.title}>
            <div className="sc-scroll">
              <table className="sc-table" data-part="early-access-rows">
                <thead>
                  <tr>
                    <th>{w.colName}</th>
                    <th>{w.colType}</th>
                    <th>{w.colTown}</th>
                    <th>{w.colLanguage}</th>
                    <th>{w.colDate}</th>
                    <th>{w.colHello}</th>
                    {actions ? <th>{CTL.colActions}</th> : null}
                  </tr>
                </thead>
                <tbody>
                  {page.items.map((r) => (
                    <tr key={r.id} data-id={r.id}>
                      <td data-label={w.colName}><b style={{ overflowWrap: "anywhere" }}>{r.name}</b></td>
                      <td data-label={w.colType}>{w.types[r.businessType] ?? r.businessType}</td>
                      <td data-label={w.colTown} style={{ overflowWrap: "anywhere" }}>{r.town}</td>
                      <td data-label={w.colLanguage}>{LANGUAGE_NAME[r.language] ?? r.language}</td>
                      <td data-label={w.colDate}><time dateTime={r.at}>{when(r.at)}</time></td>
                      <td data-label={w.colHello} data-hello={r.helloSent}>{r.helloSent ? w.helloYes : w.helloNo}</td>
                      {actions ? <td data-label={CTL.colActions}><EarlyRowActions id={r.id} status={r.status} owner={actions.owner} name={r.name} w={ROW_WORDS} /></td> : null}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
          <p className="sc-money-pages" data-part="pages">
            <span className="sc-mut">{showing(w, page.items.length, page.total)}</span>
            {!first ? <Link href={earlyHref(keepRole, lang)} prefetch={false}>{w.first}</Link> : null}
            {page.nextCursor ? <Link href={earlyHref(keepRole, lang, page.nextCursor)} prefetch={false}>{w.next}</Link> : null}
          </p>
        </>
      )}
    </section>
  );
}
