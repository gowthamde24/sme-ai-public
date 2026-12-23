import { NUMBER_TYPES, UNAVAILABLE_REASONS, displayNumber, isLine, isNumber, numberState, readyHint, type NumberType, type OwnNumber, type PickNumber, type UnavailableReason } from "@/lib/phone-picker/types";

import { parseRentDue, type RentDue } from "@/lib/billing/rent-due";

import { ApiContractError, apiRequest } from "./client";
import { isCanonicalUuid } from "./crm";
import { bad, bool, int, oneOf, optStr, readRows, rec, str } from "./shape";

/**
 * The number picker's routes (C1; contract note reports/number-picker-contract-note.md, DRAFT: the shapes may change after C1's probe). SERVER ONLY, with the person's own token.
 *   GET  /numbers/available?type&prefix&page   Owner, Admin   numbers for sale (a read: nothing is reserved; never a price, never a phone-company id)
 *   POST /numbers/claim {number, type}             Owner + second factor   the server buys it, connects it, attaches it with calls OFF; answers `kyc_pending` until the business is verified (then `ready` or `calls_off`; `getting_ready` while it is being connected)
 *   GET  /numbers                              any member   the workspace's numbers and where each stands
 * The `display` the server sends is not trusted: a number is drawn from its digits (+91 XXXXX XXXXX).
 */
const base = (tenantId: string): string => {
  if (!isCanonicalUuid(tenantId)) throw new ApiContractError("id");
  return `/v1/tenants/${tenantId}/numbers`;
};

function parseOne(row: unknown): PickNumber {
  const x = rec(row, "number");
  const number = str(x.number, "number", 20);
  if (!isNumber(number)) bad("number");
  return { number, display: displayNumber(number), type: oneOf(x.type, NUMBER_TYPES, "type") };
}
export function parseAvailable(json: unknown): { numbers: PickNumber[]; page: number; more: boolean } {
  const x = rec(json, "numbers");
  return { numbers: readRows(x.numbers, "numbers", parseOne, 100), page: int(x.page, "page", 1, 1000), more: bool(x.more, "more") };
}
export function parseOwn(row: unknown): OwnNumber {
  const x = rec(row, "number");
  // a line the workspace has is shown whatever its number looks like (10 Dec: a line that was not +91 and ten digits was dropped, and the page said "No phone number yet")
  const number = str(x.number, "number", 20);
  if (!isLine(number)) bad("number");
  const id = typeof x.id === "string" && isCanonicalUuid(x.id) ? x.id : null;
  const state = numberState(x.state);
  // a state word from a newer API is "getting ready", never a row left out: one new word must not make the page say "No phone number yet" (18 Dec 2026)
  // C1's PR 1b: the monthly rent and until when it is paid; a value that is not a sane amount or time is "not known" (no price, no date), never a row left out
  const price = typeof x.monthly_price_paise === "number" && Number.isInteger(x.monthly_price_paise) && x.monthly_price_paise >= 0 && x.monthly_price_paise <= 10_000_00 ? x.monthly_price_paise : null;
  const paid = typeof x.paid_until === "string" && x.paid_until.length <= 40 && !Number.isNaN(Date.parse(x.paid_until)) ? x.paid_until : null;
  // C1's PR-3 (18 Dec 2026): staff can stop renewing one number; the list says `renews: false` (and may say the hint `renewal_stopped`). Only an explicit stop counts: anything else renews, as before
  const stopped = x.renews === false || x.ready_hint === "renewal_stopped";
  return {
    number,
    display: displayNumber(number),
    type: oneOf(x.type, NUMBER_TYPES, "type"),
    state,
    label: optStr(x.label, "label", 80),
    ...(id ? { id } : {}),
    ...(state === "getting_ready" ? { readyHint: readyHint(x.ready_hint) } : {}),
    ...(price !== null ? { monthlyPricePaise: price } : {}),
    ...(paid !== null ? { paidUntil: paid } : {}),
    ...(stopped ? { renews: false } : {}),
    // C1's #1709: only a real true/false is kept; missing = "not known", never false (false would hide the forwarding codes before the API ships)
    ...(typeof x.takes_real_calls === "boolean" ? { takesRealCalls: x.takes_real_calls } : {}),
  };
}
export function parseOwnList(json: unknown): OwnNumber[] {
  return readRows(rec(json, "numbers").numbers, "numbers", parseOwn, 20);
}
/** The list and, from the top of the same answer, the next rent that will not fit the balance (C1's #1709; null = no warning, lib/billing/rent-due.ts). */
export function parseOwnListAndRent(json: unknown): { numbers: OwnNumber[]; rent: RentDue | null } {
  return { numbers: parseOwnList(json), rent: parseRentDue(json) };
}
/** The closed reason of a `409 numbers_unavailable`: the `reason` or the first of the `fields`; a word outside the contract is dropped. */
export function reasonOf(error: { reason?: string; extra?: { fields?: string[] } }): UnavailableReason | undefined {
  const w = error.reason ?? error.extra?.fields?.[0];
  return (UNAVAILABLE_REASONS as readonly string[]).includes(w ?? "") ? (w as UnavailableReason) : undefined;
}

