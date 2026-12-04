"use server";

import { headers } from "next/headers";

import { clientIp } from "@/lib/auth/signup-limit";
import { readTalk, storeTalk, type TalkResult } from "@/lib/public/demo";
import { talkMode } from "@/lib/public/talk-mode";
import { hasFormToken, passesTurnstile } from "@/lib/security/turnstile";
import { sharedLeadLimiter } from "@/lib/site/lead-limit";

/**
 * "Talk to us / Book a demo" (launch public pages). The input is whatever the browser sent, so every field is checked (lib/public/demo.ts); a hidden field only a script fills is a quiet success that stores nothing; a try is counted
 * against the address's hourly limit, like the waitlist and the contact form. It says ok only when the request was stored (storeTalk; `mock` mode is the one exception, for review).
 */
export async function requestTalk(input: unknown): Promise<TalkResult> {
  const mode = talkMode();
  if (mode === "off") return { ok: false, error: "down" }; // switched off: nothing is read, counted, checked or sent
  const raw = typeof input === "object" && input !== null ? (input as Record<string, unknown>) : {};
  const read = readTalk(raw);
  if (!read.ok) return read;
  if (typeof raw.website === "string" && raw.website !== "") return { ok: true };
  const ip = clientIp(await headers());
  if (!sharedLeadLimiter().allow(ip)) return { ok: false, error: "rate" };
  // `mock` sends no form, so the token is checked here; a real post carries it to where the API says it is checked (storeTalk)
  if (mode === "mock") return (await passesTurnstile(raw.turnstileToken, ip)) ? storeTalk(read.value, mode) : { ok: false, error: "check" };
  if (!hasFormToken(raw.turnstileToken)) return { ok: false, error: "check" };
  return storeTalk(read.value, mode, { token: raw.turnstileToken, ip });
}
