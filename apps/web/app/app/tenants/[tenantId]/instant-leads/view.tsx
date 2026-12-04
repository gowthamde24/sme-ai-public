import { notFound, redirect } from "next/navigation";

import { Activity, CallingNote, Queue, SourceChips, SourceState } from "@/components/v2/app/instant-leads/InstantLeads";
import { ApiDownV2, PageTop } from "@/components/v2/app/parts";
import { pageMain, warnBox } from "@/components/v2/app/ui";
import { makeT } from "@/components/v2/app/words";
import { partsWords, wordsFor } from "@/i18n/app-words";
import { getLang } from "@/i18n/get-lang";
import { ApiAuthError, ApiRequestError, fetchTenant } from "@/lib/api/client";
import { isCanonicalUuid } from "@/lib/api/crm";
import { escalate } from "@/lib/api/failure";
import { fetchActivity, fetchQueue, fetchSummary } from "@/lib/api/instant-leads";
import { requireUser } from "@/lib/auth/session";
import { MOCK_SUMMARY, mockActivity, mockQueue } from "@/lib/instant-leads/fixtures";
import { isCallState, isSourceKey, type Arrival, type Page, type Queued, type Summary } from "@/lib/instant-leads/types";
import { instagramDmScreens, instantLeadsScreens } from "@/lib/screens/flag";

type Query = Record<string, string | string[] | undefined>;
const one = (v: string | string[] | undefined) => (typeof v === "string" ? v : "");
/** The API's cursor is opaque: it goes back as it came, but only in the shape a cursor can have. */
const cursorOf = (v: string) => (/^[A-Za-z0-9_\-=.:+/]{1,500}$/.test(v) ? v : null);

/**
 * Instant leads, Activity and Queue (C1's docs/contracts/instant-leads.md): Owner, Admin and Sales; a Viewer gets "not found" (the API answers 403). Behind INSTANT_LEADS_SCREENS (off by default: neither page nor menu
 * entry exists). `mock` draws made-up rows for review.
 */
export async function InstantLeadsView({ view, tenantId, query }: { view: "activity" | "queue"; tenantId: string; query: Query }) {
  const mode = instantLeadsScreens();
  const user = await requireUser();
  if (!isCanonicalUuid(tenantId) || mode === "off") notFound();
  const down = async () => <ApiDownV2 words={await partsWords()} />;
  let role;
  try {
    role = (await fetchTenant(user.accessToken, tenantId)).role;
  } catch (error) {
    if (error instanceof ApiAuthError) redirect("/login");
    if (error instanceof ApiRequestError && error.status === 404) notFound();
    escalate(error);
    return down();
  }
  if (role === "viewer") notFound();
  const source = isSourceKey(one(query.source)) ? (one(query.source) as Summary["sources"][number]["key"]) : "all";
  const callWord = one(query.call);
  const call = view === "activity" && isCallState(callWord) ? callWord : null;
  const cursor = cursorOf(one(query.cursor));
  let summary: Summary;
  try {
    summary = mode === "mock" ? MOCK_SUMMARY : await fetchSummary(user.accessToken, tenantId);
  } catch (error) {
    if (error instanceof ApiAuthError) redirect("/login");
    if (error instanceof ApiRequestError && error.status === 403) notFound();
    escalate(error);
    return down();
  }
  // Instagram messages are paused: their source is not offered unless switched on, or unless enquiries are already counted under it (those stay findable)
  if (!instagramDmScreens()) summary = { ...summary, sources: summary.sources.filter((s) => s.key !== "instagram_dm" || s.countTotal > 0) };
  // the list failing leaves the page with its sources and the calling note, and says so
  const rows = async <T,>(load: () => Promise<Page<T>>): Promise<Page<T> | null> => {
    try {
      return await load();
    } catch (error) {
      if (error instanceof ApiAuthError) redirect("/login");
      escalate(error);
      return null;
    }
  };
  const lang = await getLang();
  const t = makeT(wordsFor(lang, ["il."]));
  const base = `/app/tenants/${tenantId}`;
  const where = { base, view, source, call };
  const chosen = summary.sources.find((s) => s.key === source);
  const manages = role === "owner" || role === "admin";
  return (
    <main className={pageMain} lang={lang}>
      <PageTop title={t(view === "queue" ? "il.queue" : "il.activity")} sub={t(view === "queue" ? "il.queue.sub" : "il.activity.sub")} />
      {mode === "mock" ? <p data-part="il-simulated" className={warnBox}>{t("il.simulated")}</p> : null}
      <CallingNote summary={summary} t={t} chooseHref={manages ? `${base}/settings/calls` : null} />
      <SourceChips summary={summary} where={where} t={t} />
      {chosen ? <SourceState source={chosen} base={base} manages={manages} t={t} /> : null}
      {view === "activity" ? (
        <Activity page={await rows<Arrival>(async () => (mode === "mock" ? mockActivity(source, call) : fetchActivity(user.accessToken, tenantId, { source, call, cursor })))} where={where} cursor={cursor} source={chosen} lang={lang} t={t} />
      ) : (
        <Queue page={await rows<Queued>(async () => (mode === "mock" ? mockQueue(source) : fetchQueue(user.accessToken, tenantId, { source, cursor })))} summary={summary} where={where} cursor={cursor} source={chosen} lang={lang} t={t} />
      )}
    </main>
  );
}
