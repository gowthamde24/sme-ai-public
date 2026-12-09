import { parseAwayReply, type AwayInput, type AwayReply } from "@/lib/away-reply/types";

import { ApiContractError, apiRequest } from "./client";
import { isCanonicalUuid } from "./crm";

/** `GET /v1/tenants/{id}/ai-assistant/away-reply` (any member) and `PUT` (Owner; a second factor only if the Owner has turned one on): the assistant's "away" message (docs/contracts/away-reply.md). SERVER ONLY. */
const path = (tenantId: string): string => {
  if (!isCanonicalUuid(tenantId)) throw new ApiContractError("id");
  return `/v1/tenants/${tenantId}/ai-assistant/away-reply`;
};
const need = (v: AwayReply | null): AwayReply => {
  if (v === null) throw new ApiContractError("Unexpected away-reply response.");
  return v;
};
export const getAwayReply = async (token: string, tenantId: string): Promise<AwayReply> => need(parseAwayReply(await apiRequest(path(tenantId), token)));
export const putAwayReply = async (token: string, tenantId: string, input: AwayInput): Promise<AwayReply> =>
  need(parseAwayReply(await apiRequest(path(tenantId), token, { method: "PUT", body: JSON.stringify({ enabled: input.enabled, texts: input.texts }) })));
