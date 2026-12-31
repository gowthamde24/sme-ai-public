"use server";

import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";

import { ApiAuthError, ApiRequestError } from "@/lib/api/client";
import { isCanonicalUuid } from "@/lib/api/crm";
import { putBillingAddress, type BillingAddress } from "@/lib/api/gstin";
import { requireUser } from "@/lib/auth/session";
import { readBillingAddress, type AddressField } from "@/lib/billing-address";

export type SaveAddressResult = { ok: true } | { ok: false; error: "invalid"; field: AddressField } | { ok: false; error: "forbidden" | "mfa" | "unavailable" };

/** Business billing details: the buyer's name, address, city, state and PIN. Owner or Admin with the second factor (the API judges both). Every key is sent; an empty field clears it. */
export async function saveBillingAddressAction(tenantId: string, input: unknown): Promise<SaveAddressResult> {
  if (!isCanonicalUuid(tenantId)) return { ok: false, error: "unavailable" };
  const user = await requireUser();
  const read = readBillingAddress(input);
  if (!read.ok) return { ok: false, error: "invalid", field: read.field };
  const value: BillingAddress = read.value;
  try {
    await putBillingAddress(user.accessToken, tenantId, value);
  } catch (error) {
    if (error instanceof ApiAuthError) redirect("/login");
    if (error instanceof ApiRequestError) {
      if (error.code === "mfa_required" || error.reason === "mfa_required") return { ok: false, error: "mfa" };
      if (error.status === 403) return { ok: false, error: "forbidden" };
    }
    return { ok: false, error: "unavailable" };
  }
  revalidatePath(`/app/tenants/${tenantId}/billing`);
  return { ok: true };
}
