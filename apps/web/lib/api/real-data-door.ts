import { apiRequest } from "@/lib/api/client";
import { isCanonicalUuid } from "@/lib/api/crm";
import { parseDoor, type DoorState } from "@/lib/door/door";

/** `GET /v1/tenants/{t}/real-data-door` (any member). A broken answer is null: the page then shows no box. SERVER ONLY. */
export async function fetchDoor(accessToken: string, tenantId: string): Promise<DoorState | null> {
  if (!isCanonicalUuid(tenantId)) return null;
  return parseDoor(await apiRequest(`/v1/tenants/${tenantId}/real-data-door`, accessToken));
}

/** `POST /v1/tenants/{t}/real-data-door/accept {version, ticks}` (Owner). Throws the API's refusal (ApiRequestError). */
export async function acceptDoor(accessToken: string, tenantId: string, version: string, ticks: boolean[]): Promise<DoorState | null> {
  return parseDoor(await apiRequest(`/v1/tenants/${tenantId}/real-data-door/accept`, accessToken, { method: "POST", body: JSON.stringify({ version, ticks }) }));
}
