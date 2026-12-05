"use server";

import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";

import { ApiAuthError, ApiRequestError, fetchTenant } from "@/lib/api/client";
import { isCanonicalUuid } from "@/lib/api/crm";
import { createSupportRequest, supportToolOf } from "@/lib/api/support-requests";
import { requireUser } from "@/lib/auth/session";

/**
 * "Have us set it up" (docs/contracts/support-requests.md): the Owner or an Admin asks our team to connect a tool. ONE closed answer: `{ok, exists}` (exists = that tool already had an open request) or one word: `unavailable` (the API's
 * switch is off: the card falls back to the support chat link), `rate_limited`, `sensitive` (the note shows an ID, card number or health word), `invalid`, `forbidden`, `down`. The tool comes from the API's closed list (the page's own ids are
 * mapped); the note is optional plain words of at most 300 characters. Nothing is logged here; nothing is sent to anybody from this path.
 */
export type SetupAnswer = { ok: true; exists: boolean } | { ok: false; error: "unavailable" | "rate_limited" | "sensitive" | "invalid" | "forbidden" | "down" };

export async function sendSetupRequestAction(tenantId: string, tool: unknown, note?: unknown): Promise<SetupAnswer> {
  const apiTool = typeof tool === "string" ? supportToolOf(tool) : null;
  const text = typeof note === "string" ? note.replace(/[\u0000-\u001f\u007f\s]+/g, " ").trim() : "";
  if (!isCanonicalUuid(tenantId) || !apiTool || (note !== undefined && typeof note !== "string") || text.length > 300) return { ok: false, error: "invalid" };
  const user = await requireUser();
  try {
    const role = (await fetchTenant(user.accessToken, tenantId)).role;
    if (role !== "owner" && role !== "admin") return { ok: false, error: "forbidden" };
    const made = await createSupportRequest(user.accessToken, tenantId, { tool: apiTool, ...(text ? { note: text } : {}) });
    revalidatePath(`/app/tenants/${tenantId}/connectors`);
    return { ok: true, exists: made.exists };
  } catch (error) {
    if (error instanceof ApiAuthError) redirect("/login");
    if (error instanceof ApiRequestError) {
      if (error.status === 404) return { ok: false, error: "unavailable" };
      if (error.status === 429) return { ok: false, error: "rate_limited" };
      if (error.status === 403) return { ok: false, error: "forbidden" };
      if (error.status === 422) return { ok: false, error: error.code === "sensitive_field_refused" ? "sensitive" : "invalid" };
    }
    return { ok: false, error: "down" };
  }
}
