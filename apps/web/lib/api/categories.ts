import { ApiContractError, apiRequest, ApiRequestError } from "./client";
import { isCanonicalUuid } from "./crm";

/**
 * The shop's own categories (C1, 998866, docs/contracts/categories.md): ONE set of words per business, for every business type ("Kanchipuram pattu", "Root canal", "Class 10"). Read by every member, written by Owner and Admin. SERVER ONLY, with the person's own token.
 * Setting a category never changes an item's price or its other fields (`/assign`). All closed words and numbers; never free text from the API.
 */
export const MAX_CATEGORIES = 60;
export const MAX_CATEGORY_NAME = 60;
export type Category = { id: string; name: string; order: number; products: number; entries: number; listItems: number };
export type Categories = { items: Category[]; without: { products: number; entries: number }; limit: number };
export type AssignItem = { kind: "product" | "entry"; id: string };
export type CategoryRefusal = "name_taken" | "category_limit" | "order_changed" | "items_not_set" | "name_too_long" | "invalid" | "forbidden" | "mfa" | "not_found" | "down";

const rec = (v: unknown): v is Record<string, unknown> => typeof v === "object" && v !== null && !Array.isArray(v);
const int = (v: unknown): number => (typeof v === "number" && Number.isInteger(v) && v >= 0 ? Math.min(v, 1_000_000) : 0);
const path = (tenantId: string, tail = ""): string => {
  if (!isCanonicalUuid(tenantId)) throw new ApiContractError("id");
  return `/v1/tenants/${tenantId}/categories${tail}`;
};

export function parseCategory(v: unknown): Category | null {
  if (!rec(v) || typeof v.id !== "string" || !isCanonicalUuid(v.id) || typeof v.name !== "string" || v.name.length < 1 || v.name.length > 120) return null;
  return { id: v.id, name: v.name, order: int(v.order), products: int(v.products), entries: int(v.entries), listItems: int(v.list_items) };
}
export function parseCategories(json: unknown): Categories {
  if (!rec(json) || !Array.isArray(json.items)) throw new ApiContractError("Unexpected categories response.");
  const w = rec(json.without_category) ? json.without_category : {};
  return { items: json.items.map(parseCategory).filter((c): c is Category => c !== null).slice(0, MAX_CATEGORIES), without: { products: int(w.products), entries: int(w.entries) }, limit: int(json.limit) || MAX_CATEGORIES };
}

export const getCategories = async (token: string, tenantId: string): Promise<Categories> => parseCategories(await apiRequest(path(tenantId), token));
export async function createCategory(token: string, tenantId: string, id: string, name: string): Promise<Category> {
  const c = parseCategory(await apiRequest(path(tenantId), token, { method: "POST", body: JSON.stringify({ id, name }) }));
  if (!c) throw new ApiContractError("category");
  return c;
}
export async function renameCategory(token: string, tenantId: string, id: string, name: string): Promise<Category> {
  const c = parseCategory(await apiRequest(path(tenantId, `/${id}`), token, { method: "PUT", body: JSON.stringify({ name }) }));
  if (!c) throw new ApiContractError("category");
  return c;
}
export const orderCategories = async (token: string, tenantId: string, ids: readonly string[]): Promise<Categories> => parseCategories(await apiRequest(path(tenantId, "/order"), token, { method: "PUT", body: JSON.stringify({ ids }) }));
export async function removeCategory(token: string, tenantId: string, id: string): Promise<{ products: number; entries: number }> {
  const j = await apiRequest(path(tenantId, `/${id}/remove`), token, { method: "POST", body: "{}" });
  return rec(j) ? { products: int(j.products), entries: int(j.entries) } : { products: 0, entries: 0 };
}
/** `to`: an existing category (`id`), a name (the category with that name, made when new) or null (without a category). 1 to 200 items, all or nothing. */
export async function assignCategory(token: string, tenantId: string, to: { id: string } | { name: string } | null, items: readonly AssignItem[]): Promise<{ category: { id: string; name: string } | null; changed: number; unchanged: number; created: boolean }> {
  if (items.length < 1 || items.length > 200 || !items.every((i) => isCanonicalUuid(i.id))) throw new ApiContractError("items");
  const j = await apiRequest(path(tenantId, "/assign"), token, { method: "POST", body: JSON.stringify({ to, items }) });
  const cat = rec(j) && rec(j.category) ? parseCategory({ ...j.category, order: 0 }) : null;
  return { category: cat ? { id: cat.id, name: cat.name } : null, changed: rec(j) ? int(j.changed) : 0, unchanged: rec(j) ? int(j.unchanged) : 0, created: rec(j) && j.created === true };
}

/** The refusal of a write as a closed word the screen has a sentence for. */
export function categoryRefusal(error: unknown): CategoryRefusal {
  if (!(error instanceof ApiRequestError)) return "down";
  if (error.code === "mfa_required") return "mfa";
  if (error.status === 403) return "forbidden";
  if (error.status === 404) return "not_found";
  if (["name_taken", "category_limit", "order_changed", "items_not_set", "name_too_long"].includes(error.code)) return error.code as CategoryRefusal;
  if (error.status === 422) return "invalid";
  return "down";
}
