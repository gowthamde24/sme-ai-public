import { notFound, redirect } from "next/navigation";

import { chatWindowAction, openChatLeadsAction, searchLeadsAction, sendCatalogueAction } from "./catalogue-actions";
import { addCategoryAction, orderCategoriesAction, putInCategoryAction, removeCategoryAction, renameCategoryAction } from "./category-actions";
import { getCategories } from "@/lib/api/categories";
import { categoryScreens } from "@/lib/screens/flag";
import type { Chip } from "@/components/v2/app/catalogue/CategoryBar";
import type { ComponentProps } from "react";
import { CatalogueView } from "@/components/v2/app/catalogue/CatalogueView";
import { hrefFor, parseQuery } from "@/components/v2/app/catalogue/catalogue-logic";
import { ApiDownV2 } from "@/components/v2/app/parts";
import { helpTipFor } from "@/components/v2/app/help/help-tip";
import { pageMain } from "@/components/v2/app/ui";
import { getLang } from "@/i18n/get-lang";
import { ApiAuthError, ApiRequestError, fetchTenant } from "@/lib/api/client";
import { escalate } from "@/lib/api/failure";
import { getLowStock, type LowStock as LowStockData } from "@/lib/api/catalogue";
import { LowStock } from "@/components/v2/app/catalogue/LowStock";
import { appV4, designV6, jobsScreens } from "@/lib/screens/flag";
import { isCanonicalUuid } from "@/lib/api/crm";
import { requireUser } from "@/lib/auth/session";
import { hasModule } from "@/lib/packs/has";
import { rawQuery } from "@/lib/packs/materials-redirect";
import { sellsPhotoItems } from "@/lib/packs/item-words";
import { readPackCached } from "@/lib/packs/read";

import { readLeadLabel } from "../visits/visits-data";
import { readCatalogue } from "./catalogue-data";
import { catalogueWords } from "./catalogue-words";
import { setStockCountAction } from "./stock-actions";
import { wordsFor } from "@/i18n/app-words";
import { partsWords } from "@/i18n/app-words";
import { withModuleWords } from "@/lib/packs/module-words";
import { BRAND_NAME } from "@/design/brand";
import { menuTitle } from "../menu-title";

export const metadata = { title: `Catalogue · ${BRAND_NAME}` };
// Per-user data from the API (and links that run out): never statically rendered or cached.
export const dynamic = "force-dynamic";

const pick = (v: string | string[] | undefined) => (Array.isArray(v) ? v[0] : v);
const MAX_CURSOR = 400;

/**
 * /app/tenants/[tenantId]/catalogue: the saree photo catalogue (job BC). Every member reads it: a photo grid with search and filter chips; Owner and Admin also see the hidden sarees (greyed) and can add one. `?lead=`
 * is the customer a saree is being chosen for (from the lead's page); it is carried to the saree's page. Server side: requireUser() runs first and every call goes to OUR API with the person's own token.
 */
