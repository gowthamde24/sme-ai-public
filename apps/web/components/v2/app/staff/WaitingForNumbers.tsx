import { ControlButton } from "@/components/v2/app/staff/ControlButton";
import { CTL } from "@/lib/staff/control-words";
import { shortDate } from "@/lib/staff/format";
import type { WaitingBusiness } from "@/lib/staff/numbers";

/** "Waiting for mobile numbers" on the Numbers page (C1's PR-12): each waiting business and, for the staff Owner or Support, "Tell them now" (a reason; a dry run unless sending is switched on: the done step says which). */
export function WaitingForNumbers({ items, can }: { items: WaitingBusiness[]; can: boolean }) {
  return (
    <section className="sc-card sc-pad" aria-label={CTL.waitingTitle} data-part="waiting-numbers">
      <h2 className="sc-h2">{CTL.waitingTitle}</h2>
      <p className="sc-note">{CTL.waitingNote}</p>
      {items.length === 0 ? (
        <p className="sc-mut">{CTL.waitingNone}</p>
      ) : (
        <ul className="sc-rows">
          {items.map((w) => (
            <li key={w.tenantId} data-id={w.tenantId}>
              <div>
                <b>{w.name}</b>
                {w.askedAt ? <small className="sc-mut">{CTL.waitingAsked(shortDate(w.askedAt))}</small> : null}
              </div>
              {can ? <div className="sc-rowtags"><ControlButton label={CTL.stockTell} title={`${CTL.stockTell}: ${w.name}`} intro={CTL.stockTellIntro(w.name)} request={{ kind: "stock_tell", tenantId: w.tenantId }} part="stock-tell" /></div> : null}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
