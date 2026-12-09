import type { Metadata } from "next";
import { cookies } from "next/headers";
import { notFound } from "next/navigation";

import { V2Root } from "@/components/v2/V2Root";
import { BRAND_NAME } from "@/design/brand";
import { THEME_COOKIE, readTheme } from "@/i18n/preferences";
import { siteT } from "@/i18n/site";
import { industryPages } from "@/lib/screens/flag";
import { requestIndexable } from "@/lib/seo/index-rule";
import { OG_SIZE, ogImagePath } from "@/lib/seo/site";
import { industryPath, INDUSTRY_LANGS, type IndustryLang } from "@/lib/site/industries";
import { industryIn } from "@/lib/site/industry-words";

import { IndustryPage } from "./IndustryPage";

/** The head and the page of a trade page in one language: shared by `/for/<industry>` and `/te|hi|kn/for/<industry>`. */
export async function industryMetadata(slug: string, lang: IndustryLang): Promise<Metadata> {
  if (!industryPages()) return {};
  const found = industryIn(slug, lang);
  if (!found) return {};
  const page = found.industry;
  const canonical = industryPath(lang, slug);
  const index = await requestIndexable();
  const image = ogImagePath(lang);
  return {
    title: page.metaTitle,
    description: page.metaDescription,
    alternates: { canonical, languages: { ...Object.fromEntries(INDUSTRY_LANGS.map((l) => [`${l}-IN`, industryPath(l, slug)])), "x-default": industryPath("en", slug) } },
    robots: index ? { index: true, follow: true } : { index: false, follow: false },
    openGraph: { type: "website", siteName: BRAND_NAME, title: page.metaTitle, description: page.metaDescription, url: canonical, locale: `${lang}_IN`, images: [{ url: image, width: OG_SIZE.width, height: OG_SIZE.height, alt: page.headline }] },
    twitter: { card: "summary_large_image", title: page.metaTitle, description: page.metaDescription, images: [image] },
  };
}

export async function IndustryScreen({ slug, lang }: { slug: string; lang: IndustryLang }) {
  if (!industryPages()) notFound();
  const found = industryIn(slug, lang);
  if (!found) notFound();
  const theme = readTheme((await cookies()).get(THEME_COOKIE)?.value);
  const t = siteT(lang);
  return (
    <V2Root theme={theme} lang={lang} site className="min-h-screen">
      <div id="top" data-screen="landing" data-page="industry">
        <a href="#main" className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-50 focus:rounded-lg focus:bg-charcoal focus:px-4 focus:py-3 focus:text-on-charcoal">
          {t("skip")}
        </a>
        <IndustryPage industry={found.industry} ui={found.ui} lang={lang} t={t} />
      </div>
    </V2Root>
  );
}
