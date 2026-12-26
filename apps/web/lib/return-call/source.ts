import { ApiAuthError, ApiRequestError } from "@/lib/api/client";
import { getReturnCall, putReturnCall } from "@/lib/api/return-call";
import { hungUpAutoCall } from "@/lib/screens/flag";

import type { ReturnCall, ReturnCallError } from "./types";

/** Where the switch is read and changed. `null` = the part is not there: the web's own switch is off, the API cannot be read, or this deployment cannot place such calls. Every refusal is a closed word the screen has a sentence for. SERVER ONLY; the Owner's role is checked by the caller. */
export type Ctx = { token: string; tenantId: string };
export type Change = { ok: true; data: ReturnCall } | { ok: false; error: ReturnCallError };

export async function readReturnCall(ctx: Ctx): Promise<ReturnCall | null> {
  if (!hungUpAutoCall()) return null;
  try {
    const s = await getReturnCall(ctx.token, ctx.tenantId);
    return s.available ? s : null;
  } catch (error) {
    if (error instanceof ApiAuthError) throw error;
    return null;
  }
}

export async function changeReturnCall(ctx: Ctx, enabled: unknown): Promise<Change> {
  if (typeof enabled !== "boolean") return { ok: false, error: "down" };
  if (!hungUpAutoCall()) return { ok: false, error: "not_available" };
  try {
    return { ok: true, data: await putReturnCall(ctx.token, ctx.tenantId, enabled) };
  } catch (error) {
    if (error instanceof ApiAuthError) throw error;
    if (error instanceof ApiRequestError) {
      if (error.code === "return_call_unavailable") return { ok: false, error: "not_available" };
      if (error.status === 403) return { ok: false, error: "forbidden" };
    }
    return { ok: false, error: "down" };
  }
}
