import { ApiRequestError, apiRequest } from "./client";
import { isCanonicalUuid } from "./crm";
import { bad, isRec, oneOf, optStr, rec, str } from "./shape";

/**
 * The business's own phone account (Model B; C1's docs/contracts/business-kyc.md; the API answers 404 unless KYC_PER_CLIENT is on). SERVER ONLY, with the person's own token. Identity numbers (PAN, GSTIN) and documents go to the API and are dropped there:
 * nothing here keeps, logs or returns them, and the API's own sentences never reach the screen (a closed `reason` gets a sentence of ours, `pick.kyc.err.*`). Aadhaar never touches us: the DigiLocker address opens on the person's own phone.
 *   GET  /phone-kyc/business            Owner, Admin   {state, account_type, step, steps, missing, reason, words}
 *   POST /phone-kyc/business/start      Owner          makes the business's own client (once; its e-mail is the signed-in Owner's)
 *   POST .../details | pan | gst | aadhaar | documents | submit      Owner
 */
export const KYC_STATES = ["not_started", "waiting_for_line", "created", "in_progress", "submitted", "verified", "stuck"] as const;
export type KycState = (typeof KYC_STATES)[number];
export const ACCOUNT_TYPES = ["individual", "business"] as const;
export type AccountType = (typeof ACCOUNT_TYPES)[number];
/** The closed reasons of a refusal (`kyc_refused` / `kyc_unavailable`), each with a sentence of ours; a word outside the list reads as `refused`. */
/** (18 Dec 2026, C1) `pan_already_used`: the PAN is registered with the phone service for another account (a 422 at the PAN step); `pan_reused`: the same person's verification from another workspace is used again (a reason on the status, never a refusal). */
export const KYC_REASONS = ["unavailable", "email_in_use", "pan_mismatch", "pan_invalid", "pan_already_used", "pan_reused", "gst_invalid", "step_order", "file_unreadable", "file_too_big", "missing_documents", "refused", "not_started", "stuck", "pan_dob_mismatch", "pan_not_accepted", "photo_too_big", "photo_already_sent", "pan_still_checking", "pan_is_business", "account_type_fixed", "live_photo_needed"] as const;
export type KycReason = (typeof KYC_REASONS)[number];
export const DOC_TYPES = ["pan", "aadhaar", "gst"] as const;
export type DocType = (typeof DOC_TYPES)[number];

/** The first month of the number, held from the credits when the account is made (business-kyc.md, "The first month of the number"). */
export const RESERVE_STATES = ["none", "held", "refunded", "applied"] as const;
export type Reserve = { state: (typeof RESERVE_STATES)[number]; amountText: string | null; priceText: string | null; dueAt: string | null; /** the amount in paise when the API sends it (0 = nothing was held) */ amountPaise?: number };
export type KycStatus = {
  state: KycState;
  accountType: AccountType | null;
  /** the step VoiceLink is on (`pan`, `aadhaar`, `gst`, `complete`), or null */
  step: string | null;
  /** which documents are uploaded */
  steps: Partial<Record<DocType, boolean>>;
  /** names of documents still missing after a submit (short plain names, at most 6) */
  missing: string[];
  reason: KycReason | null;
  /** the money held for the number (absent from an older API) */
  reserve?: Reserve | null;
  /** the DigiLocker check reached the phone service: true; still pending: false; the service does not say: null (the old `steps.aadhaar` is only about an uploaded document) */
  aadhaarVerified?: boolean | null;
  /** VoiceLink's last step, a live photo (selfie) of the person (25 Dec 2026): absent = the API does not have the step yet (names as in planner/kyc-live-photo) */
  livePhoto?: LivePhoto;
  /** the phone service's answer on the PAN (C1, 25 Dec 2026): matched, checking (being checked; the next steps stay open), or a mismatch of the name or the date (the PAN step opens again, even after a submit); absent/null = not said */
  panCheck?: PanCheck | null;
  /** C1's #1709 (app audit item 13): what pressing Start holds now, in paise (the API's number); absent when the API does not send a whole amount */
  holdPaise?: number;
  /** C1's #1709: the balance covers the hold; absent when the API does not send a real true/false (then the page is as it was) */
  canAfford?: boolean;
};

const base = (tenantId: string): string => (isCanonicalUuid(tenantId) ? `/v1/tenants/${tenantId}/phone-kyc/business` : bad("tenant id"));

/**
 * The status's own reason and state (18 Dec 2026, C1: `pan_reused` comes as a reason next to `created` / `verified`): a reason word this screen does not know is no reason (never "refused" on a status that
 * may be verified), and a state word it does not know reads as `in_progress` (never verified, never a screen that cannot open). A refusal's reason (refusalReason) still reads an unknown word as `refused`.
 */
