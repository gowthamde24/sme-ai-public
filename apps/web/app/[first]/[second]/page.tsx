import type { Metadata } from "next";

import { DevDocsScreen, devDocsMetadata } from "@/components/v2/site/v9/dev-docs-route";
import { isTranslatedIndustryLang } from "@/lib/site/industries";

import { SiteRoute, siteMetadataFor } from "../../site-route";

type Props = { params: Promise<{ first: string; second: string }> };

/** "/te/pricing", "/hi/construction", ...: a page in Telugu, Hindi or Kannada (see app/site-route.tsx); "/te/developers" (Telugu, Hindi, Kannada): the developer reference (DEVELOPER_DOCS). */
export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { first, second } = await params;
  if (second === "developers" && isTranslatedIndustryLang(first)) return devDocsMetadata(first);
  return siteMetadataFor([first, second]);
}

export default async function SiteSecondPage({ params }: Props) {
  const { first, second } = await params;
  if (second === "developers" && isTranslatedIndustryLang(first)) return <DevDocsScreen lang={first} />;
  return <SiteRoute segments={[first, second]} />;
}
