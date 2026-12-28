"use server";

import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";

import { ApiAuthError, ApiRequestError } from "@/lib/api/client";
import { isCanonicalUuid } from "@/lib/api/crm";
import { MAX_ROWS_PER_SAVE, PRICE_MAX_PAISE, PRICE_MIN_PAISE, refusedRows, savePrices, type PriceRowOut } from "@/lib/api/prices";
import { requireUser } from "@/lib/auth/session";

export type SavePriceOut =
  | { ok: true; rows: PriceRowOut[]; quotesUpdated: boolean }
  | { ok: false; error: "mfa" | "forbidden" | "refused" | "invalid" | "down"; rows?: PriceRowOut[] };

/**
 * "Save all" on the price page: the typed prices of the shop's own items, ONE call (C1's `POST /prices`, Owner only, second factor when on), all or nothing, at most 100 rows. `requestId` is made by the screen for this exact set, so a second press after a lost
 * answer replays and never saves twice. Only closed words come back (never the API's text). Nothing here guesses a price.
 */
export async function savePricesAction(tenantId: string, requestId: string, rows: { id: string; price_paise: number }[]): Promise<SavePriceOut> {
  const user = await requireUser();
  const ok = isCanonicalUuid(tenantId) && isCanonicalUuid(requestId) && Array.isArray(rows) && rows.length >= 1 && rows.length <= MAX_ROWS_PER_SAVE && new Set(rows.map((r) => r?.id)).size === rows.length && rows.every((r) => isCanonicalUuid(r?.id) && Number.isInteger(r?.price_paise) && r.price_paise >= PRICE_MIN_PAISE && r.price_paise <= PRICE_MAX_PAISE);
  if (!ok) return { ok: false, error: "invalid" };
  try {
    const saved = await savePrices(user.accessToken, tenantId, requestId, rows.map((r) => ({ kind: "catalogue" as const, id: r.id, price_paise: r.price_paise })));
    revalidatePath(`/app/tenants/${tenantId}/price-list`);
    revalidatePath(`/app/tenants/${tenantId}/catalogue`);
    return { ok: true, rows: saved.rows, quotesUpdated: saved.quotesUpdated };
  } catch (error) {
    if (error instanceof ApiAuthError) redirect("/login");
    const refused = refusedRows(error);
    if (refused) return { ok: false, error: "refused", rows: refused };
    if (error instanceof ApiRequestError) {
      if (error.code === "mfa_required") return { ok: false, error: "mfa" };
      if (error.status === 403) return { ok: false, error: "forbidden" };
      if (error.status === 422) return { ok: false, error: "invalid" };
    }
    return { ok: false, error: "down" };
  }
}
