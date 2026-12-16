import type { Metadata } from "next";
import Link from "next/link";
import { redirect } from "next/navigation";

import { OpenBusinessButton } from "@/components/v2/app/staff/OpenBusinessButton";
import { InlineScreen } from "@/components/v2/app/staff/PlainScreens";
import { TicketThreadView } from "@/components/v2/app/staff/TicketThreadView";
import { Topbar } from "@/components/v2/app/staff/Topbar";
import { readCanned } from "@/lib/staff/inbox-source";
import { loadStaff, staffSource } from "@/lib/staff/load";
import { B360 } from "@/lib/staff/biz360-words";
import { SUP, TEXT } from "@/lib/staff/words";

export const metadata: Metadata = { title: "Ticket · Staff console · Stack19" };
export const dynamic = "force-dynamic";

/** Staff console, one support ticket (owner and support): the messages, reply or internal note (with the saved replies to start from), status, assignee. Reading it is audited by the API. An unknown ticket says so in words; finance sees the "not for your role" sentence. */
export default async function TicketPage({ params }: PageProps<"/staff/support/[ticketId]">) {
  const state = await loadStaff();
  if (!state.ok) return null; // the layout drew the reason
  const { ticketId } = await params;
  const { keep, overview, me } = state.data;
  const { source } = await staffSource();
  const [thread, canned] = await Promise.all([source.thread(ticketId), readCanned()]);
  if (!thread.ok) {
    if (thread.failure === "signed_out") redirect("/staff/signed-out");
    if (thread.failure === "no_access") return <InlineScreen title={SUP.notForRole} body={SUP.notForRoleBody} keep={keep} />;
    if (thread.failure === "not_found") return <InlineScreen title={SUP.notFound} body={SUP.inboxNone} keep={keep} />;
    return <InlineScreen title={TEXT.unavailableTitle} body={TEXT.unavailableBody} keep={keep} />;
  }
  return (
    <>
      <Topbar title={thread.data.businessName} envLabel={overview.environment.label} generatedAt={overview.generatedAt} />
      <div><Link className="sc-back" href={`/staff/support${keep}`}>{SUP.back}</Link></div>
      {/* the answer-by time and "Open the business" with the ticket's reason (C1's business views, 13 Dec 2026) */}
      <div className="sc-toolrow" data-part="ticket-workspace">
        {typeof thread.data.respondInMinutes === "number" ? <span className={`sc-pill ${thread.data.respondInMinutes < 0 ? "bad" : thread.data.respondInMinutes <= 60 ? "warn" : ""}`} data-part="respond-by">{B360.respondBy(thread.data.respondInMinutes)}</span> : null}
        {thread.data.tenantId ? <OpenBusinessButton tenantId={thread.data.tenantId} name={thread.data.businessName} label={B360.openBusiness} prefill={thread.data.reasonPrefill ?? { code: "support_ticket", text: `Ticket: ${thread.data.subject}`.slice(0, 300) }} /> : null}
      </div>
      <TicketThreadView initial={thread.data} myStaffId={me.staffId} canned={canned} />
    </>
  );
}
