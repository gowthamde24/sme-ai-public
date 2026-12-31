import { notFound } from "next/navigation";

import { BRAND_NAME } from "@/design/brand";
import { isCanonicalUuid } from "@/lib/api/crm";
import { hasModule } from "@/lib/packs/has";

import { CampaignFormPage } from "../../../campaigns/pages";
import { campaignContext } from "../../../campaigns/prelude";

export const metadata = { title: `Change message · ${BRAND_NAME}` };
export const dynamic = "force-dynamic";

/** /app/tenants/[tenantId]/announcements/[campaignId]/edit: change a message to parents that is still a draft (or approved: it then goes back to draft). */
export default async function EditMessageRoute({ params }: PageProps<"/app/tenants/[tenantId]/announcements/[campaignId]/edit">) {
  const { tenantId, campaignId } = await params;
  if (!isCanonicalUuid(campaignId)) notFound();
  const got = await campaignContext(tenantId);
  if (!got.ok) return got.page;
  if (!hasModule(got.ctx.pack, "programmes")) notFound();
  return CampaignFormPage({ ...got.ctx, campaignId, announcements: true });
}
