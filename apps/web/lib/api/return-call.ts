import { ApiContractError, apiRequest } from "./client";
import { isCanonicalUuid } from "./crm";
import { parseReturnCall, type ReturnCall } from "@/lib/return-call/types";

/** `GET /v1/tenants/{id}/calls/return-call` (Owner, Admin) and `PUT` (Owner, `{enabled}`): may the assistant itself call people back who hung up. SERVER ONLY, with the person's own token. */
const path = (tenantId: string): string => {
  if (!isCanonicalUuid(tenantId)) throw new ApiContractError("id");
  return `/v1/tenants/${tenantId}/calls/return-call`;
};
const need = (v: ReturnCall | null): ReturnCall => {
  if (v === null) throw new ApiContractError("Unexpected return-call response.");
  return v;
};
export const getReturnCall = async (token: string, tenantId: string): Promise<ReturnCall> => need(parseReturnCall(await apiRequest(path(tenantId), token)));
export const putReturnCall = async (token: string, tenantId: string, enabled: boolean): Promise<ReturnCall> => need(parseReturnCall(await apiRequest(path(tenantId), token, { method: "PUT", body: JSON.stringify({ enabled }) })));
