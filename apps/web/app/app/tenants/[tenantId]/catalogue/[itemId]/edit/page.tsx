import Link from "next/link";
import { notFound, redirect } from "next/navigation";

import { assignItemCategoryAction } from "../../category-actions";
import { getCategories } from "@/lib/api/categories";
import { categoryScreens } from "@/lib/screens/flag";
import { ItemEditor } from "@/components/v2/app/catalogue/ItemEditor";
import { designV6, jobsScreens, settingsOpen } from "@/lib/screens/flag";
import type { EditorActions } from "@/components/v2/app/catalogue/catalogue-types";
import { ApiDownV2 } from "@/components/v2/app/parts";
import { backLink, pageMain } from "@/components/v2/app/ui";
import { appT } from "@/i18n/app";
import { getLang } from "@/i18n/get-lang";
import { getCatalogueItem } from "@/lib/api/catalogue";
import { ApiAuthError, ApiRequestError, fetchTenant } from "@/lib/api/client";
import { escalate } from "@/lib/api/failure";
import { isCanonicalUuid } from "@/lib/api/crm";
import { requireUser } from "@/lib/auth/session";
import { hasModule } from "@/lib/packs/has";
import { sellsPhotoItems } from "@/lib/packs/item-words";
import { readPackCached } from "@/lib/packs/read";

import { removePhotoAction, reorderPhotosAction, saveItemAction, saveItemCustomAction } from "../../catalogue-actions";
import { catalogueWords } from "../../catalogue-words";
import { formTitle } from "../../form-title";
import { partsWords } from "@/i18n/app-words";
import { getCatalogueCustom, listCustomFields } from "@/lib/api/custom-fields";
import { formFields } from "@/lib/packs/form-fields";

export async function generateMetadata({ params }: PageProps<"/app/tenants/[tenantId]/catalogue/[itemId]/edit">) {
  return { title: await formTitle((await params).tenantId, "Edit a saree", "catalogue.item.edit") };
}
export const dynamic = "force-dynamic";

/** /app/tenants/[tenantId]/catalogue/[itemId]/edit: change a saree and its photos (Owner and Admin; anyone else is sent to the saree's page). */
export default async function EditCatalogueItemPage({ params }: PageProps<"/app/tenants/[tenantId]/catalogue/[itemId]/edit">) {
  const user = await requireUser();
  const { tenantId, itemId } = await params;
  if (!isCanonicalUuid(tenantId) || !isCanonicalUuid(itemId)) notFound();
  let tenant;
  try {
    tenant = await fetchTenant(user.accessToken, tenantId);
  } catch (error) {
    if (error instanceof ApiAuthError) redirect("/login");
    if (error instanceof ApiRequestError && error.status === 404) notFound();
    escalate(error);
    return <ApiDownV2 words={await partsWords()} />;
  }
  const base = `/app/tenants/${tenantId}`;
  const pack = await readPackCached(user.accessToken, tenantId).catch(() => null);
  if (hasModule(pack, "materials")) redirect(`/app/tenants/${tenantId}/materials/${itemId}/edit`);
  if (tenant.role !== "owner" && tenant.role !== "admin") redirect(`${base}/catalogue/${itemId}`);
  let item;
  try {
    item = await getCatalogueItem(user.accessToken, tenantId, itemId);
  } catch (error) {
    if (error instanceof ApiAuthError) redirect("/login");
    if (error instanceof ApiRequestError && (error.status === 404 || error.status === 422)) notFound();
    escalate(error);
    return <ApiDownV2 words={await partsWords()} />;
  }
  const lang = await getLang();
  const t = appT(lang);
  const product = item.item_kind === "product" || sellsPhotoItems(pack);
  const words = catalogueWords(lang, jobsScreens() !== "off" && !settingsOpen(), pack, product);
  // the extra fields of the business (job CL): drawn only when the server can list them
  const fields = formFields(await listCustomFields(user.accessToken, tenantId, "catalogue_item").catch((e) => (e instanceof ApiAuthError ? redirect("/login") : [])), "catalogue_item", lang);
  const custom = fields.length > 0 ? await getCatalogueCustom(user.accessToken, tenantId, itemId).catch(() => ({})) : {};
  const cats = categoryScreens() === "off" ? null : await getCategories(user.accessToken, tenantId).then((c) => c.items.map((x) => ({ id: x.id, name: x.name }))).catch((e) => (e instanceof ApiAuthError ? redirect("/login") : null));
  const actions: EditorActions = { ...(cats ? { assignCategory: assignItemCategoryAction.bind(null, tenantId) } : {}), ...(fields.length > 0 ? { saveCustom: saveItemCustomAction.bind(null, tenantId) } : {}), save: saveItemAction.bind(null, tenantId), remove: removePhotoAction.bind(null, tenantId), reorder: reorderPhotosAction.bind(null, tenantId) };
  return (
    <main className={pageMain} lang={lang}>
      <p>
        <Link href={`${base}/catalogue/${itemId}`} className={backLink}>
          ← {item.name}
        </Link>
      </p>
      <h1 className="mb-4 mt-2 font-display text-[26px] font-semibold leading-[1.15] [overflow-wrap:anywhere] md:text-4xl">{t("catalogue.edit.title", { name: item.name })}</h1>
      <ItemEditor categories={cats} product={product} v6={designV6()} base={base} itemId={itemId} item={item} role={tenant.role} words={words} simple={jobsScreens() !== "off" && !settingsOpen()} actions={actions} fields={fields} custom={custom} uploadUrl={`${base}/catalogue/${itemId}/photos`} />
    </main>
  );
}
