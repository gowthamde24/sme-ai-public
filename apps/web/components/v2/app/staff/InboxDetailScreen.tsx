import { INBOX_BASE, refused } from "@/components/v2/app/staff/InboxScreens";
import { InboxThread } from "@/components/v2/app/staff/InboxThread";
import { InlineScreen } from "@/components/v2/app/staff/PlainScreens";
import { Topbar } from "@/components/v2/app/staff/Topbar";
import type { InboxKind } from "@/lib/staff/inbox";
import { readCanned, readInboxDetail } from "@/lib/staff/inbox-source";
import { INBOX } from "@/lib/staff/inbox-words";
import type { StaffState } from "@/lib/staff/load";

/** One request of an inbox (its own file: the list pages must not carry the detail's script). SERVER ONLY. */
/** `top` = what the page puts above the request (early access: its status and delete), so the contact page never carries that script. */
export async function InboxDetailScreen({ kind, id, state, top }: { kind: InboxKind; id: string; state: StaffState; top?: (row: { status: string; name: string }) => React.ReactNode }) {
  const { overview, keep } = state;
  if (!/^[0-9a-f-]{36}$/i.test(id)) return <InlineScreen title={INBOX.fail.not_found!} body={INBOX.back} keep={keep} />;
  const [got, canned] = await Promise.all([readInboxDetail(kind, id, overview.role), readCanned()]);
  if (!got.ok) return refused(got, keep);
  return (
    <>
      <Topbar title={got.data.row.name} envLabel={overview.environment.label} generatedAt={overview.generatedAt} />
      {top ? top(got.data.row) : null}
      <InboxThread kind={kind} d={got.data} base={INBOX_BASE[kind]} keep={keep} canned={canned} />
    </>
  );
}
