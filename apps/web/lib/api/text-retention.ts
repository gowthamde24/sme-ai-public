import { ApiContractError, apiRequest } from "./client";
import { isCanonicalUuid } from "./crm";

/**
 * "How long call text is kept" (C1's calls-search.md, 2 Dec 2026): `GET/PUT /v1/tenants/{t}/calls/text-retention`. `days` null = never (until the workspace is deleted: the usual); else 30, 90, 180 or 365. GET: Owner and Admin; PUT: the Owner with a second factor.
 * Only the words said on FINISHED calls older than that are deleted (by the worker, hourly); the call, its summary, the answers it captured, the result, the length and the cost stay. SERVER ONLY, with the person's own token.
 */
export const RETENTION_DAYS = [30, 90, 180, 365] as const;
export type RetentionDays = (typeof RETENTION_DAYS)[number];
export type TextRetention = { days: RetentionDays | null; options: readonly RetentionDays[] };

const path = (tenantId: string): string => {
  if (!isCanonicalUuid(tenantId)) throw new ApiContractError("id");
  return `/v1/tenants/${tenantId}/calls/text-retention`;
};
const isDays = (v: unknown): v is RetentionDays => (RETENTION_DAYS as readonly unknown[]).includes(v);
export function parseTextRetention(json: unknown): TextRetention {
  if (typeof json !== "object" || json === null || Array.isArray(json)) throw new ApiContractError("Unexpected text-retention answer.");
  const j = json as Record<string, unknown>;
  if (j.days !== null && !isDays(j.days)) throw new ApiContractError("Unexpected text-retention answer.");
  // the options the API offers; an answer without them offers the four it documents
  const options = Array.isArray(j.options) ? j.options.filter(isDays) : [];
  return { days: j.days, options: options.length > 0 ? options : RETENTION_DAYS };
}
export const getTextRetention = async (token: string, tenantId: string): Promise<TextRetention> => parseTextRetention(await apiRequest(path(tenantId), token));
/** The same choice again changes nothing, so a retry after a failure is safe. */
export const putTextRetention = async (token: string, tenantId: string, days: RetentionDays | null): Promise<TextRetention> => parseTextRetention(await apiRequest(path(tenantId), token, { method: "PUT", body: JSON.stringify({ days }) }));
