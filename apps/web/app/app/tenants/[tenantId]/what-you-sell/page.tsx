import Link from "next/link";
import { notFound, redirect } from "next/navigation";

import { EffectLine } from "@/components/v2/app/jobs/pages/parts";
import { SampleChip } from "@/components/v2/app/jobs/SampleChip";
import { PageTop } from "@/components/v2/app/parts";
import { ListCards } from "@/components/v2/app/lists/ListCards";
import { StarterLists } from "@/components/v2/app/lists/StarterLists";
import { SellSection } from "@/components/v2/app/sell/LazySection";
import { sellExamples } from "@/lib/sell/text";
import { exampleFor } from "@/lib/examples/examples";
import { pageMain } from "@/components/v2/app/ui";
import { BRAND_NAME } from "@/design/brand";
import { wordsFor } from "@/i18n/app-words";
import { getLang } from "@/i18n/get-lang";
import { ApiAuthError, fetchTenant } from "@/lib/api/client";
import { isCanonicalUuid } from "@/lib/api/crm";
import { getLists } from "@/lib/api/lists";
import { readWhatYouSell } from "@/lib/api/what-you-sell";
import { requireUser } from "@/lib/auth/session";
import { personaOf } from "@/lib/jobs/sample-fixtures";
import { readPackCached } from "@/lib/packs/read";
import { jobsScreens, whatYouSellLists } from "@/lib/screens/flag";
import { previewSample } from "@/lib/screens/preview";
import type { SellList } from "@/lib/lists/types";
import { hasStarterLists } from "@/lib/lists/starter-packs";
import { ENTRY_PATH, oldPagesOf, styleOfPack } from "@/lib/sell/style";
import { SELL_STYLES, type SellStyle } from "@/lib/sell/types";

import { commitListImportAction, createStartersAction, previewListImportAction } from "./lists-actions";
import { readAction, readProductsAction, readSheetAction, removeEntryAction, saveEntryAction, understandAction } from "./actions";

export const metadata = { title: `What you sell · ${BRAND_NAME}` };
export const dynamic = "force-dynamic";

/**
 * Each product shows ONCE (owner's walkthrough, 23 Dec): the built-in card of the very store the list above draws is not drawn again. Any other built-in card stays (the quote price list, or services saved before the business type changed): what a shop saved never disappears.
 */
const drawnAbove = (builtin: SellList["builtin"], style: SellStyle): boolean => builtin === (style === "products" ? "catalogue" : style);

/**
 * /app/tenants/[tenantId]/what-you-sell (JOBS, owner decision 19 Nov; mock r3-04): what the business sells, in the ONE style its business type's pack chooses (Products, Services, Courses, Properties or Price lists), filled by saying it, taking photos or importing
 * a sheet. It REPLACES the Catalogue entry of the menu while JOBS is on; the old Catalogue pages keep their addresses and stay one tap away ("Open the old page"). Not there (404) while JOBS is off. Everyone who may open the workspace reads it; Owner and Admin change it.
 * In test mode (JOBS=mock) `?style=` shows another style, so all five can be looked at; a real workspace always gets its pack's style.
 */
