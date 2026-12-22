import Link from "next/link";
import { notFound, redirect } from "next/navigation";

import { doorBox } from "@/components/v2/app/door/DoorSlot";
import { PageTop } from "@/components/v2/app/parts";
import { btnQuiet, pageMain } from "@/components/v2/app/ui";
import { VisitListForm } from "@/components/v2/app/visit-list/VisitListForm";
import { todayInIndia } from "@/components/v2/app/visits/dates";
import { BRAND_NAME } from "@/design/brand";
import { wordsFor } from "@/i18n/app-words";
import { getLang } from "@/i18n/get-lang";
import { ApiAuthError } from "@/lib/api/client";
import { escalate } from "@/lib/api/failure";
import { getProfile } from "@/lib/api/profile";
import { readVisitSettings } from "@/lib/api/visit-lists";
import { businessLanguage } from "@/lib/assistant/business-language";
import { clock } from "@/lib/clock";
import { taskScreens } from "@/lib/screens/flag";

import { leadDeskContext } from "../lead-desk-prelude";
import { addVisitListAction, planVisitListAction } from "./actions";

export const metadata = { title: `People who visited · ${BRAND_NAME}` };
export const dynamic = "force-dynamic";

/**
 * /app/tenants/[tenantId]/visit-list (owner's line RC-VISIT1): a list of people who visited or spoke to the shop and agreed to a call, each with the day and what they asked. One way of "Add leads". Not there (404) while the API's own
 * switch is off, or while the task screens (the approval) are off. Owner, Admin and Sales.
 */
export default async function VisitListRoute({ params, searchParams }: PageProps<"/app/tenants/[tenantId]/visit-list">) {
  if (taskScreens() === "off") notFound();
  const { tenantId } = await params;
  const got = await leadDeskContext(tenantId, ["owner", "admin", "sales"]);
  if (!got.ok) return got.page;
  const { accessToken, role } = got.ctx;
  const lang = await getLang();
  let settings;
  let profile;
  try {
    [settings, profile] = await Promise.all([readVisitSettings(accessToken, tenantId, lang), getProfile(accessToken, tenantId).catch((e) => (e instanceof ApiAuthError ? Promise.reject(e) : null))]);
  } catch (error) {
    if (error instanceof ApiAuthError) redirect("/login");
    escalate(error);
    throw error;
  }
  if (!settings) notFound();
  const words = wordsFor(lang, ["vl."], ["li.choose.other"]);
  const base = `/app/tenants/${tenantId}`;
  const door = await doorBox({ token: accessToken, tenantId, role, lang, back: "/visit-list", answer: (await searchParams).door });
  return (
    <main className={pageMain} lang={lang}>
      <PageTop title={words["vl.title"]} sub={words["vl.sub"]} action={<Link href={`${base}/import`} className={btnQuiet}>{words["li.choose.other"]}</Link>} />
      {door}
      <VisitListForm words={words} lang={lang} base={base} settings={settings} today={todayInIndia(clock())} actions={{ add: addVisitListAction.bind(null, tenantId), plan: planVisitListAction.bind(null, tenantId, businessLanguage(profile?.languages ?? []) ?? lang) }} />
    </main>
  );
}
