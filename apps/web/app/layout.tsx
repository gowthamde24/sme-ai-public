import type { Metadata, Viewport } from "next";
import { cookies, headers } from "next/headers";

import { CookieConsent } from "@/components/v2/legal/CookieConsent";
import { COOKIE_WORD_KEYS } from "@/components/v2/legal/cookie-words";
import { BRAND_NAME, SHORT_NAME } from "@/design/brand";
import { ServiceWorker } from "@/components/v2/pwa/ServiceWorker";
import { SiteRoot } from "@/components/v2/SiteRoot";
import { legalT } from "@/i18n/legal";
import { LANG_COOKIE, THEME_COOKIE, readLang, readTheme } from "@/i18n/preferences";
import { readSiteLangCookie } from "@/i18n/site-lang";
import { CONSENT_COOKIE, readConsent } from "@/lib/consent/consent";
import { PUBLIC_URL } from "@/lib/seo/site";
import { frameLangFor, htmlLangFor } from "@/lib/site/html-lang";
import { websiteOnly } from "@/lib/site/mode";

import "./globals.css";

// The pages draw their own fonts (design/fonts.ts, through V2Frame); no font is loaded here, so no page downloads one it does not use.
// A nonce-based CSP (proxy.ts) needs every page rendered per request: a prerendered page has no nonce for its scripts.
export const dynamic = "force-dynamic";

export const metadata: Metadata = {
  metadataBase: new URL(PUBLIC_URL), // the share pictures and canonical links are absolute (job BS)
  title: BRAND_NAME,
  description: "An AI assistant for Indian shops and businesses.",
  // installable on a phone (job BL): the manifest is app/manifest.ts; the circle icons are in public/icons
  applicationName: SHORT_NAME,
  appleWebApp: { capable: true, title: SHORT_NAME, statusBarStyle: "default" },
  icons: { icon: [{ url: "/icons/icon-192.png", sizes: "192x192", type: "image/png" }, { url: "/icons/mark.svg", type: "image/svg+xml" }], apple: [{ url: "/icons/apple-touch-icon.png", sizes: "180x180", type: "image/png" }] },
};

// the colour of the phone's address bar and the installed app's title bar: the v2 background, light and dark (design/tokens.css)
export const viewport: Viewport = {
  themeColor: [
    { media: "(prefers-color-scheme: light)", color: "#ffffff" },
    { media: "(prefers-color-scheme: dark)", color: "#0a0a0b" },
  ],
};

/**
 * `data-theme` on <html> is the theme bridge of the workspace redesign (docs-private/plans/workspace-v2-redesign-plan.md, 2.9): the choice made with the
 * v2 theme button (cookie `sme_theme`) also reaches the screens that are not yet in the v2 look, through two blocks at the end of globals.css.
 * No choice means no attribute: everything follows the system, as before. Removed in the clean-up batch.
 */
export default async function RootLayout({ children }: LayoutProps<"/">) {
  const jar = await cookies();
  const theme = readTheme(jar.get(THEME_COOKIE)?.value);
  const lang = readLang(jar.get(LANG_COOKIE)?.value);
  const chosen = readSiteLangCookie(jar.get(LANG_COOKIE)?.value);
  // the document language is the page's own (public pages: from the address prefix, or the cookie where the words follow it); headers() throws outside a request, so a failed read is English
  let path: string | null = null;
  try {
    path = (await headers()).get("x-sme-path");
  } catch {
    /* outside a request */
  }
  const pageLang = htmlLangFor(path, chosen);
  const frame = readLang(frameLangFor(path, chosen)); // the cookie notice speaks the page's language (a Tamil page: English, no Tamil legal words are shipped)
  const t = legalT(frame);
  // the cookie notice (job BH): shown once on every page until the visitor answers; the server reads the answer from the sme_consent cookie, so it never flickers for someone who has answered
  return (
    <html lang={pageLang} data-theme={theme}>
      <body>
        {children}
        {websiteOnly() ? null : <ServiceWorker lang={lang} />}
        {/* the public website: STICKY (it takes its own room at the end, so no link or button is left under it; fixed hid the footer's links, 7 Dec 2026). The app keeps release 7's fixed bar. */}
        <SiteRoot theme={theme} lang={frame} className={websiteOnly() ? "sticky bottom-0 z-[70]" : "fixed inset-x-0 bottom-0 z-[70]"}>
          <CookieConsent initial={readConsent(jar.get(CONSENT_COOKIE)?.value)} words={Object.fromEntries(COOKIE_WORD_KEYS.map((k) => [k, t(k)]))} />
        </SiteRoot>
      </body>
    </html>
  );
}
