/**
 * The pages where Meta's Embedded Signup popup ("Connect with Facebook" for WhatsApp, components/v2/app/whatsapp/ConnectWithFacebook.tsx) must be able to ANSWER BACK (22 Dec 2026: the live connect could not finish).
 * Meta's window posts the WhatsApp ids to `window.opener` and the SDK returns the code through it, so these pages need:
 *  - Meta's frame and connect hosts in their Content-Security-Policy (proxy.ts), and
 *  - Cross-Origin-Opener-Policy `same-origin-allow-popups` instead of the site's `same-origin` (next.config.ts), which would cut the popup off.
 * ONE list for both, so a page that moves or a new one that renders the button cannot lose either again.
 */
export const META_POPUP_SOURCES = ["/app/tenants/:tenantId/integrations/whatsapp", "/app/tenants/:tenantId/lead-sources/whatsapp"] as const;

const PATTERNS = [/^\/app\/tenants\/[^/]+\/integrations\/whatsapp\/?$/, /^\/app\/tenants\/[^/]+\/lead-sources\/whatsapp\/?$/];

/** Is this path one of those pages? */
export const isMetaPopupPage = (pathname: string): boolean => PATTERNS.some((p) => p.test(pathname));
