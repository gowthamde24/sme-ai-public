import { ApiRequestError } from "@/lib/api/client";
import { requireUser } from "@/lib/auth/session";
import { staffConsole } from "@/lib/screens/flag";

import { type Controls, type StaffMember, SAMPLE_STAFF_JSON, apiControls, apiStaff, parseControls, parseStaff, sampleControlsJson } from "./controls";
import { type Result, attempt } from "./source";
import { businessById } from "./staff-fixtures";
import type { StaffRole } from "./types";

/** The reads of work order item 2 (ADMIN_ACTIONS; off = 404): a business's controls (owner, support) and the staff list (owner). The sample refuses what the API refuses. SERVER ONLY. */
export async function readControls(tenantId: string, role: StaffRole): Promise<Result<Controls>> {
  if (staffConsole() === "on") {
    const user = await requireUser();
    return attempt(() => apiControls(user.accessToken, tenantId), "controls");
  }
  return attempt(async () => {
    if (role !== "owner" && role !== "support") throw new ApiRequestError(403, "forbidden", "Not allowed for this role.");
    return parseControls(sampleControlsJson(tenantId, businessById(tenantId)?.name ?? "Sample business"));
  }, "controls");
}

export async function readStaff(role: StaffRole): Promise<Result<StaffMember[]>> {
  if (staffConsole() === "on") {
    const user = await requireUser();
    return attempt(() => apiStaff(user.accessToken), "staff");
  }
  return attempt(async () => {
    if (role !== "owner") throw new ApiRequestError(403, "forbidden", "Not allowed for this role.");
    return parseStaff(SAMPLE_STAFF_JSON);
  }, "staff");
}
