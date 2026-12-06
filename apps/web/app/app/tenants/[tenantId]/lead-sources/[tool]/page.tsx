import { notFound, redirect } from "next/navigation";

import { WhatsAppSteps } from "@/components/v2/app/connect/WhatsAppSteps";
import { LazyFacebookSteps, LazyFormSteps, LazySheetSteps } from "@/components/v2/app/connect/LazySteps";
import { StepScreen } from "@/components/v2/app/connect/steps";
import { BRAND_NAME } from "@/design/brand";
import { wordsFor } from "@/i18n/app-words";
import { getLang } from "@/i18n/get-lang";
import { ApiAuthError } from "@/lib/api/client";
import { metaConnectHere } from "@/lib/api/meta-connect";
import { readSetupState } from "@/lib/api/support-requests";
import { STEP_TOOLS } from "@/lib/connectors/unified";

import { sendSetupRequestAction } from "../../support-request-actions";
import { importMode, sheetState } from "@/lib/lead-desk/imports/source";
import { META_RETURNS } from "@/lib/lead-desk/meta-return";
import { connectV2Screens, jobsScreens } from "@/lib/screens/flag";
import { cardsMode, sourcesApiFor } from "@/lib/sources/server";

import { leadDeskContext } from "../../lead-desk-prelude";
import { createSheetLinkAction, importLeadsAction, previewLeadsAction, readLeadsAction, sheetLinkAction, sheetLinksAction } from "../../import-actions";

export const metadata = { title: `Connect your tools · ${BRAND_NAME}` };
export const dynamic = "force-dynamic";

/**
 * /app/tenants/[tenantId]/lead-sources/[tool] (Owner and Admin; CONNECT_V2_SCREENS): the step screen of one tool: `sheet`, `form`, `facebook` or `whatsapp`. A numbered list, the step you are on open, the exact thing to copy in a quiet box,
 * Test it with a plain result. It calls what the old pages call (this app's cards route, the Add leads actions); nothing new on the API. Any other name is "not found".
 */
export default async function ConnectToolRoute({ params, searchParams }: PageProps<"/app/tenants/[tenantId]/lead-sources/[tool]">) {
  const { tenantId, tool } = await params;
  const { meta } = await searchParams;
  if (!connectV2Screens() || !(STEP_TOOLS as readonly string[]).includes(tool)) notFound();
  const got = await leadDeskContext(tenantId, ["owner", "admin"]);
  if (!got.ok) return got.page;
  const token = got.ctx.accessToken;
  const role = got.ctx.role === "owner" ? "owner" : "admin";
  const lang = await getLang();
  const base = `/app/tenants/${tenantId}`;
  const endpoint = `${base}/lead-sources/cards`;
  const consentTick = jobsScreens() !== "off";
  const titleKey = { sheet: "cx.t.sheet", form: "cx.t.form", facebook: "cx.t.facebook", whatsapp: "cx.t.whatsapp" }[tool as (typeof STEP_TOOLS)[number]];
  const words = wordsFor(lang, ["cx.", "crm.setup.", "crm.fail.", "sc.", "lsrc.copy", "lsrc.copied", "li.", "al.", ...(consentTick ? ["jobs.trust.consent"] : [])]);
  const cardOf = async (kind: string) => {
    const mode = cardsMode();
    const api = mode === "off" ? null : sourcesApiFor(mode, token, tenantId);
    if (!api) return null;
    const done = await api.cards().catch((error) => (error instanceof ApiAuthError ? redirect("/login") : null));
    return done && done.ok ? (done.data.find((c) => c.kind === kind) ?? null) : null;
  };
  let body;
  let aside: string[];
  if (tool === "sheet") {
    const sheets = await sheetState({ token, tenantId }).catch((error) => (error instanceof ApiAuthError ? redirect("/login") : null));
    body = (
      <LazySheetSteps
        words={words}
        base={base}
        role={role}
        test={importMode() === "mock"}
        fileEndpoint={`${base}/import/send`}
        sheets={sheets && sheets.mode === "ok" ? { access: sheets.access, links: sheets.links } : null}
        actions={{
          read: readLeadsAction.bind(null, tenantId),
          preview: previewLeadsAction.bind(null, tenantId),
          import: importLeadsAction.bind(null, tenantId),
          createLink: createSheetLinkAction.bind(null, tenantId),
          linkAct: sheetLinkAction.bind(null, tenantId),
          listLinks: sheetLinksAction.bind(null, tenantId),
        }}
      />
    );
    aside = ["cx.sheet.aside1", "cx.sheet.aside2", "cx.sheet.aside3"];
  } else if (tool === "form") {
    const card = await cardOf("website");
    if (!card || !card.available) notFound();
    body = <LazyFormSteps words={words} endpoint={endpoint} connected={card.state !== "off"} consentTick={consentTick} />;
    aside = ["cx.form.aside1", "cx.form.aside2"];
  } else if (tool === "facebook") {
    const card = await cardOf("meta");
    const facebook = (await metaConnectHere(token, tenantId).catch(() => redirect("/login"))).facebook;
    if (!card || !card.available || facebook === "off") notFound();
    const returned = typeof meta === "string" ? (meta === "connected" ? "connected" : ((META_RETURNS as readonly string[]).includes(meta) ? (meta as (typeof META_RETURNS)[number]) : null)) : null;
    body = <LazyFacebookSteps words={words} endpoint={endpoint} connected={card.status === "connected"} consentTick={consentTick} returned={returned} />;
    aside = ["cx.fb.aside1", "cx.fb.aside2"];
  } else {
    const card = await cardOf("whatsapp");
    if (!card || !card.available) notFound();
    body = <WhatsAppSteps words={words} base={base} />;
    aside = ["cx.wa.aside1"];
  }
  const sub = words[`cx.${ { sheet: "sheet", form: "form", facebook: "fb", whatsapp: "wa" }[tool as (typeof STEP_TOOLS)[number]] }.sub`] ?? "";
  const requests = await readSetupState(token, tenantId);
  const setupBox = requests ? { send: sendSetupRequestAction.bind(null, tenantId), byTool: requests } : null;
  return (
    <StepScreen words={words} base={base} title={words[titleKey] ?? ""} sub={sub} aside={aside.map((k) => words[k] ?? "")} setupTool={tool} setupBox={setupBox}>
      {body}
    </StepScreen>
  );
}
