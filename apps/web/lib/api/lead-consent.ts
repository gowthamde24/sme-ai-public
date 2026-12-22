import { ApiAuthError, apiRequest } from "./client";

/** How a lead may be contacted (C1's GET /v1/tenants/{t}/leads/{id}/consent, PR #1661, 22 Dec 2026). Read only; every member who may see the lead. */
export const CONSENT_STATES = ["granted", "withdrawn", "unknown"] as const;
export const CONSENT_VIA = ["facebook_form", "website_form", "call", "written", "import", "email", "other"] as const;
export type ConsentState = (typeof CONSENT_STATES)[number];
export type ConsentVia = (typeof CONSENT_VIA)[number];
/** `words`: what the person agreed to on THIS lead's form, sent only while a channel is granted (after a withdrawal it is null on purpose, so the page never shows an old yes). */
export type LeadConsent = { phone: ConsentState; whatsapp: ConsentState; changedAt: string | null; via: ConsentVia | null; words: string | null };

const state = (v: unknown): ConsentState => ((CONSENT_STATES as readonly unknown[]).includes(v) ? (v as ConsentState) : "unknown");

/** A value the web does not know reads as "unknown" / no channel, never as a yes. */
export function parseLeadConsent(json: unknown): LeadConsent {
  const x = (json && typeof json === "object" ? json : {}) as Record<string, unknown>;
  const phone = state(x.phone);
  const whatsapp = state(x.whatsapp);
  const changedAt = typeof x.changed_at === "string" && !Number.isNaN(Date.parse(x.changed_at)) ? x.changed_at : null;
  const via = (CONSENT_VIA as readonly unknown[]).includes(x.via) ? (x.via as ConsentVia) : x.via == null ? null : "other";
  const granted = phone === "granted" || whatsapp === "granted";
  const words = granted && typeof x.words === "string" && x.words.trim() !== "" ? x.words.trim().slice(0, 2000) : null;
  return { phone, whatsapp, changedAt, via, words };
}

/** The lead's permission, or null when it cannot be read (an API without the route answers 404; the row is then left out). */
export async function readLeadConsent(token: string, tenantId: string, leadId: string): Promise<LeadConsent | null> {
  try {
    return parseLeadConsent(await apiRequest(`/v1/tenants/${tenantId}/leads/${leadId}/consent`, token));
  } catch (error) {
    if (error instanceof ApiAuthError) throw error;
    return null;
  }
}
