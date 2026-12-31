import { notFound, redirect } from "next/navigation";

import { MessageConfirm } from "@/components/v2/app/campaigns/MessageConfirm";
import { clock12, type MessageKind } from "@/components/v2/app/campaigns/school-message";
import { pageMain } from "@/components/v2/app/ui";
import { BRAND_NAME } from "@/design/brand";
import { wordsFor } from "@/i18n/app-words";
import { getLang } from "@/i18n/get-lang";
import { ApiRequestError } from "@/lib/api/client";
import { getBillingAccess } from "@/lib/api/billing-access";
import { getCampaign, getPreview } from "@/lib/api/campaigns";
import { isCanonicalUuid } from "@/lib/api/crm";
import { hasModule } from "@/lib/packs/has";
import { schoolMessagesScreens } from "@/lib/screens/flag";

import { approveCampaignAction } from "../../../campaigns/actions";
import { campaignContext } from "../../../campaigns/prelude";

export const metadata = { title: `Check and send · ${BRAND_NAME}` };
export const dynamic = "force-dynamic";
const KINDS: readonly string[] = ["exam", "event", "holiday", "ptm", "info", "fee_due"];

/** /app/tenants/[tenantId]/announcements/[campaignId]/send: the one page before a message goes (31 Dec 2026): how many parents, when, the message as they read it, "Send to N parents". Only the Owner sends. */
export default async function SendMessageRoute({ params }: PageProps<"/app/tenants/[tenantId]/announcements/[campaignId]/send">) {
  const { tenantId, campaignId } = await params;
  if (schoolMessagesScreens() === "off" || !isCanonicalUuid(campaignId)) notFound();
  const got = await campaignContext(tenantId);
  if (!got.ok) return got.page;
  if (!hasModule(got.ctx.pack, "programmes")) notFound();
  const { accessToken, tenant } = got.ctx;
  let campaign;
  try {
    campaign = await getCampaign(accessToken, tenantId, campaignId);
  } catch (error) {
    if (error instanceof ApiRequestError && error.status === 404) notFound();
    throw error;
  }
  if (campaign.status !== "draft") redirect(`/app/tenants/${tenantId}/announcements/${campaignId}`);
  if (!KINDS.includes(campaign.kind)) notFound();
  const lang = await getLang();
  const [preview, access] = await Promise.all([getPreview(accessToken, tenantId, campaignId), getBillingAccess(accessToken, tenantId).catch(() => null)]);
  const bodies = [...new Set(preview.samples.map((s) => s.body))].slice(0, 3);
  return (
    <main className={pageMain} lang={lang}>
      <MessageConfirm
        base={`/app/tenants/${tenantId}`}
        words={wordsFor(lang, ["msf.", "msg.title"], ["today.err.generic"])}
        campaignId={campaignId}
        kind={campaign.kind as MessageKind}
        lang={lang}
        parents={preview.recipients}
        bodies={bodies}
        times={campaign.steps.map((s) => clock12(s.time))}
        sha={preview.samples_sha256}
        issues={preview.issues.map((i) => preview.issue_text[i] ?? i)}
        demo={access?.demo === true}
        canSend={tenant.role === "owner"}
        approve={approveCampaignAction.bind(null, tenantId)}
      />
    </main>
  );
}
