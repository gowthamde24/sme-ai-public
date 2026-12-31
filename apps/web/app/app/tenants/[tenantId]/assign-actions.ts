"use server";

import { redirect } from "next/navigation";

import { ApiAuthError, fetchTenant } from "@/lib/api/client";
import { isCanonicalUuid } from "@/lib/api/crm";
import { assignEmployee, refusalOf } from "@/lib/api/employees";
import { requireUser } from "@/lib/auth/session";
import { employeeScreens } from "@/lib/screens/flag";

/**
 * "Who does it" on a task or a job (EMPLOYEES; C1's POST /employees/assign, Owner and Admin). Setting the same choice twice changes nothing, so a retry is safe. The answer is a closed word: done, forbidden, not_found (a finished
 * task, an employee that is gone), validation_error, or `unconfirmed` (the server or the line failed: it may or may not have been saved).
 */
export type AssignResult = { ok: true; employeeId: string | null } | { ok: false; error: "forbidden" | "not_found" | "validation_error" | "mfa_required" | "unconfirmed" };

export async function assignEmployeeAction(tenantId: string, kind: unknown, id: unknown, employeeId: unknown): Promise<AssignResult> {
  if (employeeScreens() === "off" || !isCanonicalUuid(tenantId)) return { ok: false, error: "not_found" };
  if ((kind !== "task" && kind !== "job") || typeof id !== "string" || !isCanonicalUuid(id) || (employeeId !== null && (typeof employeeId !== "string" || !isCanonicalUuid(employeeId)))) return { ok: false, error: "validation_error" };
  const user = await requireUser();
  try {
    const role = (await fetchTenant(user.accessToken, tenantId)).role;
    if (role !== "owner" && role !== "admin") return { ok: false, error: "forbidden" };
    const out = await assignEmployee(user.accessToken, tenantId, { kind, id, employeeId });
    return { ok: true, employeeId: out.employeeId };
  } catch (error) {
    if (error instanceof ApiAuthError) redirect("/login");
    const r = refusalOf(error);
    if (r.ok) return { ok: false, error: "unconfirmed" };
    return { ok: false, error: r.error === "forbidden" || r.error === "not_found" || r.error === "validation_error" || r.error === "mfa_required" ? r.error : "unconfirmed" /* (mfa_required: the code was refused BEFORE anything was saved, so it must not say "may or may not have been saved") */ };
  }
}
