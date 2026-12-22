/**
 * The shop's Google Maps link (owner, 22 Dec 2026; C1 #1693: `maps_url` on the workspace profile). The SAME rule as the API and the database check: packages/contracts/maps_url_examples.json is the shared list
 * of links all three must accept or refuse (maps-url.test.ts reads every entry). Checked on the RAW text, not on a parsed URL: a parser drops a default port (`:443`) and resolves `/../`, which would hide what the
 * API refuses. https only, at most 500 characters, no spaces or invisible characters, no user name, password or port, no double encoding, no `.` or `..` steps (also encoded), never Google's `/url` redirect, and
 * one of Google's map addresses: maps.app.goo.gl, maps.google.com, www.google.com/maps, google.com/maps, goo.gl/maps, g.co/kgs.
 */
export const MAPS_URL_MAX = 500;

// spaces, controls, angle brackets, quotes, backslash, and the invisible characters (zero-width, joiners, direction marks, word joiner, byte-order mark)
const BAD_CHAR = /[\s\u0000-\u001f\u007f<>"\\`{}|^\u200b-\u200f\u202a-\u202e\u2060-\u2064\ufeff]/;
// after decoding a path, an encoded space (%20) is a normal place name; only the controls and invisible characters are refused there
const HIDDEN = /[\u0000-\u001f\u007f\u00ad\u200b-\u200f\u202a-\u202e\u2060-\u2064\ufeff]/; // also an encoded soft hyphen (%C2%AD); a raw one is allowed, as by the API
const START = /^https:\/\/([^/?#]*)([^?#]*)(.*)$/;

export function isGoogleMapsUrl(raw: string): boolean {
  const s = raw.trim();
  if (s === "" || s.length > MAPS_URL_MAX || BAD_CHAR.test(s) || /%25/i.test(s)) return false;
  const m = START.exec(s);
  if (!m) return false;
  const host = m[1];
  if (!/^[a-z0-9.-]+$/.test(host)) return false; // lowercase only (normalizeMapsUrl first), no user:password@, no :port
  let path: string;
  try {
    path = decodeURIComponent(m[2]);
  } catch {
    return false;
  }
  if (HIDDEN.test(path)) return false;
  const steps = path.split("/");
  if (steps.some((p) => p === "." || p === "..")) return false;
  if (steps[1] === "url") return false; // Google's redirect to any site
  const under = (root: string) => path === root || path.startsWith(`${root}/`);
  switch (host) {
    case "maps.app.goo.gl":
    case "maps.google.com":
      return true;
    case "goo.gl":
      return under("/maps");
    case "g.co":
      return under("/kgs");
    case "google.com":
    case "www.google.com":
      return under("/maps");
    default:
      return false;
  }
}

/**
 * The one spelling the API stores (C1, 22 Dec 2026: an uppercase host is refused there): the scheme and the host in lowercase, the rest as typed, trimmed. The field checks this form and the save sends it, so a
 * pasted "https://Maps.Google.com/..." still works. Nothing after the host changes (place names and Google's data keep their case).
 */
export function normalizeMapsUrl(raw: string): string {
  return raw.trim().replace(/^([a-z][a-z0-9+.-]*:\/\/[^/?#]*)/i, (start) => start.toLowerCase());
}
