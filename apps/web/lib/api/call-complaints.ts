import { ApiContractError, apiRequest } from "./client";
import { isCanonicalUuid } from "./crm";
import { COMPLAINT_KINDS, parseComplaint, type ComplaintAnswer, type ComplaintKind } from "@/lib/calls/complaints";

/** `POST /v1/tenants/{t}/call-complaints` (Owner, Admin): record that someone complained about calls (the person, the phone company or the regulator told the business); optionally about ONE call. */
export async function postCallComplaint(token: string, tenantId: string, kind: ComplaintKind, callId: string | null): Promise<ComplaintAnswer> {
  if (!isCanonicalUuid(tenantId) || (callId !== null && !isCanonicalUuid(callId)) || !(COMPLAINT_KINDS as readonly string[]).includes(kind)) throw new ApiContractError("complaint");
  const out = parseComplaint(await apiRequest(`/v1/tenants/${tenantId}/call-complaints`, token, { method: "POST", body: JSON.stringify(callId ? { kind, call_id: callId } : { kind }) }));
  if (!out) throw new ApiContractError("Unexpected complaint body.");
  return out;
}
