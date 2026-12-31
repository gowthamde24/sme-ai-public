import { notFound, redirect } from "next/navigation";

import { MessagesHub } from "@/components/v2/app/campaigns/MessagesHub";
import { messageTiles } from "@/components/v2/app/campaigns/messages-model";
import { pageMain } from "@/components/v2/app/ui";
import { wordsFor } from "@/i18n/app-words";
import { getLang } from "@/i18n/get-lang";
import { getBillingAccess } from "@/lib/api/billing-access";
import { listCampaigns } from "@/lib/api/campaigns";
import { ApiAuthError } from "@/lib/api/client";
import { hasModule } from "@/lib/packs/has";
import { marksScreens } from "@/lib/screens/flag";
import { schoolMessagesEnabled } from "@/lib/screens/school-messages";

import { CampaignsListPage } from "../campaigns/pages";
import { campaignContext } from "../campaigns/prelude";
import { BRAND_NAME } from "@/design/brand";

export const metadata = { title: `Announcements · ${BRAND_NAME}` };
export const dynamic = "force-dynamic";

/** /app/tenants/[tenantId]/announcements: messages to parents about an event, an exam or a holiday (job CS; module `programmes`), the service-message campaigns of a school. The Owner approves each once, as for any campaign. */
export default async function AnnouncementsRoute({ params, searchParams }: PageProps<"/app/tenants/[tenantId]/announcements">) {
  const { tenantId } = await params;
  const got = await campaignContext(tenantId);
  if (!got.ok) return got.page;
  if (!hasModule(got.ctx.pack, "programmes")) notFound();
  // "Messages to parents" (SCHOOL_MESSAGES_SCREENS): one way in for every kind of message; the list below is its older list
  if (await schoolMessagesEnabled(got.ctx.accessToken, tenantId)) {
    const lang = await getLang();
    const { accessToken, tenantId, tenant, pack } = got.ctx;
    const words = wordsFor(lang, ["msg.", "camp.kind.", "camp.status."]);
    const admin = tenant.role === "owner" || tenant.role === "admin";
    const access = await getBillingAccess(accessToken, tenantId).catch(() => null);
    const campaigns = await listCampaigns(accessToken, tenantId, {}).then((p) => p.items).catch((error: unknown) => (error instanceof ApiAuthError ? redirect("/login") : null));
    return (
      <main className={pageMain} lang={lang}>
        <MessagesHub title={words["msg.title"] ?? "Messages to parents"} base={`/app/tenants/${tenantId}`} words={{ ...words, "vi.lang.code": lang }} tiles={messageTiles(`/app/tenants/${tenantId}`, pack?.modules ?? [], { marks: admin && marksScreens() !== "off" })} campaigns={campaigns} canMake={tenant.role !== "viewer"} realOff={access?.demo === false} />
      </main>
    );
  }
  return CampaignsListPage({ ...got.ctx, raw: await searchParams, announcements: true });
}
