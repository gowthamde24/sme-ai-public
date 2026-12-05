import { ApiContractError, apiRequest } from "./client";
import { isCanonicalUuid } from "./crm";
import { rec } from "./shape";

/**
 * The address a shop shares its Google Sheet with (C1's docs/contracts/connectors-v2.md: `GET lead-sources/sheets/share-address` -> `{address, available}`): the address of OUR service account. `available: false` (and no address) until our key
 * exists: the page then draws nothing for it. SERVER ONLY. The address is shown as text and copied, never followed.
 */
const ADDRESS = /^[^\s@<>"']{1,64}@[A-Za-z0-9.-]{1,190}\.[A-Za-z]{2,}$/;
export type ShareAddress = { available: boolean; address: string | null };
export function parseShareAddress(raw: unknown): ShareAddress {
  const x = rec(raw, "share address");
  const a = x.available === true && typeof x.address === "string" && x.address.length <= 254 && ADDRESS.test(x.address) ? x.address : null;
  return { available: a !== null, address: a };
}
export async function getShareAddress(token: string, tenantId: string): Promise<ShareAddress> {
  if (!isCanonicalUuid(tenantId)) throw new ApiContractError("tenant id");
  return parseShareAddress(await apiRequest(`/v1/tenants/${tenantId}/lead-sources/sheets/share-address`, token));
}
