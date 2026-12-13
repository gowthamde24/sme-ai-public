"use server";

import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";

import { ApiAuthError, ApiRequestError } from "@/lib/api/client";
import { isCanonicalUuid } from "@/lib/api/crm";
import { HELP_TOPICS, createHelp, writeHelp, type HelpTopic } from "@/lib/api/help-tickets";
import { requireUser } from "@/lib/auth/session";
import { helpScreens } from "@/lib/screens/flag";

/**
 * "Get help" (docs/contracts/help-tickets.md): a new request, or one more message on one. ONE closed answer: `{ok, id}` or one word: `invalid` (empty, over 1,000 characters, an unknown topic), `forbidden` (Sales and
 * Viewers), `closed` (409 help_closed), `too_many` (409 too_many_open: ten open requests), `sensitive` (422: a card, PAN or Aadhaar number; never echoed), `rate_limited` (429), `unavailable` (404 or 503: not open),
 * `down`. Nothing is logged here.
 */
export type HelpAnswer = { ok: true; id: string } | { ok: false; error: "invalid" | "forbidden" | "closed" | "too_many" | "sensitive" | "rate_limited" | "unavailable" | "down" };

const text = (v: unknown): string | null => {
  if (typeof v !== "string") return null;
  const t = v.replace(/\r\n?/g, "\n").replace(/[\u0000-\u0008\u000b-\u001f\u007f]/g, "").trim();
  return t.length >= 1 && t.length <= 1000 ? t : null;
};

function failed(error: unknown): HelpAnswer {
  if (error instanceof ApiAuthError) redirect("/login");
  if (error instanceof ApiRequestError) {
    if (error.status === 403) return { ok: false, error: "forbidden" };
    if (error.status === 404 || error.status === 503) return { ok: false, error: "unavailable" };
    if (error.status === 409) return { ok: false, error: error.code === "too_many_open" ? "too_many" : "closed" };
    if (error.status === 422) return { ok: false, error: error.code === "sensitive_field_refused" ? "sensitive" : "invalid" };
    if (error.status === 429) return { ok: false, error: "rate_limited" };
  }
  return { ok: false, error: "down" };
}

export async function newHelpAction(tenantId: string, topic: unknown, message: unknown): Promise<HelpAnswer> {
  const body = text(message);
  if (helpScreens() !== "on") return { ok: false, error: "unavailable" };
  if (!isCanonicalUuid(tenantId) || typeof topic !== "string" || !(HELP_TOPICS as readonly string[]).includes(topic) || body === null) return { ok: false, error: "invalid" };
  const user = await requireUser();
  try {
    const made = await createHelp(user.accessToken, tenantId, topic as HelpTopic, body);
    revalidatePath(`/app/tenants/${tenantId}/help/requests`);
    return { ok: true, id: made.id };
  } catch (error) {
    return failed(error);
  }
}

export async function writeHelpAction(tenantId: string, ticketId: unknown, message: unknown): Promise<HelpAnswer> {
  const body = text(message);
  if (helpScreens() !== "on") return { ok: false, error: "unavailable" };
  if (!isCanonicalUuid(tenantId) || typeof ticketId !== "string" || !isCanonicalUuid(ticketId) || body === null) return { ok: false, error: "invalid" };
  const user = await requireUser();
  try {
    const made = await writeHelp(user.accessToken, tenantId, ticketId, body);
    revalidatePath(`/app/tenants/${tenantId}/help/requests/${ticketId}`);
    return { ok: true, id: made.id };
  } catch (error) {
    return failed(error);
  }
}
