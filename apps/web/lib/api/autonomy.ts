import { ApiContractError, apiRequest } from "./client";
import { isCanonicalUuid } from "./crm";

/**
 * "What it may do on its own" (C1's docs/contracts/assistant-autonomy.md, 3 Dec 2026): `GET /v1/tenants/{t}/assistant/autonomy` (any member) and `PUT` (Owner + second factor). Three levels over TWO stored settings (automatic WhatsApp replies,
 * and booking a visit by itself, on WhatsApp AND on calls); `custom` = the two do not match one level (replies off but visits booked on calls). SERVER ONLY, with the person's own token.
 */
export const AUTONOMY_LEVELS = ["ask_all", "routine", "routine_and_visits"] as const;
export type AutonomyLevel = (typeof AUTONOMY_LEVELS)[number];
export type Autonomy = { level: AutonomyLevel | "custom"; autoReply: boolean; bookVisits: boolean; saved: boolean };

const path = (tenantId: string): string => {
  if (!isCanonicalUuid(tenantId)) throw new ApiContractError("id");
  return `/v1/tenants/${tenantId}/assistant/autonomy`;
};
export function parseAutonomy(json: unknown): Autonomy {
  if (typeof json !== "object" || json === null || Array.isArray(json)) throw new ApiContractError("Unexpected autonomy answer.");
  const j = json as Record<string, unknown>;
  const level = j.level === "custom" || (AUTONOMY_LEVELS as readonly unknown[]).includes(j.level) ? (j.level as Autonomy["level"]) : null;
  if (level === null || typeof j.auto_reply !== "boolean" || typeof j.book_visits !== "boolean") throw new ApiContractError("Unexpected autonomy answer.");
  return { level, autoReply: j.auto_reply, bookVisits: j.book_visits, saved: j.saved === true };
}
export const getAutonomy = async (token: string, tenantId: string): Promise<Autonomy> => parseAutonomy(await apiRequest(path(tenantId), token));
/** Both settings change in ONE transaction (loosening and tightening alike); the same level again changes nothing. */
export const putAutonomy = async (token: string, tenantId: string, level: AutonomyLevel): Promise<Autonomy> => parseAutonomy(await apiRequest(path(tenantId), token, { method: "PUT", body: JSON.stringify({ level }) }));
