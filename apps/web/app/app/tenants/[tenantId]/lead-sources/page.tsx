import { escalate } from "@/lib/api/failure";
import { redirect } from "next/navigation";

import { LazyLeadSources } from "@/components/v2/app/lead-desk/LazyLeadSources";
import { DevelopersCard } from "@/components/v2/app/lead-desk/DevelopersCard";
import { ConnectPage } from "@/components/v2/app/connect/ConnectPage";
import { GuideCards } from "@/components/v2/app/lead-desk/GuideCards";
import { MoreWays } from "@/components/v2/app/lead-desk/MoreWays";
import { CARD_KINDS, type CardKind } from "@/lib/sources/types";
import { SourceCards } from "@/components/v2/app/lead-desk/LazySourceCards";
import { META_RETURNS } from "@/lib/lead-desk/meta-return";
import { PageTop } from "@/components/v2/app/parts";
import { ConnectHelpLinks } from "@/components/v2/app/help/ConnectHelpLinks";
import { mutedText, pageMain } from "@/components/v2/app/ui";
import { BRAND_NAME } from "@/design/brand";
import { wordsFor } from "@/i18n/app-words";
import { getLang } from "@/i18n/get-lang";
import { ApiAuthError } from "@/lib/api/client";
import { readSources, sourcesMode } from "@/lib/lead-desk/sources/source";
import { CallingRules } from "@/components/v2/app/calls/panel/CallingRules";
import { metaConnectHere } from "@/lib/api/meta-connect";
import { connectV2Screens, consentLineScreens, developerKeysScreens, jobsScreens } from "@/lib/screens/flag";
import { consentLines } from "@/lib/consent/line";
import { cardsMode, sourcesApiFor } from "@/lib/sources/server";

import {
  discardUnparsedAction,
  createSourceAction,
  pullIndiaMartAction,
  rotateSourceAction,
  sourceStatusAction,
} from "../lead-sources-actions";
import { RowsLeftOut } from "@/components/v2/app/RowsLeftOut";
import { skippedRows } from "@/lib/api/shape";
import { leadDeskContext } from "../lead-desk-prelude";
import { menuTitle } from "../menu-title";
import { syncAllSheetsAction } from "../import-actions";

export const metadata = { title: `Connectors · ${BRAND_NAME}` };
export const dynamic = "force-dynamic";

/**
 * /app/tenants/[tenantId]/lead-sources (night 4, Lead Desk, item 4; a tab of Settings): where leads arrive from by themselves, with a card for each (Meta Lead Ads, IndiaMART, JustDial and other portals, your website form,
 * Google Sheets, a webhook), their status, a new address when one leaks, and the mails nobody could read. Owner and Admin; everyone else gets "not found". Behind LEADS_SCREENS. The address of a source is shown once, in
 * the component, and is not on this page's server output.
 */
