import { ApiContractError, apiRequest } from "./client";
import { isCanonicalUuid } from "./crm";

/**
 * How the assistant talks to THIS person (C1's docs/contracts/voice-styles.md, section 1B, 2 Dec 2026): `GET/PUT /v1/tenants/{t}/me/assistant-style`, any member, own value only, stored per user on the server (it replaces the choice kept in a
 * browser cookie while the owner-talk-prefs route is in test mode). The seven ids are the customers' tones: `casual` is refused. `GET -> {value, saved, options}`; `PUT {value: <id> | null}` -> the same; null = back to the default.
 * SERVER ONLY, the person's own token.
 */
export const ASSISTANT_STYLES = ["friendly", "respectful", "quick", "professional", "calm_caring", "cheerful", "confident"] as const;
export type AssistantStyle = (typeof ASSISTANT_STYLES)[number];
export type AssistantStyleState = { value: AssistantStyle; saved: boolean; options: AssistantStyle[] };

const isRec = (v: unknown): v is Record<string, unknown> => typeof v === "object" && v !== null && !Array.isArray(v);
const known = (v: unknown): v is AssistantStyle => (ASSISTANT_STYLES as readonly unknown[]).includes(v);

/** The answer, read strictly: a value that is not one of the seven, or no usable options, is null (the screen then keeps what it had). Each option's label and hint come from our own words by id, never from the API's text. */
export function parseAssistantStyle(json: unknown): AssistantStyleState | null {
  if (!isRec(json) || !known(json.value) || !Array.isArray(json.options)) return null;
  const options = json.options.flatMap((o) => (isRec(o) && known(o.id) ? [o.id] : []));
  if (options.length === 0 || !options.includes(json.value)) return null;
  return { value: json.value, saved: json.saved === true, options: [...new Set(options)] };
}
const path = (tenantId: string): string => {
  if (!isCanonicalUuid(tenantId)) throw new ApiContractError("tenant id");
  return `/v1/tenants/${tenantId}/me/assistant-style`;
};
export const getAssistantStyle = async (token: string, tenantId: string): Promise<AssistantStyleState | null> => parseAssistantStyle(await apiRequest(path(tenantId), token));
export async function putAssistantStyle(token: string, tenantId: string, value: AssistantStyle | null): Promise<AssistantStyleState | null> {
  if (value !== null && !known(value)) throw new ApiContractError("style");
  return parseAssistantStyle(await apiRequest(path(tenantId), token, { method: "PUT", body: JSON.stringify({ value }) }));
}
