/**
 * The static security headers for every response (next.config.ts). The Content-Security-Policy is NOT here: it carries a
 * per-request nonce, so proxy.ts sets it. HSTS is sent only in production (over https; sending it from http://localhost
 * would be ignored by browsers and wrong for a local build).
 */
export type Header = { key: string; value: string };

export function securityHeaders(production: boolean): Header[] {
  const headers: Header[] = [
    { key: "X-Content-Type-Options", value: "nosniff" },
    { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
    // the microphone is allowed for this site's own pages only (the Ask box records a question, job BF); embedded frames cannot use it (and frame-ancestors is 'none' anyway)
    {
      key: "Permissions-Policy",
      value:
        "camera=(), microphone=(self), geolocation=(), payment=(), usb=(), interest-cohort=()",
    },
    // legacy twin of frame-ancestors 'none' for old browsers
    { key: "X-Frame-Options", value: "DENY" },
    { key: "Cross-Origin-Opener-Policy", value: "same-origin" },
  ];
  if (production)
    headers.push({
      key: "Strict-Transport-Security",
      value: "max-age=63072000; includeSubDomains",
    });
  return headers;
}

/**
 * The pages where Meta's Embedded Signup popup must answer back (lib/security/meta-popup-pages.ts): the site's `same-origin` would cut `window.opener`, so these get `same-origin-allow-popups` (our own
 * page still is not reachable from other sites' windows it did not open). next.config.ts lists these entries AFTER the site-wide ones: Next sends the LAST matching value of a header, so each page gets exactly one.
 */
export const META_POPUP_COOP: Header = { key: "Cross-Origin-Opener-Policy", value: "same-origin-allow-popups" };
