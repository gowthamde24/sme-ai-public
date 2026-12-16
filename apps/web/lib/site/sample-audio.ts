import { createHmac, randomBytes, timingSafeEqual } from "node:crypto";
import fs from "node:fs";
import path from "node:path";

/**
 * How the website's sample calls are served (owner, 11 Dec 2026: "no one should be able to download them"). SERVER ONLY. The files are outside public/ (apps/web/sample-audio/), so none has an address. A page asks for a ticket for one sound
 * (POST /listen/{id}), then for its bytes with that ticket (GET /listen/{id}?t=...). The ticket is signed, names one sound and runs out in a minute; both requests must come from a page of this site; the bytes are scrambled (lib/site/scramble.ts);
 * nothing is cached or indexed; one address may only ask so often. This stops a copied link, a direct visit, a saved file from the network tab and a plain script. It does not stop someone who records what the speaker plays or rebuilds what the page does.
 */
export const TICKET_SECONDS = 60;

export const SAMPLE_AUDIO_DIR = (): string => path.join(process.cwd(), "sample-audio");

let key: Buffer | undefined;
/** The signing key: the image's own `play.seed` (written by scripts/site-samples-bake.mjs, so every copy of one image signs alike), else one made for this process (a local run). */
export function signingKey(dir: string = SAMPLE_AUDIO_DIR()): Buffer {
  if (key) return key;
  try {
    const seed = fs.readFileSync(path.join(dir, "play.seed"), "utf8").trim();
    if (/^[0-9a-f]{64,128}$/.test(seed)) return (key = Buffer.from(seed, "hex"));
  } catch {
    // no seed: a local run
  }
  return (key = randomBytes(32));
}
export const forgetSigningKey = (): void => { key = undefined; };

const sign = (text: string): string => createHmac("sha256", signingKey()).update(text).digest("base64url");

export function issueTicket(id: string, now: number = Date.now()): string {
  const body = `${Math.floor(now / 1000) + TICKET_SECONDS}.${randomBytes(9).toString("base64url")}`;
  return `${body}.${sign(`ticket|${id}|${body}`)}`;
}

export function ticketGood(id: string, ticket: string | null, now: number = Date.now()): boolean {
  const m = /^(\d{10})\.([A-Za-z0-9_-]{12})\.([A-Za-z0-9_-]{43})$/.exec(ticket ?? "");
  if (!m) return false;
  const left = Number(m[1]) - now / 1000;
  if (left <= 0 || left > TICKET_SECONDS + 1) return false;
  const want = Buffer.from(sign(`ticket|${id}|${m[1]}.${m[2]}`));
  const got = Buffer.from(m[3]);
  return want.length === got.length && timingSafeEqual(want, got);
}

/** The key the bytes of one ticket are scrambled with. */
export const playKey = (ticket: string): Buffer => createHmac("sha256", signingKey()).update(`play|${ticket}`).digest();

const hostOf = (url: string | null): string | null => {
  try {
    return url ? new URL(url).host.toLowerCase() : null;
  } catch {
    return null;
  }
};

/**
 * Was this asked by the player on a page of this site? The player's own header must be there (a direct visit, a link and an <audio src> cannot send it, and another site's script would need a permission we never give). A browser that says
 * where a request comes from (Sec-Fetch-*) must say this site, from a script. One that does not (iPhones before iOS 16.4) must name a page of this site as the referrer.
 */
export function fromOurPlayer(headers: { get(name: string): string | null }): boolean {
  if (headers.get("x-s19-play") !== "1") return false;
  const site = headers.get("sec-fetch-site");
  if (site !== null) {
    const mode = headers.get("sec-fetch-mode");
    const dest = headers.get("sec-fetch-dest");
    return site === "same-origin" && (mode === null || mode === "cors" || mode === "same-origin") && (dest === null || dest === "empty");
  }
  const referrer = hostOf(headers.get("referer"));
  // behind our Cloudflare Worker the host the browser used is x-forwarded-host
  return referrer !== null && [headers.get("x-forwarded-host"), headers.get("host")].some((h) => h?.toLowerCase() === referrer);
}

/** At most `max` requests from one address in `windowMs`; kept in this process only. */
export function createPlayLimiter(max: number, windowMs: number, cap = 5000) {
  const seen = new Map<string, { from: number; n: number }>();
  return (address: string, now: number = Date.now()): boolean => {
    const hit = seen.get(address);
    if (!hit || now - hit.from >= windowMs) {
      if (seen.size >= cap) seen.delete(seen.keys().next().value as string);
      seen.delete(address);
      seen.set(address, { from: now, n: 1 });
      return true;
    }
    hit.n += 1;
    return hit.n <= max;
  };
}
