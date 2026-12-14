import type { Metadata } from "next";
import { redirect } from "next/navigation";

import { InlineScreen } from "@/components/v2/app/staff/PlainScreens";
import { TeamList } from "@/components/v2/app/staff/TeamList";
import { Topbar } from "@/components/v2/app/staff/Topbar";
import { CTL } from "@/lib/staff/control-words";
import { readStaff } from "@/lib/staff/controls-source";
import { loadStaff } from "@/lib/staff/load";
import { TEXT } from "@/lib/staff/words";

export const metadata: Metadata = { title: "Team · Staff console · Stack19", robots: { index: false, follow: false, nocache: true } };
export const dynamic = "force-dynamic";

/** Staff console, "Team" (work order item 2; owner only; ADMIN_ACTIONS, off = "not switched on yet"). */
export default async function TeamPage() {
  const state = await loadStaff();
  if (!state.ok) return null; // the layout drew the reason
  const { overview, keep, me } = state.data;
  if (overview.role !== "owner") return <InlineScreen title={CTL.fail.no_access!} body={CTL.ownerOnly} keep={keep} />;
  const got = await readStaff(overview.role);
  if (!got.ok) {
    if (got.failure === "signed_out") redirect("/staff/signed-out");
    if (got.failure === "not_found") return <InlineScreen title={CTL.notOnTitle} body={CTL.notOnBody} keep={keep} />;
    return <InlineScreen title={TEXT.unavailableTitle} body={TEXT.unavailableBody} keep={keep} />;
  }
  return (
    <>
      <Topbar title={CTL.teamTitle} envLabel={overview.environment.label} generatedAt={overview.generatedAt} />
      <TeamList staff={got.data} meId={me.staffId} />
    </>
  );
}
