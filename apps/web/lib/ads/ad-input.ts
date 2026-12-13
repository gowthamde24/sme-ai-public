import type { AdMeasurement } from "@/lib/api/waitlist";

/**
 * The ad tick's details for the waitlist post (docs/contracts/ad-measurement.md, browser half, rules 3 and 4), made on the server from what the browser sent (`adMeasurement: { consent, eventId, pageUrl, fbclid?, arrivalMs? }`)
 * and the visitor's own request: the user agent from its headers, `fbc` and `fbp` from Meta's `_fbc` and `_fbp` cookies. Without a `_fbc` cookie but with the `fbclid` the visitor arrived with, `fbc` is built as
 * `fb.1.<time of arrival in ms>.<fbclid>`. Anything malformed is left out; no tick (or no good event id) = null, and the field is not sent.
 */
export type AdRequest = { userAgent: string | null; fbcCookie: string | null; fbpCookie: string | null };

const EVENT_ID = /^[A-Za-z0-9._:-]{8,64}$/;
const FBC = /^fb\.1\.\d{10,16}\.[A-Za-z0-9_-]{1,500}$/;
const FBP = /^fb\.\d\.\d{10,16}\.\d{1,20}$/;
const FBCLID = /^[A-Za-z0-9_-]{1,500}$/;

export function readAdInput(raw: unknown, req: AdRequest): AdMeasurement | null {
  if (typeof raw !== "object" || raw === null) return null;
  const a = raw as Record<string, unknown>;
  if (a.consent !== true || typeof a.eventId !== "string" || !EVENT_ID.test(a.eventId)) return null;
  let page: string | null = null;
  if (typeof a.pageUrl === "string" && a.pageUrl.length <= 500) {
    try {
      const u = new URL(a.pageUrl);
      if (u.protocol === "https:" || u.protocol === "http:") page = `${u.origin}${u.pathname}`; // never the query
    } catch {
      page = null;
    }
  }
  if (!page) return null;
  const ua = req.userAgent?.trim().slice(0, 512) || null;
  let fbc = req.fbcCookie && FBC.test(req.fbcCookie) ? req.fbcCookie : null;
  const arrival = typeof a.arrivalMs === "number" && Number.isSafeInteger(a.arrivalMs) && a.arrivalMs > 1e12 && a.arrivalMs < 1e13 ? a.arrivalMs : null;
  if (!fbc && typeof a.fbclid === "string" && FBCLID.test(a.fbclid) && arrival) fbc = `fb.1.${arrival}.${a.fbclid}`;
  const fbp = req.fbpCookie && FBP.test(req.fbpCookie) ? req.fbpCookie : null;
  return { event_id: a.eventId, page_url: page, user_agent: ua, fbc, fbp };
}
