"use server";

import { ApiAuthError, fetchTenant } from "@/lib/api/client";
import { isCanonicalUuid } from "@/lib/api/crm";
import { approveVisit, decideVisitRequest, setRequireOk, type DecideResult, type SupportAccessResult } from "@/lib/api/support-access";
import { requireUser } from "@/lib/auth/session";
import { supportAccessScreens } from "@/lib/screens/flag";
import { redirect } from "next/navigation";

/** "Require my OK before support views my account" and "Allow one visit for 30 minutes" (shop Owner; the API asks for the second factor). */
async function owner(tenantId: string): Promise<string | null> {
  if (!supportAccessScreens() || !isCanonicalUuid(tenantId)) return null;
  const user = await requireUser();
  try {
    return (await fetchTenant(user.accessToken, tenantId)).role === "owner" ? user.accessToken : null;
  } catch (error) {
    if (error instanceof ApiAuthError) redirect("/login");
    return null;
  }
}

export async function setRequireOkAction(tenantId: string, on: unknown): Promise<SupportAccessResult> {
  const token = await owner(tenantId);
  if (!token || typeof on !== "boolean") return { ok: false, error: "forbidden" };
  return setRequireOk(token, tenantId, on);
}

export async function approveVisitAction(tenantId: string): Promise<SupportAccessResult> {
  const token = await owner(tenantId);
  if (!token) return { ok: false, error: "forbidden" };
  return approveVisit(token, tenantId);
}

/** A support request (C1's support-visit-requests): Allow (the 30-minute visit; the API asks for the second factor) or Not now. */
export async function decideVisitRequestAction(tenantId: string, id: unknown, allow: unknown): Promise<DecideResult> {
  const token = await owner(tenantId);
  if (!token || typeof id !== "string" || typeof allow !== "boolean") return { ok: false, error: "forbidden" };
  return decideVisitRequest(token, tenantId, id, allow);
}
