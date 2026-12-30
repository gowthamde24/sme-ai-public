import type { ReactNode } from "react";

import "@/design/v9.css";

import { V9Ftr, V9Hdr } from "@/components/v2/site/v9/generated";
import { SiteRoot } from "@/components/v2/SiteRoot";
import type { SiteT } from "@/i18n/site";
import type { SiteLang } from "@/i18n/lang";
import { shownLangs } from "@/i18n/site-lang";
import { startEntry } from "@/lib/site/entry";
import { isServed, websiteOnly } from "@/lib/site/mode";
import { sitePath, type SiteTarget } from "@/lib/site/paths";
import { waitlistMode } from "@/lib/waitlist/mode";

/**
 * The frame of every public page (job CM): skip link, header, the page in `<main id="main">`, the footer. A pure server component, so a test renders every page in every language without Next's request APIs.
 * ONE website (site check, 11 Dec 2026): these pages are light and carry the home page's own header and footer; they follow no theme choice, as the home page and the trade pages follow none.
 */
export function SiteShell({ lang, t, target, children, start: signup }: { lang: SiteLang; t: SiteT; target: SiteTarget; children: ReactNode; /** after LAUNCH (M6, 16 Dec 2026): the sign-up address the header button goes to */ start?: string }) {
  const home = sitePath(lang, { kind: "home" });
  const hrefs = Object.fromEntries(shownLangs(lang).map((l) => [l, sitePath(l, target)]));
  // the button of these pages: "Join early access" while the website stands alone (the app is closed), else the sign-up
  const web = websiteOnly();
  const start = startEntry(t, lang, t("nav.start"), { hasForm: waitlistMode() !== "off" && target.kind === "pack", start: signup }); // (only a business page carries the form itself)
  const pages = {
    pricing: sitePath(lang, { kind: "page", page: "pricing" }),
    contact: sitePath(lang, { kind: "page", page: "contact" }),
    more: ([["how-it-works", "nav.how"], ["security", "nav.security"]] as const).filter(([page]) => isServed({ kind: "page", page })).map(([page, key]) => ({ href: sitePath(lang, { kind: "page", page }), label: t(key) })),
    cta: { href: start.href, label: start.label, short: web || signup ? t("v9.hdr.9.short") : start.label },
  };
  return (
    <SiteRoot theme="light" lang={lang} site className="min-h-screen">
      <div id="top" data-screen="landing" {...(target.kind === "home" ? { "data-dots": "" } : {})} data-page={target.kind === "home" ? "home" : target.kind === "page" ? target.page : target.kind === "article" ? "help-article" : "business"}>
        <a href="#main" className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-50 focus:rounded-lg focus:bg-charcoal focus:px-4 focus:py-3 focus:text-on-charcoal">
          {t("skip")}
        </a>
        {target.kind === "home" ? (
          children // the home page (landing v9) draws its own header, <main id="main"> and footer
        ) : (
          <>
            <div className="v9 v9-chrome">
              <V9Hdr t={t} lang={lang} hrefs={hrefs} home={home} pages={pages} />
            </div>
            <main id="main">{children}</main>
            <div className="v9 v9-chrome">
              <V9Ftr t={t} lang={lang} home={home} pages={pages} hrefs={hrefs} />
            </div>
          </>
        )}
      </div>
    </SiteRoot>
  );
}
