import { SiteShell } from "@/components/v2/site/SiteShell";
import { container, lead } from "@/components/v2/site/ui";
import type { SiteLang } from "@/i18n/lang";
import type { Theme } from "@/i18n/preferences";
import { siteT } from "@/i18n/site";
import { sitePath } from "@/lib/site/paths";

const link = "inline-flex min-h-11 items-center justify-center rounded-lg border px-5 text-base font-semibold";

/**
 * The 404 page of the PUBLIC site (site audit 5 Dec 2026). Until now the public website showed the app's own "Back to your workspaces" page, in English, drawn by script (an empty body for
 * crawlers). This one is drawn on the server in the visitor's language, inside the site's own header and footer, with two ways out: the home page and Contact. The 404 status is the route's.
 */
export function SiteNotFound({ lang, theme }: { lang: SiteLang; theme?: Theme }) {
  const t = siteT(lang);
  return (
    <SiteShell lang={lang} theme={theme} t={t} target={{ kind: "home" }}>
      <section aria-labelledby="nf-h" data-part="site-not-found" className={`${container} flex flex-col items-start gap-5 pb-10 pt-10 sm:pt-16`}>
        <p className="font-display text-5xl font-bold text-muted" aria-hidden="true">
          404
        </p>
        <h1 id="nf-h" className="max-w-3xl font-display text-3xl font-bold leading-hero tracking-tight sm:text-5xl">
          {t("nf.title")}
        </h1>
        <p className={lead}>{t("nf.sub")}</p>
        <div className="flex flex-wrap gap-3">
          <a href={sitePath(lang, { kind: "home" })} className={`${link} border-brand-edge bg-brand text-on-brand hover:brightness-95`}>
            {t("nf.home")}
          </a>
          <a href={sitePath(lang, { kind: "page", page: "contact" })} className={`${link} border-edge bg-surface text-ink hover:bg-surface-2`}>
            {t("nf.contact")}
          </a>
        </div>
      </section>
    </SiteShell>
  );
}
