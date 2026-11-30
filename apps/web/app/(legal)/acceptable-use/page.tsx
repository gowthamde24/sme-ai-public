import type { Metadata } from "next";

import { LegalDoc } from "@/components/v2/legal/LegalDoc";
import { getSiteLang } from "@/i18n/get-lang";
import { legalMetadata } from "@/lib/legal/page-metadata";
import { legalDraftPages } from "@/lib/screens/flag";

import { SiteRoute, siteMetadataFor } from "../../site-route";

export async function generateMetadata(): Promise<Metadata> {
  // the long legal draft is never indexed
  if (legalDraftPages()) return legalMetadata("/acceptable-use", "Acceptable Use Policy", "What you may and may not do when you call or message people with the service. Draft.", false);
  return siteMetadataFor(["acceptable-use"]);
}

export const dynamic = "force-dynamic";

/**
 * /acceptable-use. Where LEGAL_DRAFT_PAGES is on (staging): the long legal DRAFT for the owner to read (lib/legal/aup-text.ts, English only). Everywhere else: the public site's acceptable-use page, the one
 * the footer links to. (This address has a route of its own, which is chosen before the public site's: while it answered 404 off staging, the footer link was dead on stack19.com, found 30 Nov 2026.)
 */
export default async function AcceptableUsePage() {
  if (legalDraftPages()) return <LegalDoc id="aup" lang={await getSiteLang()} />;
  return <SiteRoute segments={["acceptable-use"]} />;
}
