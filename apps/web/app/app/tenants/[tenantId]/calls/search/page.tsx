import Link from "next/link";
import type { Metadata } from "next";
import { notFound, redirect } from "next/navigation";

import { CallSearch } from "@/components/v2/app/call-search/CallSearch";
import { PageTop } from "@/components/v2/app/parts";
import { link, pageMain } from "@/components/v2/app/ui";
import { BRAND_NAME } from "@/design/brand";
import { wordsFor } from "@/i18n/app-words";
import { getLang } from "@/i18n/get-lang";
import { ApiAuthError, ApiRequestError, fetchTenant } from "@/lib/api/client";
import { isCanonicalUuid } from "@/lib/api/crm";
import { escalate } from "@/lib/api/failure";
import { requireUser } from "@/lib/auth/session";
import { callSearchScreens } from "@/lib/screens/flag";

import { searchCallsAction } from "./actions";

export const metadata: Metadata = { title: `Search inside calls · ${BRAND_NAME}` };
export const dynamic = "force-dynamic";

/**
 * /app/tenants/[tenantId]/calls/search (CALL_SEARCH_SCREENS; Owner and Admin, the others get a 404): search the words said on calls (C1's POST /calls/search). A page of its own so the Calls page pays nothing for it. The words are typed in the page and
 * sent by a server action: they are never in the address.
 */
export default async function CallSearchRoute({ params }: PageProps<"/app/tenants/[tenantId]/calls/search">) {
  if (!callSearchScreens()) notFound();
  const { tenantId } = await params;
  if (!isCanonicalUuid(tenantId)) notFound();
  const user = await requireUser();
  let role: string;
  try {
    role = (await fetchTenant(user.accessToken, tenantId)).role;
  } catch (error) {
    if (error instanceof ApiAuthError) redirect("/login");
    if (error instanceof ApiRequestError && error.status === 404) notFound();
    escalate(error);
    throw error;
  }
  if (role !== "owner" && role !== "admin") notFound();
  const lang = await getLang();
  const words = wordsFor(lang, ["cs.", "calls6.title"]);
  const base = `/app/tenants/${tenantId}`;
  return (
    <main className={pageMain} lang={lang}>
      <PageTop title={words["cs.title"] ?? "Search inside calls"} />
      <p className="mt-3">
        <Link href={`${base}/calls`} className={link}>
          {words["cs.back"] ?? "Back to Calls"}
        </Link>
      </p>
      <div className="mt-4 max-w-3xl">
        <CallSearch words={words} lang={lang} base={base} search={searchCallsAction.bind(null, tenantId)} keptHref={`${base}/settings/calls/text-retention`} />
      </div>
    </main>
  );
}
