/**
 * The business's switch for "the assistant calls back people who hung up" (`GET/PUT /v1/tenants/{id}/calls/return-call`, docs/contracts/hung-up-auto-call.md): ONE switch, owned by the Owner, OFF until the Owner turns it on. `available`: this
 * deployment can place such calls at all (its own switch, off by default); when it cannot, the part is not shown. Anything else the API sends is ignored.
 */
export type ReturnCall = { available: boolean; enabled: boolean };
export type ReturnCallError = "forbidden" | "not_available" | "down";

export function parseReturnCall(json: unknown): ReturnCall | null {
  if (typeof json !== "object" || json === null || Array.isArray(json)) return null;
  const j = json as Record<string, unknown>;
  return typeof j.enabled === "boolean" && typeof j.available === "boolean" ? { available: j.available, enabled: j.enabled } : null;
}
