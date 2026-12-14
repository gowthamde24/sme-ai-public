import type { Metadata } from "next";
import Link from "next/link";

import { newTicketAction } from "@/app/staff/ops-actions";
import { InlineScreen } from "@/components/v2/app/staff/PlainScreens";
import { Topbar } from "@/components/v2/app/staff/Topbar";
import { loadStaff } from "@/lib/staff/load";
import { CHANNELS, PRIORITIES } from "@/lib/staff/ops";
import { OPS } from "@/lib/staff/ops-words";
import { TEXT } from "@/lib/staff/words";

export const metadata: Metadata = { title: "New ticket · Staff console · Stack19", robots: { index: false, follow: false, nocache: true } };
export const dynamic = "force-dynamic";

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

/** Staff console, a new ticket for ONE business: the business is the address (/staff/support/new/<business>), bound to the form's action on the server, never a form field. Owner and support. */
export default async function NewTicketForPage({ params, searchParams }: PageProps<"/staff/support/new/[tenantId]">) {
  const state = await loadStaff();
  if (!state.ok) return null; // the layout drew the reason
  const { overview, keep } = state.data;
  if (overview.role !== "owner" && overview.role !== "support") return <InlineScreen title={TEXT.noAccessTitle} body={TEXT.noAccessBody} keep={keep} />;
  const { tenantId } = await params;
  if (!UUID.test(tenantId)) return <InlineScreen title={TEXT.unavailableTitle} body={OPS.newTicketNote} keep={keep} />;
  const q = await searchParams;
  const name = typeof q.name === "string" ? q.name.slice(0, 200) : "";
  return (
    <>
      <Topbar title={OPS.newTicket} envLabel={overview.environment.label} generatedAt={overview.generatedAt} />
      <div className="sc-analysis" data-part="new-ticket">
        {q.failed ? <p role="alert" className="sc-err">{OPS.ticketFailed}</p> : null}
        <form action={newTicketAction.bind(null, tenantId)} className="sc-card sc-pad sc-form" data-part="new-ticket-form">
          <p className="sc-toolrow">
            <b>{name || tenantId}</b>
            <Link className="sc-mut" href={`/staff/support/new${keep}`} prefetch={false}>{OPS.change}</Link>
          </p>
          <label className="sc-field">
            {OPS.subject}
            <input className="sc-input" name="subject" required minLength={3} maxLength={140} />
          </label>
          <label className="sc-field">
            {OPS.channel}
            <select className="sc-input" name="channel" defaultValue="phone">
              {CHANNELS.map((c) => <option key={c} value={c}>{OPS.channels[c]}</option>)}
            </select>
          </label>
          <label className="sc-field">
            {OPS.priority}
            <select className="sc-input" name="priority" defaultValue="normal">
              {PRIORITIES.map((p) => <option key={p} value={p}>{OPS.priorities[p]}</option>)}
            </select>
          </label>
          <button type="submit" className="sc-btn sc-primary">{OPS.create}</button>
        </form>
      </div>
    </>
  );
}