export default async function LeadSourcesRoute({
  params,
  searchParams,
}: PageProps<"/app/tenants/[tenantId]/lead-sources">) {
  const { tenantId } = await params;
  const { meta, card: openCard, classic, tool } = await searchParams;
  // CONNECT_V2_SCREENS: "Connect your tools" is this page now (the places leads come from, where results go, the calendars); the old page stays for `?classic=1`, and Facebook's return (`?meta=...`) goes to the Facebook step.
  if (connectV2Screens() && classic !== "1") {
    if (typeof meta === "string") redirect(`/app/tenants/${tenantId}/lead-sources/facebook?meta=${encodeURIComponent(meta)}`);
    return await ConnectPage({ tenantId, tool: typeof tool === "string" ? tool : undefined });
  }
  const got = await leadDeskContext(tenantId, ["owner", "admin"]);
  if (!got.ok) return got.page;
  // the cards (job context-and-easy-sources part B), read here once; a card that cannot be read leaves the old list as it was
  const cardsApi = sourcesApiFor(cardsMode(), got.ctx.accessToken, tenantId);
  const cards = cardsApi
    ? await cardsApi
        .cards()
        .catch((error) =>
          error instanceof ApiAuthError ? redirect("/login") : null,
        )
    : null;
  let read;
  try {
    read = await readSources({ token: got.ctx.accessToken, tenantId });
  } catch (error) {
    if (error instanceof ApiAuthError) redirect("/login");
    escalate(error);
    throw error;
  }
  // "Connect with Facebook": only where the API says this workspace may (every other one looks as with the switch off)
  const facebook = (await metaConnectHere(got.ctx.accessToken, tenantId).catch(() => redirect("/login"))).facebook;
  const lang = await getLang();
  const words = wordsFor(lang, [
    "scc.",
    "lsrc.",
    "rows.left_out",
    "cln.",
    "calling.rules.",
    "lsg.",
    "li.consent.",
    "li.err.",
    "li.refused.",
    "li.tag.",
    "li.cost.",
    "sc.",
    "lsrc.copy",
    "nav.item.lead-sources",
    ...(jobsScreens() !== "off" ? ["jobs.trust.consent"] : []),
  ]);
  const list =
    read.mode === "ok" ? (
      <>
      <RowsLeftOut n={skippedRows(read.sources)} text={(words["rows.left_out"] ?? "").replace("{n}", String(skippedRows(read.sources)))} />
      <LazyLeadSources
        consentLine={consentLineScreens() ? { lines: consentLines(got.ctx.tenant.name), words: { title: words["cln.title"] ?? "", hint: words["cln.hint"] ?? "", copy: words["cln.copy"] ?? "", copied: words["cln.copied"] ?? "", langs: { en: "English", te: "తెలుగు", hi: "हिन्दी", kn: "ಕನ್ನಡ" } } } : null}
        metaConnect={facebook !== "off"}
        words={words}
        base={`/app/tenants/${tenantId}`}
        test={sourcesMode() === "mock"}
        sources={read.sources}
        unparsed={read.unparsed}
        actions={{
          create: createSourceAction.bind(null, tenantId),
          rotate: rotateSourceAction.bind(null, tenantId),
          status: sourceStatusAction.bind(null, tenantId),
          pull: pullIndiaMartAction.bind(null, tenantId),
          discard: discardUnparsedAction.bind(null, tenantId),
        }}
      />
      </>
    ) : null;
  return (
    <main className={pageMain} lang={lang}>
      <PageTop
        title={words["nav.item.lead-sources"] ?? (await menuTitle("sources", lang, got.ctx.accessToken, tenantId))}
        sub={cards?.ok ? words["sc.page.sub"] : words["lsrc.sub"]}
      />
      <ConnectHelpLinks lang={lang} base={`/app/tenants/${tenantId}`} />
      <div className="mt-4">
        <CallingRules words={words} open={false} />
      </div>
      {cards?.ok ? (
        <SourceCards
          words={words}
          initial={cards.data}
          endpoint={`/app/tenants/${tenantId}/lead-sources/cards`}
          base={`/app/tenants/${tenantId}`}
          metaReturn={meta === "connected" && facebook !== "off"}
          metaConnect={facebook}
          metaResult={META_RETURNS.find((r) => r === meta) ?? null}
          consentTick={jobsScreens() !== "off"}
          syncSheets={syncAllSheetsAction.bind(null, tenantId)}
          openCard={typeof openCard === "string" && (CARD_KINDS as readonly string[]).includes(openCard) ? (openCard as CardKind) : null}
        />
      ) : null}
      {read.mode === "ok" ? (
        cards?.ok ? (
          <MoreWays
            title={words["sc.more"] ?? ""}
            open={read.unparsed.length > 0}
          >
            {list}
          </MoreWays>
        ) : (
          list
        )
      ) : cards?.ok ? null : (
        // the one error line is for a page that shows nothing: when the cards are drawn, the older list of addresses ("More ways") is simply not there (it said "could not be loaded" under working cards)
        <p className={mutedText}>{words["lsrc.unavailable"]}</p>
      )}
      {developerKeysScreens() !== "off" ? <DevelopersCard words={words} base={`/app/tenants/${tenantId}`} /> : null}
      <details className="mt-8" data-part="guides-fold">
        <summary className="cursor-pointer text-base font-semibold text-brand-text">{words["sc.guides"]}</summary>
        <div className="mt-3">
          <GuideCards words={words} base={`/app/tenants/${tenantId}`} />
        </div>
      </details>
    </main>
  );
}
