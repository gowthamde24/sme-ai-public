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
import { PHOTO_ITEMS } from "@/lib/packs/item-words";
import { readPackCached } from "@/lib/packs/read";
import { jobsScreens, whatYouSellLists } from "@/lib/screens/flag";
import { previewSample } from "@/lib/screens/preview";
import { targetOf } from "@/lib/lists/target";
import type { SellList } from "@/lib/lists/types";
import { hasStarterLists } from "@/lib/lists/starter-packs";
import { ENTRY_PATH, oldPagesOf, styleOfPack } from "@/lib/sell/style";
import { SELL_STYLES, type SellStyle } from "@/lib/sell/types";

import { commitListImportAction, createListAction, createStartersAction, knownRowsAction, previewListImportAction } from "./lists-actions";
import { knownItemsAction, readAction, readProductsAction, readSheetAction, removeEntryAction, saveEntryAction, understandAction } from "./actions";

export const metadata = { title: `What you sell · ${BRAND_NAME}` };
export const dynamic = "force-dynamic";

/**
 * Each product shows ONCE (owner's walkthrough, 23 Dec): the built-in card of the very store the list above draws is not drawn again. Any other built-in card stays (the quote price list, or services saved before the business type changed): what a shop saved never disappears.
 */
const drawnAbove = (builtin: SellList["builtin"], style: SellStyle): boolean => builtin === (style === "products" ? "catalogue" : style);

