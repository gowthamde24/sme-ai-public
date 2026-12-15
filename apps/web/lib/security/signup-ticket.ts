import { ApiRequestError, apiPublicRequest } from "@/lib/api/client";

import { type AuthCheck, captchaTokenOf } from "./auth-captcha";

/**
 * The one-time sign-up ticket (planner + C1, 15 Dec 2026; C1's contract): `POST /v1/public/signup-ticket {token, email, ip?}` -> `{ticket, expires_at}` | `{ok:false}` (a bad, used or
 * wrong-host token) | `{ok:false, unreachable:true}` | 429. The API checks the Turnstile token ITSELF (one check per single-use token), binds the ticket to the lower-cased address, and it
 * lives 10 minutes, single use. The web passes it to Supabase's sign-up as `options.data.signup_ticket`; C1's "before user created" hook (e-mail provider only: Google is untouched)
 * refuses with "signup_ticket_required" | "signup_ticket_invalid" | "signup_ticket_expired" in the message. SERVER ONLY.
 */
export type TicketAnswer = { check: "ok"; ticket: string } | { check: Exclude<AuthCheck, "ok"> };
export type AskTicket = (token: string, email: string, ip: string | null) => Promise<TicketAnswer>;

const askApi: AskTicket = async (token, email, ip) => {
  try {
    const out = await apiPublicRequest("/v1/public/signup-ticket", { method: "POST", body: { token, email, ...(ip ? { ip } : {}) } });
    const x = typeof out === "object" && out !== null ? (out as { ticket?: unknown; unreachable?: unknown }) : {};
    if (typeof x.ticket === "string" && x.ticket.length >= 16 && x.ticket.length <= 512) return { check: "ok", ticket: x.ticket };
    return { check: x.unreachable === true ? "unreachable" : "refused" };
  } catch (error) {
    return { check: error instanceof ApiRequestError && error.status < 500 && error.status !== 429 ? "refused" : "unreachable" };
  }
};

export async function issueSignupTicket(token: unknown, email: string, ip: string | null, ask: AskTicket = askApi): Promise<TicketAnswer> {
  const t = captchaTokenOf(token);
  const e = email.trim().toLowerCase();
  if (!t || !e.includes("@")) return { check: "refused" };
  return ask(t, e, ip);
}

/** Supabase's answer when C1's hook refused the ticket (it raises a 400 with the word in its message). */
export const isTicketRefusal = (error: { message?: string } | null | undefined): boolean => !!error && /signup_ticket_(required|invalid|expired)/.test(error.message ?? "");
