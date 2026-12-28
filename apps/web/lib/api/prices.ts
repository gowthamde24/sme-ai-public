import { ApiContractError, apiRequest, ApiRequestError } from "./client";
import { isCanonicalUuid } from "./crm";

/**
 * One save for many prices (C1, 998865: `POST /v1/tenants/{id}/prices`, Owner only, the second factor when it is on). `{request_id, items:[{kind, id, price_paise|null}]}`, 1 to 100 rows. All or nothing: one refused row = 409 and NOTHING is saved,
 * the answer says which row and why (`not_found`, `removed`, `not_a_price_column`, `invalid_amount`). The same request_id with the same body replays. `quotes_updated` stays false until the quote price list follows (998867): the page says so.
 * SERVER ONLY, with the person's own token. Money is integer paise (100 to 100,000,000).
 */
export const PRICE_MIN_PAISE = 100;
export const PRICE_MAX_PAISE = 100_000_000;
export const MAX_ROWS_PER_SAVE = 100;
export type PriceRowIn = { kind: "catalogue" | "entry"; id: string; price_paise: number | null };
export type RowResult = "saved" | "unchanged" | "refused" | "not_saved";
export type PriceRowOut = { kind: string; id: string; result: RowResult; reason: string | null; pricePaise: number | null };
export type PricesSaved = { replayed: boolean; quotesUpdated: boolean; rows: PriceRowOut[] };
export type PricesRefused = { ok: false; rows: PriceRowOut[] };

const RESULTS: readonly string[] = ["saved", "unchanged", "refused", "not_saved"];
const rec = (v: unknown): v is Record<string, unknown> => typeof v === "object" && v !== null && !Array.isArray(v);

export function parsePrices(json: unknown): PricesSaved {
  if (!rec(json) || !Array.isArray(json.items)) throw new ApiContractError("Unexpected prices response.");
  const rows = json.items.filter(rec).map((r): PriceRowOut => ({
    kind: typeof r.kind === "string" ? r.kind : "",
    id: typeof r.id === "string" ? r.id : "",
    result: typeof r.result === "string" && RESULTS.includes(r.result) ? (r.result as RowResult) : "refused",
    reason: typeof r.reason === "string" && /^[a-z_]{1,40}$/.test(r.reason) ? r.reason : null,
    pricePaise: typeof r.price_paise === "number" && Number.isInteger(r.price_paise) ? r.price_paise : null,
  }));
  return { replayed: json.replayed === true, quotesUpdated: json.quotes_updated === true, rows };
}

export async function savePrices(token: string, tenantId: string, requestId: string, items: readonly PriceRowIn[]): Promise<PricesSaved> {
  if (!isCanonicalUuid(tenantId) || !isCanonicalUuid(requestId)) throw new ApiContractError("id");
  if (items.length < 1 || items.length > MAX_ROWS_PER_SAVE || !items.every((i) => isCanonicalUuid(i.id) && (i.price_paise === null || (Number.isInteger(i.price_paise) && i.price_paise >= PRICE_MIN_PAISE && i.price_paise <= PRICE_MAX_PAISE)))) throw new ApiContractError("rows");
  return parsePrices(await apiRequest(`/v1/tenants/${tenantId}/prices`, token, { method: "POST", body: JSON.stringify({ request_id: requestId, items }) }));
}

/** The rows of a 409 (nothing was saved): which row was refused and why, read from the closed extras of the error. */
export function refusedRows(error: unknown): PriceRowOut[] | null {
  if (!(error instanceof ApiRequestError) || error.status !== 409 || !error.extra?.rows) return null;
  return error.extra.rows.map((r) => ({ kind: r.kind, id: r.id, result: RESULTS.includes(r.result) ? (r.result as RowResult) : "refused", reason: r.reason ?? null, pricePaise: null }));
}
