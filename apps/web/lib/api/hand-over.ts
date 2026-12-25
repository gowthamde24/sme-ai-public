import { ApiContractError, apiRequest } from "./client";
import { isCanonicalUuid } from "./crm";

/**
 * "When a caller asks for a person" (26 Dec 2026): `GET/PUT /v1/tenants/{t}/calls/hand-over`. `enabled` false = somebody calls back (the usual); true = the caller is connected to `phone` on these days (1 = Monday) between these
 * minutes of the day in India. The call-back to-do is kept either way. `available`: the deployment can connect calls. The number is a person's: never logged, never in an address. SERVER ONLY.
 */
export type HandOver = { available: boolean; enabled: boolean; phone: string | null; days: number[]; from: number; to: number };
export type HandOverInput = Omit<HandOver, "available">;

const path = (tenantId: string): string => {
  if (!isCanonicalUuid(tenantId)) throw new ApiContractError("id");
  return `/v1/tenants/${tenantId}/calls/hand-over`;
};
const minute = (v: unknown, least: number, most: number): v is number => typeof v === "number" && Number.isInteger(v) && v >= least && v <= most;
export const isDays = (v: unknown): v is number[] => Array.isArray(v) && v.length >= 1 && v.length <= 7 && v.every((d) => minute(d, 1, 7));
export function parseHandOver(json: unknown): HandOver {
  if (typeof json !== "object" || json === null || Array.isArray(json)) throw new ApiContractError("Unexpected hand-over answer.");
  const j = json as Record<string, unknown>;
  if (typeof j.available !== "boolean" || typeof j.enabled !== "boolean" || !(j.phone === null || typeof j.phone === "string") || !isDays(j.days) || !minute(j.from_minute, 0, 1439) || !minute(j.to_minute, 1, 1440))
    throw new ApiContractError("Unexpected hand-over answer.");
  return { available: j.available, enabled: j.enabled, phone: j.phone, days: j.days, from: j.from_minute, to: j.to_minute };
}
export const getHandOver = async (token: string, tenantId: string): Promise<HandOver> => parseHandOver(await apiRequest(path(tenantId), token));
/** The same choice again changes nothing, so a retry after a failure is safe. */
export const putHandOver = async (token: string, tenantId: string, v: HandOverInput): Promise<HandOver> =>
  parseHandOver(await apiRequest(path(tenantId), token, { method: "PUT", body: JSON.stringify({ enabled: v.enabled, phone: v.phone, days: v.days, from_minute: v.from, to_minute: v.to }) }));
