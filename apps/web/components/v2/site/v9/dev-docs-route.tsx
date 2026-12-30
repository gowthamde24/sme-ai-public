import type { Metadata } from "next";
import { cookies } from "next/headers";
import { notFound } from "next/navigation";

import { SiteRoot } from "@/components/v2/SiteRoot";
import { BRAND_NAME } from "@/design/brand";
import { THEME_COOKIE, readTheme } from "@/i18n/preferences";
import { siteT } from "@/i18n/site";
import { developerDocs } from "@/lib/screens/flag";
import { requestIndexable } from "@/lib/seo/index-rule";
import { OG_SIZE, ogImagePath } from "@/lib/seo/site";
import { devDocsIn, devDocsPath } from "@/lib/site/dev-docs";
import { INDUSTRY_LANGS, type IndustryLang } from "@/lib/site/industries";

import { DevDocsPage } from "./DevDocsPage";

/** The head and the page of the developer reference in one language: shared by `/developers` and `/te|hi|kn/developers`. Off (DEVELOPER_DOCS): a 404. */
export async function devDocsMetadata(lang: IndustryLang): Promise<Metadata> {
  if (!developerDocs()) return {};
  const d = devDocsIn(lang);
  const canonical = devDocsPath(lang);
  const index = await requestIndexable();
  const image = ogImagePath(lang);
  return {
    title: d.metaTitle,
    description: d.metaDescription,
    alternates: { canonical, languages: { ...Object.fromEntries(INDUSTRY_LANGS.map((l) => [`${l}-IN`, devDocsPath(l)])), "x-default": devDocsPath("en") } },
    robots: index ? { index: true, follow: true } : { index: false, follow: false },
    openGraph: { type: "website", siteName: BRAND_NAME, title: d.metaTitle, description: d.metaDescription, url: canonical, locale: `${lang}_IN`, images: [{ url: image, width: OG_SIZE.width, height: OG_SIZE.height, alt: d.headline }] },
    twitter: { card: "summary_large_image", title: d.metaTitle, description: d.metaDescription, images: [image] },
  };
}

export async function DevDocsScreen({ lang }: { lang: IndustryLang }) {
  if (!developerDocs()) notFound();
  const theme = readTheme((await cookies()).get(THEME_COOKIE)?.value);
  const t = siteT(lang);
  return (
    <SiteRoot theme={theme} lang={lang} site className="min-h-screen">
      <div id="top" data-screen="landing" data-page="developer-docs">
        <a href="#main" className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-50 focus:rounded-lg focus:bg-charcoal focus:px-4 focus:py-3 focus:text-on-charcoal">
          {t("skip")}
        </a>
        <DevDocsPage t={t} lang={lang} />
      </div>
    </SiteRoot>
  );
}
