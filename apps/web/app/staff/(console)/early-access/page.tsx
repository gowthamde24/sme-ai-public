import type { Metadata } from "next";
import { redirect } from "next/navigation";

import { EarlyAccessList } from "@/components/v2/app/staff/EarlyAccess";
import { InboxListScreen } from "@/components/v2/app/staff/InboxScreens";
import { InlineScreen } from "@/components/v2/app/staff/PlainScreens";
import { Topbar } from "@/components/v2/app/staff/Topbar";
import { earlyLangOf } from "@/lib/staff/early-access";
import { EARLY_WORDS } from "@/lib/staff/early-access-words";
import { loadStaff, staffSource } from "@/lib/staff/load";
import { TEXT } from "@/lib/staff/words";

export const metadata: Metadata = { title: "Early access requests · Staff console · Stack19", robots: { index: false, follow: false, nocache: true } };
export const dynamic = "force-dynamic";

/**
 * Staff console, "Early access requests" (the Owner and Support; the API decides and writes every read to the staff log). Read only: no phone number or e-mail, no search, no button that changes anything. `?lang=en|te|hi|kn` is the language of the page's words,
 * `?cursor=` the page marker the API gave. There is nothing to read, and no call is made, until somebody opens the page.
 */
export default async function EarlyAccessPage({ searchParams }: PageProps<"/staff/early-access">) {
  const state = await loadStaff();
  if (!state.ok) return null; // the layout drew the reason
  const { overview, keep } = state.data;
  const query = await searchParams;
  const lang = earlyLangOf(query.lang);
  const words = EARLY_WORDS[lang];
  if (overview.role === "finance") return <InlineScreen title={words.notRoleTitle} body={words.notRole} keep={keep} />;
  // the inbox (status filter and counts, each entry opens with its contact actions) when its route answers; 404 (ADMIN_ACTIONS off) = today's table below
  if (typeof query.lang !== "string") {
    const inbox = await InboxListScreen({ kind: "early", state: state.data, query });
    if (inbox) return inbox;
  }
  const cursor = typeof query.cursor === "string" && query.cursor.length > 0 && query.cursor.length <= 400 ? query.cursor : null;
  const { source, mock, role } = await staffSource();
  const got = await source.earlyAccess(cursor);
  if (!got.ok) {
    if (got.failure === "signed_out") redirect("/staff/signed-out");
    if (got.failure === "no_access") return <InlineScreen title={words.notRoleTitle} body={words.notRole} keep={keep} />;
    return <InlineScreen title={TEXT.unavailableTitle} body={TEXT.unavailableBody} keep={keep} />;
  }
  return (
    <>
      <Topbar title={words.title} envLabel={overview.environment.label} generatedAt={overview.generatedAt} />
      <EarlyAccessList page={got.data} lang={lang} keepRole={mock && role !== "owner" ? role : ""} first={cursor === null} actions={{ owner: overview.role === "owner" }} />
    </>
  );
}
