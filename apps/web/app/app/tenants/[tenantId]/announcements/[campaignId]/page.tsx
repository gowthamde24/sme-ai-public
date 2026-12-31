import { notFound, redirect } from "next/navigation";

import { MessageResult } from "@/components/v2/app/campaigns/MessageResult";
import { pageMain } from "@/components/v2/app/ui";
import { BRAND_NAME } from "@/design/brand";
import { wordsFor } from "@/i18n/app-words";
import { getLang } from "@/i18n/get-lang";
import { ApiRequestError } from "@/lib/api/client";
import { getCampaign, getResults, listRecipients, listSimulations } from "@/lib/api/campaigns";
import { isCanonicalUuid } from "@/lib/api/crm";
import { hasModule } from "@/lib/packs/has";
import { schoolMessagesScreens } from "@/lib/screens/flag";

import { CampaignPage } from "../../campaigns/pages";
import { campaignContext } from "../../campaigns/prelude";
import { campaignWords } from "../../campaigns/campaign-words";

export const metadata = { title: `Message · ${BRAND_NAME}` };
export const dynamic = "force-dynamic";

/**
 * /app/tenants/[tenantId]/announcements/[campaignId]: one message to parents under "Messages to parents". With the simple screens on (31 Dec 2026): before it is sent, the page that checks it; after, ONE page: what happened, the message, who gets it. With the screens off: the
 * campaign's own four tabs, as before.
 */
export default async function MessageRoute({ params, searchParams }: PageProps<"/app/tenants/[tenantId]/announcements/[campaignId]">) {
  const { tenantId, campaignId } = await params;
  const got = await campaignContext(tenantId);
  if (!got.ok) return got.page;
  if (!hasModule(got.ctx.pack, "programmes")) notFound();
  if (schoolMessagesScreens() === "off") return CampaignPage({ ...got.ctx, campaignId, raw: await searchParams, section: "announcements" });
  if (!isCanonicalUuid(campaignId)) notFound();
  const { accessToken, tenant } = got.ctx;
  let campaign;
  try {
    campaign = await getCampaign(accessToken, tenantId, campaignId);
  } catch (error) {
    if (error instanceof ApiRequestError && error.status === 404) notFound();
    throw error;
  }
  if (campaign.status === "draft") redirect(`/app/tenants/${tenantId}/announcements/${campaignId}/send`);
  const lang = await getLang();
  const [results, simulations, who] = await Promise.all([getResults(accessToken, tenantId, campaignId), listSimulations(accessToken, tenantId, campaignId).catch(() => []), listRecipients(accessToken, tenantId, campaignId, { limit: 20 }).catch(() => [])]);
  return (
    <main className={pageMain} lang={lang}>
      <MessageResult base={`/app/tenants/${tenantId}`} words={{ ...campaignWords(lang), ...wordsFor(lang, ["msf.r.", "msg.parents", "msg.back"]), "vi.lang.code": lang }} campaign={campaign} results={results} simulations={simulations} who={who} school={tenant.name ?? ""} />
    </main>
  );
}
