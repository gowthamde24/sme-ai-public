/**
 * The shop's Google Maps link (owner, 22 Dec 2026; C1 #1693: `maps_url` on the workspace profile). The SAME rule as the API, so the screen refuses what the API would: https only, at most 500 characters, no
 * spaces, no user name or password in it, and one of Google's map addresses: maps.app.goo.gl, goo.gl/maps, maps.google.com, www.google.com/maps, google.com/maps, g.co/kgs.
 */
export const MAPS_URL_MAX = 500;

export function isGoogleMapsUrl(raw: string): boolean {
  const s = raw.trim();
  if (s === "" || s.length > MAPS_URL_MAX || /\s/.test(s)) return false;
  let u: URL;
  try {
    u = new URL(s);
  } catch {
    return false;
  }
  if (u.protocol !== "https:" || u.username !== "" || u.password !== "" || u.port !== "") return false;
  const host = u.hostname.toLowerCase();
  const path = u.pathname;
  if (host === "maps.app.goo.gl" || host === "maps.google.com") return true;
  if (host === "goo.gl") return path === "/maps" || path.startsWith("/maps/");
  if (host === "g.co") return path === "/kgs" || path.startsWith("/kgs/");
  if (host === "google.com" || host === "www.google.com") return path === "/maps" || path.startsWith("/maps/");
  return false;
}
