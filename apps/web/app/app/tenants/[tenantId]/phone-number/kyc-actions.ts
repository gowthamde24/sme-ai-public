"use server";

import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";

import { ApiAuthError, fetchTenant } from "@/lib/api/client";
import { isCanonicalUuid } from "@/lib/api/crm";
import type { KycReason, KycStatus } from "@/lib/api/business-kyc";
import { requireUser } from "@/lib/auth/session";
import { cancelAccount, checkGst, checkPan, readStatus, saveDetails, startAadhaar, startAccount, submitAll, type KycError, type KycResult } from "@/lib/phone-kyc/source";
import { acceptUsageStep, claimNumber, searchNumbers } from "@/lib/phone-picker/source";
import type { OwnNumber, SearchResult, UnavailableReason } from "@/lib/phone-picker/types";
import { lookupPin, type PinFound } from "@/lib/phone-kyc/pincode";
import { kycPerClient, phonePicker } from "@/lib/screens/flag";

/**
 * The moves of "Get a phone number" (four steps) and "Verify your business" (KYC_PER_CLIENT with PHONE_PICKER). Owner and Admin look for numbers; only the Owner buys and verifies (the API needs the second factor for a purchase too). Every answer is a closed word the
 * screen draws in plain language. Nothing is bought unless the person ticked "How you will use this number" and pressed the last button: the purchase is the one `POST /numbers/claim`, after the business's own account exists.
 */
async function role(tenantId: string): Promise<{ token: string; role: string } | null> {
  const user = await requireUser();
  if (!isCanonicalUuid(tenantId)) return null;
  try {
    return { token: user.accessToken, role: (await fetchTenant(user.accessToken, tenantId)).role };
  } catch (error) {
    if (error instanceof ApiAuthError) redirect("/login");
    return null;
  }
}
const owner = async (tenantId: string) => {
  const who = await role(tenantId);
  return who && who.role === "owner" ? who : null;
};
const off = (): boolean => phonePicker() === "off" || kycPerClient() === "off";
const forbidden: KycResult<never> = { ok: false, error: "forbidden" };

export type BuyResult = { ok: true; number: OwnNumber; status: KycStatus | null } | { ok: false; error: KycError | "taken" | "unavailable"; reason?: UnavailableReason | KycReason; /** `credits_needed`: what is missing, as the API says it */ needed?: string };

export async function searchAvailableAction(tenantId: string, type: unknown, prefix: unknown, page: unknown): Promise<SearchResult> {
  const who = await role(tenantId);
  if (off() || !who || (who.role !== "owner" && who.role !== "admin")) return { ok: false, error: "forbidden" };
  return searchNumbers(who.token, tenantId, type, prefix, page);
}

/** The picker's "too few credits" (C1's 402 on the claim) is the buy page's `credits_needed`, which already has its sentence and its "Add credits". */
const buyError = <E extends string>(e: E): Exclude<E, "credits"> | "credits_needed" => (e === "credits" ? "credits_needed" : (e as Exclude<E, "credits">));

/** The last step: the business's own account is made (once), then the number is bought. `kyc_required` (the API wants the verification first) is an answer with its own sentence, not a failure to hide. */
export async function buyNumberAction(tenantId: string, input: { number: unknown; type: unknown; accountType: unknown; agree: unknown }): Promise<BuyResult> {
  const who = await owner(tenantId);
  if (off() || !who) return { ok: false, error: "forbidden" };
  if (input?.agree !== true) return { ok: false, error: "invalid" };
  const started = await startAccount(who.token, tenantId, input.accountType);
  if (!started.ok) return { ok: false, error: started.error, reason: started.reason, ...(started.needed ? { needed: started.needed } : {}) };
  // the tick of step 4 is stored first (C1: a real outbound call is refused until it is)
  const accepted = await acceptUsageStep(who.token, tenantId);
  if (!accepted.ok) return { ok: false, error: buyError(accepted.error), reason: "reason" in accepted ? accepted.reason : undefined };
  const claimed = await claimNumber(who.token, tenantId, input.number, input.type);
  revalidatePath(`/app/tenants/${tenantId}/phone-number`);
  if (!claimed.ok) return { ok: false, error: buyError(claimed.error), reason: claimed.reason };
  return { ok: true, number: claimed.number, status: started.data };
}

export async function kycStatusAction(tenantId: string): Promise<KycStatus | null> {
  const who = await role(tenantId);
  return who && !off() ? readStatus(who.token, tenantId) : null;
}
export async function kycStartAction(tenantId: string, type: unknown): Promise<KycResult> {
  const who = await owner(tenantId);
  return who && !off() ? startAccount(who.token, tenantId, type) : forbidden;
}
export async function kycDetailsAction(tenantId: string, input: Record<string, unknown>): Promise<KycResult> {
  const who = await owner(tenantId);
  return who && !off() ? saveDetails(who.token, tenantId, input ?? {}) : forbidden;
}
export async function kycPanAction(tenantId: string, panNumber: unknown, holderName: unknown, panDob?: unknown): Promise<KycResult> {
  const who = await owner(tenantId);
  return who && !off() ? checkPan(who.token, tenantId, panNumber, holderName, panDob) : forbidden;
}
export async function kycGstAction(tenantId: string, gstNumber: unknown): Promise<KycResult> {
  const who = await owner(tenantId);
  return who && !off() ? checkGst(who.token, tenantId, gstNumber) : forbidden;
}
export async function kycAadhaarAction(tenantId: string): Promise<KycResult<{ url: string }>> {
  const who = await owner(tenantId);
  return who && !off() ? startAadhaar(who.token, tenantId) : forbidden;
}
export async function kycSubmitAction(tenantId: string): Promise<KycResult> {
  const who = await owner(tenantId);
  const out = who && !off() ? await submitAll(who.token, tenantId) : forbidden;
  if (out.ok) revalidatePath(`/app/tenants/${tenantId}/phone-number`);
  return out;
}

/** The state and the city of a PIN code (the verification form fills them in; the person can correct them). The PIN is the only thing that leaves; a failure is "not found". */
export async function kycPinAction(tenantId: string, pin: unknown): Promise<PinFound | null> {
  const who = await owner(tenantId);
  return who && !off() ? lookupPin(pin) : null;
}
export async function kycCancelAction(tenantId: string): Promise<KycResult> {
  const who = await owner(tenantId);
  if (!who || off()) return forbidden;
  const out = await cancelAccount(who.token, tenantId);
  revalidatePath(`/app/tenants/${tenantId}/phone-number`);
  return out;
}
