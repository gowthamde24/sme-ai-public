import { ApiContractError, apiRequest } from "./client";
import { isCanonicalUuid } from "./crm";
import { parseLinesAnswer, type LinesAnswer } from "@/lib/calls/live-lines";

/**
 * `GET /v1/tenants/{t}/calls/{id}/lines?after=<n>` (Owner, Admin; Sales 403, another workspace's call 404; no-store). While the call is live it is answered from memory (no database read); see lib/calls/live-lines.ts.
 * ONE API read: the web route that serves the live panel calls this and nothing else.
 */
export async function getCallLines(token: string, tenantId: string, callId: string, after: number): Promise<LinesAnswer> {
  if (!isCanonicalUuid(tenantId) || !isCanonicalUuid(callId)) throw new ApiContractError("id");
  const n = Number.isInteger(after) && after >= 0 && after <= 2000 ? after : 0;
  const answer = parseLinesAnswer(await apiRequest(`/v1/tenants/${tenantId}/calls/${callId}/lines?after=${n}`, token));
  if (!answer) throw new ApiContractError("Unexpected lines body.");
  return answer;
}
