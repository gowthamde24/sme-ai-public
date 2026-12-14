import "@/design/v9.css";
import "@/design/dev-docs.css";

import { JsonLd } from "@/components/v2/site/JsonLd";
import type { SiteT } from "@/i18n/site";
import { BRAND_NAME } from "@/design/brand";
import { PUBLIC_URL } from "@/lib/seo/site";
import { API_PREFIX, DIGITS, ERRORS, FIRST_ANSWER, FIRST_REQUEST, OPENAPI_HREF, POSTMAN_HREF, ROUTES, VERIFY_PYTHON, devDocsIn, devDocsPath, type DevDocsSection } from "@/lib/site/dev-docs";
import { DEV_GUIDE_SLUG, industryPath, INDUSTRY_LANGS, type IndustryLang } from "@/lib/site/industries";
import { sitePath } from "@/lib/site/paths";

import { V9Ftr, V9Hdr } from "./generated";

function Code({ label, body, part }: { label: string; body: string; part: string }) {
  return (
    <figure className="dev-code" data-part={part}>
      <figcaption>{label}</figcaption>
      <pre tabIndex={0}>
        <code>{body}</code>
      </pre>
    </figure>
  );
}

/**
 * The public developer reference (`/developers`, `/te|hi|kn/developers`), in the look of the developer guide: the home page's header and footer, one headline, a list of contents, ten short sections, tables for the routes, the
 * test outcomes and the errors, three copy-paste examples with placeholders only. Server markup, no script (the page adds no JavaScript of its own).
 */
export function DevDocsPage({ t, lang = "en" }: { t: SiteT; lang?: IndustryLang }) {
  const d = devDocsIn(lang);
  const home = lang === "en" ? "/" : `/${lang}`;
  const hrefs = Object.fromEntries(INDUSTRY_LANGS.map((l) => [l, devDocsPath(l)]));
  const talk = sitePath(lang, { kind: "page", page: "talk-to-us" });
  const extra = (s: DevDocsSection) => {
    if (s.id === "first")
      return (
        <>
          <Code label={d.firstLabel} body={FIRST_REQUEST} part="code-first" />
          <Code label={d.answerLabel} body={FIRST_ANSWER} part="code-answer" />
        </>
      );
    if (s.id === "routes")
      return (
        <>
          <div className="dd-scroll" role="region" aria-label={s.title} tabIndex={0}>
            <table className="dd-table" data-part="routes">
              <thead>
                <tr>
                  <th scope="col">{d.routeHead.route}</th>
                  <th scope="col">{d.routeHead.scope}</th>
                  <th scope="col">{d.routeHead.what}</th>
                </tr>
              </thead>
              <tbody>
                {ROUTES.map((r, i) => (
                  <tr key={`${r.method} ${r.path}`}>
                    <td>
                      <code>
                        {r.method} {API_PREFIX}
                        {r.path}
                      </code>
                    </td>
                    <td>{r.scope ? <code>{r.scope}</code> : d.anyKey}</td>
                    <td>{d.routes[i]}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="ind-p dd-downloads" data-part="downloads">
            {d.downloads}{" "}
            <a href={OPENAPI_HREF} download>
              {d.openapi}
            </a>
            {" · "}
            <a href={POSTMAN_HREF} download>
              {d.postman}
            </a>
          </p>
        </>
      );
    if (s.id === "test")
      return (
        <table className="dd-table dd-narrow" data-part="digits">
          <thead>
            <tr>
              <th scope="col">{d.digitHead.digit}</th>
              <th scope="col">{d.digitHead.outcome}</th>
            </tr>
          </thead>
          <tbody>
            {DIGITS.map((digit, i) => (
              <tr key={digit}>
                <td>{digit}</td>
                <td>
                  <code>{d.digits[i]}</code>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      );
    if (s.id === "webhooks") return <Code label={d.verifyLabel} body={VERIFY_PYTHON} part="code-verify" />;
    if (s.id === "errors")
      return (
        <div className="dd-scroll" role="region" aria-label={s.title} tabIndex={0}>
          <table className="dd-table" data-part="errors">
            <thead>
              <tr>
                <th scope="col">{d.errorHead.status}</th>
                <th scope="col">{d.errorHead.code}</th>
                <th scope="col">{d.errorHead.meaning}</th>
              </tr>
            </thead>
            <tbody>
              {ERRORS.map((e, i) => (
                <tr key={e.code}>
                  <td>{e.status}</td>
                  <td>
                    <code>{e.code}</code>
                  </td>
                  <td>{d.errors[i]}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      );
    return null;
  };
  return (
    <div className="v9 ind" data-part="dev-docs">
      <V9Hdr t={t} lang={lang} hrefs={hrefs} home={home} />
      <main id="main">
        <section className="hero ind-hero" id="hero">
          <div className="wrap">
            <div className="hero-top">
              <div className="eyebrow-pill">
                <span data-part="industry-label">{d.label}</span>
              </div>
              <h1>{d.headline}</h1>
              <p className="hero-sub">{d.sub}</p>
              <div className="hero-acts">
                <a href={talk} className="btn-primary" data-part="hero-cta">
                  {d.cta}
                </a>
              </div>
              <p className="dd-guide">
                <a href={industryPath(lang, DEV_GUIDE_SLUG)} data-part="guide-link">
                  {d.guideLink}
                </a>
              </p>
            </div>
          </div>
        </section>

        <section className="sec sec-white" aria-label={d.label}>
          <div className="wrap">
            <nav className="dd-toc" aria-label={d.contents} data-part="contents">
              <h2 className="dd-toc-h">{d.contents}</h2>
              <ol>
                {d.sections.map((s) => (
                  <li key={s.id}>
                    <a href={`#${s.id}`}>{s.title}</a>
                  </li>
                ))}
              </ol>
            </nav>
            <div className="dev-steps" data-part="docs-sections">
              {d.sections.map((s) => (
                <section key={s.id} id={s.id} data-section={s.id} className="dd-sec">
                  <h2 className="ind-h">{s.title}</h2>
                  <p className="ind-p">{s.text}</p>
                  {s.points ? (
                    <ul className="ind-p dd-points">
                      {s.points.map((p) => (
                        <li key={p}>{p}</li>
                      ))}
                    </ul>
                  ) : null}
                  {extra(s)}
                </section>
              ))}
            </div>
            <p className="dev-cta">
              <a href={talk} className="btn-primary" data-part="docs-cta">
                {d.cta}
              </a>
            </p>
          </div>
        </section>
      </main>
      <V9Ftr t={t} lang={lang} home={home} hrefs={hrefs} />
      <JsonLd
        data={{
          "@context": "https://schema.org",
          "@type": "TechArticle",
          headline: d.headline,
          description: d.metaDescription,
          url: `${PUBLIC_URL}${devDocsPath(lang)}`,
          inLanguage: `${lang}-IN`,
          publisher: { "@type": "Organization", name: BRAND_NAME },
        }}
      />
    </div>
  );
}