export default async function WhatYouSellRoute({ params, searchParams }: PageProps<"/app/tenants/[tenantId]/what-you-sell">) {
  if (jobsScreens() === "off") notFound();
  const { tenantId } = await params;
  if (!isCanonicalUuid(tenantId)) notFound();
  const { style: asked } = await searchParams;
  const user = await requireUser();
  let role: string;
  try {
    role = (await fetchTenant(user.accessToken, tenantId)).role;
  } catch (error) {
    if (error instanceof ApiAuthError) redirect("/login");
    notFound();
  }
  const lang = await getLang();
  const words = wordsFor(lang, ["jobs.sell.", "catalogue.colour.", ...(whatYouSellLists() ? ["wls."] : [])], ["jobs.tb.s5.security", "jobs.sample", "jobs.sample.note"]);
  const pack = await readPackCached(user.accessToken, tenantId).catch((error) => (error instanceof ApiAuthError ? redirect("/login") : null));
  const pick = typeof asked === "string" && jobsScreens() === "mock" ? SELL_STYLES.find((s) => s === asked) : undefined;
  // a SAMPLE business of the staging preview (lib/screens/preview.ts) sells in its own style; "my business" and everyone else follow the pack
  const sampleType = previewSample();
  const style = pick ?? (sampleType ? personaOf(sampleType).sell : styleOfPack(pack?.packId, pack?.sellStyle));
  const modules = pack?.modules ?? null;
  const base = `/app/tenants/${tenantId}`;
  const owns = role === "owner" || role === "admin";
  const read = await readWhatYouSell(user.accessToken, tenantId, style, modules, owns);
  // the owner's own lists (flag WHAT_YOU_SELL_LISTS): a list that cannot be read leaves the page whole, the lists are then not drawn
  const lists = whatYouSellLists() ? await getLists(user.accessToken, tenantId).catch((error) => (error instanceof ApiAuthError ? redirect("/login") : null)) : null;
  const old = oldPagesOf(style, modules, jobsScreens() === "mock").map((o) => ({ href: `${base}${o.path}`, word: o.word }));
  return (
    <main className={pageMain} lang={lang}>
      <PageTop title={words["jobs.sell.page.title"] ?? "What you sell"} sub={words["jobs.sell.page.sub"]} />
      {read.state === "ready" ? (
        <>
          {read.data.sample ? (
            <p data-part="sample-sell" className="m-0 mt-4">
              <SampleChip words={words} note />
            </p>
          ) : read.data.live ? null : (
            <div className="mt-4">
              <EffectLine part="test-mode" text={words["jobs.sell.mock"] ?? ""} />
            </div>
          )}
          <SellSection
            examples={((packId) => { const own = sellExamples(style, packId); const price = exampleFor(packId, "price_from", lang); return { say: own.say, name: exampleFor(packId, "item_name", lang, lang === "en" ? { fallback: own.name } : {}) ?? own.name /* the style's own name example is English: other languages fall back to the file's "default" entry */, ...(price ? { price } : {}) }; })(sampleType || pick ? null : pack?.packId ?? null)}
            style={style}
            entries={read.data.entries}
            words={words}
            base={base}
            actions={owns ? { save: saveEntryAction.bind(null, tenantId), remove: removeEntryAction.bind(null, tenantId), understand: understandAction.bind(null, tenantId), read: readAction.bind(null, tenantId), readSheet: readSheetAction.bind(null, tenantId), readProducts: readProductsAction.bind(null, tenantId), previewList: previewListImportAction.bind(null, tenantId), commitList: commitListImportAction.bind(null, tenantId) } : null}
            live={read.data.live}
            ownerPrice={role === "owner"}
            paths={ENTRY_PATH[style]}
            oldLinks={old}
            priceListHref={owns && (modules ?? []).includes("quotes") ? `${base}/price-list` : null}
            targets={(lists ?? []).filter((l) => !l.builtin).map((l) => ({ id: l.id, name: l.name, priceKey: (l.columns.find((c) => c.role === "price" && c.quoteDefault) ?? l.columns.find((c) => c.role === "price"))?.key ?? null, categoryKey: l.columns.find((c) => c.role === "category")?.key ?? null, categoryChoices: l.columns.find((c) => c.role === "category")?.choices ?? [] }))}
          />
          {read.data.cut ? (
            <p data-part="cut" className="m-0 mt-3 text-[14px] text-muted">
              {(words["jobs.sell.cut"] ?? "Showing the first {n} items. See all of them on the full list.").replace("{n}", String(read.data.entries.length))}
            </p>
          ) : null}
        </>
      ) : (
        <div data-part={read.state} className="flex flex-col gap-3">
          <p className="m-0 text-muted">{words[read.state === "unready" ? "jobs.sell.unready" : "jobs.sell.unread"]}</p>
          {old.map((o) => (
            <p key={o.href} className="m-0">
              <Link href={o.href} prefetch={false} className="font-semibold text-brand-text underline underline-offset-4">
                {words[`jobs.sell.${o.word}`]}
              </Link>
            </p>
          ))}
        </div>
      )}
      {lists ? (
        <div className="mt-6">
          {/* the starter lists only for a shop that has nothing yet (owner's walkthrough, 23 Dec): the API lists a built-in store only when it holds something, so an empty answer means no products and no lists; they exist for the business types in lib/lists/starter-packs.ts */}
          {owns && hasStarterLists(pack?.packId) && lists.length === 0 && (read.state !== "ready" || read.data.entries.length === 0) ? <div className="mb-4"><StarterLists words={words} make={createStartersAction.bind(null, tenantId)} /></div> : null}
          <ListCards lists={read.state === "ready" ? lists.filter((l) => !drawnAbove(l.builtin, style)) : lists} words={words} base={base + "/what-you-sell"} canAdd={owns} />
        </div>
      ) : null}
    </main>
  );
}
