import { cache } from "react";

import { parseMorning, type Morning } from "@/lib/today-morning/types";

import { ApiAuthError, apiRequest } from "./client";
import { isCanonicalUuid } from "./crm";

/**
 * The two Get-started steps only the morning page knows (C1's docs/contracts/today-morning.md, `GET /v1/tenants/{id}/today/morning`): `opening_hours` and `handover_rules`, each `{key, done}` in `get_started.steps`.
 * STRICTLY OPTIONAL: a system whose API has no morning page (an older one answers 404), a `get_started` of null (all the first steps are done), a step the API left out, or any read that fails gives null or fewer
 * steps, never an error and never a guess. Only an expired sign-in is passed on. SERVER ONLY.
 */
export type MorningSteps = { opening_hours?: boolean; handover_rules?: boolean };
export function parseMorningSteps(json: unknown): MorningSteps | null {
  if (typeof json !== "object" || json === null) return null;
  const g = (json as { get_started?: unknown }).get_started;
  const steps = typeof g === "object" && g !== null ? (g as { steps?: unknown }).steps : null;
  if (!Array.isArray(steps)) return null;
  const out: MorningSteps = {};
  for (const s of steps) {
    if (typeof s !== "object" || s === null) continue;
    const { key, done } = s as { key?: unknown; done?: unknown };
    if ((key === "opening_hours" || key === "handover_rules") && typeof done === "boolean") out[key] = done;
  }
  return out;
}
/** The morning page, read once for a request (the Get-started card and the morning section ask for the same page): null when it is not there (an older API answers 404) or cannot be read. Only an expired sign-in is passed on. */
const readMorningJson = cache(async (token: string, tenantId: string): Promise<unknown> => {
  if (!isCanonicalUuid(tenantId)) return null;
  try {
    return await apiRequest(`/v1/tenants/${tenantId}/today/morning`, token);
  } catch (error) {
    if (error instanceof ApiAuthError) throw error;
    return null;
  }
});
export async function readMorningSteps(token: string, tenantId: string): Promise<MorningSteps | null> {
  return parseMorningSteps(await readMorningJson(token, tenantId));
}
/** The morning page for the section of Today (numbers with yesterday's, coming up, blockers, heads-up, credits); null = not drawn. */
export async function readMorning(token: string, tenantId: string): Promise<Morning | null> {
  return parseMorning(await readMorningJson(token, tenantId));
}
