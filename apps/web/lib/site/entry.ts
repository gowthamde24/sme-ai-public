import type { SiteLang } from "@/i18n/lang";
import type { SiteT } from "@/i18n/site";

import { waitlistMode } from "@/lib/waitlist/mode";

import { siteMode, type SiteMode } from "./mode";
import { sitePath } from "./paths";

/**
 * Where the "start the trial" buttons of the public pages lead (job DQ). Normally to sign-up with the button's own words. In website mode the app is closed, so every one of them is "Book a demo" and goes to the form: on the
 * page that has the form (a business type) to its anchor, from any other page to the home page's form; with the waitlist off, to the contact page's own form. Pure.
 */
export function startEntry(t: SiteT, lang: SiteLang, label: string, opts: { hasForm?: boolean; mode?: SiteMode; /** after LAUNCH (M6, 16 Dec 2026): the sign-up address; the button goes there with the after-launch words of `demo.cta` ("Start free") */ start?: string } = {}): { href: string; label: string } {
  if (opts.start) return { href: opts.start, label: t("demo.cta") };
  if ((opts.mode ?? siteMode()) !== "website") return { href: "/signup", label };
  if (opts.hasForm) return { href: "#demo", label: t("demo.cta") };
  const href = waitlistMode() === "off" ? `${sitePath(lang, { kind: "page", page: "contact" })}#form` : `${sitePath(lang, { kind: "home" })}#early-access`;
  return { href, label: t("demo.cta") };
}