const statusReason = (v: unknown): KycReason | null => ((KYC_REASONS as readonly unknown[]).includes(v) ? (v as KycReason) : null);
const kycState = (v: unknown): KycState => ((KYC_STATES as readonly unknown[]).includes(v) ? (v as KycState) : "in_progress");

function parseReserve(v: unknown): Reserve | null {
  if (!isRec(v) || !(RESERVE_STATES as readonly unknown[]).includes(v.state)) return null;
  const t = (x: unknown): string | null => (typeof x === "string" && x.length > 0 && x.length <= 40 ? x : null);
  const paise = typeof v.amount_paise === "number" && Number.isInteger(v.amount_paise) && v.amount_paise >= 0 ? v.amount_paise : undefined;
  return { state: v.state as Reserve["state"], amountText: t(v.amount_text), priceText: t(v.price_text), dueAt: typeof v.due_at === "string" ? v.due_at.slice(0, 40) : null, ...(paise === undefined ? {} : { amountPaise: paise }) };
}
export function parseStatus(json: unknown): KycStatus {
  const x = rec(json, "kyc");
  const steps: Partial<Record<DocType, boolean>> = {};
  if (isRec(x.steps)) for (const k of DOC_TYPES) if (typeof x.steps[k] === "boolean") steps[k] = x.steps[k] as boolean;
  const missing = Array.isArray(x.missing) ? x.missing.filter((m): m is string => typeof m === "string" && m.length > 0 && m.length <= 40).slice(0, 6) : [];
  const step = optStr(x.step, "step", 20);
  return {
    state: kycState(x.state),
    // an account type from a newer API is "not known" (null), never a verify page that fails to load (18 Dec 2026)
    accountType: (ACCOUNT_TYPES as readonly unknown[]).includes(x.account_type) ? (x.account_type as (typeof ACCOUNT_TYPES)[number]) : null,
    step: step !== null && /^[a-z]+$/.test(step) ? step : null,
    steps,
    missing,
    reason: statusReason(x.reason),
    reserve: parseReserve(x.reserve),
    aadhaarVerified: typeof x.aadhaar_verified === "boolean" ? x.aadhaar_verified : null,
    ...(parseLivePhoto(x.live_photo) ? { livePhoto: parseLivePhoto(x.live_photo) as LivePhoto } : {}),
    ...((PAN_CHECKS as readonly unknown[]).includes(x.pan_check) ? { panCheck: x.pan_check as PanCheck } : {}),
    ...(typeof x.hold_paise === "number" && Number.isSafeInteger(x.hold_paise) && x.hold_paise >= 0 && x.hold_paise <= 100_000_000_00 ? { holdPaise: x.hold_paise } : {}),
    ...(typeof x.can_afford === "boolean" ? { canAfford: x.can_afford } : {}),
  };
}
/** `422 kyc_fields_invalid` (business-kyc.md, 26 Nov 2026): each bad field of the form and its closed word (`mobile_invalid`, `pincode_invalid`, ...). Null for any other refusal. */
export function fieldReasons(error: unknown): Record<string, string> | null {
  if (error instanceof ApiRequestError && error.code === "city_not_found") return { city: "city_not_found" }; // (C1's name for the city the phone service does not know)
  return error instanceof ApiRequestError && error.code === "kyc_fields_invalid" && error.extra?.reasons ? error.extra.reasons : null;
}
/** A refusal's closed reason (`error.reason`, else the `fields` word the client keeps); `missing_documents` also carries the names of the documents. */
export function refusalReason(error: unknown): { reason: KycReason; missing: string[] } | null {
  if (!(error instanceof ApiRequestError)) return null;
  if (error.code !== "kyc_refused" && error.code !== "kyc_unavailable" && error.status !== 409 && error.status !== 422 && error.status !== 503) return null;
  const word = error.reason ?? error.extra?.fields?.[0];
  return { reason: (KYC_REASONS as readonly string[]).includes(word ?? "") ? (word as KycReason) : error.code === "kyc_unavailable" ? "unavailable" : "refused", missing: [] };
}

export async function readKyc(token: string, tenantId: string): Promise<KycStatus> {
  return parseStatus(await apiRequest(base(tenantId), token));
}
const post = async (token: string, tenantId: string, tail: string, body: unknown): Promise<unknown> => apiRequest(`${base(tenantId)}/${tail}`, token, { method: "POST", body: JSON.stringify(body) });

