import { acceptUsage, claimNumber as apiClaim, listAvailable, listOwnAndRent, reasonOf, releaseOwn } from "@/lib/api/numbers";
import type { RentDue } from "@/lib/billing/rent-due";
import { ApiAuthError, ApiRequestError } from "@/lib/api/client";
import { clearJar, readJar, writeJar } from "@/lib/mock/jar";
import { kycPerClient, numberRelease, phonePicker } from "@/lib/screens/flag";

import { displayNumber, isNumber, isPrefix, isType, type ClaimResult, type NumberType, type OwnNumber, type PickNumber, type Refusal, type SearchResult } from "./types";

/**
 * Where the number picker gets its numbers. `mock` (staging) = made-up numbers from a fixture and ONE small cookie for the number "picked": nothing is bought or rented; `on` = C1's routes (lib/api/numbers.ts), which are
 * not live yet (C1 builds the buying side only after a read-only probe of the phone company's account). Every input is checked again here (the browser is not trusted); only the Owner claims (the action checks the role).
 */
export const COOKIE = "sme_phone_picker_mock";
const PAGE = 20;
type Kept = { number: string; type: NumberType; at: number };
const parseKept = (v: unknown): Kept | null => {
  const x = v as Partial<Kept> | null;
  return x && isNumber(x.number) && isType(x.type) && typeof x.at === "number" ? { number: x.number, type: x.type, at: x.at } : null;
};

/** The made-up numbers for a type and the digits they start with: a mobile number starts with 6 to 9; a landline is a city code (40, 80, 44...) and eight digits. Deterministic, so a test can name them. */
export function fixtureNumbers(type: NumberType, prefix: string, page: number): { numbers: PickNumber[]; more: boolean } {
  const lead = type === "mobile" ? "9429" : "4012";
  if (type === "mobile" && prefix !== "" && !/^[6-9]/.test(prefix)) return { numbers: [], more: false };
  if (type === "landline" && prefix !== "" && !/^[2-8]/.test(prefix)) return { numbers: [], more: false };
  if (prefix === "000" || prefix.startsWith("0")) return { numbers: [], more: false };
  const start = (prefix || lead).slice(0, 6);
  const total = 45;
  const out: PickNumber[] = [];
  for (let i = (page - 1) * PAGE; i < Math.min(page * PAGE, total); i += 1) {
    const rest = String(492465 + i * 7).padStart(10 - start.length, "0").slice(-(10 - start.length));
    const number = `+91${start}${rest}`;
    out.push({ number, display: displayNumber(number), type });
  }
  return { numbers: out, more: page * PAGE < total };
}

export const pickerMode = phonePicker;

export async function searchNumbers(token: string, tenantId: string, type: unknown, prefix: unknown, page: unknown): Promise<SearchResult> {
  const mode = phonePicker();
  const p = typeof page === "number" && Number.isInteger(page) && page >= 1 && page <= 50 ? page : 1;
  if (mode === "off" || !isType(type) || !isPrefix(prefix)) return { ok: false, error: "invalid" };
  if (mode === "mock") {
    const kept = await readJar(COOKIE, parseKept, null);
    if (kept) return { ok: false, error: "unavailable", reason: "already_has_number" };
    return { ok: true, ...fixtureNumbers(type, prefix, p), page: p };
  }
  try {
    return { ok: true, ...(await listAvailable(token, tenantId, type, prefix, p)) };
  } catch (error) {
    return refused(error);
  }
}

export async function claimNumber(token: string, tenantId: string, number: unknown, type: unknown): Promise<ClaimResult> {
  const mode = phonePicker();
  if (mode === "off" || !isNumber(number) || !isType(type)) return { ok: false, error: "invalid" };
  if (mode === "mock") {
    if (await readJar(COOKIE, parseKept, null)) return { ok: false, error: "unavailable", reason: "already_has_number" };
    const shown = fixtureNumbers(type, "", 1).numbers.concat(fixtureNumbers(type, number.slice(3, 6), 1).numbers);
    if (!shown.some((n) => n.number === number)) return { ok: false, error: "taken" };
    if (!(await writeJar(COOKIE, { number, type, at: Date.now() }))) return { ok: false, error: "down" };
    return { ok: true, number: { number, display: displayNumber(number), type, state: "getting_ready", label: null } };
  }
  try {
    return { ok: true, number: await apiClaim(token, tenantId, number, type) };
  } catch (error) {
    return refused(error);
  }
}

/** The Owner ticked "How you will use this number": the acceptance is stored (before the purchase). The test screen keeps nothing. */
export async function acceptUsageStep(token: string, tenantId: string): Promise<Refusal | { ok: true }> {
  const mode = phonePicker();
  if (mode === "off") return { ok: false, error: "invalid" };
  if (mode === "mock") return { ok: true };
  try {
    await acceptUsage(token, tenantId);
    return { ok: true };
  } catch (error) {
    return refused(error);
  }
}

