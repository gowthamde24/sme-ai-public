/**
 * `ops.stack19.com` serves the staff console and nothing else (reports/ops-console-golive-11dec.md: the same web service, a second name): on the ops host only the console, sign-in, the sign-in steps, two-step
 * security and the "still signed in?" check answer (and the bare address goes to /staff); on every other host /staff is a plain 404. `OPS_HOST` (run setting) names the host; unset = nothing changes.
 * The host is the one the browser used (`x-forwarded-host` from our Cloudflare Worker, else `host`: lib/seo/index-rule.ts). The console's own sign-in and second factor stay the guard; this keeps the two names apart.
 */
export function opsHost(value: string | undefined = process.env.OPS_HOST): string | null {
  const v = value?.trim().toLowerCase();
  return v && /^[a-z0-9.-]{3,253}$/.test(v) && v.includes(".") ? v : null;
}

/** The host the browser used: `x-forwarded-host` (our Cloudflare Worker), else `host` (the same reading as lib/seo/index-rule.ts, without its server-only import). */
export const hostOf = (h: { get(name: string): string | null }): string | null => (h.get("x-forwarded-host") ?? h.get("host"))?.split(",")[0]?.trim() ?? null;

// + the service worker's offline pages and the app icons (public/offline, public/icons: sw.js and the manifest load them on every host), and the two legal pages the sign-in page links to (16 Dec 2026: they were 404s on the ops host)
const OPS_PATHS = [/^\/staff(\/|$)/, /^\/login(\/|$)/, /^\/auth(\/|$)/, /^\/app\/security(\/|$)/, /^\/app\/session$/, /^\/[^/]+\.[a-z0-9]{2,12}$/i, /^\/(offline|icons)\/[^/]+\.[a-z0-9]{2,12}$/i, /^\/(privacy|terms)$/];

/** Is this request on the ops host? */
export const isOpsHost = (host: string | null, ops: string | null = opsHost()): boolean => ops !== null && (host ?? "").toLowerCase().split(":")[0] === ops;
/** The ops host's own address (https), or null when there is none. */
export const opsOrigin = (ops: string | null = opsHost()): string | null => (ops ? `https://${ops}` : null);

/** A path read once more in its decoded form (`/%73taff` is `/staff`), so an encoded address cannot slip past a rule; a broken escape is judged as it came. */
export function plainPath(pathname: string): string {
  try {
    return decodeURIComponent(pathname);
  } catch {
    return pathname;
  }
}

/**
 * What the proxy does with a request: let it through, send it to the console, or answer 404. On the ops host the bare address AND `/app` go to the console: every sign-in step that ends at the app's front door
 * (a signed-in /login, the default after sign-in, a new password) lands a staff member on /staff instead of a 404 (review, 12 Dec 2026).
 */
export function opsVerdict(host: string | null, pathname: string, ops: string | null): "pass" | "to-console" | "missing" {
  if (!ops) return "pass";
  const onOps = isOpsHost(host, ops);
  if (onOps) {
    if (pathname === "/" || pathname === "/app" || pathname === "/app/") return "to-console";
    return OPS_PATHS.some((r) => r.test(pathname)) ? "pass" : "missing";
  }
  return /^\/staff(\/|$)/.test(pathname) ? "missing" : "pass";
}
