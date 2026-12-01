import { ApiContractError, apiRequest } from "./client";
import { oneOf, rec, uuid } from "./shape";

/** `POST /v1/integrations/meta-leads/finish` (C1's docs/contracts/meta-lead-ads.md, change of 1 Dec 2026): the sign-in that came back from Facebook is finished with the signed-in person's own session. */
export const META_RESULTS = ["connected", "denied", "missing_permission", "expired", "error"] as const;
export type MetaResult = (typeof META_RESULTS)[number];
export type MetaSignin = { state: string; code: string | null; error: string | null };
export type MetaFinished = { tenantId: string | null; result: MetaResult };

export function parseMetaFinished(raw: unknown): MetaFinished {
  const x = rec(raw, "meta_finish");
  if (x.tenant_id === undefined) throw new ApiContractError("Unexpected meta finish answer.");
  return { tenantId: x.tenant_id === null ? null : uuid(x.tenant_id, "tenant_id"), result: oneOf(x.result, META_RESULTS, "result") };
}
export const finishMetaSignin = async (token: string, signin: MetaSignin): Promise<MetaFinished> =>
  parseMetaFinished(await apiRequest("/v1/integrations/meta-leads/finish", token, { method: "POST", body: JSON.stringify(signin) }));
