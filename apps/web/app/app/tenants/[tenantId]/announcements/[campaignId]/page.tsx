import { notFound } from "next/navigation";

import { BRAND_NAME } from "@/design/brand";
import { hasModule } from "@/lib/packs/has";

import { CampaignPage } from "../../campaigns/pages";
import { campaignContext } from "../../campaigns/prelude";

export const metadata = { title: `Message · ${BRAND_NAME}` };
export const dynamic = "force-dynamic";

/** /app/tenants/[tenantId]/announcements/[campaignId]: one message to parents (31 Dec 2026), the same four tabs as a campaign, but under "Messages to parents": that menu row stays the current one and the way back is "All messages". */
export default async function MessageRoute({ params, searchParams }: PageProps<"/app/tenants/[tenantId]/announcements/[campaignId]">) {
  const { tenantId, campaignId } = await params;
  const got = await campaignContext(tenantId);
  if (!got.ok) return got.page;
  if (!hasModule(got.ctx.pack, "programmes")) notFound();
  return CampaignPage({ ...got.ctx, campaignId, raw: await searchParams, section: "announcements" });
}
