"use server";

import { cookies, headers } from "next/headers";

import { readAdInput } from "@/lib/ads/ad-input";

import { postWaitlist } from "@/lib/api/waitlist";
import { clientIp } from "@/lib/auth/signup-limit";
import { hasFormToken, passesTurnstile } from "@/lib/security/turnstile";
import { sharedLeadLimiter } from "@/lib/site/lead-limit";
import { waitlistMode } from "@/lib/waitlist/mode";
import { readWaitlist, type WaitlistResult } from "@/lib/waitlist/types";

/**
 * "Book a demo / join the waitlist" (job DQ). The input is whatever the browser sent, so every field is checked here (lib/waitlist/types.ts); a hidden field only a script fills is a quiet success that stores nothing; a try is counted
 * against the address's hourly limit (the API has its own, 5 an hour per address). `WAITLIST=mock` keeps nothing at all (review and pictures); `1` (or unset in website mode) posts to the API.
 */
export async function joinWaitlist(input: unknown): Promise<WaitlistResult> {
  const mode = waitlistMode();
  if (mode === "off") return { ok: false, error: "down" };
  const raw = typeof input === "object" && input !== null ? (input as Record<string, unknown>) : {};
  const read = readWaitlist(raw);
  if (!read.ok) return read;
  if (typeof raw.website === "string" && raw.website !== "") return { ok: true };
  const head = await headers();
  const ip = clientIp(head);
  if (!sharedLeadLimiter().allow(ip)) return { ok: false, error: "rate" };
  // the check box (when it is on): no good token, no form. `mock` sends no form, so the token is checked here; a real post carries it to where the API says it is checked (postWaitlist)
  if (mode === "mock") return (await passesTurnstile(raw.turnstileToken, ip)) ? { ok: true } : { ok: false, error: "check" };
  if (!hasFormToken(raw.turnstileToken)) return { ok: false, error: "check" };
  // the optional "Tell Meta that I signed up" tick: its details from the visitor's own request (postWaitlist sends them only when the API says it can send the event)
  const jar = await cookies();
  const ad = readAdInput(raw.adMeasurement, { userAgent: head.get("user-agent"), fbcCookie: jar.get("_fbc")?.value ?? null, fbpCookie: jar.get("_fbp")?.value ?? null });
  return postWaitlist(read.value, { token: raw.turnstileToken, ip, ad });
}
