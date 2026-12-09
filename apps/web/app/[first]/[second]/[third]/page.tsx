import type { Metadata } from "next";

import { IndustryScreen, industryMetadata } from "@/components/v2/site/v9/industry-route";
import { isTranslatedIndustryLang } from "@/lib/site/industries";

import { SiteRoute, siteMetadataFor } from "../../../site-route";

type Props = { params: Promise<{ first: string; second: string; third: string }> };

/** "/te/help/set-up-your-assistant": a help article in Telugu, Hindi, Kannada or Tamil (see app/site-route.tsx). "/te/for/clinics": a trade page in Telugu, Hindi or Kannada. */
export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { first, second, third } = await params;
  if (second === "for" && isTranslatedIndustryLang(first)) return industryMetadata(third, first);
  return siteMetadataFor([first, second, third]);
}

export default async function SiteThirdPage({ params }: Props) {
  const { first, second, third } = await params;
  if (second === "for" && isTranslatedIndustryLang(first)) return <IndustryScreen slug={third} lang={first} />;
  return <SiteRoute segments={[first, second, third]} />;
}
