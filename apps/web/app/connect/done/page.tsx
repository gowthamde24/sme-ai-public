import { redirect } from "next/navigation";

import { finishOauthAction } from "@/app/app/tenants/[tenantId]/connectors/connectors-actions";
import { ConnectDone, type Initial } from "@/components/v2/app/connect/ConnectDone";
import { BRAND_NAME } from "@/design/brand";
import { wordsFor } from "@/i18n/app-words";
import { getLang } from "@/i18n/get-lang";
import { isCanonicalUuid } from "@/lib/api/crm";
import { CAL_RESULTS } from "@/lib/api/google-calendar";
import { requireUser } from "@/lib/auth/session";
import { readCrmReturn } from "@/lib/connectors/crm-return";
import { SHORT_NAMES } from "@/lib/connectors/tool-names";

export const metadata = { title: `Connecting · ${BRAND_NAME}` };
export const dynamic = "force-dynamic";

const first = (v: string | string[] | undefined): string | undefined => (Array.isArray(v) ? v[0] : v);

/**
 * /connect/done (owner, 5 Dec 2026): the SMALL page a sign-in at another tool lands on (the proxy rewrites the provider's way back to the Connectors or Calendar page to this, built only from the known words: lib/connectors/return-path.ts),
 * outside the app frame: a centred card with the mark, a spinner and "Connecting <Tool>…", then a tick and "<Tool> is connected. You can close this tab.", or one plain sentence and a button to try again. It saves the one-time ticket HERE
 * (the same action as before: Owner and Admin, the API decides again) and tells the first tab. Signed-in people only (the proxy asks; this asks again). A visit with nothing to say goes to the workspace.
 */
export default async function ConnectDonePage({ searchParams }: PageProps<"/connect/done">) {
  const q = await searchParams;
  const tenantId = first(q.t);
  if (!tenantId || !isCanonicalUuid(tenantId)) redirect("/app");
  await requireUser();
  const base = `/app/tenants/${tenantId}`;
  const crm = readCrmReturn(q);
  const calendar = first(q.google_calendar);
  const words = wordsFor(await getLang(), ["crm.oauth.", "crm.fail.", "gcal.res.", "cd."]);
  if (crm) {
    const initial: Initial = crm.result === "ready" && crm.ticket ? { kind: "saving" } : { kind: "say", key: crm.result === "denied" ? "crm.oauth.denied" : crm.result === "expired" ? "crm.oauth.expired" : "crm.oauth.error" };
    return (
      <ConnectDone
        words={words}
        brand={BRAND_NAME}
        tool={SHORT_NAMES[crm.connector] ?? crm.connector}
        connector={crm.connector}
        ticket={crm.ticket}
        initial={initial}
        finish={finishOauthAction.bind(null, tenantId)}
        appHref={`${base}/connectors?classic=1&open=${crm.connector}`}
        retryHref={`${base}/connectors?classic=1&open=${crm.connector}`}
        failWord={crm.result === "ready" ? "invalid" : crm.result}
      />
    );
  }
  if (calendar !== undefined) {
    const word = (CAL_RESULTS as readonly string[]).includes(calendar) ? calendar : "error";
    const initial: Initial = word === "connected" ? { kind: "done" } : { kind: "say", key: `gcal.res.${word}` };
    return <ConnectDone words={words} brand={BRAND_NAME} tool={SHORT_NAMES.google_calendar} connector="google_calendar" ticket={null} initial={initial} finish={null} appHref={`${base}/integrations/google-calendar`} retryHref={`${base}/integrations/google-calendar`} failWord={word} />;
  }
  redirect(`${base}/connectors`);
}
