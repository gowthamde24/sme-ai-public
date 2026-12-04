import { ApiAuthError } from "@/lib/api/client";
import { getLimits, type LimitsOut } from "@/lib/api/limits";

import { buildLimits, type Limits } from "./model";

/** Settings > Limits reads the API's own `GET /limits`. One that cannot be read is null and the page says "Not shown yet" (nothing is guessed). A rejected session is thrown. */
export async function readLimits(ctx: { token: string; tenantId: string }): Promise<Limits | null> {
  try {
    return buildLimits(await getLimits(ctx.token, ctx.tenantId));
  } catch (error) {
    if (error instanceof ApiAuthError) throw error;
    return null;
  }
}

/** The same read as the raw answer, for the Owner's tighten-only controls (they need each kind's field and whether it can be tightened). null = not readable: no controls are drawn. */
export async function readLimitsRaw(ctx: { token: string; tenantId: string }): Promise<LimitsOut | null> {
  try {
    return await getLimits(ctx.token, ctx.tenantId);
  } catch (error) {
    if (error instanceof ApiAuthError) throw error;
    return null;
  }
}

