import { ApiAuthError, ApiContractError, ApiRequestError, apiRequest } from "./client";
import { isCanonicalUuid } from "./crm";
import { bool, oneOf, optStr, rec } from "./shape";

/**
 * Live access for the developer API (C1's docs/contracts/developer-api.md section 6; API setting DEVELOPER_LIVE, staging only, off by default). SERVER ONLY, with the person's own token. `GET live` answers `available: false` (or 404) while it is off: the card is then not drawn.
 * Enabling is the OWNER's, with the second factor and seven promises ticked; the API decides again. Nothing typed here is kept by the web: the answer is read and passed on.
 */
export const LIVE_STATUS = ["off", "enabled", "suspended"] as const;
export const PROMISES = ["authorised", "contract_read", "leads_asked", "operator_told", "no_bad_data", "keys_secret", "hours_and_stop"] as const;
export type Promise7 = (typeof PROMISES)[number];
export type Live = {
  status: (typeof LIVE_STATUS)[number];
  kycVerified: boolean;
  contractVersion: string | null;
  a2pDeclaredOn: string | null;
  a2pOperator: string | null;
  hoursEnd: string | null;
  hasOwnNumber: boolean;
  available: boolean;
};
const DATE = /^\d{4}-\d{2}-\d{2}$/;
const HOUR = /^(1[0-9]|20):[0-5][0-9]$|^21:00$/;
export function parseLive(json: unknown): Live {
  const x = rec(json, "live access");
  const date = optStr(x.a2p_declared_on, "a2p_declared_on", 40);
  const hours = optStr(x.hours_end, "hours_end", 8);
  return {
    status: oneOf(x.status, LIVE_STATUS, "status"),
    kycVerified: x.kyc_verified === true,
    contractVersion: optStr(x.contract_version, "contract_version", 40),
    a2pDeclaredOn: date && DATE.test(date.slice(0, 10)) ? date.slice(0, 10) : null,
    a2pOperator: optStr(x.a2p_operator, "a2p_operator", 120),
    hoursEnd: hours && HOUR.test(hours.slice(0, 5)) ? hours.slice(0, 5) : null,
    hasOwnNumber: x.has_own_number === true,
    available: bool(x.available ?? false, "available"),
  };
}
export type LiveFail = { ok: false; error: "promise" | "verify" | "number" | "suspended" | "na" | "invalid" | "mfa" | "forbidden" | "other" };
export function liveFailOf(error: unknown): LiveFail {
  if (error instanceof ApiAuthError) throw error;
  if (error instanceof ApiRequestError) {
    const by: Record<string, LiveFail["error"]> = { live_promise_missing: "promise", live_not_verified: "verify", no_own_number: "number", live_suspended: "suspended", live_not_available: "na", invalid_live_access: "invalid", mfa_required: "mfa" };
    if (by[error.code]) return { ok: false, error: by[error.code] };
    if (error.status === 403) return { ok: false, error: "forbidden" };
  }
  return { ok: false, error: "other" };
}
const base = (tenantId: string): string => {
  if (!isCanonicalUuid(tenantId)) throw new ApiContractError("tenant id");
  return `/v1/tenants/${tenantId}/developer/live`;
};
/** null = the card is not drawn (the API has it off, or answers 404 for this workspace); a real failure is thrown. */
export async function getLive(token: string, tenantId: string): Promise<Live | null> {
  try {
    const live = parseLive(await apiRequest(base(tenantId), token));
    return live.available ? live : null;
  } catch (error) {
    if (error instanceof ApiRequestError && error.status === 404) return null;
    throw error;
  }
}
export type EnableInput = { contractVersion: string; declaredOn: string; operator: string; hoursEnd: string };
export async function enableLive(token: string, tenantId: string, i: EnableInput): Promise<Live> {
  const promises = Object.fromEntries(PROMISES.map((p) => [p, true]));
  const body = { contract_version: i.contractVersion, a2p_declared_on: i.declaredOn, a2p_operator: i.operator, hours_end: i.hoursEnd, promises };
  return parseLive(await apiRequest(`${base(tenantId)}/enable`, token, { method: "POST", body: JSON.stringify(body) }));
}
export const disableLive = async (token: string, tenantId: string): Promise<Live> => parseLive(await apiRequest(`${base(tenantId)}/disable`, token, { method: "POST", body: JSON.stringify({}) }));
