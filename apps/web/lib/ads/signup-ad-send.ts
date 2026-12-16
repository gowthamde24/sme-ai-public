import { cookies } from "next/headers";

import { apiRequest } from "@/lib/api/client";

import { SIGNUP_AD_COOKIE, metaCookie, readSignupAd } from "./signup-ad";

/**
 * After the first-login set-up made the business: if the person ticked "Tell Meta that I signed up" on the sign-up form, send C1's route the same event id the browser's pixel used, then forget the cookie. Never
 * blocks or fails the set-up: any refusal (the route not live yet, a notice version that does not describe it, a repeat) is ignored. SERVER ONLY.
 */
export async function sendSignupAd(token: string): Promise<"sent" | "none" | "failed"> {
  let jar;
  try {
    jar = await cookies();
  } catch {
    return "none";
  }
  const ad = readSignupAd(jar.get(SIGNUP_AD_COOKIE)?.value);
  if (!ad) return "none";
  try {
    await apiRequest("/v1/signup/ad-measurement", token, { method: "POST", body: JSON.stringify({ event_id: ad.eventId, page_url: ad.pageUrl, fbc: metaCookie(jar.get("_fbc")?.value), fbp: metaCookie(jar.get("_fbp")?.value) }) });
    return "sent";
  } catch {
    return "failed";
  } finally {
    try {
      jar.delete(SIGNUP_AD_COOKIE); // one event per account: never sent twice
    } catch {
      // a read-only cookie store (a page render): left to expire
    }
  }
}
