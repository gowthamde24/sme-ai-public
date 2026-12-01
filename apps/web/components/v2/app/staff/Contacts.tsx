import type { ContactRequest } from "@/lib/staff/contacts";
import { CONTACTS } from "@/lib/staff/words";

const when = (iso: string) => new Intl.DateTimeFormat("en-GB", { timeZone: "Asia/Kolkata", day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit", hourCycle: "h23" }).format(new Date(iso));

/** The messages as plain cards. The phone number is text to read or copy (nothing here dials or messages anybody); "may call" is only what the person ticked. */
export function ContactList({ rows }: { rows: ContactRequest[] }) {
  return (
    <section aria-label={CONTACTS.title} style={{ display: "grid", gap: 12 }}>
      <p className="sc-note">{CONTACTS.logged}</p>
      {rows.length === 0 ? <p>{CONTACTS.empty}</p> : null}
      <ul data-part="contact-requests" style={{ listStyle: "none", margin: 0, padding: 0, display: "grid", gap: 12 }}>
        {rows.map((r) => (
          <li key={r.reference} className="sc-card" data-reference={r.reference}>
            <p style={{ margin: 0, display: "flex", flexWrap: "wrap", gap: 12, justifyContent: "space-between" }}>
              <strong style={{ overflowWrap: "anywhere" }}>{r.name}</strong>
              <span>
                {r.reference} · <time dateTime={r.at}>{when(r.at)}</time> {CONTACTS.ist}
              </span>
            </p>
            <p style={{ margin: "6px 0 0", overflowWrap: "anywhere" }}>
              {r.phone ? <span style={{ userSelect: "all", marginRight: 16 }}>{r.phone}</span> : null}
              {r.email ? <a href={`mailto:${r.email}`}>{r.email}</a> : null}
            </p>
            <p style={{ margin: "6px 0 0" }}>{[r.businessKind, r.goodTime ? `${CONTACTS.goodTime} ${r.goodTime}` : null].filter(Boolean).join(" · ")}</p>
            {r.sells ? <p style={{ margin: "6px 0 0", overflowWrap: "anywhere" }}>{r.sells}</p> : null}
            {r.phone ? <p style={{ margin: "6px 0 0" }} data-call-ok={r.callOk}>{r.callOk ? CONTACTS.callOk : CONTACTS.callNo}</p> : null}
          </li>
        ))}
      </ul>
    </section>
  );
}
