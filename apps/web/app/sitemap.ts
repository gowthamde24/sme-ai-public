import type { MetadataRoute } from "next";

import { developerDocs, industryPages, questionsPages } from "@/lib/screens/flag";
import { QUESTIONS, questionPath } from "@/lib/questions/questions";
import { requestIndexable } from "@/lib/seo/index-rule";
import { devDocsPath } from "@/lib/site/dev-docs";
import { DEV_GUIDE_SLUG, industryPath, INDUSTRY_LANGS, INDUSTRY_PAGES } from "@/lib/site/industries";
import { PUBLIC_LANGS, PUBLIC_URL } from "@/lib/seo/site";
import { isServed } from "@/lib/site/mode";
import { sitePath } from "@/lib/site/paths";
import { allTargets } from "@/lib/site/routes";

export const dynamic = "force-dynamic";

/** sitemap.xml (job BS, extended by jobs CM and DQ): every page the site serves, in every language, with its language alternates; empty unless the response may be indexed (lib/seo/index-rule.ts). Website mode lists only the pages it serves. */
export default async function sitemap(): Promise<MetadataRoute.Sitemap> {
  if (!(await requestIndexable())) return [];
  const pages = allTargets().filter((target) => isServed(target)).flatMap((target) => {
    const languages = Object.fromEntries(PUBLIC_LANGS.map((l) => [l === "en" ? "en-IN" : `${l}-IN`, PUBLIC_URL + sitePath(l, target)]));
    return PUBLIC_LANGS.map((l) => ({ url: PUBLIC_URL + sitePath(l, target), changeFrequency: "monthly" as const, priority: target.kind === "home" ? (l === "en" ? 1 : 0.8) : l === "en" ? 0.7 : 0.5, alternates: { languages } }));
  });
  const legal = ["/privacy", "/terms", "/data-deletion", "/acceptable-use/policy"].map((path) => ({ url: `${PUBLIC_URL}${path}`, changeFrequency: "yearly" as const, priority: 0.3 }));
  const industries = industryPages() ? [...INDUSTRY_PAGES.map((p) => p.slug), DEV_GUIDE_SLUG].flatMap((slug) => {
    const languages = Object.fromEntries(INDUSTRY_LANGS.map((l) => [`${l}-IN`, PUBLIC_URL + industryPath(l, slug)]));
    return INDUSTRY_LANGS.map((l) => ({ url: PUBLIC_URL + industryPath(l, slug), changeFrequency: "monthly" as const, priority: l === "en" ? 0.6 : 0.4, alternates: { languages } }));
  }) : [];
  const docs = developerDocs() ? INDUSTRY_LANGS.map((l) => ({ url: PUBLIC_URL + devDocsPath(l), changeFrequency: "monthly" as const, priority: l === "en" ? 0.6 : 0.4, alternates: { languages: Object.fromEntries(INDUSTRY_LANGS.map((x) => [`${x}-IN`, PUBLIC_URL + devDocsPath(x)])) } })) : [];
  // the questions and answers (QUESTIONS_PAGES; English only for now)
  const questions = questionsPages() ? [{ url: `${PUBLIC_URL}/questions`, changeFrequency: "weekly" as const, priority: 0.6 }, ...QUESTIONS.questions.map((q) => ({ url: PUBLIC_URL + questionPath(q.slug), changeFrequency: "monthly" as const, priority: 0.5 }))] : [];
  return [...pages, ...industries, ...docs, ...questions, ...legal];
}
