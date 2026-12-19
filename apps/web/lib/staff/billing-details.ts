import { ApiRequestError, apiRequest } from "@/lib/api/client";
import { isRec } from "@/lib/api/shape";
import { requireUser } from "@/lib/auth/session";
import { staffConsole } from "@/lib/screens/flag";

import { type Result, attempt } from "./source";
import type { StaffRole } from "./types";

/**
 * What "Correct business details" starts from (C1's #1620, `GET /v1/admin/businesses/{t}/billing-details?access_id=`; owner and support, behind the profile grant): the GSTIN and the five billing parts as the business has
 * them now, each a string or null. The keys are the ones the correction sends. A value that is not a short string reads as null (an empty box), never a guess. SERVER ONLY.
 */
export type BillingNow = { legal_name: string | null; address: string | null; city: string | null; state_code: string | null; pin: string | null };
export type ProfileNow = { gstin: string | null; billing: BillingNow };
const BILLING_KEYS = ["legal_name", "address", "city", "state_code", "pin"] as const;
const s = (v: unknown, max: number): string | null => (typeof v === "string" && v.trim() !== "" && v.length <= max ? v.trim() : null);

export function parseProfileNow(raw: unknown): ProfileNow {
  const o = isRec(raw) ? raw : {};
  const b = isRec(o.billing) ? o.billing : {};
  const max: Record<(typeof BILLING_KEYS)[number], number> = { legal_name: 200, address: 300, city: 80, state_code: 2, pin: 10 };
  return { gstin: s(o.gstin, 20), billing: Object.fromEntries(BILLING_KEYS.map((k) => [k, s(b[k], max[k])])) as BillingNow };
}

export function sampleProfileNowJson() {
  return { gstin: "36AABCU9603R1ZM", billing: { legal_name: "Sri Lakshmi Silks", address: "12 Main Road, Kothapet", city: "Hyderabad", state_code: "36", pin: "500035" } };
}

export async function readProfileNow(role: StaffRole, tenantId: string, access: string): Promise<Result<ProfileNow>> {
  if (staffConsole() === "on") {
    const t = (await requireUser()).accessToken;
    return attempt(async () => parseProfileNow(await apiRequest(`/v1/admin/businesses/${encodeURIComponent(tenantId)}/billing-details?access_id=${encodeURIComponent(access)}`, t)), "billing-details");
  }
  return attempt(async () => {
    if (!(role === "owner" || role === "support")) throw new ApiRequestError(403, "forbidden", "Not allowed for this role.");
    if (!access.startsWith("mock-access-")) throw new ApiRequestError(403, "access_required", "Open the business first.");
    return parseProfileNow(sampleProfileNowJson());
  }, "billing-details");
}
