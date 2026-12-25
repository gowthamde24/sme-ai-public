import { notFound, redirect } from "next/navigation";

import { isCanonicalUuid } from "@/lib/api/crm";

export const dynamic = "force-dynamic";

/**
 * /app/tenants/[tenantId]/campaigns/[campaignId]/call-settings: the old address of one campaign's own call settings and first sentence (job DQ part 3). No call reads either of them (checked 25 Dec 2026), so the
 * page and its card are not shown; the address opens the campaign, and the API keeps what was saved. When calls read them, the form is still there: CallSettingsAdvanced and OpeningLine with `campaign`.
 */
export default async function CampaignCallSettingsRoute({ params }: PageProps<"/app/tenants/[tenantId]/campaigns/[campaignId]/call-settings">) {
  const { tenantId, campaignId } = await params;
  if (!isCanonicalUuid(tenantId) || !isCanonicalUuid(campaignId)) notFound();
  redirect(`/app/tenants/${tenantId}/campaigns/${campaignId}`);
}