/**
 * /app/tenants/[tenantId]/what-you-sell (JOBS, owner decision 19 Nov; mock r3-04): what the business sells, in the ONE style its business type's pack chooses (Products, Services, Courses, Properties or Price lists), filled by saying it, taking photos or importing
 * a sheet. It REPLACES the Catalogue entry of the menu while JOBS is on; the old Catalogue pages keep their addresses and stay one tap away ("Open the old page"). Not there (404) while JOBS is off. Everyone who may open the workspace reads it; Owner and Admin change it.
 * In test mode (JOBS=mock) `?style=` shows another style, so all five can be looked at; a real workspace gets its pack's style, or with `?style=` one it has saved something in.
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
  const words = wordsFor(lang, ["jobs.sell.", "catalogue.colour.", "catalogue.fabric.", "catalogue.band.", ...(whatYouSellLists() ? ["wls."] : [])], ["catalogue.field.fabric", "catalogue.field.price_band", "catalogue.err.band", "jobs.tb.s5.security", "jobs.sample", "jobs.sample.note"]);
  const pack = await readPackCached(user.accessToken, tenantId).catch((error) => (error instanceof ApiAuthError ? redirect("/login") : null));
  // the owner's own lists (flag WHAT_YOU_SELL_LISTS); null = they could not be read (the page says so) or the feature is off
  const lists = whatYouSellLists() ? await getLists(user.accessToken, tenantId).catch((error) => (error instanceof ApiAuthError ? redirect("/login") : null)) : null;
  const mock = jobsScreens() === "mock";
  // `?style=`: any style in test mode; in a real workspace only one the shop has SAVED something in (its card links here), so services saved before the business type changed can still be opened and changed
  const saved = typeof asked === "string" && !mock ? SELL_STYLES.find((s) => s === asked && s !== "products" && (lists ?? []).some((l) => l.builtin === s)) : undefined;
  const pick = saved ?? (typeof asked === "string" && mock ? SELL_STYLES.find((s) => s === asked) : undefined);
  // a SAMPLE business of the staging preview (lib/screens/preview.ts) sells in its own style; "my business" and everyone else follow the pack
  const sampleType = previewSample();
  const ownStyle = sampleType ? personaOf(sampleType).sell : styleOfPack(pack?.packId, pack?.sellStyle);
  const style = pick ?? ownStyle;
  const modules = pack?.modules ?? null;
  const has = (m: string) => (modules ?? []).includes(m);
  const base = `/app/tenants/${tenantId}`;
  const here = `${base}/what-you-sell`;
  const owns = role === "owner" || role === "admin";
  // the business type could not be read: what the shop sells is not known, so nothing is guessed
  const packFailed = !pack && !mock && !sampleType && !pick;
  const read = packFailed ? ({ state: "packfail" } as const) : await readWhatYouSell(user.accessToken, tenantId, style, modules, owns);
  // no store of its own for this business type (most types: only some have the catalogue): the shop's OWN lists take what it says, photographs or imports (the lists have no business-type gate in the API)
  const ownLists = read.state === "unready" && style === "products" && whatYouSellLists();
  const old = oldPagesOf(style, modules, mock).map((o) => ({ href: `${base}${o.path}`, word: o.word }));
  const priceListHref = owns && has("quotes") && !has("materials") ? `${base}/price-list` : null;
  const paths = { photos: ENTRY_PATH[style].photos, sheet: mock || has("quotes") ? ENTRY_PATH[style].sheet : null }; // (the price list page is switched off, 403, for a type without quotes: its sheet is read here)
  const targets = (lists ?? []).filter((l) => !l.builtin).map(targetOf);
  const examples = ((packId) => { const own = sellExamples(style, packId); const price = exampleFor(packId, "price_from", lang); return { say: own.say, name: exampleFor(packId, "item_name", lang, lang === "en" ? { fallback: own.name } : {}) ?? own.name /* the style's own name example is English: other languages fall back to the file's "default" entry */, ...(price ? { price } : {}) }; })(sampleType || pick ? null : pack?.packId ?? null);
  const actions = owns ? { save: saveEntryAction.bind(null, tenantId), remove: removeEntryAction.bind(null, tenantId), knownItems: knownItemsAction.bind(null, tenantId), understand: understandAction.bind(null, tenantId), read: readAction.bind(null, tenantId), readSheet: readSheetAction.bind(null, tenantId), readProducts: readProductsAction.bind(null, tenantId), previewList: previewListImportAction.bind(null, tenantId), commitList: commitListImportAction.bind(null, tenantId), knownRows: knownRowsAction.bind(null, tenantId), createList: createListAction.bind(null, tenantId) } : null;
  const link = "inline-flex min-h-11 items-center font-semibold text-brand-text underline underline-offset-4";
  return (
    <main className={pageMain} lang={lang}>
      <PageTop title={words["jobs.sell.page.title"] ?? "What you sell"} sub={words["jobs.sell.page.sub"]} />
      {saved && saved !== ownStyle ? (
        <p data-part="back-to-own" className="m-0 mt-2">
          <Link href={here} prefetch={false} className={link}>
            {`← ${words["jobs.sell.page.title"] ?? "What you sell"}`}
          </Link>
        </p>
      ) : null}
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
            item={has(PHOTO_ITEMS) && read.data.live && style === "products"}
            examples={examples}
            style={style}
            entries={read.data.entries}
            words={words}
            base={base}
            actions={actions}
            live={read.data.live}
            ownerPrice={role === "owner"}
            paths={paths}
            oldLinks={old}
            priceListHref={priceListHref}
            targets={targets}
            listed={(lists ?? []).reduce((n, l) => (l.builtin ? n : n + l.rowCount), 0)}
          />
          {read.data.cut ? (
            <p data-part="cut" className="m-0 mt-3 text-[14px] text-muted">
              {(words["jobs.sell.cut"] ?? "Showing the first {n} items. See all of them on the full list.").replace("{n}", String(read.data.entries.length))}
            </p>
          ) : null}
        </>
      ) : (
        <div data-part={ownLists ? "own-lists" : read.state} className="flex flex-col gap-3">
          {ownLists ? (
            // (lists that could not be read are not guessed to be empty: nothing is offered until they are read)
            lists && actions ? <SellSection ownLists examples={examples} style="products" entries={[]} words={words} base={base} actions={actions} live ownerPrice={role === "owner"} paths={{ photos: null, sheet: null }} oldLinks={[]} priceListHref={priceListHref} targets={targets} /> : null
          ) : (
            <p className="m-0 text-muted">
              {words[read.state === "unready" ? "jobs.sell.unready" : read.state === "packfail" ? "jobs.sell.readfail" : "jobs.sell.unread"]}{" "}
              {read.state === "packfail" ? (
                <Link href={here} prefetch={false} className={link}>
                  {words["jobs.sell.retry"]}
                </Link>
              ) : null}
            </p>
          )}
          {(read.state === "packfail" && owns ? [{ href: `${base}/price-list`, word: "old_prices" as const }] : old).map((o) => (
            <p key={o.href} className="m-0">
              <Link href={o.href} prefetch={false} className={link}>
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
          {ownLists && !owns && lists.length === 0 ? <p data-part="nothing" className="m-0 text-muted">{words["wls.nothing"]}</p> : null}
          <ListCards lists={read.state === "ready" ? lists.filter((l) => !drawnAbove(l.builtin, style)) : lists} words={words} base={here} canAdd={owns} modules={modules} />
        </div>
      ) : whatYouSellLists() ? (
        <p data-part="lists-unread" className="m-0 mt-6 text-muted">
          {words["wls.unread"]}{" "}
          <Link href={here} prefetch={false} className={link}>
            {words["jobs.sell.retry"]}
          </Link>
        </p>
      ) : null}
    </main>
  );
}
