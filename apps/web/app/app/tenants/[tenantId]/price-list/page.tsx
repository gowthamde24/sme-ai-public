import { notFound, redirect } from "next/navigation";

import { ApiAuthError, ApiRequestError, fetchTenant } from "@/lib/api/client";
import { escalate } from "@/lib/api/failure";
import { isCanonicalUuid } from "@/lib/api/crm";
import { requireUser } from "@/lib/auth/session";
import { sendMaterialsBusinessTo } from "@/lib/packs/materials-redirect";

import { GstLazy } from "@/components/v2/app/catalogue/GstLazy";
import type { PriceItem } from "@/components/v2/app/catalogue/PriceRows";
import { PriceRowsLazy } from "@/components/v2/app/catalogue/PriceRowsLazy";
import { quietButton } from "@/components/v2/quiet-button";
import { PriceRowsStatic } from "@/components/v2/app/catalogue/PriceRowsStatic";
import { listCatalogueItems } from "@/lib/api/catalogue";
import { priceSaveScreens } from "@/lib/screens/flag";
import { commitPriceListAction, previewPriceListAction } from "./price-list-actions";
import { gstSummary } from "@/lib/api/prices";
import { gstQuestionAction } from "./gst-actions";
import { savePricesAction } from "./price-save-actions";
import { PriceListImport } from "./price-list-import";
import { mutedText, noteBox, pageH1, pageMain } from "@/components/v2/app/ui";
import { PriceRanges } from "../item-types/price-ranges";
import { sectionH2 } from "../item-types/section-h2";
import { LoadedPriceListSection } from "./loaded-price-list";
import { ApiDownV2 } from "@/components/v2/app/parts";
import { makeT } from "@/components/v2/app/words";
import { wordsFor, partsWords } from "@/i18n/app-words";
import { getLang } from "@/i18n/get-lang";
import { BRAND_NAME } from "@/design/brand";
import { secondFactorNeeded } from "@/lib/auth/second-factor";

export const metadata = { title: `Price lists · ${BRAND_NAME}` };
// Per-user data from the API: never statically rendered or cached.
export const dynamic = "force-dynamic";

/** Today's date in India: the default day a new price list starts. */
function todayInIndia(now: Date): string {
  return new Date(now.getTime() + 5.5 * 3600 * 1000).toISOString().slice(0, 10);
}

/**
 * /app/tenants/[tenantId]/price-list: the "Price lists" tab (owner, 15 Nov 2026: one row of tabs, Products | Price lists). On top: load a price list from a CSV file (owner or admin); under it the section "Price ranges" (the
 * item types with their lowest and highest price). Server-side only; requireUser() runs FIRST and every call goes to OUR API with the user's own token. A sales user reads the price ranges and is asked nothing else; a viewer
 * sees a plain notice and nothing is asked of the API for them.
 */
export default async function PriceListPage({ params, searchParams }: PageProps<"/app/tenants/[tenantId]/price-list">) {
  const lang = await getLang();
  const words = wordsFor(lang, ["pl.", "it.", "qp."], ["nav.item.catalogue"]);
  const t = makeT(words);
  const user = await requireUser();
  const { tenantId } = await params;
  if (!isCanonicalUuid(tenantId)) notFound();
  await sendMaterialsBusinessTo(user.accessToken, tenantId, "/catalogue");

  let tenant;
  try {
    tenant = await fetchTenant(user.accessToken, tenantId);
  } catch (error) {
    if (error instanceof ApiAuthError) redirect("/login");
    if (error instanceof ApiRequestError && error.status === 404) notFound();
    escalate(error);
    return <ApiDownV2 words={await partsWords()} />;
  }
  const admin = tenant.role === "owner" || tenant.role === "admin";
  if (!admin && tenant.role !== "sales")
    return (
      <main className={pageMain} lang={lang}>
        <h1 className={pageH1}>{t("nav.item.catalogue")}</h1>
        <p className={mutedText}>{t("pl.an_owner_or_admin_loads_the")}</p>
      </main>
    );
  // the shop's own items with one price field each (C1's POST /prices): only when switched on, i.e. the API has the call; else today's page alone
  let rows: { items: PriceItem[]; more: string | null } | null = null;
  if (priceSaveScreens() !== "off" && (admin || tenant.role === "sales")) {
    const after = ((await searchParams)?.after as string | undefined) ?? undefined;
    try {
      const page = await listCatalogueItems(user.accessToken, tenantId, { limit: 50, ...(after && after.length < 400 ? { after } : {}) });
      rows = {
        items: page.items.map((i) => ({ id: i.id, name: i.name, thumb: i.cover?.thumb_url ?? null, price: i.price_paise !== null ? (i.price_paise % 100 === 0 ? String(i.price_paise / 100) : (i.price_paise / 100).toFixed(2)) : "", band: i.price_band_label, ...(i.fields ? { fields: i.fields } : {}) })),
        more: page.next_cursor ? `?after=${encodeURIComponent(page.next_cursor)}` : null,
      };
    } catch (error) {
      if (error instanceof ApiAuthError) redirect("/login");
      rows = null; // the rows could not be read: today's page still works
    }
  }
  const owner = tenant.role === "owner";
  // the shop's SAVED GST answers (C1 998870, GET /prices/gst; Owner or Admin): the card shows them, so a reload never shows a blank question over saved prices. An API without the read, or a failed read: no summary, the card as before.
  let gstSaved: Awaited<ReturnType<typeof gstSummary>> | null = null;
  if (priceSaveScreens() !== "off" && admin) {
    try {
      gstSaved = await gstSummary(user.accessToken, tenantId);
    } catch (error) {
      if (error instanceof ApiAuthError) redirect("/login");
      gstSaved = null;
    }
  }
  return (
    <main className={pageMain} lang={lang}>
      <h1 className={pageH1}>{t("nav.item.catalogue")}</h1>
      {rows ? <GstLazy summary={gstSaved} words={words} run={gstQuestionAction.bind(null, tenantId)} canSave={owner} securityHref="/app/security" /> : null}
      {rows ? <PriceRowsLazy fallback={<PriceRowsStatic words={words} items={rows.items} canSave={owner} moreHref={rows.more} />} failedText={t("pl.rows.loaderr")} retryText={t("pl.rows.retry")} retryClass={quietButton} words={words} items={rows.items} canSave={owner} save={savePricesAction.bind(null, tenantId)} securityHref="/app/security" moreHref={rows.more} /> : null}
      {await LoadedPriceListSection({ accessToken: user.accessToken, tenantId, words })}
      <section aria-labelledby="price-list-heading" data-part="load-price-list">
        <h2 id="price-list-heading" className={sectionH2}>
          {rows ? t("pl.rows.file") : t("pl.load_a_price_list")}
        </h2>
        {admin ? (
          <>
            <p role="note" className={noteBox}>
              {t("pl.a_price_list_is_a_file")}
            </p>
            <PriceListImport words={words}
              preview={previewPriceListAction.bind(null, tenantId)}
              commit={commitPriceListAction.bind(null, tenantId)}
              today={todayInIndia(new Date())}
              secondFactorMissing={secondFactorNeeded(user)}
            />
          </>
        ) : (
          <p className={mutedText}>{t("pl.an_owner_or_admin_loads_the")}</p>
        )}
      </section>
      {await PriceRanges({ accessToken: user.accessToken, tenantId, role: tenant.role, secondFactorMissing: secondFactorNeeded(user), words })}
    </main>
  );
}
