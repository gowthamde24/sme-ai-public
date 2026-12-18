import { CTL } from "@/lib/staff/control-words";

import { ControlButton } from "./ControlButton";

/**
 * "Do-not-call" on the support view of a business (staff console P0, 18 Dec 2026; C1's #1576 `POST /v1/admin/businesses/{t}/do-not-call`): after a person complains to us, staff add their number so the assistant never
 * calls or messages it. Owner and support; a reason (the business reads it) and the typed word DO-NOT-CALL; add only, never remove. Server markup; the dialog loads on the first press.
 */
export function DncAddCard({ tenantId }: { tenantId: string }) {
  return (
    <section className="sc-card sc-pad" aria-label={CTL.dncTitle} data-part="dnc-add-card">
      <h2 className="sc-h2">{CTL.dncTitle}</h2>
      <p className="sc-note">{CTL.dncNote}</p>
      <div className="sc-actions">
        <ControlButton label={CTL.dncAdd} title={CTL.dncAdd} intro={CTL.dncIntro} request={{ kind: "dnc_add", tenantId }} fields="phone" confirm="DO-NOT-CALL" part="dnc-add" />
      </div>
    </section>
  );
}
