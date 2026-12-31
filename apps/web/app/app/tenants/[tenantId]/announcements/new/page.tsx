import { randomUUID } from "node:crypto";

import { notFound, redirect } from "next/navigation";

import { SchoolMessageForm } from "@/components/v2/app/campaigns/SchoolMessageForm";
import type { MessageKind } from "@/components/v2/app/campaigns/school-message";
import { pageMain } from "@/components/v2/app/ui";
import { BRAND_NAME } from "@/design/brand";
import { wordsFor } from "@/i18n/app-words";
import { getLang } from "@/i18n/get-lang";
import { getBillingAccess } from "@/lib/api/billing-access";
import { getCampaign } from "@/lib/api/campaigns";
import { isCanonicalUuid } from "@/lib/api/crm";
import { listProgrammes } from "@/lib/api/education";
import { hasModule } from "@/lib/packs/has";
import { schoolMessagesReal, schoolMessagesScreens } from "@/lib/screens/flag";

import { CampaignFormPage } from "../../campaigns/pages";
import { campaignContext } from "../../campaigns/prelude";
import { prepareMessageAction } from "../message-actions";

export const metadata = { title: `New message · ${BRAND_NAME}` };
export const dynamic = "force-dynamic";

const KINDS: readonly string[] = ["exam", "event", "holiday", "ptm", "info", "fee_due"];

/**
 * /app/tenants/[tenantId]/announcements/new: with "Messages to parents" on (SCHOOL_MESSAGES_SCREENS) a SIMPLE form for the kind chosen on the hub (`?kind=`): only its questions, who, when, and the message as a parent reads it (31 Dec 2026). Without the flag, the
 * older announcement form, as before. The page makes the campaign's id, so pressing "Check and send" twice is a retry.
 */
export default async function NewAnnouncementRoute({ params, searchParams }: PageProps<"/app/tenants/[tenantId]/announcements/new">) {
  const { tenantId } = await params;
  const got = await campaignContext(tenantId);
  if (!got.ok) return got.page;
  if (!hasModule(got.ctx.pack, "programmes")) notFound();
  const raw = await searchParams;
  if (schoolMessagesScreens() === "off") return CampaignFormPage({ ...got.ctx, campaignId: null, announcements: true, initialKind: raw.kind });
  const kind = typeof raw.kind === "string" && KINDS.includes(raw.kind) ? (raw.kind as MessageKind) : null;
  if (!kind || (kind === "fee_due" && !hasModule(got.ctx.pack, "fees"))) redirect(`/app/tenants/${tenantId}/announcements`);
  const lang = await getLang();
  const programmes = await listProgrammes(got.ctx.accessToken, tenantId).catch(() => []);
  // "Change" opens the form on the SAME draft (one sendable message, not two): only a draft of this school can be taken again
  let draftId: string = randomUUID();
  if (typeof raw.from === "string" && isCanonicalUuid(raw.from)) {
    const old = await getCampaign(got.ctx.accessToken, tenantId, raw.from).catch(() => null);
    if (old && old.status === "draft" && old.kind === kind) draftId = raw.from;
  }
  const words = wordsFor(lang, ["msf.", "msg.title", "msg.back", "msg.real.off"], ["today.err.generic", "camp.err.invalid"]);
  // a real business is told BEFORE it fills in the form that sending to real parents is not available yet (a demo business runs the whole way, simulated)
  const access = await getBillingAccess(got.ctx.accessToken, tenantId).catch(() => null);
  const realOff = access?.demo === false && !schoolMessagesReal();
  return (
    <main className={pageMain} lang={lang}>
      {realOff ? <p role="note" data-part="real-off" className="mb-4 max-w-3xl rounded-lg border border-line bg-surface-2 p-3 text-base">{words["msg.real.off"]}</p> : null}
      <SchoolMessageForm base={`/app/tenants/${tenantId}`} words={words} kind={kind} programmes={programmes} school={got.ctx.tenant.name ?? ""} lang={lang as "en"} campaignId={draftId} action={prepareMessageAction.bind(null, tenantId)} fromId={typeof raw.from === "string" ? raw.from : null} />
    </main>
  );
}
