import { notFound, redirect } from "next/navigation";

import { HelpRequestList } from "@/components/v2/app/help/HelpRequests";
import { ApiDownV2 } from "@/components/v2/app/parts";
import { pageMain } from "@/components/v2/app/ui";
import { appT } from "@/i18n/app";
import { partsWords } from "@/i18n/app-words";
import { getLang } from "@/i18n/get-lang";
import { ApiAuthError, ApiRequestError } from "@/lib/api/client";
import { isCanonicalUuid } from "@/lib/api/crm";
import { escalate } from "@/lib/api/failure";
import { listHelp } from "@/lib/api/help-tickets";
import { requireUser } from "@/lib/auth/session";
import { helpScreens } from "@/lib/screens/flag";
import { BRAND_NAME } from "@/design/brand";

import { newHelpAction } from "../help-actions";

export const metadata = { title: `Help · ${BRAND_NAME}` };
export const dynamic = "force-dynamic";

/** /app/tenants/[tenantId]/help/requests: the shop's questions to us (docs/contracts/help-tickets.md). Not there unless HELP_SCREENS=1 and the API's list answers (it is a 404 while the API's switch is off). */
export default async function HelpRequestsPage({ params }: PageProps<"/app/tenants/[tenantId]/help/requests">) {
  if (helpScreens() !== "on") notFound();
  const user = await requireUser();
  const { tenantId } = await params;
  if (!isCanonicalUuid(tenantId)) notFound();
  const lang = await getLang();
  const t = appT(lang);
  const base = `/app/tenants/${tenantId}`;
  let items;
  try {
    items = await listHelp(user.accessToken, tenantId);
  } catch (error) {
    if (error instanceof ApiAuthError) redirect("/login");
    if (error instanceof ApiRequestError && error.status === 404) notFound();
    if (error instanceof ApiRequestError && error.status === 403) {
      return (
        <main className={pageMain} lang={lang}>
          <p role="status" className="text-base text-muted" data-part="help-forbidden">{t("help.req.err.forbidden")}</p>
        </main>
      );
    }
    escalate(error);
    return <ApiDownV2 words={await partsWords()} />;
  }
  return (
    <main className={pageMain} lang={lang}>
      <HelpRequestList items={items} t={t} lang={lang} base={base} action={newHelpAction.bind(null, tenantId)} />
    </main>
  );
}
