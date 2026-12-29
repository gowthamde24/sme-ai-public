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
/** What the quote store says after a save (C1, 998870): `quotesReason` (why no new version was written: quotes_off, none_ready, unchanged, too_many_rows) and, per item that cannot be quoted yet, what it still needs. Closed words only. */
export type QuoteMissing = { kind: string; id: string; missing: string[] };
export type QuotesInfo = { quotesUpdated: boolean; quotesReason: string | null; quotesMissing: QuoteMissing[] };
export type PricesSaved = { replayed: boolean; rows: PriceRowOut[] } & QuotesInfo;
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
  return { replayed: json.replayed === true, rows, ...parseQuotes(json) };
}

const WORD = /^[a-z_]{1,40}$/;
export function parseQuotes(json: Record<string, unknown>): QuotesInfo {
  const missing = Array.isArray(json.quotes_missing)
    ? json.quotes_missing
        .filter(rec)
        .map((m): QuoteMissing => ({ kind: typeof m.kind === "string" && WORD.test(m.kind) ? m.kind : "", id: typeof m.id === "string" ? m.id : "", missing: Array.isArray(m.missing) ? m.missing.filter((w): w is string => typeof w === "string" && WORD.test(w)).slice(0, 8) : [] }))
        .slice(0, 1000)
    : [];
  return { quotesUpdated: json.quotes_updated === true, quotesReason: typeof json.quotes_reason === "string" && WORD.test(json.quotes_reason) ? json.quotes_reason : null, quotesMissing: missing };
}

export async function savePrices(token: string, tenantId: string, requestId: string, items: readonly PriceRowIn[]): Promise<PricesSaved> {
  if (!isCanonicalUuid(tenantId) || !isCanonicalUuid(requestId)) throw new ApiContractError("id");
  if (items.length < 1 || items.length > MAX_ROWS_PER_SAVE || !items.every((i) => isCanonicalUuid(i.id) && (i.price_paise === null || (Number.isInteger(i.price_paise) && i.price_paise >= PRICE_MIN_PAISE && i.price_paise <= PRICE_MAX_PAISE)))) throw new ApiContractError("rows");
  return parsePrices(await apiRequest(`/v1/tenants/${tenantId}/prices`, token, { method: "POST", body: JSON.stringify({ request_id: requestId, items }) }));
}

/** The rows of a 409 (nothing was saved): which row was refused and why, read from the closed extras of the error. */
export function refusedRows(error: unknown): PriceRowOut[] | null {
  if (!(error instanceof ApiRequestError) || error.status !== 409 || !error.extra?.rows) return null;
  const word = (v: unknown): v is string => typeof v === "string" && /^[A-Za-z0-9_.:-]{1,80}$/.test(v);
  return error.extra.rows
    .filter((r): r is { kind: string; id: string; result: string; reason?: unknown } => typeof r === "object" && r !== null && word((r as Record<string, unknown>).kind) && word((r as Record<string, unknown>).id) && word((r as Record<string, unknown>).result))
    .map((r) => ({ kind: r.kind, id: r.id, result: RESULTS.includes(r.result) ? (r.result as RowResult) : "refused", reason: word(r.reason) ? r.reason : null, pricePaise: null }));
}

/**
 * The shop's one GST question (C1 #1854, `POST /prices/gst`, Owner only, second factor when on): "Do your prices include GST? yes / no + rate / we do not charge GST". It fills only the prices whose GST is not answered yet; an answer the Owner already
 * gave stays unless `replace_answered` is true (a separate, explicit choice, never on by default). It never touches a minimum quantity. `preview: true` writes nothing and says how many would be set and how many already have an answer.
 * The rate is in basis points with at most ONE decimal in percent (1250 = 12.5 %; 1225 is refused). SERVER ONLY.
 */
export type GstBody = { preview: boolean; gst_included: boolean | null; gst_bps: number | null; replace_answered: boolean };
export type GstCounts = { catalogue: number; entries: number; lists: number; listPrices: number; alreadyAnswered: number };
export type GstResult = GstCounts & { preview: boolean; replaceAnswered: boolean; changed: { catalogue: number; entries: number; lists: number } | null };

