import { ControlButton } from "@/components/v2/app/staff/ControlButton";
import { CTL } from "@/lib/staff/control-words";

/** The states the API can end (C1's PR-7: an answered call that is still going; a call still ringing is refused with call_not_here, and a staff member never cancels our own ringing call). */
const LIVE = new Set(["in_progress"]);

/**
 * "Hang up this call" on one call's page (C1's PR-7): the staff Owner or Support, a reason, no typed word. Shown only while the call reads as going (no end time); the API decides again (409 call_not_here).
 * It never listens in and never takes over.
 */
export function HangUpCall({ tenantId, callId, state, endedAt, role }: { tenantId: string; callId: string; state: string; endedAt: string | null; role: string }) {
  if (!(role === "owner" || role === "support") || !LIVE.has(state) || endedAt) return null;
  return (
    <p className="sc-back-row" data-part="hang-up-row">
      <ControlButton label={CTL.hangUp} title={CTL.hangUp} intro={CTL.hangUpIntro} request={{ kind: "call_hangup", tenantId, callId }} danger part="hang-up" />
    </p>
  );
}
