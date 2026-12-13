import { notFound, redirect } from "next/navigation";

import { HelpThread } from "@/components/v2/app/help/HelpRequests";
import { ApiDownV2 } from "@/components/v2/app/parts";
import { pageMain } from "@/components/v2/app/ui";
import { appT } from "@/i18n/app";
import { partsWords } from "@/i18n/app-words";
import { getLang } from "@/i18n/get-lang";
import { ApiAuthError, ApiRequestError } from "@/lib/api/client";
import { isCanonicalUuid } from "@/lib/api/crm";
import { escalate } from "@/lib/api/failure";
import { getHelp } from "@/lib/api/help-tickets";
import { requireUser } from "@/lib/auth/session";
import { helpScreens } from "@/lib/screens/flag";
import { BRAND_NAME } from "@/design/brand";

import { writeHelpAction } from "../../help-actions";

export const metadata = { title: `Help · ${BRAND_NAME}` };
export const dynamic = "force-dynamic";

/** One question to us and our answers (docs/contracts/help-tickets.md); "Write again" unless it is closed. Another workspace's question is a 404 (the API says so). */
export default async function HelpRequestPage({ params }: PageProps<"/app/tenants/[tenantId]/help/requests/[ticketId]">) {
  if (helpScreens() !== "on") notFound();
  const user = await requireUser();
  const { tenantId, ticketId } = await params;
  if (!isCanonicalUuid(tenantId) || !isCanonicalUuid(ticketId)) notFound();
  const lang = await getLang();
  const t = appT(lang);
  let ticket;
  try {
    ticket = await getHelp(user.accessToken, tenantId, ticketId);
  } catch (error) {
    if (error instanceof ApiAuthError) redirect("/login");
    if (error instanceof ApiRequestError && (error.status === 404 || error.status === 403)) notFound();
    escalate(error);
    return <ApiDownV2 words={await partsWords()} />;
  }
  return (
    <main className={pageMain} lang={lang}>
      <HelpThread ticket={ticket} t={t} lang={lang} base={`/app/tenants/${tenantId}`} action={writeHelpAction.bind(null, tenantId, ticketId)} />
    </main>
  );
}
