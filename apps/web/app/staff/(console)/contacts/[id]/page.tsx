import type { Metadata } from "next";

import { InboxDetailScreen } from "@/components/v2/app/staff/InboxDetailScreen";
import { InlineScreen } from "@/components/v2/app/staff/PlainScreens";
import { loadStaff } from "@/lib/staff/load";
import { TEXT } from "@/lib/staff/words";

export const metadata: Metadata = { title: "Contact request · Staff console · Stack19", robots: { index: false, follow: false, nocache: true } };
export const dynamic = "force-dynamic";

/** Staff console, one contact request with its words, replies, notes and actions (13 Dec 2026; C1's admin-console-inbox.md). Owner and Support; the read is logged. */
export default async function Page({ params }: PageProps<"/staff/contacts/[id]">) {
  const state = await loadStaff();
  if (!state.ok) return null; // the layout drew the reason
  const { overview, keep } = state.data;
  if (overview.role !== "owner" && overview.role !== "support") return <InlineScreen title={TEXT.noAccessTitle} body={TEXT.noAccessBody} keep={keep} />;
  return <InboxDetailScreen kind="contact" id={(await params).id} state={state.data} />;
}
