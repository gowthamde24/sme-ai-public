import { notFound } from "next/navigation";
import Link from "next/link";
import type { Metadata } from "next";

import { PageTop } from "@/components/v2/app/parts";
import { GroupPage } from "@/components/v2/app/settings-groups/SettingsRows";
import { link, pageMain } from "@/components/v2/app/ui";
import { BRAND_NAME } from "@/design/brand";
import { appV4, employeeScreens } from "@/lib/screens/flag";

import { groupContext, rowOf } from "../group";

export const metadata: Metadata = { title: `Your assistant · ${BRAND_NAME}` };
export const dynamic = "force-dynamic";

/** Settings > Your assistant (Owner and Admin): the voice, what it knows, what it may do on its own and a practice call; employees, quote rules and "Everything it did" behind More. Rows open the pages that hold them today. */
export default async function AssistantGroup({ params }: PageProps<"/app/tenants/[tenantId]/settings/assistant">) {
  const { tenantId } = await params;
  const { words, admin, base } = await groupContext(tenantId);
  if (!admin) notFound();
  const training = `${base}/ai-team/training`;
  const rows = [rowOf(words, "voice", `${training}?section=voice`), rowOf(words, "knowledge", `${training}?section=knowledge`), rowOf(words, "rules", `${training}?section=rules`), rowOf(words, "practice", `${training}?section=practice`)];
  const more = [...(employeeScreens() !== "off" ? [rowOf(words, "employees", `${base}/employees`)] : []), rowOf(words, "quotes", `${base}/settings/all?section=quotes`), ...(appV4() ? [rowOf(words, "activity", `${base}/everything`)] : [])];
  return (
    <main className={pageMain}>
      <PageTop title={words["sg.g.assistant"] ?? "Your assistant"} />
      <GroupPage words={words} promise={words["sg.p.assistant"] ?? ""} rows={rows} more={more} back={<Link href={`${base}/settings`} className={link}>{words["sg.back"]}</Link>} />
    </main>
  );
}
