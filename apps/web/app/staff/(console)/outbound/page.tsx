import type { Metadata } from "next";
import { redirect } from "next/navigation";

import { OutboundScreen } from "@/components/v2/app/staff/OutboundScreen";
import { InlineScreen } from "@/components/v2/app/staff/PlainScreens";
import { Topbar } from "@/components/v2/app/staff/Topbar";
import { loadStaff } from "@/lib/staff/load";
import { canSeeOutbound, readOutbound } from "@/lib/staff/outbound";
import { OUT_OUTCOMES, OUT_TEXT, type OutOutcome } from "@/lib/staff/outbound-words";
import { TEXT } from "@/lib/staff/words";

import { outboundCapAction, outboundPauseAction } from "../../outbound-actions";

export const metadata: Metadata = { title: "Outgoing calls · Staff console · Stack19", robots: { index: false, follow: false, nocache: true } };
export const dynamic = "force-dynamic";

/**
 * Staff console, "Outgoing calls" (C1's docs/contracts/admin-outbound.md, 16 Dec 2026): the API's telephony switches, the instant staff pause and today's figures for owner, support and finance; the owner pauses or resumes
 * EVERY real outgoing call at once (typed PAUSE / RESUME and a reason; no deploy) and sets the default daily limit per workspace. A 404 (the routes are not deployed yet) is a calm "not available yet" card.
 */
export default async function OutboundPage({ searchParams }: PageProps<"/staff/outbound">) {
  const state = await loadStaff();
  if (!state.ok) return null; // the layout drew the reason
  const { overview, keep } = state.data;
  if (!canSeeOutbound(overview.role)) return <InlineScreen title={TEXT.noAccessTitle} body={TEXT.noAccessBody} keep={keep} />;
  const got = await readOutbound(overview.role);
  if (!got.ok && got.failure === "signed_out") redirect("/staff/signed-out");
  const q = await searchParams;
  const done = typeof q.done === "string" && (OUT_OUTCOMES as readonly string[]).includes(q.done) ? (q.done as OutOutcome) : null;
  return (
    <>
      <Topbar title={OUT_TEXT.title} envLabel={overview.environment.label} generatedAt={overview.generatedAt} />
      <div className="sc-analysis" data-part="outbound">
        {got.ok ? (
          <OutboundScreen state={got.data} owner={overview.role === "owner"} keep={keep} done={done} pauseAction={outboundPauseAction} capAction={outboundCapAction} />
        ) : got.failure === "not_found" ? (
          <section className="sc-card sc-pad" aria-label={OUT_TEXT.notYetTitle} data-part="outbound-not-yet">
            <h2 className="sc-h2">{OUT_TEXT.notYetTitle}</h2>
            <p className="sc-note">{OUT_TEXT.notYetBody}</p>
          </section>
        ) : (
          <InlineScreen title={TEXT.unavailableTitle} body={got.ref ? `${TEXT.unavailableBody} (${got.ref})` : TEXT.unavailableBody} keep={keep} />
        )}
      </div>
    </>
  );
}
