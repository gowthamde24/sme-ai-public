import { apiRequest, ApiContractError } from "@/lib/api/client";
import { isCanonicalUuid } from "@/lib/api/crm";
import { parseAiUndertaking, type AiUndertaking } from "@/lib/talk-training/ai-undertaking";

/** `GET /v1/tenants/{t}/talk-training/ai-undertaking` (Owner, Admin). SERVER ONLY. Accepting is done with the switch itself (one PUT on how-assistant-speaks). */
export async function getAiUndertaking(token: string, tenantId: string): Promise<AiUndertaking> {
  if (!isCanonicalUuid(tenantId)) throw new ApiContractError("id");
  const out = parseAiUndertaking(await apiRequest(`/v1/tenants/${tenantId}/talk-training/ai-undertaking`, token));
  if (!out) throw new ApiContractError("Unexpected promise body.");
  return out;
}
