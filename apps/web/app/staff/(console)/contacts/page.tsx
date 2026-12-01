import type { Metadata } from "next";
import { redirect } from "next/navigation";

import { ContactList } from "@/components/v2/app/staff/Contacts";
import { InlineScreen } from "@/components/v2/app/staff/PlainScreens";
import { Topbar } from "@/components/v2/app/staff/Topbar";
import { loadStaff, staffSource } from "@/lib/staff/load";
import { CONTACTS, TEXT } from "@/lib/staff/words";

export const metadata: Metadata = { title: "Contact requests · Staff console · Stack19", robots: { index: false, follow: false, nocache: true } };
export const dynamic = "force-dynamic";

/** Staff console, the "Talk to us" messages (the Owner and Support; the API decides and writes every read to the staff log). Read only. */
export default async function ContactRequestsPage() {
  const state = await loadStaff();
  if (!state.ok) return null; // the layout drew the reason
  const { overview, keep } = state.data;
  if (overview.role === "finance") return <InlineScreen title={CONTACTS.notRoleTitle} body={CONTACTS.notRole} keep={keep} />;
  const { source } = await staffSource();
  const contacts = await source.contacts();
  if (!contacts.ok) {
    if (contacts.failure === "signed_out") redirect("/staff/signed-out");
    if (contacts.failure === "no_access") return <InlineScreen title={CONTACTS.notRoleTitle} body={CONTACTS.notRole} keep={keep} />;
    return <InlineScreen title={TEXT.unavailableTitle} body={TEXT.unavailableBody} keep={keep} />;
  }
  return (
    <>
      <Topbar title={CONTACTS.title} envLabel={overview.environment.label} generatedAt={overview.generatedAt} />
      <ContactList rows={contacts.data} />
    </>
  );
}
