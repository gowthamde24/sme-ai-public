import type { Metadata } from "next";

import { IndustryScreen, industryMetadata } from "@/components/v2/site/v9/industry-route";
import { INDUSTRY_PAGES } from "@/lib/site/industries";

type Props = { params: Promise<{ industry: string }> };

/** `/for/clinics`, `/for/wholesale`, ...: the industry pages behind INDUSTRY_PAGES=1, in English (`/te/for/...` etc.: app/[first]/[second]/[third]). Off: a 404 (and no sitemap entry). */
export const dynamicParams = true;
export function generateStaticParams() {
  return INDUSTRY_PAGES.map((p) => ({ industry: p.slug }));
}

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  return industryMetadata((await params).industry, "en");
}

export default async function IndustryRoute({ params }: Props) {
  return IndustryScreen({ slug: (await params).industry, lang: "en" });
}