export async function listAvailable(accessToken: string, tenantId: string, type: NumberType, prefix: string, page: number) {
  const q = new URLSearchParams({ type, page: String(page) });
  if (prefix) q.set("prefix", prefix);
  return parseAvailable(await apiRequest(`${base(tenantId)}/available?${q.toString()}`, accessToken));
}
/** The 201 of a claim carries the number, its state and (since 28 Nov, C1's note) its type; an older answer without the type keeps the type of the list the person picked from. */
export function parseClaimed(json: unknown, type: NumberType): OwnNumber {
  const x = rec(json, "number");
  const number = str(x.number, "number", 20);
  if (!isNumber(number)) bad("number");
  const state = numberState(x.state);
  return { number, display: displayNumber(number), type: x.type === undefined ? type : oneOf(x.type, NUMBER_TYPES, "type"), state, label: null, ...(state === "getting_ready" ? { readyHint: readyHint(x.ready_hint) } : {}) };
}
/** `type` is sent with the number: the API looks for it in the list of that type and takes "mobile" when it is left out, so a landline was always "just taken" (23 Dec 2026). */
export async function claimNumber(accessToken: string, tenantId: string, number: string, type: NumberType): Promise<OwnNumber> {
  return parseClaimed(await apiRequest(`${base(tenantId)}/claim`, accessToken, { method: "POST", body: JSON.stringify({ number, type }) }), type);
}
/** "How you will use this number" (call-compliance.md, 26 Nov 2026): the Owner's acceptance is stored before the purchase; a real outbound call is refused with `usage_not_accepted` until it is. Owner + second factor. The version label is C1's. */
export const USAGE_VERSION = "2026-11-30";
export async function acceptUsage(accessToken: string, tenantId: string): Promise<void> {
  await apiRequest(`${base(tenantId)}/usage-ack`, accessToken, { method: "POST", body: JSON.stringify({ version: USAGE_VERSION }) });
}
/** "Release this number" (C1's Release D): Owner + second factor; `{confirm: true}`. The answer's state: `released`, or `release_pending` when we finish it by hand. */
export async function releaseOwn(accessToken: string, tenantId: string, id: string): Promise<"released" | "release_pending"> {
  if (!isCanonicalUuid(id)) throw new ApiContractError("id");
  const x = rec(await apiRequest(`${base(tenantId)}/${id}/release`, accessToken, { method: "POST", body: JSON.stringify({ confirm: true }) }), "release");
  return x.state === "release_pending" ? "release_pending" : x.state === "released" ? "released" : bad("state");
}
export async function listOwn(accessToken: string, tenantId: string): Promise<OwnNumber[]> {
  return parseOwnList(await apiRequest(base(tenantId), accessToken));
}
export async function listOwnAndRent(accessToken: string, tenantId: string): Promise<{ numbers: OwnNumber[]; rent: RentDue | null }> {
  return parseOwnListAndRent(await apiRequest(base(tenantId), accessToken));
}

