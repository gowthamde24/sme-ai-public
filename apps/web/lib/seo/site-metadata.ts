import type { Metadata } from "next";

import { BRAND_NAME } from "@/design/brand";
import { fillPlain } from "@/i18n/fill";
import type { SiteLang } from "@/i18n/lang";
import { pubDict } from "@/i18n/public";
import { siteDict } from "@/i18n/site";
import { articleBySlug, articleKeys, pubVars } from "@/lib/public/data";
import { launchedText, packTextLevel } from "@/lib/site/launch-words";
import { SITE_PACKS, textIn } from "@/lib/site/packs";
import { sitePath, type SiteTarget } from "@/lib/site/paths";

import { OG_SIZE, PUBLIC_LANGS, SITE_LIVE, ogImagePath, ogImagePathForSlug } from "./site";

const LOCALE: Record<SiteLang, string> = { en: "en_IN", te: "te_IN", hi: "hi_IN", kn: "kn_IN", ta: "ta_IN" };
const HREFLANG: Record<SiteLang, string> = { en: "en-IN", te: "te-IN", hi: "hi-IN", kn: "kn-IN", ta: "ta-IN" };

/** The title and the description of a page in one language. `launched` (the LAUNCH switch is open, M3 16 Dec 2026): a key reads its after-launch words `post.<key>` when the store has them, and a business type's title loses "(soon)". */
export function pageText(lang: SiteLang, target: SiteTarget, launched = false): { title: string; description: string; image: string; imageAlt: string } {
  const plain = siteDict(lang);
  const d = (launched ? new Proxy(plain, { get: (o, k: string) => (o as Record<string, string>)[`post.${k}`] ?? (o as Record<string, string>)[k] }) : plain) as typeof plain;
  const after = launched ? launchedText : (s: string) => s;
  const home = { title: d["meta.title"], description: d["meta.description"], image: ogImagePath(lang), imageAlt: d["v9.hero.3"] };
  if (target.kind === "home") return { ...home, title: fillPlain(home.title), description: fillPlain(home.description), imageAlt: fillPlain(home.imageAlt) };
  if (target.kind === "pack") {
    const pack = SITE_PACKS.find((p) => p.slug === target.slug);
    if (pack) return { title: fillPlain(launched ? launchedText(textIn(pack.meta.title, lang), packTextLevel(pack.meta.title.en)) : textIn(pack.meta.title, lang)), description: fillPlain(launched ? launchedText(textIn(pack.meta.description, lang), packTextLevel(pack.meta.description.en)) : textIn(pack.meta.description, lang)), image: ogImagePathForSlug(pack.slug, lang), imageAlt: fillPlain(after(textIn(pack.hero.h1, lang))) };
  }
  const pubPlain = pubDict(lang);
  const pub = (launched ? new Proxy(pubPlain, { get: (o, k: string) => (o as Record<string, string>)[`post.${k}`] ?? (o as Record<string, string>)[k] }) : pubPlain) as typeof pubPlain;
  if (target.kind === "article") {
    const a = articleBySlug(target.slug);
    if (a) return { title: fillPlain(`${pub[articleKeys(a).title]}: {brand}`, pubVars()), description: fillPlain(pub[articleKeys(a).summary], pubVars()), image: home.image, imageAlt: fillPlain(home.imageAlt) };
  }
  if (target.kind === "page") {
    const own = ({ status: "status", "acceptable-use": "aup", refunds: "refund", "talk-to-us": "talk", help: "help", pricing: "price" } as Record<string, string | undefined>)[target.page];
    if (own) return { title: fillPlain(pub[`pub.${own}.meta.t` as keyof typeof pub], pubVars()), description: fillPlain(pub[`pub.${own}.meta.d` as keyof typeof pub], pubVars()), image: home.image, imageAlt: fillPlain(home.imageAlt) };
  }
  const key = target.kind === "page" ? ({ pricing: "pricing", "how-it-works": "how", security: "security", contact: "contact" } as Record<string, "pricing" | "how" | "security" | "contact">)[target.page] ?? "pricing" : "pricing";
  return { title: fillPlain(d[`meta.${key}.title`]), description: fillPlain(d[`meta.${key}.description`]), image: home.image, imageAlt: fillPlain(home.imageAlt) };
}

/**
 * The head of one public page in one language (job CM, extending job BS): a plain title and description in that language, the page's own address as canonical, the same page in the other languages as alternates, a share
 * picture with the owl (Open Graph and Twitter; a business type's page has its own), and the robots rule: noindex unless `index` (lib/seo/index-rule.ts: the launch switch, or website mode served from stack19.com). `canonical` is the address this response is served at ("/"
 * is cookie-driven, so it is "/" whatever language the cookie says; "/te" is always Telugu).
 */
export function siteMetadata(lang: SiteLang, target: SiteTarget, canonical: string = sitePath(lang, target), index: boolean = SITE_LIVE, launched = false): Metadata {
  const { title, description, image, imageAlt } = pageText(lang, target, launched);
  const img = { url: image, width: OG_SIZE.width, height: OG_SIZE.height, alt: imageAlt };
  return {
    title,
    description,
    alternates: {
      canonical,
      languages: { ...Object.fromEntries(PUBLIC_LANGS.map((l) => [HREFLANG[l], sitePath(l, target)])), "x-default": sitePath("en", target) },
    },
    // Tamil pages stay reachable but are never indexed until they are finished (owner, 5 Dec 2026)
    robots: index && lang !== "ta" ? { index: true, follow: true } : { index: false, follow: false },
    openGraph: { type: "website", siteName: BRAND_NAME, title, description, url: canonical, locale: LOCALE[lang], images: [img] },
    twitter: { card: "summary_large_image", title, description, images: [img.url] },
  };
}
