import { notFound } from "next/navigation";
import Link from "next/link";
import type { Metadata } from "next";

import { PageTop } from "@/components/v2/app/parts";
import { GroupPage } from "@/components/v2/app/settings-groups/SettingsRows";
import { link, pageMain } from "@/components/v2/app/ui";
import { BRAND_NAME } from "@/design/brand";
import { appV4, jobsScreens } from "@/lib/screens/flag";

import { groupContext, rowOf } from "../group";

export const metadata: Metadata = { title: `Calls and messages · ${BRAND_NAME}` };
export const dynamic = "force-dynamic";

/** Settings > Calls and messages (Owner and Admin): the phone number, the night hours and automatic sending (Owner), alerts and limits; the do-not-call list behind More. Rows open the sections that hold them today. */
export default async function CallsGroup({ params }: PageProps<"/app/tenants/[tenantId]/settings/calls">) {
  const { tenantId } = await params;
  const { words, admin, role, base } = await groupContext(tenantId);
  if (!admin) notFound();
  const all = `${base}/settings/all`;
  const rows = [
    rowOf(words, "phone", `${base}/phone-number`),
    ...(role === "owner" ? [rowOf(words, "night", `${all}?section=agent`)] : []),
    ...(appV4() ? [rowOf(words, "alerts", `${all}?section=notifications`), rowOf(words, "limits", `${all}?section=limits`)] : []),
  ];
  const more = jobsScreens() !== "off" ? [rowOf(words, "dnc", `${base}/do-not-call`)] : [];
  return (
    <main className={pageMain}>
      <PageTop title={words["sg.g.calls"] ?? "Calls and messages"} />
      <GroupPage words={words} promise={words["sg.p.calls"] ?? ""} rows={rows} more={more} back={<Link href={`${base}/settings`} className={link}>{words["sg.back"]}</Link>} />
    </main>
  );
}
