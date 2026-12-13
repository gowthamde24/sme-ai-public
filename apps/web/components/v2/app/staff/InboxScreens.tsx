import { redirect } from "next/navigation";

import { InboxList } from "@/components/v2/app/staff/InboxList";
import { InlineScreen } from "@/components/v2/app/staff/PlainScreens";
import { Topbar } from "@/components/v2/app/staff/Topbar";
import { type InboxKind, STATUSES, markerOf } from "@/lib/staff/inbox";
import { readInboxList } from "@/lib/staff/inbox-source";
import { INBOX } from "@/lib/staff/inbox-words";
import type { StaffState } from "@/lib/staff/load";
import type { Result } from "@/lib/staff/source";
import { TEXT } from "@/lib/staff/words";

/** The two inbox screens (list and one request) for both kinds; the pages only choose the kind. A refusal is plain words; 404 on the early-access inbox = the old list (the page decides). SERVER ONLY. */
export const INBOX_BASE: Record<InboxKind, string> = { contact: "/staff/contacts", early: "/staff/early-access" };

export function refused(got: Result<unknown> & { ok: false }, keep: string) {
  if (got.failure === "signed_out") redirect("/staff/signed-out");
  if (got.failure === "no_access") return <InlineScreen title={TEXT.noAccessTitle} body={TEXT.noAccessBody} keep={keep} />;
  if (got.failure === "not_found") return <InlineScreen title={INBOX.fail.not_found!} body={INBOX.oldList} keep={keep} />;
  return <InlineScreen title={TEXT.unavailableTitle} body={got.ref ? `${TEXT.unavailableBody} (${got.ref})` : TEXT.unavailableBody} keep={keep} />;
}

export async function InboxListScreen({ kind, state, query }: { kind: InboxKind; state: StaffState; query: Record<string, string | string[] | undefined> }) {
  const { overview, keep } = state;
  const status = typeof query.status === "string" && [...STATUSES[kind], "all"].includes(query.status) ? query.status : "all";
  const marker = markerOf(query);
  const got = await readInboxList(kind, status, overview.role, marker);
  if (!got.ok) return got.failure === "not_found" ? null : refused(got, keep);
  return (
    <>
      <Topbar title={INBOX.titles[kind]} envLabel={overview.environment.label} generatedAt={overview.generatedAt} />
      <InboxList kind={kind} list={got.data} status={status} base={INBOX_BASE[kind]} keep={keep} paged={marker !== null} />
    </>
  );
}
