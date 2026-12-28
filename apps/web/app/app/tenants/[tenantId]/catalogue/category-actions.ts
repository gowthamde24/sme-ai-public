"use server";

import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";

import { ApiAuthError } from "@/lib/api/client";
import { assignCategory, categoryRefusal, createCategory, getCategories, MAX_CATEGORY_NAME, orderCategories, removeCategory, renameCategory, type AssignItem, type Categories, type CategoryRefusal } from "@/lib/api/categories";
import { isCanonicalUuid } from "@/lib/api/crm";
import { requireUser } from "@/lib/auth/session";
import { appT } from "@/i18n/app";
import { getLang } from "@/i18n/get-lang";

export type CatOut<T> = { ok: true; data: T } | { ok: false; error: CategoryRefusal };

/** What the shop's categories screens do (Owner and Admin write, every member reads; C1's contract docs/contracts/categories.md). Only closed words come back: the screen has a sentence for each. Nothing here touches a price. */
async function run<T>(tenantId: string, inputOk: boolean, work: (token: string) => Promise<T>): Promise<CatOut<T>> {
  const user = await requireUser();
  if (!inputOk || !isCanonicalUuid(tenantId)) return { ok: false, error: "invalid" };
  try {
    const data = await work(user.accessToken);
    revalidatePath(`/app/tenants/${tenantId}/catalogue`);
    revalidatePath(`/app/tenants/${tenantId}/what-you-sell`);
    return { ok: true, data };
  } catch (error) {
    if (error instanceof ApiAuthError) redirect("/login");
    return { ok: false, error: categoryRefusal(error) };
  }
}
const nameOk = (n: unknown): n is string => typeof n === "string" && n.trim().length >= 1 && n.trim().length <= MAX_CATEGORY_NAME;

export async function readCategoriesAction(tenantId: string): Promise<CatOut<Categories>> {
  return run(tenantId, true, (t) => getCategories(t, tenantId));
}
/** `id` is made once by the screen: the same id again is a retry. */
export async function addCategoryAction(tenantId: string, id: string, name: string) {
  return run(tenantId, isCanonicalUuid(id) && nameOk(name), (t) => createCategory(t, tenantId, id, name.trim()));
}
export async function renameCategoryAction(tenantId: string, id: string, name: string) {
  return run(tenantId, isCanonicalUuid(id) && nameOk(name), (t) => renameCategory(t, tenantId, id, name.trim()));
}
export async function orderCategoriesAction(tenantId: string, ids: string[]) {
  return run(tenantId, Array.isArray(ids) && ids.length > 0 && ids.every(isCanonicalUuid), (t) => orderCategories(t, tenantId, ids));
}
export async function removeCategoryAction(tenantId: string, id: string) {
  return run(tenantId, isCanonicalUuid(id), (t) => removeCategory(t, tenantId, id));
}
/** Put the chosen items in a category: an existing one (`id`), a typed name (made when new) or none (`null`). 1 to 200 items, all or nothing. */
export async function assignCategoryAction(tenantId: string, to: { id: string } | { name: string } | null, items: AssignItem[]) {
  return run(tenantId, Array.isArray(items) && items.length >= 1 && items.length <= 200 && items.every((i) => (i.kind === "product" || i.kind === "entry") && isCanonicalUuid(i.id)) && (to === null || ("id" in to ? isCanonicalUuid(to.id) : nameOk(to.name))), (t) => assignCategory(t, tenantId, to, items));
}

/** The same, for the Select bar: the refusal comes back as ONE sentence in the person's language. */
export async function putInCategoryAction(tenantId: string, to: { id: string } | { name: string } | null, ids: string[]): Promise<{ ok: true; data: { category: { id: string; name: string } | null; changed: number } } | { ok: false; error: string }> {
  const r = await assignCategoryAction(tenantId, to, Array.isArray(ids) ? ids.map((id) => ({ kind: "product" as const, id })) : []);
  if (r.ok) return { ok: true, data: { category: r.data.category, changed: r.data.changed } };
  const t = appT(await getLang());
  return { ok: false, error: t(`catalogue.cat.err.${r.error}` as "catalogue.cat.err.down", { n: 60 }) };
}

/** The item's form: put the (just saved) item in a category, as one sentence in the person's language on a refusal. */
export async function assignItemCategoryAction(tenantId: string, to: { id: string } | { name: string } | null, itemId: string): Promise<{ ok: true } | { ok: false; error: string }> {
  const r = await assignCategoryAction(tenantId, to, [{ kind: "product", id: itemId }]);
  if (r.ok) return { ok: true };
  const t = appT(await getLang());
  return { ok: false, error: t(`catalogue.cat.err.${r.error}` as "catalogue.cat.err.down", { n: 60 }) };
}