export const kycCancel = async (token: string, tenantId: string): Promise<KycStatus> => parseStatus(await post(token, tenantId, "cancel", {}));
export const kycStart = async (token: string, tenantId: string): Promise<KycStatus> => parseStatus(await post(token, tenantId, "start", {}));
export type KycDetails = { accountType: AccountType; businessName: string | null; fullName: string; phone: string; billingAddress: string; state: string | null; city: string | null; pincode: string | null };
export const kycDetails = async (token: string, tenantId: string, d: KycDetails): Promise<KycStatus> =>
  parseStatus(
    await post(token, tenantId, "details", {
      account_type: d.accountType,
      ...(d.businessName ? { business_name: d.businessName } : {}),
      full_name: d.fullName,
      phone: d.phone,
      billing_address: d.billingAddress,
      ...(d.state ? { state: d.state } : {}),
      ...(d.city ? { city: d.city } : {}),
      ...(d.pincode ? { pincode: d.pincode } : {}),
      accept_terms: true,
    }),
  );
/** The PAN step. `pan_dob` ("YYYY-MM-DD", VoiceLink's new required date, 25 Dec 2026) is sent; an API from before it refuses the unknown field (422 `validation_error` naming `pan_dob`), and then the step is sent once more without it, as before. */
export const kycPan = async (token: string, tenantId: string, panNumber: string, holderName: string, panDob: string | null = null): Promise<KycStatus> => {
  const send = (dob: string | null) => post(token, tenantId, "pan", { pan_number: panNumber, holder_name: holderName, ...(dob ? { pan_dob: dob } : {}) });
  try {
    return parseStatus(await send(panDob));
  } catch (error) {
    const fields = error instanceof ApiRequestError ? error.extra?.fields : undefined;
    if (panDob && error instanceof ApiRequestError && error.status === 422 && error.code === "validation_error" && Array.isArray(fields) && fields.some((f) => String(f).includes("pan_dob"))) return parseStatus(await send(null));
    throw error;
  }
};
export const kycGst = async (token: string, tenantId: string, gstNumber: string): Promise<KycStatus> => parseStatus(await post(token, tenantId, "gst", { gst_number: gstNumber }));
/** `{redirect_url}`: the DigiLocker address to open on the person's own phone. Only an https address is accepted. */
export async function kycAadhaar(token: string, tenantId: string): Promise<string> {
  const url = str(rec(await post(token, tenantId, "aadhaar", {}), "aadhaar").redirect_url, "redirect_url", 2000);
  if (!/^https:\/\//i.test(url)) bad("redirect_url");
  return url;
}
export const kycDocument = async (token: string, tenantId: string, type: DocType, contentType: string, base64: string): Promise<KycStatus> =>
  parseStatus(await post(token, tenantId, "documents", { document_type: oneOf(type, DOC_TYPES, "document_type"), content_type: oneOf(contentType, ["image/jpeg", "image/png", "application/pdf"] as const, "content_type"), content_base64: base64 }));
export const PAN_CHECKS = ["matched", "checking", "name_mismatch", "date_mismatch"] as const;
export type PanCheck = (typeof PAN_CHECKS)[number];
export const LIVE_PHOTO_STATES = ["none", "pending", "approved", "rejected"] as const;
export const LIVE_PHOTO_TYPES = ["image/jpeg", "image/png", "image/webp"] as const;
export const LIVE_PHOTO_MAX_BYTES = 5 * 1024 * 1024;
/** `reason`: a closed word of the phone service's refusal (rejected only), never free text */
/** why the phone service did not accept the photo (rejected only; C1's API, 25 Dec 2026) */
export const LIVE_PHOTO_REASONS = ["unclear", "too_dark", "face_not_visible", "no_match", "other"] as const;
export type LivePhotoReason = (typeof LIVE_PHOTO_REASONS)[number];
export type LivePhoto = { state: (typeof LIVE_PHOTO_STATES)[number]; reason: LivePhotoReason | null };
function parseLivePhoto(v: unknown): LivePhoto | null {
  if (!isRec(v) || !(LIVE_PHOTO_STATES as readonly unknown[]).includes(v.state)) return null;
  return { state: v.state as LivePhoto["state"], reason: v.state === "rejected" && typeof v.reason === "string" && (LIVE_PHOTO_REASONS as readonly string[]).includes(v.reason) ? (v.reason as LivePhotoReason) : null };
}
/** The live photo (selfie): JPEG, PNG or WebP, at most 5 MB, base64 like the documents (POST .../business/live-photo). */
export const kycLivePhoto = async (token: string, tenantId: string, contentType: string, base64: string): Promise<KycStatus> =>
  parseStatus(await post(token, tenantId, "live-photo", { content_type: oneOf(contentType, LIVE_PHOTO_TYPES, "content_type"), content_base64: base64 }));
export const kycSubmit = async (token: string, tenantId: string): Promise<KycStatus> => parseStatus(await post(token, tenantId, "submit", {}));
