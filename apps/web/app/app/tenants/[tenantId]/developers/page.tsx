import Link from "next/link";
import { notFound, redirect } from "next/navigation";

import { ActivityTab } from "@/components/v2/app/developers/ActivityTab";
import { DevelopersView, TABS, type Tab } from "@/components/v2/app/developers/DevelopersView";
import { FirstRequest } from "@/components/v2/app/developers/FirstRequest";
import { LiveAccess } from "@/components/v2/app/developers/LiveAccess";
import { WebhooksTab } from "@/components/v2/app/developers/WebhooksTab";
import { WebhooksOff } from "@/components/v2/app/developers/WebhookPrimer";
import { DeveloperKeysCard } from "@/components/v2/app/settings/LazyDeveloperKeys";
import { backLink } from "@/components/v2/app/ui";
import { BRAND_NAME } from "@/design/brand";
import { wordsFor } from "@/i18n/app-words";
import { getLang } from "@/i18n/get-lang";
import { ApiAuthError, ApiRequestError, fetchTenant } from "@/lib/api/client";
import { isCanonicalUuid } from "@/lib/api/crm";
import { getLive } from "@/lib/api/developer-live";
import { getActivityUsage, listActivity, listEndpoints, listEvents } from "@/lib/api/webhooks-out";
import { developerApiBase } from "@/lib/developer/base";
import { hookSample } from "@/lib/developer/docs";
import { readDeveloper } from "@/lib/developer/source";
import { isLang } from "@/lib/developer/overview";
import { DEVELOPER_PAGE_WORDS } from "@/lib/developer/page-words";
import { escalate } from "@/lib/api/failure";
import { connectV2Screens } from "@/lib/screens/flag";
import { requireUser } from "@/lib/auth/session";

import { createKeyAction, revokeKeyAction, rotateKeyAction } from "../settings/developer-actions";
import { disableLiveAction, enableLiveAction } from "./live-actions";
import { activityAction, changeHookAction, createHookAction, deleteHookAction, deliveriesAction, replayHookAction, rotateHookAction, testHookAction } from "./webhooks-actions";

export const metadata = { title: `Developers · ${BRAND_NAME}` };
export const dynamic = "force-dynamic";

const isTab = (v: unknown): v is Tab => typeof v === "string" && (TABS as readonly string[]).includes(v);

/** /app/tenants/[tenantId]/developers (Owner and Admin): Overview, API keys (the test-key card; with no key, the first request to run), Webhooks (what they are while the feature is off; add an address, send a test event, the delivery log when on), API activity (with no request yet, the first request to run) and Docs and downloads. */
export default async function DevelopersPage({ params, searchParams }: PageProps<"/app/tenants/[tenantId]/developers">) {
  const { tenantId } = await params;
  const sp = await searchParams;
  if (!isCanonicalUuid(tenantId)) notFound();
  const user = await requireUser();
  let role: string;
  try {
    role = (await fetchTenant(user.accessToken, tenantId)).role;
  } catch (error) {
    if (error instanceof ApiAuthError) redirect("/login");
    notFound();
  }
  if (role !== "owner" && role !== "admin") notFound();
  const tab: Tab = isTab(sp.tab) ? sp.tab : "overview";
  const ui = await getLang();
  const base = `/app/tenants/${tenantId}/developers`;
  const address = developerApiBase();
  const words = wordsFor(ui, [...DEVELOPER_PAGE_WORDS, "cx.title"]);
  const dev = tab === "keys" || tab === "overview" ? await readDeveloper(user.accessToken, tenantId) : null;
  // Live access (C1's developer-api.md section 6): drawn only where the API has it on; a part that cannot be read leaves the card out
  const live = tab === "keys" && dev && dev.mode === "ok" ? await getLive(user.accessToken, tenantId).catch((e) => { if (e instanceof ApiAuthError) redirect("/login"); return null; }) : null;
  const keys =
    dev && dev.mode === "ok" ? (
      <>
        <p className="m-0 text-[15px] text-muted">{words["dvp.test"]}</p>
        <DeveloperKeysCard words={words} lang={ui} keys={dev.keys} usage={dev.usage} mock={dev.mock} liveKeys={live?.status === "enabled"} actions={{ create: createKeyAction.bind(null, tenantId), rotate: rotateKeyAction.bind(null, tenantId), revoke: revokeKeyAction.bind(null, tenantId) }} simple />
        {dev.keys !== null && dev.keys.every((k) => k.revokedAt !== null) ? <FirstRequest words={words} base={base} address={address} where="keys" /> : null}
        {live ? <LiveAccess words={words} live={live} owner={role === "owner"} actions={{ enable: enableLiveAction.bind(null, tenantId), disable: disableLiveAction.bind(null, tenantId) }} /> : null}
      </>
    ) : (
      <p role="note" className="m-0 border-y border-line py-3 text-[15px] text-muted">
        {words["dvp.keys.off"]}
      </p>
    );
  // the tabs C1's routes opened (WEBHOOKS_OUT on the API; a 404 means "not open for this workspace", said plainly)
  const closed = (e: unknown): null => {
    if (e instanceof ApiAuthError) redirect("/login");
    if (!(e instanceof ApiRequestError && e.status === 404)) escalate(e);
    return null;
  };
  let hooks: React.ReactNode = null;
  if (tab === "hooks") {
    const [endpoints, events] = await Promise.all([listEndpoints(user.accessToken, tenantId).catch(closed), listEvents(user.accessToken, tenantId).catch(closed)]);
    hooks =
      endpoints && events ? (
        <WebhooksTab
          words={words}
          endpoints={endpoints}
          events={events}
          owner={role === "owner"}
          primer={{ sample: hookSample("lead_created"), docsHref: `${base}?tab=docs#hooks` }}
          actions={{ create: createHookAction.bind(null, tenantId), change: changeHookAction.bind(null, tenantId), rotate: rotateHookAction.bind(null, tenantId), remove: deleteHookAction.bind(null, tenantId), test: testHookAction.bind(null, tenantId), replay: replayHookAction.bind(null, tenantId), log: deliveriesAction.bind(null, tenantId) }}
        />
      ) : (
        <WebhooksOff words={words} sample={hookSample("lead_created")} docsHref={`${base}?tab=docs#hooks`} />
      );
  }
  let activity: React.ReactNode = null;
  if (tab === "activity") {
    const [usage, first] = await Promise.all([getActivityUsage(user.accessToken, tenantId).catch(closed), listActivity(user.accessToken, tenantId, null).catch(closed)]);
    activity =
      usage || first ? (
        <ActivityTab words={words} usage={usage} first={first} load={activityAction.bind(null, tenantId)} empty={<FirstRequest words={words} base={base} address={address} where="activity" plain />} />
      ) : (
        <p role="note" className="m-0 border-y border-line py-3 text-[15px] text-muted">
          {words["dvh.act.off"]}
        </p>
      );
  }
  // no tab leads here any more (owner, 23 Dec 2026): the page opens from Connectors > More options, so it has the way back
  const back = connectV2Screens() ? (
    <Link href={`/app/tenants/${tenantId}/lead-sources`} prefetch={false} className={backLink} data-part="back-to-connectors">
      <span aria-hidden="true">←</span> {words["cx.title"]}
    </Link>
  ) : null;
  return <DevelopersView words={words} ui={ui} base={base} tab={tab} lang={isLang(sp.lang) ? sp.lang : "curl"} keys={keys} hooks={hooks} activity={activity} open={dev?.mode === "ok" && !dev.mock && dev.keys !== null} back={back} />;
}