/** The workspace's number (the first one), or null. In the test screen it is "getting ready" for a minute, then ready. */
export async function readOwn(token: string, tenantId: string): Promise<OwnNumber | null> {
  return (await readOwnAll(token, tenantId))[0] ?? null;
}

/** ALL the workspace's numbers (C1's PR 1b: a business may hold many; the API always listed all, the page read the first). Empty when there is none or the API could not answer. */
export async function readOwnAll(token: string, tenantId: string): Promise<OwnNumber[]> {
  return (await readOwnAllAndRent(token, tenantId)).numbers;
}
/** The same, with the next rent that will not fit the balance from the top of the same answer (C1's #1709; null = no warning, and always null in the test screen). `unread`: the API could not answer, which is NOT "no number" (a page must then offer no buying: review, 25 Dec 2026). */
export async function readOwnAllAndRent(token: string, tenantId: string): Promise<{ numbers: OwnNumber[]; rent: RentDue | null; unread?: true }> {
  const mode = phonePicker();
  if (mode === "off") return { numbers: [], rent: null };
  if (mode === "mock") {
    const kept = await readJar(COOKIE, parseKept, null);
    if (!kept) return { numbers: [], rent: null };
    // with the business's own account (KYC_PER_CLIENT) a bought number is not active until the business is verified (C1: buy first, verify after)
    const verified = kycPerClient() === "off" || (await (await import("@/lib/phone-kyc/source")).readStatus(token, tenantId))?.state === "verified";
    return { numbers: [{ number: kept.number, display: displayNumber(kept.number), type: kept.type, state: Date.now() - kept.at < 60_000 ? "getting_ready" : verified ? "ready" : "kyc_pending", label: null }], rent: null };
  }
  try {
    return await listOwnAndRent(token, tenantId);
  } catch (error) {
    if (error instanceof ApiAuthError) throw error;
    return { numbers: [], rent: null, unread: true };
  }
}

/**
 * The workspace's number for the page that has no picker (PHONE_PICKER off, VoiceLink only): a read of `GET /numbers`. `unread` when the API could not answer (it answers 503 `numbers_unavailable` when the buying side is not set up, and that
 * must not be drawn as "No phone number yet": the line may well be there). Never throws except for a lost session.
 */
export type NumberRead = { mode: "ok"; own: OwnNumber | null; rent?: RentDue | null } | { mode: "unread" };
export async function readNumber(token: string, tenantId: string): Promise<NumberRead> {
  try {
    const { numbers, rent } = await listOwnAndRent(token, tenantId);
    return { mode: "ok", own: numbers[0] ?? null, ...(rent ? { rent } : {}) };
  } catch (error) {
    if (error instanceof ApiAuthError) throw error;
    return { mode: "unread" };
  }
}

export type ReleaseResult = { ok: true; state: "released" | "release_pending" } | Refusal;
/** The ten digits after +91 (or all the digits of another line), for "type the number to confirm". */
export const lineDigits = (v: string): string => v.replace(/\D/g, "").replace(/^91(?=\d{10}$)/, "");
/**
 * "Release this number" (owner, 15 Dec 2026; C1's Release D): the person typed the number to confirm, and it must be THIS number (checked here again: the browser is not trusted).
 * `mock` gives the made-up number back; `1` asks the API (Owner + second factor). A line without its id (still getting ready) cannot be released yet.
 */
export async function releaseNumber(token: string, tenantId: string, own: OwnNumber, typed: unknown): Promise<ReleaseResult> {
  if (numberRelease() === "off") return { ok: false, error: "unavailable" };
  if (typeof typed !== "string" || lineDigits(typed) === "" || lineDigits(typed) !== lineDigits(own.number)) return { ok: false, error: "invalid" };
  if (numberRelease() === "mock" || phonePicker() === "mock") {
    await clearJar(COOKIE);
    return { ok: true, state: "released" };
  }
  if (!own.id) return { ok: false, error: "unavailable" };
  try {
    return { ok: true, state: await releaseOwn(token, tenantId, own.id) };
  } catch (error) {
    return refused(error);
  }
}

/** Test screen only: give the number back (so the picker can be tried again). */
export async function resetMock(): Promise<void> {
  if (phonePicker() === "mock") await clearJar(COOKIE);
}

function refused(error: unknown): Refusal {
  if (error instanceof ApiAuthError) throw error;
  if (error instanceof ApiRequestError) {
    if (error.status === 403) return { ok: false, error: (error.code === "mfa_required" || error.code === "step_up_required") ? "step_up" : "forbidden" };
    if (error.status === 422) return { ok: false, error: "invalid" };
    // a further number's first month is taken from the credits when the claim starts (C1's PR 1b): too few = nothing bought, "Add credits"
    if (error.status === 402 && (error.code === "credits_needed" || error.reason === "credits_needed")) return { ok: false, error: "credits" };
    if (error.status === 409) return error.code === "number_taken" ? { ok: false, error: "taken" } : { ok: false, error: "unavailable", reason: reasonOf(error) };
  }
  return { ok: false, error: "down" };
}
