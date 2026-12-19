import { ControlButton } from "@/components/v2/app/staff/ControlButton";
import { CTL } from "@/lib/staff/control-words";
import { shortDate } from "@/lib/staff/format";
import type { AccessItems } from "@/lib/staff/access-items";

/**
 * "Keys and calendar links" on a business's page (C1's P1 PR-7): the business's API keys (name, mode, first and last characters; never the key) and each member's calendar link. The staff Owner may revoke a key or stop an
 * ACTIVE calendar link (type REVOKE, a reason); everyone with the grant sees the state. The business sees each change in its activity.
 */
export function AccessItemsCard({ items, tenantId, owner }: { items: AccessItems; tenantId: string; owner: boolean }) {
  const when = (iso: string | null, what: string) => (iso ? `${what} ${shortDate(iso)}` : null);
  return (
    <section className="sc-card sc-pad" aria-label={CTL.accessTitle} data-part="access-items">
      <h2 className="sc-h2">{CTL.accessTitle}</h2>
      <p className="sc-note">{owner ? CTL.accessNote : CTL.ownerOnly}</p>
      <h3 className="sc-h3">{CTL.keysTitle}</h3>
      {items.keys.length === 0 ? <p className="sc-mut">{CTL.keysNone}</p> : (
        <ul className="sc-rows" data-part="dev-keys">
          {items.keys.map((k) => (
            <li key={k.id} data-id={k.id}>
              <div>
                <b>{k.name || CTL.keyUnnamed}</b>
                <small className="sc-mut">{[k.mode, k.prefix || k.last4 ? `${k.prefix ?? ""}…${k.last4 ?? ""}` : null, when(k.createdAt, "made"), when(k.lastUsedAt, "last used") ?? "never used"].filter(Boolean).join(" · ")}</small>
              </div>
              <div className="sc-rowtags">
                <span className={`sc-pill ${k.revokedAt ? "" : "ok"}`}>{k.revokedAt ? CTL.keyRevoked(shortDate(k.revokedAt)) : CTL.keyActive}</span>
                {owner && !k.revokedAt ? <ControlButton label={CTL.keyRevoke} title={`${CTL.keyRevoke}: ${k.name || CTL.keyUnnamed}`} intro={CTL.keyRevokeIntro} request={{ kind: "key_revoke", tenantId, keyId: k.id }} confirm="REVOKE" danger part="key-revoke" /> : null}
              </div>
            </li>
          ))}
        </ul>
      )}
      <h3 className="sc-h3">{CTL.linksTitle}</h3>
      {items.links.length === 0 ? <p className="sc-mut">{CTL.linksNone}</p> : (
        <ul className="sc-rows" data-part="calendar-links">
          {items.links.map((l) => (
            <li key={l.userId} data-id={l.userId}>
              <div>
                <b>{l.email || l.userId.slice(0, 8)}</b>
                <small className="sc-mut">{[when(l.createdAt, "made"), when(l.lastUsedAt, "last read")].filter(Boolean).join(" · ")}</small>
              </div>
              <div className="sc-rowtags">
                <span className={`sc-pill ${l.active ? "ok" : ""}`}>{l.active ? CTL.linkActive : CTL.linkNone}</span>
                {owner && l.active ? <ControlButton label={CTL.calendarRevoke} title={CTL.calendarRevoke} intro={CTL.calendarIntro(l.email || "this person")} request={{ kind: "calendar_revoke", tenantId, userId: l.userId }} confirm="REVOKE" danger part="calendar-revoke" /> : null}
              </div>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
