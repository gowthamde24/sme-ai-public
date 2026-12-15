/**
 * "Tell Meta that I signed up" on the SIGN-UP form (owner, 14 Dec 2026: Meta tracking at launch, cookie option B; C1's route POST /v1/signup/ad-measurement {event_id, page_url, fbc, fbp} -> 204, event "Lead").
 * The tick is optional and never pre-ticked. Only when it is ticked does the browser keep ONE event id and the page address in this first-party cookie (nothing is kept, and no Meta script runs, before the tick), and send
 * the pixel's Lead with that id; the first-login set-up then sends the same id to the API (with the person's token) and forgets the cookie. Pure parts: the browser writes, the server reads.
 */
export const SIGNUP_AD_COOKIE = "sme_ad_signup";
export const SIGNUP_AD_DAYS = 7;

export type SignupAd = { eventId: string; pageUrl: string };

const EVENT = /^[A-Za-z0-9-]{8,64}$/;

/** The cookie's value: `<event id>|<page address>` (the address encoded, at most 600 characters). */
export function writeSignupAd(ad: SignupAd): string {
  return `${ad.eventId}|${encodeURIComponent(ad.pageUrl.slice(0, 600))}`;
}
export function readSignupAd(value: string | undefined | null): SignupAd | null {
  if (!value) return null;
  const at = value.indexOf("|");
  if (at < 0) return null;
  const eventId = value.slice(0, at);
  let pageUrl = "";
  try {
    pageUrl = decodeURIComponent(value.slice(at + 1));
  } catch {
    return null;
  }
  if (!EVENT.test(eventId) || !/^https:\/\/[^\s]{1,600}$/.test(pageUrl)) return null;
  return { eventId, pageUrl };
}

/** Meta's own cookies, as the API takes them (only shaped values; anything else is left out). */
export const metaCookie = (v: string | undefined | null): string | null => (typeof v === "string" && /^fb\.\d\.\d{10,16}\.[A-Za-z0-9_.-]{1,200}$/.test(v) ? v : null);
