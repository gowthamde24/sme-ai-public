import "@/design/v9.css";

import { JsonLd } from "@/components/v2/site/JsonLd";
import type { SiteT } from "@/i18n/site";
import { BRAND_NAME } from "@/design/brand";
import { PUBLIC_URL } from "@/lib/seo/site";
import { developerDocs } from "@/lib/screens/flag";
import { devDocsIn, devDocsPath } from "@/lib/site/dev-docs";
import { SEND_EXAMPLE, VERIFY_EXAMPLE, devGuideIn } from "@/lib/site/dev-guide";
import { DEV_GUIDE_SLUG, industryPath, INDUSTRY_LANGS, type IndustryLang } from "@/lib/site/industries";
import { sitePath } from "@/lib/site/paths";

import { V9Ftr, V9Hdr } from "./generated";

/**
 * The developer guide "Send us a lead, get the call" (`/for/developers`, `/te|hi|kn/for/developers`), in the look of the industry pages: the home page's header and footer, one headline, six short sections, two copy-paste examples with
 * placeholders only (no key, no secret), and one action: ask us to set developer access up. Server markup, no script.
 */
export function DevGuidePage({ t, lang = "en" }: { t: SiteT; lang?: IndustryLang }) {
  const g = devGuideIn(lang);
  const home = lang === "en" ? "/" : `/${lang}`;
  const hrefs = Object.fromEntries(INDUSTRY_LANGS.map((l) => [l, industryPath(l, DEV_GUIDE_SLUG)]));
  const code = { send: { label: g.requestLabel, body: SEND_EXAMPLE }, events: { label: g.verifyLabel, body: VERIFY_EXAMPLE } } as const;
  return (
    <div className="v9 ind" data-part="dev-guide" data-industry={DEV_GUIDE_SLUG}>
      <V9Hdr t={t} lang={lang} hrefs={hrefs} home={home} />
      <main id="main">
        <section className="hero ind-hero" id="hero">
          <div className="wrap">
            <div className="hero-top">
              <div className="eyebrow-pill">
                <span data-part="industry-label">{g.label}</span>
              </div>
              <h1>{g.headline}</h1>
              <p className="hero-sub">{g.sub}</p>
              <div className="hero-acts">
                <a href={sitePath(lang, { kind: "page", page: "talk-to-us" })} className="btn-primary" data-part="hero-cta">
                  {g.cta}
                </a>
              </div>
            </div>
          </div>
        </section>

        <section className="sec sec-white" aria-label={g.label}>
          <div className="wrap">
            <ol className="dev-steps" data-part="guide-sections">
              {g.sections.map((s) => {
                const sample = s.id === "send" ? code.send : s.id === "events" ? code.events : null;
                return (
                  <li key={s.id} data-section={s.id}>
                    <h2 className="ind-h">{s.title}</h2>
                    {s.steps ? (
                      <ol className="ind-p dev-how">
                        {s.steps.map((step) => (
                          <li key={step}>{step}</li>
                        ))}
                      </ol>
                    ) : (
                      <p className="ind-p">{s.text}</p>
                    )}
                    {sample ? (
                      <figure className="dev-code" data-part={`code-${s.id}`}>
                        <figcaption>{sample.label}</figcaption>
                        <pre tabIndex={0}>
                          <code>{sample.body}</code>
                        </pre>
                      </figure>
                    ) : null}
                  </li>
                );
              })}
            </ol>
            <p className="dev-cta">
              <a href={sitePath(lang, { kind: "page", page: "talk-to-us" })} className="btn-primary" data-part="guide-cta">
                {g.cta}
              </a>
            </p>
            {developerDocs() ? (
              <p className="ind-p dev-cta">
                <a href={devDocsPath(lang)} data-part="guide-docs-link">
                  {devDocsIn(lang).fromGuide}
                </a>
              </p>
            ) : null}
          </div>
        </section>
      </main>
      <V9Ftr t={t} lang={lang} home={home} />
      <JsonLd
        data={{
          "@context": "https://schema.org",
          "@type": "TechArticle",
          headline: g.headline,
          description: g.metaDescription,
          url: `${PUBLIC_URL}${industryPath(lang, DEV_GUIDE_SLUG)}`,
          inLanguage: `${lang}-IN`,
          publisher: { "@type": "Organization", name: BRAND_NAME },
        }}
      />
    </div>
  );
}
