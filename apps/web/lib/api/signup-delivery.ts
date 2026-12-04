import { apiPublicRequest } from "./client";

/**
 * Whether the sign-up confirmation mail got through (C1's docs/contracts/signup-bounces.md, 2 Dec 2026): `POST /v1/signup/email-delivery {email}` -> `{email_delivery}`, public, rate-limited, only about the sign-up mail of the last 7 days, never
 * echoing the address. Anything that is not exactly one of the five words (a 404 while the flag is off, a 429, a network error) reads as "unknown": the page then says what it always said. The address is sent in the body only.
 */
export const DELIVERY = ["unknown", "delivered", "delayed", "bounced", "blocked"] as const;
export type EmailDelivery = (typeof DELIVERY)[number];
export function parseDelivery(json: unknown): EmailDelivery {
  const v = typeof json === "object" && json !== null && !Array.isArray(json) ? (json as Record<string, unknown>).email_delivery : null;
  return (DELIVERY as readonly unknown[]).includes(v) ? (v as EmailDelivery) : "unknown";
}
export async function readEmailDelivery(email: string): Promise<EmailDelivery> {
  try {
    return parseDelivery(await apiPublicRequest("/v1/signup/email-delivery", { method: "POST", body: { email } }));
  } catch {
    return "unknown";
  }
}
