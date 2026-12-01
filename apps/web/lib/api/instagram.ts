import { parseAuthorize } from "@/lib/sources/types";

import { ApiContractError, ApiRequestError, apiRequest } from "./client";
import { bool, int, list, nstr, oneOf, optIso, rec } from "./shape";

/** Instagram messages, the connection (C1's docs/contracts/instagram-dm.md, 1 Dec 2026). SERVER ONLY, with the person's own token. While the API's switch is off every route answers 404. */
export const INSTAGRAM_PROBLEMS = ["permission_removed", "expired", "not_professional", "messages_access_off"] as const;
export type InstagramState = {
  state: "not_available" | "not_connected" | "connected" | "needs_attention";
  username: string | null;
  /** A problem this screen does not know reads null: the card still says it needs attention. */
  problem: (typeof INSTAGRAM_PROBLEMS)[number] | null;
  lastMessageAt: string | null;
  conversations7d: number;
};
export type InstagramAccount = { id: string; name: string; selected: boolean };
export const INSTAGRAM_OFF: InstagramState = { state: "not_available", username: null, problem: null, lastMessageAt: null, conversations7d: 0 };

const base = (tenantId: string) => `/v1/tenants/${tenantId}/instagram`;
export function parseInstagram(raw: unknown): InstagramState {
  const x = rec(raw, "instagram");
  const account = x.account === null || x.account === undefined ? null : rec(x.account, "instagram.account");
  return {
    state: oneOf(x.state, ["not_available", "not_connected", "connected", "needs_attention"] as const, "instagram.state"),
    username: account ? nstr(account.username, "instagram.username", 60) : null,
    problem: (INSTAGRAM_PROBLEMS as readonly unknown[]).includes(x.problem) ? (x.problem as InstagramState["problem"]) : null,
    lastMessageAt: optIso(x.last_message_at, "instagram.last_message_at"),
    conversations7d: int(x.conversations_7d ?? 0, "instagram.conversations_7d"),
  };
}
export const parseInstagramAccounts = (raw: unknown): InstagramAccount[] =>
  list(rec(raw, "instagram.accounts").items, "instagram.accounts.items", 50).map((row) => {
    const a = rec(row, "account");
    const id = nstr(a.id, "account.id", 64);
    if (!/^[A-Za-z0-9_-]{1,64}$/.test(id)) throw new ApiContractError("Unexpected account.id in an API response.");
    return { id, name: nstr(a.name, "account.name", 120), selected: bool(a.selected, "account.selected") };
  });

/** A 404 is the API's switch being off: "coming soon", never an error. */
export async function getInstagram(token: string, tenantId: string): Promise<InstagramState> {
  try {
    return parseInstagram(await apiRequest(base(tenantId), token));
  } catch (error) {
    if (error instanceof ApiRequestError && error.status === 404) return INSTAGRAM_OFF;
    throw error;
  }
}
export async function connectInstagram(token: string, tenantId: string): Promise<string> {
  const url = parseAuthorize(await apiRequest(`${base(tenantId)}/connect`, token, { method: "POST", body: JSON.stringify({ consent: true }) }));
  if (url === null) throw new ApiContractError("Unexpected instagram connect answer.");
  return url;
}
export const instagramAccounts = async (token: string, tenantId: string): Promise<InstagramAccount[]> => parseInstagramAccounts(await apiRequest(`${base(tenantId)}/accounts`, token));
export async function selectInstagramAccount(token: string, tenantId: string, id: string): Promise<InstagramState> {
  if (!/^[A-Za-z0-9_-]{1,64}$/.test(id)) throw new ApiContractError("id");
  return parseInstagram(await apiRequest(`${base(tenantId)}/accounts/${id}/select`, token, { method: "POST", body: "{}" }));
}
export const disconnectInstagram = async (token: string, tenantId: string): Promise<InstagramState> => parseInstagram(await apiRequest(`${base(tenantId)}/disconnect`, token, { method: "POST", body: "{}" }));

/** The ways back from Meta (`?instagram=` on Integrations). */
export const INSTAGRAM_RETURNS = ["connected", "denied", "missing_permission", "not_professional", "expired", "error"] as const;
export type InstagramReturn = (typeof INSTAGRAM_RETURNS)[number];
export const instagramReturn = (v: unknown): InstagramReturn | null => ((INSTAGRAM_RETURNS as readonly unknown[]).includes(v) ? (v as InstagramReturn) : null);