const num = (v: unknown): number => (typeof v === "number" && Number.isInteger(v) && v >= 0 ? Math.min(v, 1_000_000) : 0);
export function parseGst(json: unknown): GstResult {
  if (!rec(json) || json.ok !== true) throw new ApiContractError("Unexpected GST response.");
  const c = rec(json.changed) ? json.changed : null;
  return {
    preview: json.preview === true,
    replaceAnswered: json.replace_answered === true,
    catalogue: num(json.catalogue),
    entries: num(json.entries),
    lists: num(json.lists),
    listPrices: num(json.list_prices),
    alreadyAnswered: num(json.already_answered),
    changed: c ? { catalogue: num(c.catalogue), entries: num(c.entries), lists: num(c.lists) } : null,
  };
}
export { rateToBps } from "@/lib/gst-rate";
export async function gstShop(token: string, tenantId: string, body: GstBody): Promise<GstResult> {
  if (!isCanonicalUuid(tenantId)) throw new ApiContractError("id");
  const answered = body.gst_included !== null || body.gst_bps !== null;
  if (!answered || (body.gst_bps !== null && (!Number.isInteger(body.gst_bps) || body.gst_bps < 0 || body.gst_bps > 10_000 || body.gst_bps % 10 !== 0)) || (body.gst_included === false && body.gst_bps === null)) throw new ApiContractError("gst answer");
  return parseGst(await apiRequest(`/v1/tenants/${tenantId}/prices/gst`, token, { method: "POST", body: JSON.stringify(body) }));
}

/**
 * The shop's saved GST answers, READ (C1 998870, `GET /prices/gst`, Owner or Admin): how many prices say "included", "added on top", "no GST" or nothing yet, and `answer` when every answered price says the same.
 * The card shows it so a reload never shows a blank question over saved answers. SERVER ONLY.
 */
export type GstSummary = { included: number; extra: number; none: number; notAnswered: number; unclear: number; answer: { kind: "included" | "extra" | "none"; gstBps: number | null } | null };
export function parseGstSummary(json: unknown): GstSummary {
  if (!rec(json)) throw new ApiContractError("Unexpected GST summary.");
  const a: GstSummary["answer"] = rec(json.answer) && (json.answer.kind === "included" || json.answer.kind === "extra" || json.answer.kind === "none") ? { kind: json.answer.kind as "included" | "extra" | "none", gstBps: typeof json.answer.gst_bps === "number" && Number.isInteger(json.answer.gst_bps) && json.answer.gst_bps >= 0 && json.answer.gst_bps <= 10_000 ? json.answer.gst_bps : null } : null;
  return { included: num(json.included), extra: num(json.extra), none: num(json.none), notAnswered: num(json.not_answered), unclear: num(json.unclear), answer: a };
}
export async function gstSummary(token: string, tenantId: string): Promise<GstSummary> {
  if (!isCanonicalUuid(tenantId)) throw new ApiContractError("id");
  return parseGstSummary(await apiRequest(`/v1/tenants/${tenantId}/prices/gst`, token));
}

/**
 * One row of "More": the GST rate (basis points), whether the price includes GST, the smallest quantity. A field LEFT OUT keeps the saved value; an explicit null clears it (C1 `POST /prices/quote-fields`, Owner only, 1 to 100 rows, all or nothing, the same request id with the same rows is answered again). SERVER ONLY.
 */
export type QuoteFieldsRow = { kind: "catalogue" | "entry"; id: string; gst_bps?: number | null; gst_included?: boolean | null; min_qty?: number | null };
export type QuoteFieldsSaved = QuotesInfo & { replayed: boolean; rows: { kind: string; id: string; result: "saved" | "unchanged" }[] };
export async function saveQuoteFields(token: string, tenantId: string, requestId: string, items: readonly QuoteFieldsRow[]): Promise<QuoteFieldsSaved> {
  const ok = (r: QuoteFieldsRow) => isCanonicalUuid(r.id) && (r.gst_bps === undefined || r.gst_bps === null || (Number.isInteger(r.gst_bps) && r.gst_bps >= 0 && r.gst_bps <= 10_000 && r.gst_bps % 10 === 0)) && (r.min_qty === undefined || r.min_qty === null || (Number.isInteger(r.min_qty) && r.min_qty >= 1 && r.min_qty <= 10_000)) && ("gst_bps" in r || "gst_included" in r || "min_qty" in r);
  if (!isCanonicalUuid(tenantId) || !isCanonicalUuid(requestId) || items.length < 1 || items.length > MAX_ROWS_PER_SAVE || !items.every(ok)) throw new ApiContractError("quote fields");
  const json = await apiRequest(`/v1/tenants/${tenantId}/prices/quote-fields`, token, { method: "POST", body: JSON.stringify({ request_id: requestId, items }) });
  if (!rec(json) || !Array.isArray(json.items)) throw new ApiContractError("Unexpected quote fields response.");
  return { replayed: json.replayed === true, rows: json.items.filter(rec).map((r) => ({ kind: typeof r.kind === "string" ? r.kind : "", id: typeof r.id === "string" ? r.id : "", result: r.result === "saved" ? ("saved" as const) : ("unchanged" as const) })), ...parseQuotes(json) };
}
