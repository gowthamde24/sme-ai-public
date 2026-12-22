import { ControlButton } from "@/components/v2/app/staff/ControlButton";
import { shortDate } from "@/lib/staff/format";
import { PAUSE_KINDS, type PauseKind, type Pausable, type PausableItem } from "@/lib/staff/pausable";

/**
 * "Pause what floods" on a business's page (C1's P1 PR-6): every lead source, sheet, CRM push, webhook, campaign, calling list, standing rule and plan the business has, by kind and state (no names: C1's read sends
 * none), and "Pause" where C1's rules allow it, for the staff Owner or Support with a reason. Staff only pause: the business switches it back on itself, and sees our pause in its activity. English only (the console).
 */
const TITLE: Record<PauseKind, string> = {
  lead_source: "Lead sources",
  sheet_link: "Google Sheets",
  crm_push: "CRM pushes",
  webhook: "Webhooks",
  campaign: "Campaigns",
  outreach_batch: "Calling lists",
  outreach_rule: "Standing rules",
  task: "Plans",
};
const ONE: Record<PauseKind, string> = {
  lead_source: "lead source",
  sheet_link: "Google Sheet",
  crm_push: "CRM push",
  webhook: "webhook",
  campaign: "campaign",
  outreach_batch: "calling list",
  outreach_rule: "standing rule",
  task: "plan",
};
const STATE: Record<string, string> = { active: "On", on: "On", off: "Off", paused: "Paused", running: "Running", approved: "Approved", draft: "Draft", planned: "Planned", done: "Done", completed: "Done", cancelled: "Cancelled", failed: "Failed", error: "Error" };
const human = (w: string) => w.replace(/_/g, " ");
const said = (w: string) => STATE[w] ?? human(w).replace(/^./, (c) => c.toUpperCase());

function Row({ x, tenantId, can }: { x: PausableItem; tenantId: string; can: boolean }) {
  const facts = [
    x.type ? human(x.type) : null,
    x.failing ? (x.lastAt ? `failing since ${shortDate(x.lastAt)}` : "last sync failed") : x.lastAt ? (x.kind === "lead_source" ? `last lead ${shortDate(x.lastAt)}` : `synced ${shortDate(x.lastAt)}`) : null,
    x.staffPaused ? "paused by our support" : null,
    `id ${x.id.slice(0, 8)}`,
  ].filter(Boolean);
  return (
    <li data-kind={x.kind} data-id={x.id}>
      <div>
        <b>{said(x.state)}</b>
        <small className="sc-mut">{facts.join(" · ")}</small>
      </div>
      <div className="sc-rowtags">
        <span className={`sc-pill ${x.failing ? "bad" : x.state === "paused" || x.state === "off" ? "warn" : "ok"}`}>{said(x.state)}</span>
        {can && x.canPause ? (
          <ControlButton
            label="Pause"
            title={`Pause this ${ONE[x.kind]}`}
            intro={`Stops this ${ONE[x.kind]} now. The business can switch it back on itself, and sees in its activity that our support paused it, with your reason.`}
            request={{ kind: "staff_pause", tenantId, what: x.kind, id: x.id }}
            danger
            part="staff-pause"
          />
        ) : null}
      </div>
    </li>
  );
}

export function PausableCard({ p, tenantId, can }: { p: Pausable; tenantId: string; /** the staff Owner or Support */ can: boolean }) {
  const kinds = PAUSE_KINDS.filter((k) => (p[k]?.length ?? 0) > 0);
  return (
    <section className="sc-card sc-pad" aria-label="Pause what floods" data-part="pausable">
      <h2 className="sc-h2">Pause what floods</h2>
      <p className="sc-note">When something of this business sends too much (leads, messages, calls, pushes), pause it here. Only pausing: the business switches it back on itself.</p>
      {kinds.length === 0 ? <p className="sc-mut">This business has nothing that can be paused.</p> : null}
      {kinds.map((k) => (
        <div key={k}>
          <h3 className="sc-h3">{TITLE[k]}</h3>
          <ul className="sc-rows" data-part={`pausable-${k}`}>
            {p[k]!.map((x) => <Row key={x.id} x={x} tenantId={tenantId} can={can} />)}
          </ul>
        </div>
      ))}
    </section>
  );
}