export default async function CataloguePage({ params, searchParams }: PageProps<"/app/tenants/[tenantId]/catalogue">) {
  const user = await requireUser();
  const { tenantId } = await params;
  const raw = await searchParams;
  if (!isCanonicalUuid(tenantId)) notFound();
  let tenant;
  try {
    tenant = await fetchTenant(user.accessToken, tenantId);
  } catch (error) {
    if (error instanceof ApiAuthError) redirect("/login");
    if (error instanceof ApiRequestError && error.status === 404) notFound();
    escalate(error);
    return <ApiDownV2 words={await partsWords()} />;
  }
  // a business that sells by area, weight or piece (module `materials`, job CO) sees its products here, not the saree photo catalogue
  const pack = await readPackCached(user.accessToken, tenantId).catch(() => null);
  if (hasModule(pack, "materials")) redirect(`/app/tenants/${tenantId}/materials${rawQuery(raw)}`);
  const lang = await getLang();
  const query = parseQuery(raw);
  const rawAfter = pick(raw.after);
  const after = rawAfter && rawAfter.length <= MAX_CURSOR ? rawAfter : null;
  const admin = tenant.role === "owner" || tenant.role === "admin";
  const leadParam = pick(raw.lead);
  let data;
  let lead = null;
  try {
    [data, lead] = await Promise.all([readCatalogue(user.accessToken, tenantId, query, admin, after), leadParam && tenant.role !== "viewer" ? readLeadLabel(user.accessToken, tenantId, leadParam) : Promise.resolve(null)]);
  } catch (error) {
    if (error instanceof ApiAuthError) redirect("/login");
    escalate(error);
    throw error;
  }
  // app v4 (part 6): what is running low ("Red Kanchi silk: 2 left, about 3 asked this week"); a read that fails says so, it never hides the catalogue
  let low: LowStockData | null = null;
  let lowUnread = false;
  if (appV4() && !after) {
    try {
      low = await getLowStock(user.accessToken, tenantId);
    } catch (error) {
      if (error instanceof ApiAuthError) redirect("/login");
      lowUnread = true;
    }
  }
  const lw = withModuleWords(wordsFor(lang, ["ls."]), pack);
  const top = low ? <LowStock items={low.items} countsAvailable={low.countsAvailable} canCount={admin} base={`/app/tenants/${tenantId}`} words={lw} count={setStockCountAction.bind(null, tenantId)} /> : lowUnread ? <p className="m-0 text-sm text-muted">{lw["ls.unread"]}</p> : null;
  // the shop's own categories (C1, 998866): the chips are a VIEW kept in the address; Owner and Admin also edit them. Hidden until switched on; a read that fails draws no chips and the catalogue still works.
  const cw = catalogueWords(lang, jobsScreens() !== "off", pack);
  let cats: ComponentProps<typeof CatalogueView>["cats"] = null;
  if (categoryScreens() !== "off") {
    try {
      const data = await getCategories(user.accessToken, tenantId);
      const here = `/app/tenants/${tenantId}`;
      const keep = { lead: lead?.leadId ?? null };
      const all = data.items.reduce((n, c) => n + c.products, 0) + data.without.products;
      const chips: Chip[] = [
        { key: "all", label: cw["catalogue.cat.all.word"] ?? "All", n: all, href: hrefFor(here, { ...query, category: undefined }, keep), on: !query.category },
        ...data.items.map((c) => ({ key: c.id, label: c.name, n: c.products, href: hrefFor(here, { ...query, category: c.id }, keep), on: query.category === c.id })),
        ...(data.without.products > 0 || query.category === "none" ? [{ key: "none", label: cw["catalogue.cat.none.word"] ?? "Without a category", n: data.without.products, href: hrefFor(here, { ...query, category: "none" }, keep), on: query.category === "none" }] : []),
      ];
      const found = data.items.find((c) => c.id === query.category);
      cats = {
        data,
        chips,
        actions: admin ? { add: addCategoryAction.bind(null, tenantId), rename: renameCategoryAction.bind(null, tenantId), order: orderCategoriesAction.bind(null, tenantId), remove: removeCategoryAction.bind(null, tenantId) } : null,
        put: admin ? { categories: data.items.map((c) => ({ id: c.id, name: c.name })), assign: putInCategoryAction.bind(null, tenantId) } : null,
        current: query.category === "none" ? "none" : found ? { id: found.id, name: found.name } : null,
        noneHref: hrefFor(here, { ...query, category: "none" }, keep),
      };
    } catch (error) {
      if (error instanceof ApiAuthError) redirect("/login");
      cats = null;
    }
  }
  return (
    <main className={pageMain} lang={lang}>
      <CatalogueView ds={designV6()} top={top} title={await menuTitle("catalogue", lang, user.accessToken, tenantId)} help={helpTipFor(lang, `/app/tenants/${tenantId}`, "catalogue", designV6(), pack)} base={`/app/tenants/${tenantId}`} words={catalogueWords(lang, jobsScreens() !== "off", pack)} role={tenant.role} query={query} items={data.items} more={data.more} paged={after !== null} lead={lead} simple={jobsScreens() !== "off"} product={sellsPhotoItems(pack)} many={tenant.role !== "viewer" ? { search: searchLeadsAction.bind(null, tenantId), send: sendCatalogueAction.bind(null, tenantId), openChats: openChatLeadsAction.bind(null, tenantId), windowOf: chatWindowAction.bind(null, tenantId) } : null} sendNow={admin} cats={cats} />
    </main>
  );
}
