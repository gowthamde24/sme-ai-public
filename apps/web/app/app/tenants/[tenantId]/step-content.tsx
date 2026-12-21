import { redirect } from "next/navigation";

import { LazyConnectWhatsapp, LazyFacebookSteps, LazyFormSteps, LazySheetSteps } from "@/components/v2/app/connect/LazySteps";
import { wordsFor } from "@/i18n/app-words";
import type { Lang } from "@/i18n/lang";
import { ApiAuthError } from "@/lib/api/client";
import { metaConnectHere } from "@/lib/api/meta-connect";
import { STEP_TOOLS } from "@/lib/connectors/unified";
import { importMode, sheetState } from "@/lib/lead-desk/imports/source";
import { META_RETURNS } from "@/lib/lead-desk/meta-return";
import { jobsScreens } from "@/lib/screens/flag";
import { cardsMode, sourcesApiFor } from "@/lib/sources/server";

import { createSheetLinkAction, importLeadsAction, previewLeadsAction, readLeadsAction, sheetLinkAction, sheetLinksAction } from "./import-actions";
import { whatsappContent } from "./whatsapp-content";

export type StepTool = (typeof STEP_TOOLS)[number];
/**
 * What a step screen is made of (the sheet, the website form, Facebook lead ads, WhatsApp): the body, the lines beside it, the words, its title and its sub line. ONE function so the page of the tool (`/lead-sources/<tool>`) and the side panel of the Connect page
 * (`?tool=`) show exactly the same thing: nothing about configuration lives on one of them only. A tool that is not open for this workspace is "not found" (the page) or no body (the panel asks first).
 */
export async function stepContent({ tenantId, tool, token, role, lang, meta }: { tenantId: string; tool: StepTool; token: string; role: "owner" | "admin"; lang: Lang; meta?: string }) {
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
    if (!card || !card.available) return null;
    body = <LazyFormSteps words={words} endpoint={endpoint} connected={card.state !== "off"} consentTick={consentTick} />;
    aside = ["cx.form.aside1", "cx.form.aside2"];
  } else if (tool === "facebook") {
    const card = await cardOf("meta");
    const facebook = (await metaConnectHere(token, tenantId).catch(() => redirect("/login"))).facebook;
    if (!card || !card.available || facebook === "off") return null;
    const returned = typeof meta === "string" ? (meta === "connected" ? "connected" : ((META_RETURNS as readonly string[]).includes(meta) ? (meta as (typeof META_RETURNS)[number]) : null)) : null;
    body = <LazyFacebookSteps words={words} endpoint={endpoint} connected={card.status === "connected"} consentTick={consentTick} returned={returned} canDisconnect={role === "owner" || role === "admin"} />;
    aside = ["cx.fb.aside1", "cx.fb.aside2"];
  } else {
    // the number's own setup (it used to be a step that sent the person to Integrations); there for Owner and Admin whether or not WhatsApp is a lead source here
    body = <div className="flex flex-col gap-5">{await whatsappContent({ tenantId, token, role, lang, Form: LazyConnectWhatsapp })}</div>;
    aside = ["cx.wa.aside1"];
  }
  const sub = words[`cx.${ { sheet: "sheet", form: "form", facebook: "fb", whatsapp: "wa" }[tool as (typeof STEP_TOOLS)[number]] }.sub`] ?? "";
  return { body, aside, words, titleKey, sub };
}
