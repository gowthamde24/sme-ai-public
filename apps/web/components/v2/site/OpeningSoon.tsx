import { Orb } from "@/components/v2/Orb";
import { SiteShell } from "@/components/v2/site/SiteShell";
import { WaitlistSection, type WaitlistAction } from "@/components/v2/site/WaitlistSection";
import { btnPrimary, container, lead } from "@/components/v2/site/ui";
import { siteT } from "@/i18n/site";
import type { SiteLang } from "@/i18n/lang";
import type { Theme } from "@/i18n/preferences";
import { sitePath } from "@/lib/site/paths";

/**
 * "Opening soon — join early access" (job DQ): what the app, sign-in and sign-up show while the site is in website mode (SITE_MODE=website; proxy.ts rewrites those addresses here). The public site's frame, one headline, one line, and the same
 * "Join early access" form as the home page. Pure: the route reads the language and theme cookies and passes them in.
 */
export function OpeningSoon({ lang, theme, waitlist }: { lang: SiteLang; theme?: Theme; waitlist?: WaitlistAction }) {
  const t = siteT(lang);
  return (
    <SiteShell lang={lang} theme={theme} t={t} target={{ kind: "home" }}>
      <main id="main">
      <section aria-labelledby="h1" className={`${container} flex flex-col items-start gap-5 pb-6 pt-10 sm:pt-16`} data-part="opening-soon">
        <Orb px={64} state="think" halo />
        <h1 id="h1" className="max-w-3xl font-display text-3xl font-bold leading-hero tracking-tight sm:text-5xl">
          {t("soon.title")}
        </h1>
        <p className={lead}>{t("soon.sub")}</p>
        {/* the way in while the form is off: without it the page asked the visitor to tell us about their business and gave them nowhere to do it */}
        <a href={sitePath(lang, { kind: "page", page: "contact" })} className={`${btnPrimary} max-sm:w-full`}>
          {t("nf.contact")}
        </a>
        <a href={sitePath(lang, { kind: "home" })} className="inline-flex min-h-11 items-center text-base font-semibold text-brand-text hover:underline">
          {t("nf.home")}
        </a>
      </section>
      <WaitlistSection t={t} lang={lang} action={waitlist} />
      </main>
    </SiteShell>
  );
}
