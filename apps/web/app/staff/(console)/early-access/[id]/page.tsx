import type { Metadata } from "next";

import { EarlyRowActions } from "@/components/v2/app/staff/EarlyRowActions";
import { InboxDetailScreen } from "@/components/v2/app/staff/InboxDetailScreen";
import { CTL } from "@/lib/staff/control-words";
import { InlineScreen } from "@/components/v2/app/staff/PlainScreens";
import { loadStaff } from "@/lib/staff/load";
import { TEXT } from "@/lib/staff/words";

export const metadata: Metadata = { title: "Early access request · Staff console · Stack19", robots: { index: false, follow: false, nocache: true } };
export const dynamic = "force-dynamic";

/** Staff console, one early access request with its words, replies, notes and actions (13 Dec 2026; C1's admin-console-inbox.md). Owner and Support; the read is logged. */
export default async function Page({ params }: PageProps<"/staff/early-access/[id]">) {
  const state = await loadStaff();
  if (!state.ok) return null; // the layout drew the reason
  const { overview, keep } = state.data;
  if (overview.role !== "owner" && overview.role !== "support") return <InlineScreen title={TEXT.noAccessTitle} body={TEXT.noAccessBody} keep={keep} />;
  const id = (await params).id;
  const words = { statusLabel: CTL.statusLabel, setStatus: CTL.setStatus, statusNames: CTL.statusNames, saved: CTL.saved, deleteEntry: CTL.deleteEntry, deleteIntro: CTL.deleteIntro, fail: CTL.fail };
  return (
    <InboxDetailScreen
      kind="early"
      id={id}
      state={state.data}
      top={(row) => (
        <section className="sc-card sc-pad" aria-label={CTL.statusLabel} data-part="early-status-box">
          <h2 className="sc-h2">{CTL.statusLabel}</h2>
          <EarlyRowActions id={id} status={row.status} owner={overview.role === "owner"} name={row.name} w={words} />
        </section>
      )}
    />
  );
}
