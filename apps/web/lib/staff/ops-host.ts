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

const OPS_PATHS = [/^\/staff(\/|$)/, /^\/login(\/|$)/, /^\/auth(\/|$)/, /^\/app\/security(\/|$)/, /^\/app\/session$/, /^\/[^/]+\.[a-z0-9]{2,12}$/i];

/** What the proxy does with a request: let it through, send the bare ops address to the console, or answer 404. */
export function opsVerdict(host: string | null, pathname: string, ops: string | null): "pass" | "to-console" | "missing" {
  if (!ops) return "pass";
  const onOps = (host ?? "").toLowerCase().split(":")[0] === ops;
  if (onOps) {
    if (pathname === "/") return "to-console";
    return OPS_PATHS.some((r) => r.test(pathname)) ? "pass" : "missing";
  }
  return /^\/staff(\/|$)/.test(pathname) ? "missing" : "pass";
}
