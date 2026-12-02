import Link from "next/link";
import type { Metadata } from "next";

import { PageTop } from "@/components/v2/app/parts";
import { GroupPage } from "@/components/v2/app/settings-groups/SettingsRows";
import { link, pageMain } from "@/components/v2/app/ui";
import { BRAND_NAME } from "@/design/brand";

import { groupContext, rowOf } from "../group";

export const metadata: Metadata = { title: `Account and safety · ${BRAND_NAME}` };
export const dynamic = "force-dynamic";

/** Settings > Account and safety (every member): two-step sign-in, what we keep, your data, language and look; developers and connected apps behind More (Owner and Admin). Rows open the sections of /settings/all until each is rebuilt here. */
export default async function AccountGroup({ params }: PageProps<"/app/tenants/[tenantId]/settings/account">) {
  const { tenantId } = await params;
  const { words, admin, base } = await groupContext(tenantId);
  const all = `${base}/settings/all`;
  const rows = [rowOf(words, "security", `${all}?section=security`), rowOf(words, "privacy", `${all}?section=privacy`), rowOf(words, "data", `${all}?section=data`), rowOf(words, "language", `${all}?section=language`)];
  const more = admin ? [rowOf(words, "developers", `${base}/developers`), rowOf(words, "integrations", `${base}/integrations`)] : [];
  return (
    <main className={pageMain}>
      <PageTop title={words["sg.g.account"] ?? "Account and safety"} />
      <GroupPage words={words} promise={words["sg.p.account"] ?? ""} rows={rows} more={more} back={<Link href={`${base}/settings`} className={link}>{words["sg.back"]}</Link>} />
    </main>
  );
}
