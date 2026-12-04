import Link from "next/link";
import { notFound, redirect } from "next/navigation";

import { PartProblem } from "@/components/v2/app/cc/PartProblem";
import { ApiDownV2, BackLink, PageTop } from "@/components/v2/app/parts";
import { SetupFlowView } from "@/components/v2/app/setup-flow/SetupFlowView";
import { pageH2, pageMain, warnBox } from "@/components/v2/app/ui";
import { makeT } from "@/components/v2/app/words";
import { BRAND_NAME } from "@/design/brand";
import { partsWords, wordsFor } from "@/i18n/app-words";
import { getLang } from "@/i18n/get-lang";
import { ApiAuthError, ApiRequestError, fetchTenant } from "@/lib/api/client";
import { isCanonicalUuid } from "@/lib/api/crm";
import { escalate } from "@/lib/api/failure";
import { settle } from "@/lib/api/part";
import { getFlowResults, getSetupFlow, listSetupFlows, type FlowPage, type FlowResults, type SetupFlow } from "@/lib/api/setup-flow";
import { requireUser } from "@/lib/auth/session";
import { setupFlowScreens } from "@/lib/screens/flag";
import { SAMPLE_FLOW, SAMPLE_RESULTS } from "@/lib/setup-flow-sample";

import { approveFlowAction, cancelFlowAction, morePeopleAction, refreshFlowAction, runFlowAction, savePlanAction, startFlowAction } from "./actions";

export const metadata = { title: `Easy setup · ${BRAND_NAME}` };
export const dynamic = "force-dynamic";

/**
 * The one easy setup flow (C1's docs/contracts/setup-flow.md): Tell, Review, Approve, Results. Owner and Admin (Sales and Viewer: not there). Behind SETUP_FLOW_SCREENS (off: not there); `mock` draws a made-up plan nothing can change.
 * `?flow=<id>` opens one flow; without it the person can start a new one and sees the earlier ones.
 */
export default async function SetupFlowPage({ params, searchParams }: PageProps<"/app/tenants/[tenantId]/my-assistant/setup-flow">) {
  const mode = setupFlowScreens();
  const user = await requireUser();
  const { tenantId } = await params;
  if (!isCanonicalUuid(tenantId) || mode === "off") notFound();
  let role;
  try {
    role = (await fetchTenant(user.accessToken, tenantId)).role;
  } catch (error) {
    if (error instanceof ApiAuthError) redirect("/login");
    if (error instanceof ApiRequestError && error.status === 404) notFound();
    escalate(error);
    return <ApiDownV2 words={await partsWords()} />;
  }
  if (role !== "owner" && role !== "admin") notFound();
  const lang = await getLang();
  const words = wordsFor(lang, ["sf."]);
  const problemWords = wordsFor(lang, ["problem.", "apierr."]);
  const t = makeT(words);
  const base = `/app/tenants/${tenantId}/my-assistant/setup-flow`;
  const raw = (await searchParams).flow;
  const flowId = typeof raw === "string" && isCanonicalUuid(raw) ? raw : null;
  let flow: Awaited<ReturnType<typeof settle<{ flow: SetupFlow; results: FlowResults | null }>>> | null = null;
  let earlier: Awaited<ReturnType<typeof settle<FlowPage>>> | null = null;
  try {
    if (flowId || mode === "mock") {
      flow = await settle(async () => {
        if (mode === "mock") return { flow: SAMPLE_FLOW, results: SAMPLE_RESULTS };
        const f = await getSetupFlow(user.accessToken, tenantId, flowId as string);
        const results = f.state === "drafted" || f.state === "reviewing" || f.state === "approved" ? null : await getFlowResults(user.accessToken, tenantId, f.id).catch(() => null);
        return { flow: f, results };
      });
    } else {
      earlier = await settle(async () => listSetupFlows(user.accessToken, tenantId));
    }
  } catch (error) {
    if (error instanceof ApiAuthError) redirect("/login");
    escalate(error);
    throw error;
  }
  const isOwner = role === "owner";
  const actions =
    mode === "on"
      ? {
          start: startFlowAction.bind(null, tenantId),
          save: savePlanAction.bind(null, tenantId),
          approve: approveFlowAction.bind(null, tenantId),
          run: runFlowAction.bind(null, tenantId),
          cancel: cancelFlowAction.bind(null, tenantId),
          refresh: refreshFlowAction.bind(null, tenantId),
          more: morePeopleAction.bind(null, tenantId),
        }
      : undefined;
  return (
    <main className={pageMain} lang={lang}>
      <BackLink href={`/app/tenants/${tenantId}`} label={t("sf.back")} />
      <PageTop title={t("sf.title")} sub={t("sf.sub")} />
      {mode === "mock" ? <p data-part="sf-simulated" className={warnBox}>{t("sf.simulated")}</p> : null}
      {flow && !flow.ok ? (
        <PartProblem kind={flow.kind} retryAfter={flow.retryAfter} words={problemWords} title={t("sf.title")} />
      ) : (
        <SetupFlowView words={words} initial={flow?.ok ? flow.data.flow : null} results={flow?.ok ? flow.data.results : null} canWrite isOwner={isOwner} actions={actions} base={base} />
      )}
      {earlier?.ok && earlier.data.items.length > 0 ? (
        <section aria-labelledby="sf-earlier">
          <h2 id="sf-earlier" className={pageH2}>
            {t("sf.earlier")}
          </h2>
          <ul className="m-0 flex list-none flex-col gap-1 p-0">
            {earlier.data.items.map((f) => (
              <li key={f.id} className="flex flex-wrap items-baseline gap-3 border-t border-line py-2">
                <Link href={`${base}?flow=${f.id}`} className="font-semibold text-brand-text [overflow-wrap:anywhere]" lang="en">
                  {f.sentence}
                </Link>
                <span className="text-sm text-muted">{t(`sf.state.${f.state}`)}</span>
              </li>
            ))}
          </ul>
        </section>
      ) : null}
      {earlier && !earlier.ok ? <PartProblem kind={earlier.kind} retryAfter={earlier.retryAfter} words={problemWords} title={t("sf.earlier")} /> : null}
    </main>
  );
}
