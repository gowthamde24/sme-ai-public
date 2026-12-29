"use server";

import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";

import { ApiAuthError, ApiRequestError } from "@/lib/api/client";
import { isCanonicalUuid } from "@/lib/api/crm";
import { MAX_ROWS_PER_SAVE, PRICE_MAX_PAISE, PRICE_MIN_PAISE, refusedRows, saveQuoteFields, savePrices, type PriceRowOut, type QuotesInfo } from "@/lib/api/prices";
import { requireUser } from "@/lib/auth/session";

export type SavePriceOut =
  | { ok: true; rows: PriceRowOut[]; quotes: QuotesInfo }
  | { ok: false; error: "mfa" | "forbidden" | "refused" | "invalid" | "down"; rows?: PriceRowOut[] };
/** One row of the "More" fields: only the keys the Owner changed (a left-out key keeps the saved value, an explicit null clears it). */
export type FieldRow = { id: string; gst_bps?: number | null; gst_included?: boolean | null; min_qty?: number | null };

/**
 * "Save all" on the price page: the typed prices of the shop's own items, ONE call (C1's `POST /prices`, Owner only, second factor when on), all or nothing, at most 100 rows. `requestId` is made by the screen for this exact set of rows, so a second press after a lost
 * answer replays and never saves twice. Only closed words come back (never the API's text). Nothing here guesses a price.
 * With `fields` true the rows are the "More" fields instead (`POST /prices/quote-fields`: GST rate, price includes GST, smallest quantity), the same rules; ONE action for both so the app loads one server-action line less.
 * Either answer carries what the quote store says (`quotes`: updated, why not, which items still lack something), so the screen never claims a quote follows when it does not.
 */
export async function savePricesAction(tenantId: string, requestId: string, rows: ({ id: string; price_paise: number } | FieldRow)[], fields = false): Promise<SavePriceOut> {
  const user = await requireUser();
  const priceOk = (r: unknown): r is { id: string; price_paise: number } => !!r && typeof r === "object" && isCanonicalUuid(String((r as { id?: string }).id)) && Number.isInteger((r as { price_paise?: number }).price_paise) && (r as { price_paise: number }).price_paise >= PRICE_MIN_PAISE && (r as { price_paise: number }).price_paise <= PRICE_MAX_PAISE;
  const fieldOk = (r: unknown): r is FieldRow => {
    if (!r || typeof r !== "object" || !isCanonicalUuid(String((r as FieldRow).id))) return false;
    const f = r as FieldRow;
    const bps = f.gst_bps === undefined || f.gst_bps === null || (Number.isInteger(f.gst_bps) && f.gst_bps >= 0 && f.gst_bps <= 10_000 && f.gst_bps % 10 === 0);
    const inc = f.gst_included === undefined || f.gst_included === null || typeof f.gst_included === "boolean";
    const min = f.min_qty === undefined || f.min_qty === null || (Number.isInteger(f.min_qty) && f.min_qty >= 1 && f.min_qty <= 10_000);
    return bps && inc && min && ("gst_bps" in f || "gst_included" in f || "min_qty" in f);
  };
  const ok = isCanonicalUuid(tenantId) && isCanonicalUuid(requestId) && Array.isArray(rows) && rows.length >= 1 && rows.length <= MAX_ROWS_PER_SAVE && new Set(rows.map((r) => r?.id)).size === rows.length && rows.every(fields ? fieldOk : priceOk);
  if (!ok) return { ok: false, error: "invalid" };
  try {
    const saved = fields
      ? await saveQuoteFields(user.accessToken, tenantId, requestId, (rows as FieldRow[]).map((r) => ({ kind: "catalogue" as const, ...r })))
      : await savePrices(user.accessToken, tenantId, requestId, (rows as { id: string; price_paise: number }[]).map((r) => ({ kind: "catalogue" as const, id: r.id, price_paise: r.price_paise })));
    revalidatePath(`/app/tenants/${tenantId}/price-list`);
    revalidatePath(`/app/tenants/${tenantId}/catalogue`);
    return { ok: true, rows: fields ? [] : (saved as Awaited<ReturnType<typeof savePrices>>).rows, quotes: { quotesUpdated: saved.quotesUpdated, quotesReason: saved.quotesReason, quotesMissing: saved.quotesMissing } };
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
