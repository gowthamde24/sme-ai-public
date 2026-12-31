import { notFound, redirect } from "next/navigation";

import { audienceTo } from "@/components/v2/app/campaigns/audience-to";
import { mentionsChildName } from "@/components/v2/app/campaigns/info-rules";
import { MessageConfirm } from "@/components/v2/app/campaigns/MessageConfirm";
import { addDays, clock12, indiaClock, type MessageKind } from "@/components/v2/app/campaigns/school-message";
import { pageMain } from "@/components/v2/app/ui";
import { BRAND_NAME } from "@/design/brand";
import { wordsFor } from "@/i18n/app-words";
import { getLang } from "@/i18n/get-lang";
import { ApiAuthError, ApiRequestError } from "@/lib/api/client";
import { getBillingAccess } from "@/lib/api/billing-access";
import { getCampaign, getPreview } from "@/lib/api/campaigns";
import { isCanonicalUuid } from "@/lib/api/crm";
import { listProgrammes } from "@/lib/api/education";
import { hasModule } from "@/lib/packs/has";
import { schoolMessagesEnabled } from "@/lib/screens/school-messages";

import { approveCampaignAction } from "../../../campaigns/actions";
import { campaignContext } from "../../../campaigns/prelude";
import { studentFirstNames } from "../../child-names";

export const metadata = { title: `Check and send · ${BRAND_NAME}` };
export const dynamic = "force-dynamic";
const KINDS: readonly string[] = ["exam", "event", "holiday", "ptm", "info", "fee_due"];

/** /app/tenants/[tenantId]/announcements/[campaignId]/send: the one page before a message goes (31 Dec 2026): how many parents, when, the message as they read it, "Send to N parents". Only the Owner sends. */
export default async function SendMessageRoute({ params }: PageProps<"/app/tenants/[tenantId]/announcements/[campaignId]/send">) {
  const { tenantId, campaignId } = await params;
  if (!isCanonicalUuid(campaignId)) notFound();
  const got = await campaignContext(tenantId);
  if (!got.ok) return got.page;
  if (!(await schoolMessagesEnabled(got.ctx.accessToken, tenantId))) notFound();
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
  // a session that has ended goes to the sign-in page, never to an error page
  const [preview, access] = await Promise.all([getPreview(accessToken, tenantId, campaignId), getBillingAccess(accessToken, tenantId).catch(() => null)]).catch((error: unknown) => (error instanceof ApiAuthError ? redirect("/login") : Promise.reject(error)));
  // the SAVED steps, as the days they really fall on (the first day plus each offset), and which of them have gone by right now (India): shown as they are, never worked out again in the browser
  const nowIst = indiaClock();
  const anchor = preview.first_due;
  const saved = campaign.kind === "fee_due" || !anchor ? [] : campaign.steps.map((s) => ({ day: addDays(anchor, s.offset_days), time: s.time })).sort((a, b) => (a.day + a.time).localeCompare(b.day + b.time)).map((s) => ({ ...s, past: s.day < nowIst.day || (s.day === nowIst.day && Number(s.time.slice(0, 2)) * 60 + Number(s.time.slice(3, 5)) <= nowIst.minutes) }));
  // WHO gets it is read from what was SAVED (the campaign's own audience, by id, against the school's class list), never from the browser or the name
  const programmes = campaign.kind === "fee_due" ? [] : await listProgrammes(accessToken, tenantId).catch(() => null);
  const to = campaign.kind === "fee_due" ? ({ kind: "all" } as const) : audienceTo(campaign.audience_filter, programmes ?? []);
  // "Is this about one child?": a whole word of the saved message that is a first name of the students it goes to (the class or section by id, or the whole school), worked out HERE so the Owner sees it on any phone; only a warning
  const scope = to.kind === "class" ? { programmeId: to.programmeId, ...(to.groupId ? { groupId: to.groupId } : {}) } : to.kind === "all" && campaign.kind !== "fee_due" ? {} : null;
  const found = scope ? await studentFirstNames(accessToken, tenantId, scope) : null;
  const warnName = found ? mentionsChildName(campaign.message_text, found.names) : false;
  const namePartial = found ? !found.complete && !warnName : false;
  const bodies = [...new Set(preview.samples.map((s) => s.body))].slice(0, 3);
  return (
    <main className={pageMain} lang={lang}>
      <MessageConfirm
        base={`/app/tenants/${tenantId}`}
        words={wordsFor(lang, ["msf.", "msg.title"], ["msg.real.off", "today.err.generic", "today.err.mfa", "today.err.mfa.link", "camp.ap.switchoff.now"])}
        campaignId={campaignId}
        kind={campaign.kind as MessageKind}
        lang={lang}
        parents={preview.recipients}
        bodies={bodies}
        saved={saved}
        today={nowIst.day}
        times={campaign.steps.map((s) => clock12(s.time))}
        sha={preview.samples_sha256}
        issues={preview.issues.map((i) => preview.issue_text[i] ?? i)}
        demo={access?.demo === true}
        toClass={to.kind === "class" ? to.name : ""}
        toUnknown={to.kind === "unknown"}
        warnName={warnName}
        namePartial={namePartial}
        realOff={access?.demo === false}
        sendingOn={preview.sending_on}
        canSend={tenant.role === "owner"}
        approve={approveCampaignAction.bind(null, tenantId)}
      />
    </main>
  );
}
