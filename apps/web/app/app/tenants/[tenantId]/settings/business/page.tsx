import { PageTop } from "@/components/v2/app/parts";
import { GroupPage } from "@/components/v2/app/settings-groups/SettingsRows";
import { link, pageMain } from "@/components/v2/app/ui";
import Link from "next/link";
import type { Metadata } from "next";

import { BRAND_NAME } from "@/design/brand";

import { groupContext, rowOf } from "../group";

export const metadata: Metadata = { title: `Your business · ${BRAND_NAME}` };
export const dynamic = "force-dynamic";

/** Settings > Your business: the business details, the team and the person's own profile; the fields for customers and products behind More (admins). Rows that open the sections of /settings/all until each is rebuilt here. */
export default async function BusinessGroup({ params }: PageProps<"/app/tenants/[tenantId]/settings/business">) {
  const { tenantId } = await params;
  const { words, admin, base } = await groupContext(tenantId);
  const all = `${base}/settings/all`;
  const rows = [...(admin ? [rowOf(words, "business", `${all}?section=business`)] : []), rowOf(words, "members", `${all}?section=members`), rowOf(words, "profile", `${all}?section=profile`)];
  const more = admin ? [rowOf(words, "fields", `${all}?section=fields`)] : [];
  return (
    <main className={pageMain}>
      <PageTop title={words["sg.g.business"] ?? "Your business"} />
      <GroupPage words={words} promise={words["sg.p.business"] ?? ""} rows={rows} more={more} back={<Link href={`${base}/settings`} className={link}>{words["sg.back"]}</Link>} />
    </main>
  );
}
