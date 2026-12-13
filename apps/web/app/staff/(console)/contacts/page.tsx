import type { Metadata } from "next";

import { InboxListScreen } from "@/components/v2/app/staff/InboxScreens";
import { InlineScreen } from "@/components/v2/app/staff/PlainScreens";
import { loadStaff } from "@/lib/staff/load";
import { CONTACTS, TEXT } from "@/lib/staff/words";

export const metadata: Metadata = { title: "Contact requests · Staff console · Stack19", robots: { index: false, follow: false, nocache: true } };
export const dynamic = "force-dynamic";

/** Staff console, "Contact requests" as a working inbox (13 Dec 2026; C1's admin-console-inbox.md): filter by status, one card per message, each opens the message with its actions. Owner and Support; every read is logged. */
export default async function ContactRequestsPage({ searchParams }: PageProps<"/staff/contacts">) {
  const state = await loadStaff();
  if (!state.ok) return null; // the layout drew the reason
  const { overview, keep } = state.data;
  if (overview.role === "finance" || overview.role === "viewer") return <InlineScreen title={CONTACTS.notRoleTitle} body={CONTACTS.notRole} keep={keep} />;
  return (await InboxListScreen({ kind: "contact", state: state.data, query: await searchParams })) ?? <InlineScreen title={TEXT.unavailableTitle} body={TEXT.unavailableBody} keep={keep} />;
}
